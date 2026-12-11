#!/usr/bin/env python3
"""e+e- pair mass of the DDVCS Bethe-Heitler events: RDataFrame on top of podio's reader.

``podio::CreateDataFrame`` puts podio's own reader under RDataFrame
(``podio/DataSource.h``). The columns are not flat numbers but whole
collections, ``edm4hep::MCParticleCollection`` and so on, so the code in
``Define`` works with the EDM objects as EICrecon does (``p.getMomentum()``,
relations included), while RDataFrame runs the event loop. The per-event code
is C++ compiled at run time. Only the collections named are read. Booking
and the event loop follow the same RDataFrame practice as ``analyse_rdf.py``
(``rdf_common.py``).

Compared with plain RDataFrame (``analyse_rdf.py``), which reads the flat
columns, this builds every object of the collections it reads, so it is
slower. It is the reader to use when relations or EDM helpers are needed.

Run it on one thread (the default). With ``--threads 4`` it hung in testing
(podio 1.9, ROOT 6.40, files read over root://); the cause was not looked into.

Per event, the same as ``analyse_rdf.py``:
  truth pair  the final-state e+ and e- whose parent is the generator's timelike photon
              (generatorStatus 3), found through the MCParticles parents relation
  reco pair   the tracks the truth-matching (ReconstructedChargedParticleAssociations)
              links to those two particles, given the electron mass

    analyse_podio_rdf.py --selection selection.json --out result.podio_rdf.json [--threads 1]
"""
import argparse
import time

import numpy as np
import ROOT

import common
import rdf_common

COLLECTIONS = ['MCParticles', 'ReconstructedChargedParticles', 'ReconstructedChargedParticleAssociations']

for lib in ('libpodioDataSourceDict', 'libedm4hepDict', 'libedm4eicDict'):
    if ROOT.gSystem.Load(lib) < 0:
        raise SystemExit(f'cannot load {lib}: run inside eic-shell')

ROOT.gInterpreter.Declare(r'''
#include "podio/DataSource.h"
#include "edm4hep/MCParticleCollection.h"
#include "edm4eic/ReconstructedParticleCollection.h"
#include "edm4eic/MCRecoParticleAssociationCollection.h"
#include <set>
namespace ddvcs {
// px, py, pz, sign and mass of the objects with a non-zero sign go to ddvcs::pair_mass
// (rdf_common.py). The objects are read with the EDM's own accessors.
struct Entries {
  RVecD px, py, pz, q, m;
  template <class O> void add(const O& o, double sign, double mass) {
    const auto p = o.getMomentum();
    px.push_back(p.x); py.push_back(p.y); pz.push_back(p.z); q.push_back(sign); m.push_back(mass);
  }
  double mass() const { return pair_mass(px, py, pz, q, m); }
};
// Whether a particle comes from the timelike photon: a final-state e+ or e- whose first parent
// has generator status 3.
inline bool from_photon(const edm4hep::MCParticle& p) {
  if (p.getGeneratorStatus() != 1 || std::abs(p.getPDG()) != 11) return false;
  const auto parents = p.getParents();
  return !parents.empty() && parents[0].getGeneratorStatus() == 3;
}
inline double truth_pair_mass(const edm4hep::MCParticleCollection& mc) {
  Entries e;
  for (const auto& p : mc)
    if (from_photon(p)) e.add(p, -p.getPDG(), p.getMass());       // e- has PDG > 0
  return e.mass();
}
inline double reco_pair_mass(const edm4eic::MCRecoParticleAssociationCollection& assoc, double electron_mass) {
  Entries e;
  std::set<int> seen;                                           // a track linked twice counts once
  for (const auto& a : assoc) {
    const auto sim = a.getSim();
    const auto rec = a.getRec();
    if (!sim.isAvailable() || !rec.isAvailable() || !from_photon(sim)) continue;
    if (seen.insert(rec.getObjectID().index).second) e.add(rec, rec.getCharge(), electron_mass);
  }
  return e.mass();
}
}
''')


def strings(xs):
    v = ROOT.std.vector['std::string']()
    for x in xs:
        v.push_back(x)
    return v


def frame(urls):
    """The data frame over the files, with m_true, m_reco and ntrk defined. Nothing is read yet."""
    return (ROOT.podio.CreateDataFrame(strings(urls), strings(COLLECTIONS))
          .Define('m_true', 'ddvcs::truth_pair_mass(MCParticles)')
          .Define('m_reco', f'ddvcs::reco_pair_mass(ReconstructedChargedParticleAssociations, {common.ELECTRON_MASS})')
          .Define('ntrk', '(int)ReconstructedChargedParticles.size()'))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selection', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--threads', type=int, default=1, help='more than 1 hung in testing')
    a = ap.parse_args()
    sel, urls = common.load_selection(a.selection)
    started = time.time()
    if a.threads > 1:
        ROOT.EnableImplicitMT(a.threads)

    groups = rdf_common.group_by_format(urls)    # one frame per storage format
    print('formats:', {k: len(v) for k, v in groups.items()})
    tally, cutflow = rdf_common.run({k: frame(v) for k, v in groups.items()}, concurrent=False)
    import podio
    common.write_result(a.out, 'podio_rdf', tally, sel, a.selection, urls, started,
                        {'ROOT': ROOT.gROOT.GetVersion(), 'podio': podio.__version__, 'numpy': np.__version__},
                        {'cutflow': cutflow, 'formats': {k: len(v) for k, v in groups.items()}})


if __name__ == '__main__':
    main()
