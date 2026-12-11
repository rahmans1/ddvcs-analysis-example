#!/usr/bin/env python3
"""Write the report of one analysis result: a plot and a short markdown page.

    report.py result.json [--outdir DIR]

Takes the result of any of ``analyse_rdf.py``, ``analyse_uproot.py``,
``analyse_podio.py``, ``analyse_podio_rdf.py``. Writes ``<sample>.<reader>.mass.png`` and ``<sample>.<reader>.report.md`` into DIR (default: beside
the result). Every number in the report is taken from the result file, whichever reader wrote it; nothing
is read from storage.
"""
import argparse
import json
import math
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def frac(k, n):
    """k/n as text with its binomial error."""
    if not n:
        return 'n/a'
    p = k / n
    return f'{100 * p:.1f} ± {100 * math.sqrt(p * (1 - p) / n):.1f} %'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('result')
    ap.add_argument('--outdir')
    a = ap.parse_args()
    r = json.load(open(a.result))
    outdir = a.outdir or os.path.dirname(os.path.abspath(a.result))
    os.makedirs(outdir, exist_ok=True)
    stem = f'{r["sample"]}.{r["reader"]}'
    png = os.path.join(outdir, f'{stem}.mass.png')
    md = os.path.join(outdir, f'{stem}.report.md')

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11, 4.2))
    def stairs(axis, key, **style):
        h = r['hist'][key]
        edges = np.linspace(h['lo'], h['hi'], len(h['counts']) + 1)
        axis.stairs(h['counts'], edges, **style)
        return 1000 * (edges[1] - edges[0])
    stairs(ax, 'm_true', label='truth e+e- pair (from the photon)', color='0.55', lw=1)
    width = stairs(ax, 'm_reco', label='matched reconstructed tracks', color='C0', lw=1.5)
    ax.axvspan(*r['window'], color='0.9', zorder=0, label='window')
    ax.set_xlabel('e+e- pair mass [GeV]')
    ax.set_ylabel(f'events / {width:.0f} MeV')
    ax.legend(fontsize=8)
    width = stairs(bx, 'dm', label='reco minus truth', color='C0', lw=1.5)
    fit = r['fit']
    if fit:
        x = np.linspace(*fit['range'], 100)
        bx.plot(x, fit['amplitude'] * np.exp(-0.5 * ((x - fit['mean']) / fit['sigma']) ** 2), 'C3--', lw=1,
                label=f'core fit: {1000 * fit["mean"]:+.0f} MeV, σ {1000 * fit["sigma"]:.0f} MeV')
    bx.set_yscale('log')
    bx.set_xlabel('reconstructed minus truth pair mass [GeV]')
    bx.set_ylabel(f'events / {width:.0f} MeV')
    bx.legend(fontsize=8)
    fig.suptitle(f'{r["sample"]}: {r["events"]} events, {r["files_read"]} files, read with {r["reader"]}', fontsize=10)
    fig.tight_layout()
    fig.savefig(png, dpi=130)

    n = r['events']
    lines = [
        f'# {r["sample"]}: e+e- pair mass check', '',
        f'Read {r["files_read"]} of the sample\'s {r["files_in_sample"]} files '
        f'({n} events) in {r.get("seconds_total", r["seconds"])} s (whole run; {r["seconds"]} s after start-up) with the {r["reader"]} reader '
        f'({", ".join(f"{k} {v}" for k, v in r["versions"].items())}), on {r["made"]}.', '',
        '| Quantity | Value |', '|---|---|',
        f'| Events read | {n} |',
        f'| With a truth e+e- pair from the photon | {r["events_with_truth_pair"]} ({frac(r["events_with_truth_pair"], n)}) |',
        f'| With both pair leptons matched to opposite-charge tracks | {r["events_with_reco_pair"]} ({frac(r["events_with_reco_pair"], n)}) |',
        f'| Reconstructed mass within 100 MeV of the truth | {r["dm_within_100MeV"]} ({frac(r["dm_within_100MeV"], r["events_with_both_pairs"])} of the matched) |',
        f'| Reconstructed pair mass in {r["window"][0]:g}-{r["window"][1]:g} GeV | {r["events_in_window"]} ({frac(r["events_in_window"], n)}) |',
    ]
    if fit:
        lines.append(f'| Mass shift, reco minus truth (core fit) | {1000 * fit["mean"]:+.1f} ± {1000 * fit["mean_err"]:.1f} MeV |')
        lines.append(f'| Mass resolution (core fit) | {1000 * fit["sigma"]:.1f} ± {1000 * fit["sigma_err"]:.1f} MeV |')
    else:
        lines.append('| Resolution fit | not made (too few pairs or fit failed) |')
    if r.get('cutflow'):
        lines += ['', '| RDataFrame filter | Passed | Of |', '|---|---|---|']
        lines += [f'| {c["cut"]} | {c["pass"]} | {c["all"]} |' for c in r['cutflow']]
    lines += ['', f'![pair mass]({os.path.basename(png)})', '',
              'The truth pair is the final-state e+ and e- whose parent is the timelike photon (generator status 3). '
              'The reconstructed pair is the tracks the truth-matching associations link to them, given the electron '
              'mass; no particle identification or event selection is applied. Bethe-Heitler pairs have a falling mass '
              'spectrum with no peak, so the resolution is measured on reco minus truth. The fit is a Gaussian on the core '
              f'({1000 * fit["range"][0]:.0f} to {1000 * fit["range"][1]:+.0f} MeV), so it leaves out the radiative tail.'
              if fit else 'No fit was made.',
              '', f'Area: `{r["base"]}`. The files read are listed in `{os.path.basename(a.result)}`.', '']
    open(md, 'w').write('\n'.join(lines))
    print(f'wrote {png}\nwrote {md}')


if __name__ == '__main__':
    main()
