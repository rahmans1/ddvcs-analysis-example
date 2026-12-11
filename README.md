# ddvcs-analysis-example

An example ePIC analysis workflow for RNTuple RECO files on an XRootD door. It has three steps: find the files, analyse them, and report the result. The analysis step is written four times, once for each way of reading the files: ROOT RDataFrame on the raw columns, uproot with awkward array, podio's `RNTupleReader` in a Python loop, and RDataFrame on top of podio's reader (`podio::CreateDataFrame`). All four versions do the same work and write the same result format, so their outputs can be compared number for number.

The analysis follows two podio relations, the `MCParticles` parents and the truth-matching associations between tracks and MC particles, so it shows how each reader gets at a relation.

By default it reads a set of DDVCS e+e- Bethe-Heitler samples (e p → e' p' e+ e-, pair mass 8-14 GeV), at 9x130 and 9x275 GeV, for both electron helicities, and at 9x275 for the high-acceptance and high-divergence beam settings. The set holds 6 samples of 1,000 files of 1,000 events each (1.5 TB) and is readable without a credential at

```
root://dtn2304.jlab.org:8443//jlab-osdf-ro/eic/EPIC/work/USER_TEST/ddvcs-ee-bh-1M
```

## Steps

```mermaid
flowchart LR
    door[("XRootD door<br/>USER_TEST/ddvcs-ee-bh-1M<br/>6 samples, 6,000 files")]
    list[("lists/ddvcs-ee-bh-1M.files.txt.gz<br/>file list with sizes")]
    find["find_files.py<br/>match words to sample names"]
    sel[/"selection.json<br/>one sample, a root:// URL per file"/]

    door -->|"xrdfs ls"| find
    list -->|"--from-list"| find
    find -.->|"--write-list"| list
    find -->|"--select"| sel

    subgraph analyse ["Analyse: pick one reader"]
        rdf["analyse_rdf.py<br/>ROOT RDataFrame"]
        upr["analyse_uproot.py<br/>uproot + awkward"]
        pod["analyse_podio.py<br/>podio RNTupleReader"]
        prd["analyse_podio_rdf.py<br/>RDataFrame on podio"]
    end

    sel --> rdf & upr & pod & prd
    door ==>|"root:// reads of the RNTuple files"| analyse

    res[/"result.{rdf,uproot,podio,podio_rdf}.json<br/>counts, fit, histograms, files read"/]
    rdf & upr & pod & prd --> res

    res --> rep["report.py"] --> out[/"*.mass.png and *.report.md"/]
    res --> cmp["compare_results.py"] --> verdict[/"side-by-side table:<br/>do the readers agree?"/]
```

| Step | Script | Takes | Writes |
|---|---|---|---|
| Find | `scripts/find_files.py` | words | `selection.json`: the sample and the `root://` address and size of each file |
| Analyse | `scripts/analyse_rdf.py`, `analyse_uproot.py`, `analyse_podio.py` or `analyse_podio_rdf.py` | `selection.json` | `result.<reader>.json`: counts, resolution fit, histograms, the files read |
| Report | `scripts/report.py` | a result | `<sample>.<reader>.mass.png` and `<sample>.<reader>.report.md` |
| Compare | `scripts/compare_results.py` | several results | a side-by-side table, and whether they agree |
| Profile | `scripts/profile_readers.py` | a selection and one reader | start-up, time and bytes per file on one core |

`lists/ddvcs-ee-bh-1M.files.txt.gz` lists every file in the area, 6,000 in all, with sizes. The header records the time it was made. `find_files.py --from-list` selects from it without contacting the door, which is instant and works when the door is down. The trade-off is that it shows the area as it was when the list was made. To refresh it, run `find_files.py --write-list lists/ddvcs-ee-bh-1M.files.txt.gz`. To read it by eye, run `zcat lists/ddvcs-ee-bh-1M.files.txt.gz | grep 9x130`.

`common.py` holds what the readers share: the binning, the resolution fit and the result format. `rdf_common.py` holds what the two RDataFrame readers share, including the C++ helpers that follow the relations.

The two RDataFrame readers follow RDataFrame practice:
- per-event quantities are `Define`d with `ROOT::VecOps` and `ROOT::Math::PxPyPzMVector`;
- selections are named `Filter`s;
- every `Count`, `Histo1D` and `Report` is booked lazily, so all files are read in one event loop;
- histograms are filled by RDataFrame and handed to numpy through ROOT's UHI interface (`h.values()`).

The `Report` cut-flow is stored in the result and shown in the report. The uproot and podio readers fill the same bins with numpy.

## Running

Run everything inside [eic-shell](https://github.com/eic/eic-shell), which provides `xrdfs`, ROOT with RNTuple, podio, uproot and matplotlib.

```bash
cd examples
python3 ../scripts/find_files.py                                   # list the samples
python3 ../scripts/find_files.py 9x275 hplus                       # narrow by words; -word excludes
python3 ../scripts/find_files.py ab_9x275_ddvcs_ee_bhonly_hplus_hiacc --select selection.json --max-files 4
python3 ../scripts/find_files.py --from-list ../lists/ddvcs-ee-bh-1M.files.txt.gz ab_9x275_ddvcs_ee_bhonly_hplus_hiacc --select selection.json --max-files 4   # same, from the list

python3 ../scripts/analyse_rdf.py    --selection selection.json --out result.rdf.json
python3 ../scripts/analyse_uproot.py --selection selection.json --out result.uproot.json -j 4
python3 ../scripts/analyse_podio.py  --selection selection.json --out result.podio.json  -j 4
python3 ../scripts/analyse_podio_rdf.py --selection selection.json --out result.podio_rdf.json

python3 ../scripts/report.py result.rdf.json
python3 ../scripts/compare_results.py result.rdf.json result.uproot.json result.podio.json result.podio_rdf.json
```

Give `--base root://host:port//path` to `find_files.py` to use another area. The area must have the layout `<base>/FILE/<sample>/plain/RECO_RNTUPLE/<sample>.<chunk>.eicrecon.edm4eic.root`.

## The analysis

```mermaid
flowchart TB
    ev(["one event"])
    ev --> mc["MCParticles"]
    ev --> as["ReconstructedChargedParticleAssociations"]
    ev --> trk["ReconstructedChargedParticles"]

    mc --> fs["final-state e+ or e-<br/>generatorStatus == 1"]
    fs --> par["first parent, through the parents relation,<br/>has generatorStatus == 3 (the timelike photon)"]
    par --> mt["m_true: truth pair mass<br/>-1 if no pair"]

    par -->|"the pair's MC particles"| link["associations whose sim end<br/>is one of them"]
    as --> link
    link -->|"their rec ends"| sel["matched tracks, given the electron mass"]
    trk --> sel
    sel --> mr["m_reco: mass of the matched tracks,<br/>one of each charge; -1 if not both"]
    trk --> nt["n_charged: number of tracks"]

    mt & mr --> dm["dm = m_reco - m_true<br/>events with both"]

    subgraph RDF ["RDataFrame readers"]
        f["named Filters: truth pair,<br/>reco track pair, reco mass in window"]
        h["Count, Histo1D, Report<br/>filled by RDataFrame, read out with UHI"]
        f --> h
    end
    subgraph NP ["uproot and podio readers"]
        t["Tally.fill<br/>counts and histograms with numpy"]
    end

    mt & mr & dm & nt --> f
    mt & mr & dm & nt --> t
    h --> tally["common.Tally<br/>same bins either way"]
    t --> tally
    tally --> fit["common.fit_core<br/>Gaussian on the core of dm"]
    fit --> res[/"result.json<br/>plus the cut-flow from the RDataFrame readers"/]
```

Per event:

- **Truth pair:** the final-state e+ and e- in `MCParticles` whose first parent has generator status 3. In these samples that parent is the timelike photon, so the scattered electron, which comes from the beam electron (status 4), is left out.
- **Reconstructed pair:** the tracks in `ReconstructedChargedParticles` that `ReconstructedChargedParticleAssociations` links to the two truth leptons, given the electron mass. If more than one track is linked to a lepton, the highest-pT one of each charge is used.

A Bethe-Heitler pair has a falling mass spectrum with no peak, so a fit to the reconstructed mass alone says little. The scripts fill both pair masses and their difference, count the events with a pair, the events whose reconstructed mass lies in 8-14 GeV and the events reconstructed within 100 MeV of the truth, and fit a Gaussian to the core of the difference (±200 MeV around its fullest bin). There is no particle identification and no event selection: the pair is chosen through the truth-matching, so the numbers describe the tracking of the pair, not a selection.

### How each reader follows a relation

A podio relation is stored as index columns. The parents of particle `i` are the entries `parents_begin[i]` to `parents_end[i]` of `_MCParticles_parents.index`, each an index into `MCParticles` of the same event. An association is one entry each in `_ReconstructedChargedParticleAssociations_rec.index` (the track) and `_ReconstructedChargedParticleAssociations_sim.index` (the MC particle).

| Reader | Parents | Associations |
|---|---|---|
| RDataFrame | `ddvcs::first_parent_has_status` in `rdf_common.py`: a C++ loop over the per-event index columns | `ddvcs::matched_to`: a mask over the tracks, set at the `rec` index of every association whose `sim` end is a pair lepton |
| uproot + awkward | `event_take`: the index columns are flattened and offset by where each event starts, then used as numpy fancy indices | `event_mark`: the same offsets, used to set a mask over the flattened tracks |
| podio | `p.getParents()[0].getGeneratorStatus()` | `a.getSim()`, `a.getRec()`, compared by `getObjectID().index` |
| RDataFrame on podio | the same accessors in C++ | the same accessors in C++, over the association collection |

The by-hand versions read only the columns they name. The accessor versions read the collections and build the objects, which costs time but is how EICrecon code reads.

## The four readers

All four readers take the same selection, do the same work per event, and hand the same numbers to `common.py`. Only the way they get the data out of the files differs.

```mermaid
flowchart LR
    sel[/"selection.json"/]

    subgraph R ["RDataFrame: 37 MB per file<br/>4 files: 16.6 s on 8 threads"]
        direction TB
        r1["RDataFrame('events', urls)<br/>all files, N threads"]
        r2["columns by name, relation index columns included<br/>only the pages used are read"]
        r3["Define with ROOT::VecOps and C++ helpers<br/>named Filters"]
        r4["lazy Count, Histo1D, Report<br/>one event loop, UHI values()"]
        r1 --> r2 --> r3 --> r4
    end

    subgraph U ["uproot + awkward: 32 MB per file<br/>4 files: 9.6 s in 4 processes"]
        direction TB
        u1["uproot.open(url)['events']<br/>one file per process, no ROOT"]
        u2["one field at a time, zipped into records;<br/>index columns read as jagged arrays"]
        u3["masks, flattened fancy indexing<br/>whole-array operations, no event loop"]
        u4["numpy arrays: m_true, m_reco, ntrk"]
        u1 --> u2 --> u3 --> u4
    end

    subgraph P ["podio: 256 MB per file<br/>4 files: 47 s in 4 processes"]
        direction TB
        p1["get_reader(url).get('events', collections)<br/>one file per process<br/>the whole event is read; named ones are built"]
        p2["frame.get('MCParticles')<br/>typed EDM objects"]
        p3["Python loop<br/>p.getParents(), a.getSim(), a.getRec()"]
        p4["lists: m_true, m_reco, ntrk"]
        p1 --> p2 --> p3 --> p4
    end

    subgraph H ["RDataFrame on podio: 254 MB per file<br/>plus 211 MB once at set-up<br/>4 files: 71 s on 1 thread"]
        direction TB
        h1["podio::CreateDataFrame(urls, collections)<br/>podio's reader: the whole event is read"]
        h2["columns are whole collections<br/>edm4hep::MCParticleCollection,<br/>edm4eic::MCRecoParticleAssociationCollection"]
        h3["C++ functions, compiled at run time<br/>getParents(), getSim(), getRec()"]
        h4["lazy Count, Histo1D, Report<br/>one event loop, UHI values()"]
        h1 --> h2 --> h3 --> h4
    end

    sel --> r1 & u1 & p1 & h1
    r4 & h4 -->|"filled histograms"| tally["common.Tally and fit_core"]
    u4 & p4 -->|"per-event values, Tally.fill"| tally
    tally --> res[/"result.json<br/>same format, same numbers"/]
```

| | RDataFrame | uproot + awkward | podio | RDataFrame on podio |
|---|---|---|---|---|
| Needs ROOT | yes | no | yes | yes |
| File read by | ROOT's RNTuple data source | uproot (pure Python) | podio's reader | podio's reader, under RDataFrame |
| Data as | columns by name (`MCParticles.momentum.x`) | jagged arrays, one per field, zipped into records | frames of typed EDM objects (`p.getMomentum()`) | columns that are whole collections of EDM objects |
| Per-event code | `Define` with `ROOT::VecOps`, C++ (JIT) | whole-array operations, no event loop | Python loop | `Define` with C++ (JIT) using the EDM accessors |
| Relations (parents, associations) | by hand, through index columns | by hand, through index columns | followed by the EDM accessors | followed by the EDM accessors |
| Histograms filled by | RDataFrame (`Histo1D`), read out through UHI | numpy | numpy | RDataFrame (`Histo1D`), read out through UHI |
| Parallel | threads (`--threads`) | processes, one file each (`-j`) | processes, one file each (`-j`) | one thread (4 threads hung in testing on the Υ example) |
| 4 files, 4,000 events, whole run | 16.6 s, 8 threads | 9.6 s, 4 processes | 46.8 s, 4 processes | 70.5 s, 1 thread |
| the same, after start-up | 12.9 s | 4.8 s | 45.3 s | 64.8 s |

These numbers are from the `examples/` run (`ab_9x275_ddvcs_ee_bhonly_hplus_hiacc`, 4 files, read over the door). All four readers gave the same counts and histograms:

| | Value |
|---|---|
| Events | 4,000 |
| With a truth pair from the photon | 4,000 |
| With both pair leptons matched to opposite-charge tracks | 2,460 (61.5 %) |
| Reconstructed mass in 8-14 GeV | 2,033 |
| Reconstructed within 100 MeV of the truth | 912 (37 % of the matched) |
| Core fit of reco minus truth | shift -18.7 MeV, σ 108 MeV |

Each result file records two times: `seconds_total` is the whole run from process start, and `seconds` is the time after imports and start-up (loading ROOT, compiling the C++ helpers). The times vary from run to run with load on the door.

## Where the time goes

`scripts/profile_readers.py` runs one reader's own code on one core, with no parallel work. It does the start-up once, then reads the files one after another. For each phase it records the wall time, the CPU time and the bytes read (the process's `rchar`). The numbers below come from the 4 example files (`examples/profile.*.json`).

| Reader | Start-up, once | Each file, one core | Read per file | 4 files on one core | 4 files in parallel (above) |
|---|---|---|---|---|---|
| RDataFrame | 9 s | 1.5 s | 37 MB | 15 s | 16.6 s, 8 threads |
| uproot + awkward | 4 s | 3.6 s | 32 MB | 18 s | 9.6 s, 4 processes |
| podio | 4 s | 27 s for the first file, 14 s after | 256 MB | 73 s | 47 s, 4 processes |
| RDataFrame on podio | 14 s, of which 211 MB read | 14 s | 254 MB | 69 s | 71 s, 1 thread |

A file is about 250 MB compressed.

- **Bytes decide the time per file.** The column readers fetch only the pages they use, the relation index columns included. The two podio readers fetch the whole event, even when given a collection list, because podio 1.9 builds the full RNTuple entry. RDataFrame on podio also reads about 211 MB once while it sets up.
- **The relations cost the column readers little.** The index columns add a few MB per file: 37 and 32 MB here, against 29 and 26 MB for the [Υ example](https://github.com/rahmans1/upsilon-analysis-example), which reads no relation.
- **For RDataFrame, start-up is most of a short run.** On a whole sample it is negligible.
- **The first file costs podio more.** Its first file took 27 s and the later ones 14 s. In parallel, every worker process pays it once.

For a whole sample (1,000 files) on one core, these rates come to about 25 min and 37 GB for RDataFrame, and about 1 h and 32 GB for uproot. Either podio reader would take about 4 h and read about 255 GB. These are estimates from the rates above, not measured runs; the door's speed and load set the real numbers.

## TTree and RNTuple in one list

During the transition, a sample may hold files of both storage formats. Each reader handles that, and does it its own way:

| Reader | How it handles the two formats |
|---|---|
| RDataFrame (both versions) | One data frame reads one format: a mixed list fails, in either order. `rdf_common.group_by_format` splits the files, and `rdf_common.run` runs one frame per format and merges the counts, histograms and cut-flow. The plain RDataFrame version runs both frames together with `ROOT.RDF.RunGraphs`. A name ending in `.rnt.root` marks an RNTuple; any other file is opened once to see which it is. The column names of podio files are the same in both formats, including the relation index columns, so the same `Define`s serve both. |
| uproot | Each file is read according to its own format. An RNTuple has a field `MCParticles.momentum`; a TTree has only the leaves `MCParticles.momentum.x`, `.y` and `.z`. The index columns have the same names in both. |
| podio | `podio.reading.get_reader` picks the TTree or the RNTuple reader for a file. It decides from the first file of a list, and with podio 1.9 a mixed list crashed it. Each file therefore gets its own reader. |

This was checked on one file of the example and a TTree copy of it, made with `podio-ttree-to-rntuple --reverse` in eic-shell. All four readers ran on RNTuple only, TTree only, and both mixed orders. The 16 results agree: the single-format runs are identical, and the mixed runs are exactly twice them, histograms included. The relation index columns read the same in both formats.

## As a Claude Code skill

`.claude/skills/ddvcs-analysis/SKILL.md` describes the workflow for Claude Code. In a session started in this repository, a request such as "check the pair mass resolution in the 9x130 positive-helicity sample" runs find → analyse → report.
