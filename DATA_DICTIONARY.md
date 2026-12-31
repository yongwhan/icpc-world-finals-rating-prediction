# Data dictionary

## Frozen analysis matrix

One row in `data/processed/complete_cases.csv` is one team appearance with three verified, eligible pre-contest ratings. The matrix is shared across scoring rules.

| Field | Definition |
| --- | --- |
| `edition` | Nominal World Finals edition. Use the coverage ledger for the actual contest date. |
| `rank` | Within-edition numeric placement from the source selected in the coverage ledger. Shared placements are preserved. |
| `field_n` | Number of numeric placements in the selected full ranked field. |
| `performance` | The value of 1 − (rank − 1) / (field size − 1). |
| `score_max` | Maximum of the three eligible Codeforces ratings. |
| `score_mean` | Arithmetic mean of the three eligible Codeforces ratings, before display rounding. |
| `component` | Local index of connected team appearances sharing a verified Codeforces identity. Used only for paired resampling. |
| `predicted_rank_max`, `predicted_rank_mean` | Descending score ranks among the complete cases in that edition. Equal scores share the first position they occupy. |

## Coverage and source metadata

`data/metadata/coverage.csv` is one row per historical edition or the forthcoming 2026 edition. It includes the actual date, host, source URLs, counts from the ICPC API and CPHOF listing, number of ranked teams in the chosen result source, roster counts, verified identity and eligible rating counts, and complete-case coverage. A blank rank field means the full denominator was unresolved. A legacy winners list does not supply a denominator. `archive_sources.csv` and `historical_sources.csv` contain older source leads and counts of numeric rows recovered from archived results.

The JSON object in `exclusions` classifies each ranked team once, in the following order. The private contestant audit retains more granular explanations.

| Code | Meaning |
| --- | --- |
| `before_rating_history` | Finals date precedes the first Codeforces update. |
| `roster_missing_or_incomplete` | No unambiguous link to a roster of three distinct contestants. |
| `unverified_identity` | At least one contestant lacks a single direct supported profile link. |
| `duplicate_identity` | Multiple roster slots share a Codeforces identity. |
| `rating_history_unavailable` | At least one history response is unavailable. |
| `no_precontest_rating` | The account did not exist by the cutoff, or recovered history supplies no unambiguous earlier update. |
| `included` | All eligibility checks pass. |

`data/processed/selection_*.csv` contains counts and summaries of included and excluded teams by edition, placement band, and institution continent where available. Continent is assigned using the public roster's country field and is a proxy for qualification region. An unknown continent is retained as a category. Placement bands refer to normalized placement, with 75–100 representing the top band.

## Statistical tables

`primary.csv` reports Kendall's tau-b, Spearman and Pearson correlations for maximum and mean scores, paired differences, and their uncertainty. Delta always subtracts the maximum-rule measure from the mean-rule measure. `Macro` weights each eligible edition equally. `Weighted` weights by the fixed eligible sample size. Confidence limits are the 2.5th and 97.5th percentiles of a shared contestant-component weighted bootstrap, conditional on the observed editions and linkable teams.

`subgroups.csv` includes all teams and editions represented in each band, with separate counts for only those entering the within-edition macro-average. A band can include fewer than three teams in an edition and therefore contribute to the coverage count only. `disagreement.csv` counts opposite predicted orderings, diagnostic ties, and correct orders. `robustness.csv` contains leave-one-edition-out, recent-edition, and higher-coverage estimates. A blank estimate or interval means the statistic could not be supported.

The standings audit columns count joined CPHOF ranks for comparison and discrepancies in rank, solved count and penalty. Scoreboard rank is retained in the analysis when its convention differs from the roster source. Numeric tied rank bands are represented by their first rank. The official-region selection table uses the per-team Category field on the 2022 and 2023 finals scoreboards. Those scoreboards provide the qualification region for the entire ranked field.
