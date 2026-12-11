"""What the two RDataFrame readers share: the per-event helpers and the booked results.

Follows RDataFrame practice: per-event quantities are ``Define``d with ROOT's
own vector tools (``ROOT::VecOps``, ``ROOT::Math::PxPyPzMVector``); the
selections are named ``Filter``s; every result (``Count``, ``Histo1D``,
``Report``) is booked lazily first and the event loop runs once, when the
first result is read. The histograms come back to numpy through ROOT's
UHI interface (``h.values()``).

One data frame reads one storage format. In a list that mixes TTree and
RNTuple files (the transition period), ``group_by_format`` splits the files
and ``run`` runs one frame per format and merges the results. The column
names of podio files are the same in both formats, so one ``Define`` serves
both.
"""
from concurrent.futures import ThreadPoolExecutor

import ROOT

import common

ROOT.gInterpreter.Declare(r'''
#include "ROOT/RVec.hxx"
#include "Math/Vector4D.h"
namespace ddvcs {
using ROOT::RVecD;
// Mass of the highest-pT entry of each sign (the first one on a tie); -1 when a sign is missing.
inline double pair_mass(const RVecD& px, const RVecD& py, const RVecD& pz, const RVecD& sign, const RVecD& mass) {
  if (px.empty()) return -1;
  const RVecD pt = sqrt(px * px + py * py);
  const auto ip = ROOT::VecOps::ArgMax(ROOT::VecOps::Where(sign > 0, pt, -1.));
  const auto in = ROOT::VecOps::ArgMax(ROOT::VecOps::Where(sign < 0, pt, -1.));
  if (!(sign[ip] > 0) || !(sign[in] < 0)) return -1;
  const ROOT::Math::PxPyPzMVector a(px[ip], py[ip], pz[ip], mass[ip]), b(px[in], py[in], pz[in], mass[in]);
  return std::max((a + b).M(), 0.);
}
// The same for columns of any number type (float momenta, int PDG codes ...), computed in double.
template <class X, class Y, class Z, class S, class M>
double pair_mass(const X& px, const Y& py, const Z& pz, const S& sign, const M& mass) {
  auto d = [](const auto& v) { return RVecD(v.begin(), v.end()); };
  return pair_mass(d(px), d(py), d(pz), d(sign), d(mass));
}
// For each particle, whether its first parent has the given generator status. The relation is
// stored as a range [begin, end) per particle into one index column of the whole event.
template <class B, class E, class I, class S>
ROOT::RVecB first_parent_has_status(const B& begin, const E& end, const I& parent, const S& status, int want) {
  ROOT::RVecB out(begin.size(), false);
  for (size_t i = 0; i < begin.size(); ++i)
    if (end[i] > begin[i]) out[i] = status[parent[begin[i]]] == want;
  return out;
}
// For each track, whether an association links it to a particle where `lep` holds. The association
// collection stores the two ends as index columns, rec (the track) and sim (the MC particle).
template <class R, class S, class L>
ROOT::RVecB matched_to(std::size_t ntrk, const R& rec, const S& sim, const L& lep) {
  ROOT::RVecB out(ntrk, false);
  for (size_t a = 0; a < rec.size(); ++a)
    if (sim[a] >= 0 && std::size_t(sim[a]) < lep.size() && lep[sim[a]] && rec[a] >= 0 && std::size_t(rec[a]) < ntrk)
      out[rec[a]] = true;
  return out;
}
}
''')


def book(df):
    """Book everything on a frame that has m_true, m_reco and ntrk defined. Nothing runs yet."""
    model = lambda name, e: (name, '', len(e) - 1, float(e[0]), float(e[-1]))
    truth = df.Filter('m_true >= 0', 'truth pair')
    both = truth.Filter('m_reco >= 0', 'and a reco track pair').Define('dm', 'm_reco - m_true')
    reco = df.Filter('m_reco >= 0', 'reco track pair')
    window = reco.Filter(f'm_reco > {common.WINDOW[0]} && m_reco < {common.WINDOW[1]}', 'reco mass in window')
    return {
        'events': df.Count(), 'true_pairs': truth.Count(), 'reco_pairs': reco.Count(),
        'both_pairs': both.Count(), 'in_window': window.Count(),
        'm_true': truth.Histo1D(model('m_true', common.MASS_EDGES), 'm_true'),
        'm_reco': reco.Histo1D(model('m_reco', common.MASS_EDGES), 'm_reco'),
        'dm': both.Histo1D(model('dm', common.DM_EDGES), 'dm'),
        'n_charged': df.Histo1D(model('n_charged', common.NTRK_EDGES), 'ntrk'),
        'reports': [both.Report(), window.Report()],      # a Report lists the filters above its node
    }


def tally(booked):
    """Run the event loop (once) and hand the results over as a common.Tally."""
    t = common.Tally()
    for k in ('events', 'true_pairs', 'reco_pairs', 'both_pairs', 'in_window'):
        setattr(t, k, int(booked[k].GetValue()))
    for k in ('m_true', 'm_reco', 'dm', 'n_charged'):
        t.h[k] = booked[k].GetValue().values().astype(float)       # UHI
    cutflow = [{'cut': c.GetName(), 'pass': int(c.GetPass()), 'all': int(c.GetAll())}
               for r in booked['reports'] for c in r.GetValue()]
    return t, cutflow


def file_format(url):
    """'RNTuple' or 'TTree': the name says so when it ends in .rnt.root, otherwise the file is asked."""
    if url.endswith('.rnt.root'):
        return 'RNTuple'
    f = ROOT.TFile.Open(url)
    if not f or f.IsZombie():
        raise OSError(f'cannot open {url}')
    key = f.GetKey('events')
    kind = key.GetClassName() if key else ''
    f.Close()
    if not kind:
        raise OSError(f'no "events" in {url}')
    return 'RNTuple' if 'RNTuple' in kind else 'TTree'


def group_by_format(urls, workers=16):
    """The files split by storage format, in their order. One data frame cannot mix TTree and RNTuple."""
    ROOT.EnableThreadSafety()
    with ThreadPoolExecutor(workers) as pool:
        kinds = list(pool.map(file_format, urls))
    groups = {}
    for url, kind in zip(urls, kinds):
        groups.setdefault(kind, []).append(url)
    return groups


def run(frames_by_format, concurrent=True):
    """Book every frame, run their event loops (together with RunGraphs when concurrent), merge the results."""
    booked = {k: book(df) for k, df in frames_by_format.items()}
    if concurrent and len(booked) > 1:
        ROOT.RDF.RunGraphs([b['events'] for b in booked.values()])
    total, cut = common.Tally(), {}
    for b in booked.values():
        t, cutflow = tally(b)
        total.add(t)
        for c in cutflow:
            m = cut.setdefault(c['cut'], {'cut': c['cut'], 'pass': 0, 'all': 0})
            m['pass'] += c['pass']
            m['all'] += c['all']
    return total, list(cut.values())
