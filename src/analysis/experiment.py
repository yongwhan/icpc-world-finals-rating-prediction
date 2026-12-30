"""Compare the prespecified scoring rules on a common set of team appearances."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, pearsonr, spearmanr

CONFIG = json.loads(Path("configs/analysis.json").read_text())
COLS = ["tau_max", "tau_mean", "delta_tau", "rho_max", "rho_mean", "delta_rho",
        "pearson_max", "pearson_mean", "delta_pearson"]
SEED = CONFIG["seed"]
B = CONFIG["bootstrap_replicates"]


def metric_vector(x, z, y):
    if min(len(np.unique(z)), len(np.unique(x)), len(np.unique(y))) < 2:
        return np.full(len(COLS), np.nan)
    result = []
    for metric in (kendalltau, spearmanr, pearsonr):
        first = metric(x, y).statistic
        second = metric(z, y).statistic
        result.extend((first, second, second - first))
    return np.array(result)


def paired_counts(x, z, y):
    left, right = np.triu_indices(len(x), k=1)
    max_order = np.sign(x[left] - x[right])
    mean_order = np.sign(z[left] - z[right])
    actual = np.sign(y[left] - y[right])
    opposite = max_order * mean_order < 0
    return np.array([np.sum(opposite & (max_order == actual)),
                     np.sum(opposite & (mean_order == actual)),
                     np.sum(opposite & (actual == 0)),
                     np.sum((max_order == 0) | (mean_order == 0))])


def weighted_correlations(weights, x, z, y):
    """Pair-weighted tau-b, Spearman with weighted midranks, and Pearson."""
    left, right = np.triu_indices(len(y), 1)
    pair_weight = weights[:, left] * weights[:, right]
    order_y = np.sign(y[left] - y[right])
    order_x = np.sign(x[left] - x[right])
    order_z = np.sign(z[left] - z[right])

    def tau(order):
        denom = np.sqrt((pair_weight @ (order != 0)) * (pair_weight @ (order_y != 0)))
        return np.divide(pair_weight @ (order * order_y), denom,
                         out=np.full(len(weights), np.nan), where=denom != 0)

    unit = weights / weights.sum(axis=1, keepdims=True)

    def correlation(first, second):
        first_centered = first - (unit * first).sum(axis=1, keepdims=True)
        second_centered = second - (unit * second).sum(axis=1, keepdims=True)
        denom = np.sqrt((unit * first_centered ** 2).sum(axis=1)
                        * (unit * second_centered ** 2).sum(axis=1))
        return np.divide((unit * first_centered * second_centered).sum(axis=1), denom,
                         out=np.full(len(weights), np.nan), where=denom > 1e-14)

    def midrank(values):
        return unit @ ((values[:, None] < values[None, :])
                       + 0.5 * (values[:, None] == values[None, :]))

    rank_y = midrank(y)
    metrics = []
    for first, second in [(tau(order_x), tau(order_z)),
                          (correlation(midrank(x), rank_y), correlation(midrank(z), rank_y)),
                          (correlation(x, y), correlation(z, y))]:
        metrics += [first, second, second - first]
    disagree = order_x * order_z < 0
    classification = np.column_stack([disagree & (order_x == order_y),
                                      disagree & (order_z == order_y),
                                      disagree & (order_y == 0),
                                      (order_x == 0) | (order_z == 0)])
    return np.column_stack(metrics), pair_weight @ classification


def component_labels(handles):
    parents = list(range(len(handles)))
    first_team = {}

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for index, team in enumerate(handles):
        for handle in team.split("|"):
            previous = first_team.setdefault(handle, index)
            parents[root(index)] = root(previous)
    roots = [root(i) for i in range(len(handles))]
    return pd.factorize(np.asarray(roots))[0]


def interval(draws, adequate=True):
    draws = np.asarray(draws)
    valid = draws[np.isfinite(draws)]
    if not adequate or len(valid) < CONFIG["minimum_valid_bootstrap_fraction"] * len(draws):
        return np.nan, np.nan
    return tuple(np.quantile(valid, [0.025, 0.975]))


def make_input(teams, output):
    output.mkdir(exist_ok=True, parents=True)
    sample = teams.loc[teams["inclusion"].eq("included")].copy().reset_index(drop=True)
    if len(sample):
        sample["component"] = component_labels(sample["handles"])
    else:
        sample["component"] = pd.Series(dtype=int)
    cols = ["edition", "rank", "field_n", "performance", "score_max", "score_mean", "component"]
    sample = sample[cols + ["handles"]]

    def export(frame, filename):
        data = frame[cols].copy()
        ratings = data.groupby("edition")[["score_max", "score_mean"]]
        data[["predicted_rank_max", "predicted_rank_mean"]] = ratings.rank(
            method="min", ascending=False).astype(int)
        data.to_csv(output / filename, index=False)

    export(sample, "complete_cases.csv")
    probable = teams.loc[teams["sensitivity_max"].notna()].copy()
    if len(probable):
        for field in ("max", "mean"):
            probable["score_" + field] = probable["sensitivity_" + field]
        probable["handles"] = probable["sensitivity_handles"]
    expanded = pd.concat([sample, probable], ignore_index=True)
    expanded["component"] = component_labels(expanded["handles"])
    export(expanded, "verified_plus_probable.csv")
    ranked = teams.loc[teams["edition"].ge(2010)].copy()
    ranked["placement_group"] = pd.cut(ranked["performance"], [-0.001, .25, .5, .75, 1],
                                       labels=["0-25", "25-50", "50-75", "75-100"])
    ranked["included"] = ranked["inclusion"].eq("included")
    placement = ranked.groupby(["edition", "placement_group", "included"],
                               observed=True).size().rename("teams").reset_index()
    placement.to_csv(output / "selection_placement.csv", index=False)
    geographic = ranked.assign(region=ranked["geography"].fillna("Unknown"))
    region = geographic.groupby(["edition", "region", "included"]).size().rename("teams").reset_index()
    region.to_csv(output / "selection_geography.csv", index=False)
    coded = ranked.loc[ranked["region"].notna()]
    coded.groupby(["edition", "region", "included"]).size().rename("teams").reset_index().to_csv(
        output / "selection_official_regions.csv", index=False)
    ranked.groupby(["edition", "included"])["performance"].agg(["size", "median", "mean"]).reset_index().to_csv(
        output / "selection_summary.csv", index=False)


def eligible_groups(sample):
    groups = {}
    for year, part in sample.groupby("edition", sort=True):
        values = part[["score_max", "score_mean", "performance"]].to_numpy().T
        if (len(part) >= CONFIG["minimum_teams_for_correlation"]
                and all(len(np.unique(a)) > 1 for a in values)):
            groups[int(year)] = (part.index.to_numpy(), values)
    return groups


def raw_groups(groups, weights):
    raw_by_edition = {}
    disagreement_by_edition = {}
    for year, (indices, values) in groups.items():
        estimate = metric_vector(*values)
        counts = paired_counts(*values)
        reps, count_reps = weighted_correlations(weights[:, indices], *values)
        raw_by_edition[year] = (estimate, reps, len(indices))
        disagreement_by_edition[year] = (counts, count_reps, len(indices))
    return raw_by_edition, disagreement_by_edition


def summarize(estimate, reps, n, label, editions, sufficient):
    row = {"edition": label, "n": n, "editions": editions}
    for name, point, draws in zip(COLS, estimate, reps.T):
        row[name] = point
        row[name + "_lo"], row[name + "_hi"] = interval(draws, sufficient)
    return row


def macro(raw_by_edition, weighted=False):
    if not raw_by_edition:
        return np.full(len(COLS), np.nan), np.full((B, len(COLS)), np.nan), 0
    estimates, replicates, sizes = zip(*raw_by_edition.values())
    weights = sizes if weighted else None
    return (np.average(estimates, weights=weights, axis=0),
            np.average(replicates, weights=weights, axis=0), sum(sizes))


def disagreement_fraction(counts):
    decisive = counts[..., 0] + counts[..., 1]
    return np.divide(counts[..., 1], decisive, out=np.full(decisive.shape, np.nan),
                     where=decisive != 0)


def disagreement_row(label, counts, reps, n):
    fraction = float(disagreement_fraction(counts))
    lo, hi = interval(disagreement_fraction(reps), n >= CONFIG["minimum_teams_for_correlation"])
    return dict(edition=label, n=n, max_correct=counts[0], mean_correct=counts[1],
                official_ties=counts[2], pairs_with_prediction_ties=counts[3],
                decisive=counts[0] + counts[1], opposite_predictions=sum(counts[:3]),
                max_fraction=1 - fraction, max_lo=1 - hi, max_hi=1 - lo,
                mean_fraction=fraction, mean_lo=lo, mean_hi=hi)


def bootstrap_weights(sample):
    if len(sample):
        rng = np.random.default_rng(SEED)
        # Positive exponential bootstrap weights keep repeated contestants
        # together and preserve the original edition structure.
        component_count = sample["component"].nunique()
        return rng.exponential(size=(B, component_count))[:, sample["component"].to_numpy(int)]
    return np.empty((B, 0), dtype=int)


def analyze(sample, coverage, expanded=None):
    sample = sample.reset_index(drop=True)
    weights = bootstrap_weights(sample)
    groups = eligible_groups(sample)
    main, disagreements = raw_groups(groups, weights)
    minimum = CONFIG["minimum_teams_for_correlation"]
    primary = [summarize(est, reps, n, year, 1, n >= minimum)
               for year, (est, reps, n) in main.items()]
    for label, weighted in [("Macro", False), ("Weighted", True)]:
        est, reps, n = macro(main, weighted)
        primary.append(summarize(est, reps, n, label, len(main), n >= minimum))
    coverage_pct = coverage.set_index("edition")["coverage_pct"].to_dict()
    for row in primary:
        row["coverage_pct"] = coverage_pct.get(row["edition"], np.nan)
    pair_rows = [disagreement_row(year, *value) for year, value in disagreements.items()]
    if disagreements:
        counts, reps, ns = zip(*disagreements.values())
        pair_rows.append(disagreement_row("Overall", np.sum(counts, axis=0),
                                         np.sum(reps, axis=0), sum(ns)))
    subgroups = []
    for group_column in ("score_mean", "score_max"):
        bounds = [-np.inf, *CONFIG["subgroup_cutpoints"], np.inf]
        for bottom, top, label in zip(bounds, bounds[1:], ("<2000", "2000–2499", "≥2500")):
            part = sample.loc[sample[group_column].ge(bottom) & sample[group_column].lt(top)]
            raw_sub, _ = raw_groups(eligible_groups(part), weights)
            est, reps, n = macro(raw_sub)
            row = summarize(est, reps, n, label, len(raw_sub), n >= minimum)
            row.update(grouping=group_column, teams_total=len(part),
                       editions_total=part["edition"].nunique())
            subgroups.append(row)
    robustness = []
    keys = list(main)
    restricted = {f"Omit {year}": [k for k in keys if k != year] for year in keys}
    restricted["Most recent eligible"] = keys[-CONFIG["recent_editions"]:]
    restricted["Higher coverage"] = [k for k in keys
                                     if coverage_pct[k] >= CONFIG["higher_coverage_percent"]]
    restricted["At least eight complete cases"] = [k for k in keys if main[k][2] >= 8]
    for label, years in restricted.items():
        est, reps, n = macro({k: main[k] for k in years})
        robustness.append(summarize(est, reps, n, label, len(years), n >= minimum))
    if expanded is not None:
        if len(expanded) > len(sample):
            alternative, _ = raw_groups(eligible_groups(expanded), bootstrap_weights(expanded))
            supported = {k: alternative[k] for k in main if k in alternative}
        else:
            supported = main
        est, reps, n = macro(supported)
        robustness.append(summarize(est, reps, n, "Verified plus probable", len(supported),
                                    n >= minimum))
    return dict(primary=pd.DataFrame(primary), subgroups=pd.DataFrame(subgroups),
                disagreement=pd.DataFrame(pair_rows), robustness=pd.DataFrame(robustness))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/processed"))
    parser.add_argument("--coverage", type=Path, default=Path("data/metadata/coverage.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/tables"))
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    sample = pd.read_csv(args.input / "complete_cases.csv")
    coverage = pd.read_csv(args.coverage)
    alternative = args.input / "verified_plus_probable.csv"
    expanded = pd.read_csv(alternative) if alternative.exists() else None
    for name, table in analyze(sample, coverage, expanded).items():
        table.to_csv(args.output / f"{name}.csv", index=False, float_format="%.10g")
    print(pd.read_csv(args.output / "primary.csv")[["edition", "n", "tau_max", "tau_mean",
                                                   "delta_tau", "delta_tau_lo", "delta_tau_hi"]])


if __name__ == "__main__":
    main()
