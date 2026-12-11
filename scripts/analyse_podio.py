#!/usr/bin/env python3
"""e+e- pair mass of the DDVCS Bethe-Heitler events, read with podio's reader.

podio gives back the EDM itself: a frame per event, collections of typed
objects with their accessors (``getPDG()``, ``getMomentum()``), and the
relations between them. Code written this way reads like the C++ of an
EICrecon algorithm. The work is a Python loop over events and particles, so
it is slow (about 30 s per 1,000-event file over the door). Use it for a few
files, or when relations matter.

Name the collections in ``reader.get('events', COLLECTIONS)``: without them
podio builds every collection of the event (about 45 s per file). With podio
1.9 the whole event is still read from the file (about 256 MB), so naming the
collections saves object building, not bytes.

Per event, the same as ``analyse_rdf.py``:
  truth pair  the final-state e+ and e- whose parent is the generator's timelike photon
              (generatorStatus 3), found through the MCParticles parents relation
  reco pair   the tracks the truth-matching (ReconstructedChargedParticleAssociations)
              links to those two particles, given the electron mass

Here the relations are plain accessors: ``p.getParents()`` gives the parent
particles, and an association's ``getSim()`` and ``getRec()`` give the two
objects it links, compared by their ``getObjectID().index``.

``podio.reading.get_reader`` picks the TTree or the RNTuple reader for each
file. It decides from the first file of a list, so a list that mixes the two
formats crashes it (podio 1.9). Here each file gets its own reader, so mixed
lists work.

    analyse_podio.py --selection selection.json --out result.podio.json [-j 8]
"""
import argparse
import math
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import common

COLLECTIONS = ['MCParticles', 'ReconstructedChargedParticles', 'ReconstructedChargedParticleAssociations']


def pair_mass(entries):
    """entries: (sign, px, py, pz, mass). Mass of the leading-pT entry of each sign; -1 if one is missing."""
    best = {}
    for sign, px, py, pz, m in entries:
        if sign == 0:
            continue
        s = sign > 0
        pt = math.hypot(px, py)
        if s not in best or pt > best[s][0]:
            best[s] = (pt, px, py, pz, m)
    if len(best) < 2:
        return -1.0
    E = sum(math.sqrt(px * px + py * py + pz * pz + m * m) for _, px, py, pz, m in best.values())
    x, y, z = (sum(b[i] for b in best.values()) for i in (1, 2, 3))
    return math.sqrt(max(E * E - x * x - y * y - z * z, 0.0))


def one(url):
    from podio.reading import get_reader       # imported in the worker, after the fork
    m_true, m_reco, ntrk = [], [], []
    for frame in get_reader(url).get('events', COLLECTIONS):   # TTree or RNTuple, as the file is
        leptons, pair = [], set()
        for p in frame.get('MCParticles'):
            if p.getGeneratorStatus() != 1 or abs(p.getPDG()) != 11:
                continue
            parents = p.getParents()
            if len(parents) == 0 or parents[0].getGeneratorStatus() != 3:
                continue
            mom = p.getMomentum()
            leptons.append((-p.getPDG(), mom.x, mom.y, mom.z, p.getMass()))     # e- has PDG > 0
            pair.add(p.getObjectID().index)
        matched = set()
        for a in frame.get('ReconstructedChargedParticleAssociations'):
            sim, rec = a.getSim(), a.getRec()
            if sim.isAvailable() and rec.isAvailable() and sim.getObjectID().index in pair:
                matched.add(rec.getObjectID().index)
        tracks = frame.get('ReconstructedChargedParticles')
        reco = []
        for i in sorted(matched):
            t = tracks[i]
            mom = t.getMomentum()
            reco.append((t.getCharge(), mom.x, mom.y, mom.z, common.ELECTRON_MASS))
        m_true.append(pair_mass(leptons))
        m_reco.append(pair_mass(reco))
        ntrk.append(len(tracks))
    return common.Tally().fill(m_true, m_reco, ntrk)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selection', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('-j', '--jobs', type=int, default=8, help='files read at once')
    a = ap.parse_args()
    sel, urls = common.load_selection(a.selection)
    started = time.time()
    tally = common.Tally()
    with ProcessPoolExecutor(a.jobs) as pool:
        for t in pool.map(one, urls):
            tally.add(t)
    import ROOT
    common.write_result(a.out, 'podio', tally, sel, a.selection, urls, started,
                        {'ROOT': ROOT.gROOT.GetVersion(), 'numpy': np.__version__})


if __name__ == '__main__':
    main()
