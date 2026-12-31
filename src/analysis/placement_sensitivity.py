"""Compare ranking rules after matching the ranked field's placement mix."""

from pathlib import Path

import numpy as np
import pandas as pd

from src.analysis.experiment import bootstrap_weights, interval, weighted_correlations

BANDS = ("0-25", "25-50", "50-75", "75-100")


def placement_sensitivity(sample, placement):
    sample = sample.reset_index(drop=True).assign(
        placement_group=lambda data: pd.cut(
            data.performance, [-0.001, 0.25, 0.5, 0.75, 1], labels=BANDS
        )
    )
    counts = placement.pivot(
        index=["edition", "placement_group"], columns="included", values="teams"
    ).fillna(0)
    counts = counts.reindex(columns=[False, True], fill_value=0)
    bootstrap = bootstrap_weights(sample)
    results = []
    summaries = []

    for edition, teams in sample.groupby("edition"):
        bands = counts.loc[edition].reindex(BANDS, fill_value=0)
        linked = teams.placement_group.value_counts().reindex(BANDS, fill_value=0)
        if not np.array_equal(bands[True], linked):
            raise ValueError(f"Placement counts disagree with the analysis matrix in {edition}")
        if bands.to_numpy().sum() != teams.field_n.iat[0]:
            raise ValueError(f"Placement totals disagree with the ranked field in {edition}")
        if linked.eq(0).any():
            continue

        # Fixed weights give each quarter its share of the official ranked field.
        calibration = teams.placement_group.map(bands.sum(axis=1) / bands[True]).to_numpy(float)
        draws = np.vstack((np.ones(len(teams)), bootstrap[:, teams.index]))
        scores = teams[["score_max", "score_mean", "performance"]].to_numpy().T
        unweighted, _ = weighted_correlations(draws, *scores)
        weighted, _ = weighted_correlations(draws * calibration, *scores)
        contrasts = np.column_stack((unweighted[:, 2], weighted[:, 2]))
        summaries.append(contrasts)
        results.append(summary_row(edition, len(teams), 1, contrasts))

    if not summaries:
        raise ValueError("No edition had a linked team in every placement quarter")
    results.append(summary_row(
        "Equal-edition average", sum(row["teams"] for row in results),
        len(results), np.mean(summaries, axis=0)
    ))
    return pd.DataFrame(results)


def summary_row(edition, teams, editions, contrasts):
    row = {"edition": edition, "teams": teams, "editions": editions}
    for label, values in zip(("unweighted", "placement_weighted"), contrasts.T):
        row[f"{label}_delta_tau"] = values[0]
        row[f"{label}_lo"], row[f"{label}_hi"] = interval(values[1:])
    return row


def main():
    source = Path("data/processed")
    sample = pd.read_csv(source / "complete_cases.csv")
    placement = pd.read_csv(source / "selection_placement.csv")
    placement_sensitivity(sample, placement).to_csv(
        "results/tables/placement_sensitivity.csv", index=False, float_format="%.10g"
    )


if __name__ == "__main__":
    main()
