#!/usr/bin/env python3
"""e+e- pair mass of the DDVCS Bethe-Heitler events, read with ROOT RDataFrame.

RDataFrame reads the RNTuple columns by name (``MCParticles.momentum.x`` ...)
over all files at once and on several threads. The code follows RDataFrame
practice (see ``rdf_common.py``): ``Define`` with ``ROOT::VecOps``, named
``Filter``s, lazily booked ``Count``/``Histo1D``/``Report``, one event loop.
It is the fastest of the readers here.

Per event:
  truth pair  the final-state e+ and e- whose parent is the generator's timelike photon
              (generatorStatus 3), found through the MCParticles parents relation
  reco pair   the tracks in ReconstructedChargedParticles that the truth-matching
              (ReconstructedChargedParticleAssociations) links to those two particles,
              given the electron mass; the highest-pT one of each charge if there are more

Both relations are followed by hand on the flat columns: ``MCParticles.parents_begin``
points into the index column ``_MCParticles_parents.index``, and an association is
two index columns, ``_ReconstructedChargedParticleAssociations_rec.index`` (the
track) and ``..._sim.index`` (the MC particle). See ``rdf_common.py``.

    analyse_rdf.py --selection selection.json --out result.rdf.json [--threads 8]
"""
import argparse
import time

import numpy as np
import ROOT

import common
import rdf_common


def frame(urls):
    """The data frame over the files, with m_true, m_reco and ntrk defined. Nothing is read yet."""
    mc, trk, assoc = 'MCParticles', 'ReconstructedChargedParticles', '_ReconstructedChargedParticleAssociations'
    return (ROOT.RDataFrame('events', urls)
          .Define('from_gamma', f'ddvcs::first_parent_has_status({mc}.parents_begin, {mc}.parents_end,'
                                f' _{mc}_parents.index, {mc}.generatorStatus, 3)')
          .Define('lep', f'{mc}.generatorStatus == 1 && abs({mc}.PDG) == 11 && from_gamma')
          .Define('m_true', f'ddvcs::pair_mass({mc}.momentum.x[lep], {mc}.momentum.y[lep], {mc}.momentum.z[lep],'
                            f' -{mc}.PDG[lep], {mc}.mass[lep])')                 # e- has PDG > 0
          .Define('matched', f'ddvcs::matched_to({trk}.charge.size(), {assoc}_rec.index, {assoc}_sim.index, lep)')
          .Define('m_reco', f'ddvcs::pair_mass({trk}.momentum.x[matched], {trk}.momentum.y[matched],'
                            f' {trk}.momentum.z[matched], {trk}.charge[matched],'
                            f' ROOT::RVecD(Sum(matched, std::size_t(0)), {common.ELECTRON_MASS}))')
          .Define('ntrk', f'(int){trk}.charge.size()'))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selection', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--threads', type=int, default=8)
    a = ap.parse_args()
    sel, urls = common.load_selection(a.selection)
    started = time.time()
    if a.threads > 1:
        ROOT.EnableImplicitMT(a.threads)

    groups = rdf_common.group_by_format(urls)    # one frame per storage format
    print('formats:', {k: len(v) for k, v in groups.items()})
    tally, cutflow = rdf_common.run({k: frame(v) for k, v in groups.items()}, concurrent=True)
    common.write_result(a.out, 'rdataframe', tally, sel, a.selection, urls, started,
                        {'ROOT': ROOT.gROOT.GetVersion(), 'numpy': np.__version__}, {'cutflow': cutflow, 'formats': {k: len(v) for k, v in groups.items()}})


if __name__ == '__main__':
    main()
