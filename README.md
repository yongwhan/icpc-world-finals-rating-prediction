# Can Individual Ratings Predict ICPC Team Success?

This study compares two fixed ways of aggregating individual Codeforces ratings for International Collegiate Programming Contest (ICPC) World Finals teams. Each team has three contestants. The response is normalized within-edition placement. The primary estimate is the equal-edition mean difference in Kendall's tau-b, using the same complete cases for the two scoring rules.

## Main result

The v1.1.0 analysis includes 1,174 of 1,900 ranked team appearances (61.8%) across 15 editions from 2011 through 2025. The mean-rating rule had slightly higher rank agreement when editions were weighted equally, and slightly lower agreement when weighted by the number of included teams. Both paired 95% intervals include zero.

| Edition weighting | Maximum rating τ-b | Mean rating τ-b | Difference (mean minus maximum) | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Equal (primary) | 0.571 | 0.580 | +0.009 | [−0.021, 0.045] |
| By included team count | 0.606 | 0.603 | −0.003 | [−0.024, 0.016] |

See the [primary table](results/tables/primary.csv) and the [edition-level plot with a text description](results/figures/README.md#difference-in-kendalls-tau-b). The comparison is retrospective and uses teams with three verified pre-contest ratings. Missing ratings or roster links can affect which teams enter the analysis. The intervals are conditional on the observed editions and included sample, so generalization to other teams or future finals remains uncertain.

## Reproduce the analysis

Start in a checkout of the [v1.1.0 release](https://github.com/yongwhan/icpc-world-finals-rating-prediction/releases/tag/v1.1.0) to reproduce the tables described below. Python 3.12 and make are required. Create an isolated environment from the pinned requirements. The public reproduction uses the frozen inputs included in the release and requires no source-account lookup or acquisition cache.

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
make reproduce PYTHON=.venv/bin/python
```

`make data` verifies the frozen data checksums. `make analysis` regenerates the statistical CSVs. `make figures` regenerates vector and raster figures and the manuscript's LaTeX table fragments. `make test` runs the integrity and reproduction checks. These commands run offline after installing dependencies. The data dictionary documents denominators, missingness, and outputs.

### Read the reproduced results

Use the [v1.0.0 release](https://github.com/yongwhan/icpc-world-finals-rating-prediction/releases/tag/v1.0.0) at [commit f73bb15](https://github.com/yongwhan/icpc-world-finals-rating-prediction/tree/f73bb15abd6c515858d5210cac1be953a291f2e8) to reproduce the original release tables. Version 1.1.0 adds the placement-weighted sensitivity analysis and independent checks of Kendall's tau-b estimates and interval endpoints. The table below describes the outputs included in v1.1.0. Choose the version to cite from the [release list](https://github.com/yongwhan/icpc-world-finals-rating-prediction/releases).

[GitHub Actions](https://github.com/yongwhan/icpc-world-finals-rating-prediction/actions/workflows/reproduce.yml) runs the public reproduction from a fresh checkout. It compares the regenerated CSVs and LaTeX fragments with the committed files on Linux and macOS. The byte-for-byte PDF and PNG comparison uses arm64 macOS 15 and Python 3.12.10 with the pinned dependencies, matching the rendering environment used to verify the published figures. Use the [text descriptions and figure data](results/figures/README.md) to read the plots without the PDFs.

| Result | Where to check |
| --- | --- |
| Complete-case count and edition coverage | Use the 2011–2025 rows of [`data/metadata/coverage.csv`](data/metadata/coverage.csv). Divide the sum of `complete_cases` by the sum of `ranked_teams`. |
| Equal-edition rank agreement and paired interval | Use the `Macro` row of [`results/tables/primary.csv`](results/tables/primary.csv). The `Weighted` row weights by the number of included teams. |
| Correct order when the predictions reverse | Use the `Overall` row of [`results/tables/disagreement.csv`](results/tables/disagreement.csv) for the pooled shares. For the equal-edition mean-rule share, average `mean_fraction` over the 15 edition rows. |
| Frequency of opposite predicted orders | Divide `opposite_predictions` in the `Overall` row by the number of within-edition complete-case pairs. Sum n × (n − 1) / 2 using `n` from each edition row of [the disagreement table](results/tables/disagreement.csv). |
| Placement and geographic coverage | Select 2011–2025 in the [placement](data/processed/selection_placement.csv) or [continent](data/processed/selection_geography.csv) table. Divide included teams by the sum of included and excluded teams for each group. Use the [qualification region table](data/processed/selection_official_regions.csv) for 2022–2023. |
| Rating bands and sensitivity checks | Use [`results/tables/subgroups.csv`](results/tables/subgroups.csv) for rating bands under both grouping rules and [`results/tables/robustness.csv`](results/tables/robustness.csv) for edition restrictions and the probable-link check. |
| Placement imbalance sensitivity | Use [`results/tables/placement_sensitivity.csv`](results/tables/placement_sensitivity.csv). The script gives each placement quarter its share of the full ranked field in editions with coverage in every quarter. Both columns use the same editions and teams. |

The [data dictionary](DATA_DICTIONARY.md) explains the fields and denominators. The published inputs permit a full rerun of the statistical analysis. The test suite also recomputes the primary and placement-weighted estimates and intervals with a separate pairwise implementation. These are computational cross-checks within this project. Individual link decisions and raw rating histories require the source-acquisition workflow and are governed by the [data access and reuse terms](DATA_LICENSE.md).

## Rebuild the data from public sources

```sh
make acquire PYTHON=.venv/bin/python
make freeze PYTHON=.venv/bin/python
make reproduce PYTHON=.venv/bin/python
```

The acquisition is resumable using a private `.cache/` directory. Standings are selected using the edition source ledger and the scoreboard mapping in `configs/`. Published final scoreboards have priority where available and checked. The ICPC public standings API covers some editions and also exposes awards ranks, which can differ from numerical scoreboard placement. Older archived standings and partial winners records stay in the source inventory. The Dubai edition labeled 2026 was postponed to April 2027. The World Finals [2020 Invitational](https://cphof.org/standings/icpc_wfi/2020) is a separate event.

The archive copies used for the 2012–2016 scoreboards come from [de Boer and de Campos (2019)](https://doi.org/10.1016/j.dib.2019.104382). The source ledger identifies the copy used for each edition.

The first stage locates roster URLs through the [Hall of Fame series index](https://cphof.org/contest/icpc). A contestant must have an explicit Codeforces profile link on their roster member page. The acquisition makes no approximate personal-name joins. The official batch account lookup resolves historical handles and identifies accounts created after their contest cutoff. Historical rating endpoints are queried serially, with at least two seconds between requests. The acquisition uses account creation dates to identify ineligible accounts and reads predictor values solely from timestamped rating histories. Live rebuilds can take over an hour and may differ from the frozen matrix if public sources change. The eligibility cutoff uses the published contest start where available and local midnight otherwise. The cutoff configuration records the timing evidence and time zone.

The optional public [API snapshot](https://codeforces.com/topic/158208/en1?mobile=false) was collected on 25–30 September 2026. To use it, download `userdata.tar.xz` from the author's download link to a local directory, verify its digest against the study source metadata, then run `python -m src.collection.rating_snapshot /path/to/userdata.tar.xz .cache/rating_snapshot.sqlite` before `make acquire`. Use the same Python as the main environment. Snapshot histories are selected by handle and can be checked against the live endpoint. The raw source archives and identifiable linkage audit stay in private local directories. See [data access and reuse](DATA_LICENSE.md).

## Interpretation

The uncertainty calculation is paired. All appearances connected by a recurring verified contestant share a bootstrap weight, and correlations are calculated within each edition. Intervals describe uncertainty conditional on the observed editions and linkage sample. The complete-case coverage and selection tables are needed when interpreting any ranking difference. The comparison is retrospective and involves no model fitting.

## Contribute a correction

For a reproducibility issue, include the commit or tag, the command, the Python version, and the affected table and edition. Use aggregate output or a synthetic example in public reports. Keep contestant-level linkage records, raw histories, and source caches local as described in the [data access and reuse terms](DATA_LICENSE.md).

For an analysis or plotting change, run the public reproduction in your branch and inspect the output diff before opening a pull request.

```sh
make reproduce PYTHON=.venv/bin/python
git diff -- results/tables results/latex results/figures
```

Expect CSV and LaTeX output to be unchanged for a result-preserving edit. Check figure bytes using the macOS rendering environment above. For an intentional change, explain what changed and include the corresponding regenerated outputs. Update the [figure descriptions](results/figures/README.md) when the visual or numerical interpretation changes.
