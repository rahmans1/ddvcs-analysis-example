#!/usr/bin/env python3
"""Put the results of several readers side by side and say whether they agree.

    compare_results.py result.rdf.json result.uproot.json result.podio.json result.podio_rdf.json

The readers are fed the same selection and do the same per-event work, so the
counts and histograms are expected to be equal. A one-bin migration can occur
where a mass lands within float rounding of a bin edge. Two times are shown:
the whole run from process start, and the part after imports and start-up
(loading ROOT, compiling the C++ helpers).
"""
import json
import sys

import numpy as np

rs = [json.load(open(p)) for p in sys.argv[1:]]
if len(rs) < 2:
    sys.exit(__doc__)
if len({(r['sample'], tuple(r['files'])) for r in rs}) != 1:
    sys.exit('the results were not made from the same files')

rows = [('seconds, whole run', lambda r: r.get('seconds_total', '-')),
        ('seconds, after start-up', lambda r: r['seconds']), ('events', lambda r: r['events']),
        ('with truth pair', lambda r: r['events_with_truth_pair']),
        ('with reco pair', lambda r: r['events_with_reco_pair']),
        ('reco mass in window', lambda r: r['events_in_window']),
        ('within 100 MeV', lambda r: r['dm_within_100MeV']),
        ('shift [MeV]', lambda r: f'{1000 * r["fit"]["mean"]:+.1f}' if r['fit'] else '-'),
        ('width [MeV]', lambda r: f'{1000 * r["fit"]["sigma"]:.1f}' if r['fit'] else '-')]
print(f'{rs[0]["sample"]}, {rs[0]["files_read"]} files')
print(f'{"":22}' + ''.join(f'{r["reader"]:>14}' for r in rs))
for name, get in rows:
    print(f'{name:22}' + ''.join(f'{get(r):>14}' for r in rs))

ref = rs[0]
same = True
for r in rs[1:]:
    for k in ('events', 'events_with_truth_pair', 'events_with_reco_pair', 'events_in_window', 'dm_within_100MeV'):
        if r[k] != ref[k]:
            same = False
            print(f'DIFF {k}: {ref["reader"]} {ref[k]}, {r["reader"]} {r[k]}')
    for h in ref['hist']:
        d = np.abs(np.array(r['hist'][h]['counts']) - np.array(ref['hist'][h]['counts'])).sum()
        if d:
            same = False
            print(f'DIFF histogram {h}: {r["reader"]} differs from {ref["reader"]} by {int(d)} entries')
print('all readers agree' if same else 'the readers differ: see DIFF lines')
sys.exit(0 if same else 1)
