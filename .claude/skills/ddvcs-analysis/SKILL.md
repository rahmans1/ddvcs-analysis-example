---
name: ddvcs-analysis
description: Example analysis workflow over RNTuple RECO files in a user test area on an XRootD door (default the DDVCS e+e- Bethe-Heitler set, USER_TEST/ddvcs-ee-bh-1M at JLab). It finds the files of a sample by words, analyses them in place (e+e- pair mass and its resolution, following the MCParticles parents relation and the truth-matching associations) with one of four readers (ROOT RDataFrame, uproot with awkward array, podio RNTupleReader, RDataFrame on podio via podio::CreateDataFrame), and reports the result as a plot and a markdown page. Use when someone asks to "analyse the DDVCS files", "check the pair mass resolution in <sample>", which DDVCS samples or files the area holds, how to follow podio relations (parents, associations) with uproot, podio or RDataFrame on RNTuple files, or for a template of a find → analyse → report workflow on files outside Rucio. Needs eic-shell only; no Rucio, no credential.
---

# Find, analyse and report: the DDVCS example

The scripts are in `scripts/` at the top of this repository; the README has the details. Run them inside eic-shell. When running non-interactively, pipe the commands to the container on stdin.

| Step | Script | Takes | Writes |
|---|---|---|---|
| Find | `find_files.py` | words | `selection.json` |
| Analyse | `analyse_rdf.py`, `analyse_uproot.py`, `analyse_podio.py` or `analyse_podio_rdf.py` | `selection.json` | `result.<reader>.json` |
| Report | `report.py` | a result | `<sample>.<reader>.mass.png`, `<sample>.<reader>.report.md` |
| Compare | `compare_results.py` | several results | the readers side by side |

## Find

The search works on words, not meaning, so turning what the user said into words that appear in sample names is your job:

| The user says | Words |
|---|---|
| 9 on 130, 9 on 275 | `9x130`, `9x275` |
| positive / negative helicity | `hplus`, `hminus` |
| high acceptance / high divergence setting (9x275 only) | `hiacc`, `hidiv` |

Words match anywhere in the name, ignoring case. A word starting with `-` excludes names containing it. A whole sample name (`ab_9x275_ddvcs_ee_bhonly_hplus_hiacc`) selects only that sample. Run without `--select` first and read what matches. When the description leaves more than one sample, show the user the choices and ask; do not pick for them. Then use `--select selection.json`, with `--max-files N` for a quick look; the default is all files in the sample (1,000 files, about 250 GB). The script says when a sample has no file.

`--from-list lists/ddvcs-ee-bh-1M.files.txt.gz` selects from the file list kept in the repository, not from the door. Use it when the door is slow or down, or for a quick answer about what the area holds. The list shows the area as it was when the list was made (the date is in its header and in the selection's `source`), so state that date when you answer from it. `--write-list` refreshes the list; do this only when the user asks.

## Analyse: which reader

The user asked for a reader (RDataFrame, uproot/awkward, podio, RDataFrame on podio) → use that one. Otherwise use `analyse_rdf.py` (the ROOT way), or `analyse_uproot.py` when ROOT is not wanted; both read only the columns used. To show or check the readers against each other, run all four on the same selection, then run `compare_results.py`. It prints the readers side by side and exits non-zero if they differ.

| Reader | Suits | Relations followed |
|---|---|---|
| `analyse_rdf.py --threads N` | many files; whole samples | by hand, through the index columns, in C++ helpers (`rdf_common.py`) |
| `analyse_uproot.py -j N` | no ROOT, a numpy/awkward workflow | by hand, through the index columns, as whole-array operations |
| `analyse_podio.py -j N` | EDM objects and relations as in EICrecon, in Python; a few files | `p.getParents()`, `a.getSim()`, `a.getRec()` |
| `analyse_podio_rdf.py` | the same in C++ under RDataFrame; one thread only (4 threads hung in testing on the Υ example) | the same accessors |

The README's "The four readers" and "Where the time goes" give the measured times; quote them with the time they are (`seconds_total` is the whole run, `seconds` is after start-up). The two podio readers read whole events (podio 1.9), so avoid them for whole samples.

## TTree and RNTuple files

A selection may mix the two storage formats. Every reader handles a mixed list: the RDataFrame readers run one frame per format and merge the results; uproot and podio choose per file. Do not hand a mixed list to `podio.reading.get_reader` or to `podio::CreateDataFrame` yourself: both decide the format from the first file.

## Report

`report.py result.<reader>.json`. Every number on the page comes from the result. When telling the user, give the headline numbers one line each: events read, fraction with both pair leptons matched to tracks, mass shift and resolution from the core fit, and the reader used. Give the paths of the page and the plot. Do not paste the page.

## Limits to state when they bear on the answer

- **Bethe-Heitler only.** The pair mass spectrum falls from the generator's lower edge at 8 GeV; there is no peak. The resolution is measured on reconstructed minus truth mass.
- **Truth-matched pair.** The reconstructed pair is chosen through the truth-matching, not by an event selection, and every track gets the electron mass. The numbers describe tracking of the pair, not a selection efficiency.
- **The core fit leaves out the tails.** It is a Gaussian within ±200 MeV of the fullest bin of reco minus truth.
- **Test files, not production.** They have no Rucio record. The listing is whatever the door shows at the time of the run.
