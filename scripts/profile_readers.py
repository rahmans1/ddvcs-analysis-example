#!/usr/bin/env python3
"""Where the time goes: profile one reader on the files of a selection, on one core.

Runs the reader's own code with no parallel work: start-up once, then the
files one after another. For each phase it records the wall time, the CPU time
and the bytes the process read (``rchar`` from /proc, which counts network
reads). The RDataFrame readers read all files in one event loop, so their time
per file is the loop divided by the number of files.

    profile_readers.py --selection selection.json --reader uproot [--out profile.uproot.json]

Readers: rdf, uproot, podio, podio_rdf. Linux only (reads /proc/self/io).
Start each reader in a fresh process, so that one reader's start-up is not
hidden by another's.
"""
import argparse
import json
import os
import resource
import sys
import time

T_START = time.time()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def rchar():
    for line in open('/proc/self/io'):
        if line.startswith('rchar'):
            return int(line.split()[1])


def cpu():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


class Clock:
    def __init__(self):
        self.phases, self.last = [], (T_START, 0.0, 0)
        self.last = (time.time(), cpu(), rchar())

    def mark(self, name):
        now = (time.time(), cpu(), rchar())
        self.phases.append({'phase': name, 'wall': round(now[0] - self.last[0], 2),
                            'cpu': round(now[1] - self.last[1], 2), 'MB': round((now[2] - self.last[2]) / 1e6, 1)})
        self.last = now


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selection', required=True)
    ap.add_argument('--reader', required=True, choices=['rdf', 'uproot', 'podio', 'podio_rdf'])
    ap.add_argument('--out')
    a = ap.parse_args()
    clock = Clock()

    import common
    sel, urls = common.load_selection(a.selection)
    if a.reader in ('rdf', 'podio_rdf'):
        import rdf_common
        m = __import__('analyse_rdf' if a.reader == 'rdf' else 'analyse_podio_rdf')
        clock.mark('start-up: import, load ROOT, compile helpers')
        booked = rdf_common.book(m.frame(urls))
        clock.mark('set-up: open files, compile Defines, book')
        tally, _ = rdf_common.tally(booked)
        clock.mark(f'event loop over {len(urls)} files')
    else:
        m = __import__('analyse_uproot' if a.reader == 'uproot' else 'analyse_podio')
        if a.reader == 'podio':
            import ROOT  # noqa: F401  (loaded here so that start-up is counted as start-up)
            from podio.reading import get_reader  # noqa: F401
        clock.mark('start-up: imports')
        tally = common.Tally()
        for i, url in enumerate(urls):
            tally.add(m.one(url))
            clock.mark(f'file {i + 1}')

    phases = clock.phases
    start = sum(p['wall'] for p in phases if p['phase'].startswith(('start-up', 'set-up')))
    work = [p for p in phases if not p['phase'].startswith(('start-up', 'set-up'))]
    out = {'reader': a.reader, 'sample': sel['sample'], 'files': len(urls), 'events': tally.events,
           'reco_pairs': tally.reco_pairs, 'phases': phases,
           'start_s': round(start, 1),
           'per_file_s': round(sum(p['wall'] for p in work) / len(urls), 1),
           'per_file_cpu_s': round(sum(p['cpu'] for p in work) / len(urls), 1),
           'start_MB': round(sum(p['MB'] for p in phases if p not in work), 1),
           'per_file_MB': round(sum(p['MB'] for p in work) / len(urls), 1),
           'total_s': round(sum(p['wall'] for p in phases), 1),
           'made': common.dt.datetime.now(common.dt.timezone.utc).isoformat(timespec='seconds')}
    print(json.dumps(out))
    if a.out:
        json.dump(out, open(a.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
