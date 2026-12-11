# ab_9x275_ddvcs_ee_bhonly_hplus_hiacc: e+e- pair mass check

Read 4 of the sample's 1000 files (4000 events) in 70.5 s (whole run; 64.8 s after start-up) with the podio_rdf reader (ROOT 6.40.04, podio 1.9.0, numpy 2.2.6), on 2026-12-11T12:27:40+00:00.

| Quantity | Value |
|---|---|
| Events read | 4000 |
| With a truth e+e- pair from the photon | 4000 (100.0 ± 0.0 %) |
| With both pair leptons matched to opposite-charge tracks | 2460 (61.5 ± 0.8 %) |
| Reconstructed mass within 100 MeV of the truth | 912 (37.1 ± 1.0 % of the matched) |
| Reconstructed pair mass in 8-14 GeV | 2033 (50.8 ± 0.8 %) |
| Mass shift, reco minus truth (core fit) | -18.7 ± 3.5 MeV |
| Mass resolution (core fit) | 107.8 ± 3.8 MeV |

| RDataFrame filter | Passed | Of |
|---|---|---|
| truth pair | 4000 | 4000 |
| and a reco track pair | 2460 | 4000 |
| reco track pair | 2460 | 4000 |
| reco mass in window | 2033 | 2460 |

![pair mass](ab_9x275_ddvcs_ee_bhonly_hplus_hiacc.podio_rdf.mass.png)

The truth pair is the final-state e+ and e- whose parent is the timelike photon (generator status 3). The reconstructed pair is the tracks the truth-matching associations link to them, given the electron mass; no particle identification or event selection is applied. Bethe-Heitler pairs have a falling mass spectrum with no peak, so the resolution is measured on reco minus truth. The fit is a Gaussian on the core (-230 to +170 MeV), so it leaves out the radiative tail.

Area: `root://dtn2304.jlab.org:8443//jlab-osdf-ro/eic/EPIC/work/USER_TEST/ddvcs-ee-bh-1M`. The files read are listed in `result.podio_rdf.json`.
