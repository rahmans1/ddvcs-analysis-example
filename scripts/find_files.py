#!/usr/bin/env python3
"""Find the RNTuple RECO files of one sample in a user test area on an XRootD door.

The area is laid out as

    <base>/FILE/<sample>/plain/RECO_RNTUPLE/<sample>.<chunk>.eicrecon.edm4eic.root

A sample is one directory under ``<base>/FILE``; it is also the one run of the
sample. The search is over sample
names: the ones that hold every word given are kept. A word is matched
anywhere in the name, whatever its case; a word that starts with ``-``
leaves out the names that hold it; a word equal to a whole sample name
selects that sample alone.

    find_files.py                              # every sample in the area
    find_files.py 9x275 hplus -hidiv           # narrow by words
    find_files.py ab_9x130_ddvcs_ee_bhonly_hplus --select selection.json --max-files 10

``--select FILE`` writes the one sample left, with the root:// address and
size of each file, as the selection that the ``analyse_*.py`` scripts take.
It refuses while more than one sample matches.

By default it lists the door with ``xrdfs``. ``--from-list FILE`` reads a
file list written earlier instead (gzipped text, one ``<size> <path under
the base>`` per line, after ``#`` header lines naming the base and the time
it was made). That is instant and works when the door is down, but it shows
the area as it was when the list was made. ``--write-list FILE`` walks the
door once and writes such a list.

    find_files.py --write-list ../lists/ddvcs-ee-bh-1M.files.txt.gz
    find_files.py --from-list ../lists/ddvcs-ee-bh-1M.files.txt.gz 9x130 hminus

It reads no data file, and needs no credential on a read-only door.
``--selftest`` runs the matching alone.
"""
import argparse
import datetime as dt
import gzip
import json
import re
import subprocess
import sys

DEFAULT_BASE = 'root://dtn2304.jlab.org:8443//jlab-osdf-ro/eic/EPIC/work/USER_TEST/ddvcs-ee-bh-1M'
FILE_SUFFIX = '.root'
FILE_DIR = '/plain/RECO_RNTUPLE/'
BASE_RE = re.compile(r'^(root://[^/]+)/(/.*?)/*$')


def split_base(base):
    m = BASE_RE.match(base)
    if not m:
        sys.exit(f'--base must look like root://host:port//path, got {base}')
    return m.group(1), m.group(2)


def ls(door, path):
    """Entries of one directory as (is_dir, size, full path)."""
    r = subprocess.run(['xrdfs', door, 'ls', '-l', path], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f'xrdfs ls {path}: {r.stderr.strip() or r.stdout.strip()}')
    out = []
    for line in r.stdout.splitlines():
        f = line.split()
        if len(f) < 7:
            continue
        out.append((f[0].startswith('d'), int(f[3]), f[-1]))
    return sorted(out, key=lambda e: e[2])


def match(names, words):
    """Names that hold every word; a word that is a whole name wins alone."""
    lower = {n.lower(): n for n in names}
    for w in words:
        if w.lower() in lower:
            return [lower[w.lower()]]
    keep = [w.lower() for w in words if not w.startswith('-')]
    drop = [w[1:].lower() for w in words if w.startswith('-') and len(w) > 1]
    return [n for n in names
            if all(w in n.lower() for w in keep) and not any(w in n.lower() for w in drop)]


def selftest():
    names = ['ab_9x130_ddvcs_ee_bhonly_hminus', 'ab_9x130_ddvcs_ee_bhonly_hplus',
             'ab_9x275_ddvcs_ee_bhonly_hminus_hiacc', 'ab_9x275_ddvcs_ee_bhonly_hminus_hidiv',
             'ab_9x275_ddvcs_ee_bhonly_hplus_hiacc', 'ab_9x275_ddvcs_ee_bhonly_hplus_hidiv']
    assert match(names, []) == names
    assert match(names, ['9x130']) == names[:2]
    assert match(names, ['9x275', 'hplus', '-hidiv']) == ['ab_9x275_ddvcs_ee_bhonly_hplus_hiacc']
    assert match(names, ['AB_9x130_ddvcs_ee_bhonly_hplus']) == ['ab_9x130_ddvcs_ee_bhonly_hplus']
    assert match(names, ['hminus', 'hidiv']) == ['ab_9x275_ddvcs_ee_bhonly_hminus_hidiv']
    assert match(names, ['tcs']) == []
    assert split_base(DEFAULT_BASE + '/') == ('root://dtn2304.jlab.org:8443',
                                               '/jlab-osdf-ro/eic/EPIC/work/USER_TEST/ddvcs-ee-bh-1M')
    print('selftest passed')


def sample_files(door, root, sample):
    """Every RNTuple RECO file of a sample, and the runs that have none (the sample is its one run)."""
    try:
        got = [(size, path) for d, size, path in ls(door, f'{root}/FILE/{sample}/plain/RECO_RNTUPLE')
               if not d and path.endswith(FILE_SUFFIX)]
    except RuntimeError:
        got = []
    files = [{'url': f'{door}/{path}', 'size': size, 'run': sample} for size, path in got]
    return files, ([] if got else [sample])


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def write_list(base, path):
    """Walk the area once and write every RNTuple RECO file, with its size, to a gzipped list."""
    door, root = split_base(base)
    r = subprocess.run(['xrdfs', door, 'ls', '-l', '-R', root], capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        sys.exit(f'xrdfs ls -R {root}: {r.stderr.strip()}')
    rows = []
    for line in r.stdout.splitlines():
        f = line.split()
        if len(f) >= 7 and not f[0].startswith('d') and FILE_DIR in f[-1] and f[-1].endswith(FILE_SUFFIX):
            rows.append((int(f[3]), f[-1][len(root) + 1:]))
    rows.sort(key=lambda x: x[1])
    with gzip.open(path, 'wt') as out:
        out.write(f'# RNTuple RECO files of a user test area: <size in bytes> <path under the base>\n'
                  f'# base: {base}\n# made: {now()}\n'
                  f'# files: {len(rows)}, bytes: {sum(s for s, _ in rows)}\n')
        out.writelines(f'{s} {p}\n' for s, p in rows)
    print(f'wrote {path}: {len(rows)} files, {sum(s for s, _ in rows) / 1e12:.2f} TB')


def read_list(path):
    """The base, the time made, and {sample: [(size, path under the base)]} of a list."""
    head, by_sample = {}, {}
    with gzip.open(path, 'rt') as f:
        for line in f:
            if line.startswith('#'):
                k, _, v = line[1:].partition(':')
                if k.strip() in ('base', 'made'):
                    head[k.strip()] = v.strip()
                continue
            size, rel = line.split()
            by_sample.setdefault(rel.split('/')[1], []).append((int(size), rel))
    if 'base' not in head:
        sys.exit(f'{path} has no "# base:" line')
    return head['base'], head.get('made', 'unknown'), by_sample


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('words', nargs='*')
    ap.add_argument('--base', default=DEFAULT_BASE, help='root://host:port//path of the area')
    ap.add_argument('--select', metavar='FILE', help='write the one sample left as the selection')
    ap.add_argument('--max-files', type=int, default=0, help='keep only the first N files (0 = all)')
    ap.add_argument('--from-list', metavar='FILE', help='read a file list written earlier instead of the door')
    ap.add_argument('--write-list', metavar='FILE', help='walk the door and write the file list, then stop')
    ap.add_argument('--selftest', action='store_true')
    a, extra = ap.parse_known_args()
    a.words += extra                      # words that start with '-' arrive here
    if a.selftest:
        return selftest()

    if a.write_list:
        return write_list(a.base, a.write_list)
    if a.from_list:
        a.base, made, listed = read_list(a.from_list)
        source = f'list {a.from_list}, made {made}'
        print(f'reading {a.from_list}, made {made}: the area as it was then')
        samples = sorted(listed)
    else:
        source = f'door, listed {now()}'
        door, root = split_base(a.base)
        samples = [p.rsplit('/', 1)[-1] for d, _, p in ls(door, f'{root}/FILE') if d]
    hits = match(samples, a.words)
    print(f'{len(hits)} of {len(samples)} samples match {" ".join(a.words) or "(no words)"}')
    if len(hits) != 1:
        for n in hits:
            print(' ', n)
        if a.select:
            sys.exit(f'--select needs exactly one sample, {len(hits)} match; add a word or give the whole name')
        return

    sample = hits[0]
    if a.from_list:
        files = [{'url': f'{a.base}/{rel}', 'size': size, 'run': rel.split('/')[1]} for size, rel in listed[sample]]
        empty = []                       # a list holds files only; runs with none show on the door
    else:
        files, empty = sample_files(door, root, sample)
    total = len(files)
    runs = sorted({f['run'] for f in files})
    print(f'{sample}: {total} files in {len(runs)} runs, {sum(f["size"] for f in files) / 1e9:.1f} GB')
    if empty:
        print(f'  runs with no RNTuple file: {", ".join(empty)}')
    if not files:
        sys.exit('no file to select')
    if a.max_files and a.max_files < total:
        files = files[:a.max_files]
        print(f'  keeping the first {len(files)}')
    print(' ', files[0]['url'])
    if a.select:
        with open(a.select, 'w') as f:
            json.dump({'base': a.base, 'sample': sample, 'words': a.words, 'source': source,
                       'made': now(),
                       'files_in_sample': total, 'files': files}, f, indent=1)
        print(f'wrote {a.select}: {len(files)} files')


if __name__ == '__main__':
    main()
