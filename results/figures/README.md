# Text descriptions and underlying data

Use these descriptions with the linked CSVs for a text alternative to the untagged figure PDFs. The CSVs contain the same values used to draw the plots.

## Codeforces rating and World Finals placement

[Scatter plot (PDF)](rating_vs_placement.pdf) · [Scatter plot (PNG)](rating_vs_placement.png) · [Plot data (CSV)](../../data/processed/complete_cases.csv)

The left panel uses the maximum pre-contest rating among each team's three contestants. The right panel uses their mean rating. Each panel plots the same complete-case teams. Higher locations on the vertical scale indicate better normalized World Finals placement. Marker shape and color distinguish editions from 2011 through 2025. Both panels show a generally upward cloud with substantial spread. Teams with similar ratings can finish far apart.

To read the data by team row, use `edition`, `score_max` for the left horizontal coordinate, `score_mean` for the right, and `performance` for both vertical coordinates. See the [data dictionary](../../DATA_DICTIONARY.md) for how performance and eligibility are defined.

## Difference in Kendall's tau-b

[Difference plot (PDF)](kendall_difference.pdf) · [Difference plot (PNG)](kendall_difference.png) · [Point estimates and intervals (CSV)](../tables/primary.csv)

Each row gives the mean-rating rule's Kendall tau-b minus the maximum-rating rule's Kendall tau-b. Positive values favor the mean rule. The vertical reference line at zero represents equal rank agreement. The points show the estimates and the horizontal bars show the paired intervals when available.

Read `delta_tau`, `delta_tau_lo`, and `delta_tau_hi` for each edition and for the `Macro` row. The edition labels show `n`, the number of included teams. The diamond represents the equal-edition average. In the v1.1.0 result it is about 0.009, with an interval from about −0.021 to 0.045. The interval includes zero. The CSV also contains a team-count-weighted summary, which is outside the plot.
