"""Generate LaTeX fragments and numerical macros directly from reported CSVs."""
import argparse
from pathlib import Path

import pandas as pd


def number(value, precision=3, plus=False):
    if pd.isna(value):
        return r"\textemdash"
    return f"{value:{'+' if plus else ''}.{precision}f}"


def interval(lo, hi, precision=3):
    return f"[{lo:.{precision}f}, {hi:.{precision}f}]" if pd.notna(lo) and pd.notna(hi) else r"\textemdash"


def tabular(spec, header, rows, long=False):
    environment = "longtable" if long else "tabular"
    line = " " + "\\" * 2
    body = ["\\begin{" + environment + "}{" + spec + "}", r"\toprule",
            " & ".join(header) + line, r"\midrule"]
    if long:
        body += [r"\endhead"]
    body.extend(" & ".join(str(value) for value in row) + line for row in rows)
    body.extend([r"\bottomrule", "\\end{" + environment + "}"])
    return "\n".join(body) + "\n"


def make_tables(results, coverage, sample):
    import json

    primary = pd.read_csv(results / "primary.csv")
    subgroups = pd.read_csv(results / "subgroups.csv")
    disagreements = pd.read_csv(results / "disagreement.csv")
    population = coverage.loc[coverage["status"].eq("held")]
    rows = []
    for r in population.itertuples():
        if pd.isna(r.ranked_teams):
            label = "Full numeric field unavailable"
        elif int(r.edition) <= 2010:
            label = "Before first eligible rating update"
        else:
            codes = json.loads(r.exclusions)
            groups = ((codes.get("roster_missing_or_incomplete", 0), "roster"),
                      (codes.get("unverified_identity", 0) + codes.get("duplicate_identity", 0), "identity"),
                      (codes.get("rating_history_unavailable", 0), "history unavailable"),
                      (codes.get("no_precontest_rating", 0), "no earlier rating"))
            label = ", ".join(f"{n} {reason}" for n, reason in groups if n) or "None"
        rows.append([r.edition, number(r.ranked_teams, 0), int(r.complete_cases),
                     number(r.coverage_pct, 1), label])
    tables = {
        "coverage.tex": tabular(r"lrrrp{.48\linewidth}", ["Edition", "Ranked", "Complete", r"Coverage (\%)",
                                          "Main exclusion reasons"], rows, long=True),
        "primary.tex": tabular("lrrrrl", ["Edition", "$n$", r"$\tau_{\max}$",
                                           r"$\tau_{\mathrm{mean}}$", r"$\Delta\tau$",
                                           r"Paired 95\% interval"],
                               [[r.edition, r.n, number(r.tau_max), number(r.tau_mean),
                                 number(r.delta_tau, plus=True), interval(r.delta_tau_lo, r.delta_tau_hi)]
                                for r in primary.itertuples()]),
        "subgroups.tex": tabular("lrrrrrl", ["Mean rating", "Teams", "Editions",
                                             r"$\tau_{\max}$", r"$\tau_{\mathrm{mean}}$",
                                             r"$\Delta\tau$", r"Paired 95\% interval"],
                                [[label, r.teams_total, f"{r.editions}/{r.editions_total}",
                                  number(r.tau_max), number(r.tau_mean), number(r.delta_tau, plus=True),
                                  interval(r.delta_tau_lo, r.delta_tau_hi)]
                                 for label, r in zip(("$<2000$", "$2000$ to $<2500$", r"$\geq2500$"),
                                     subgroups.loc[subgroups["grouping"].eq("score_mean")].itertuples())])
    }
    main = primary.loc[primary["edition"].eq("Macro")].iloc[0]
    pair = disagreements.loc[disagreements["edition"].eq("Overall")].iloc[0]
    eligible = primary.loc[~primary["edition"].isin(["Macro", "Weighted"]), "edition"].astype(int)
    current = coverage.loc[coverage["edition"].isin(eligible)]
    codeforces_era = population.loc[population["edition"].gt(2010)]
    complete = len(sample)
    values = {
        "HeldEditions": len(population),
        "RankedKnown": f"{int(population.ranked_teams.sum()):,}",
        "RankedEditions": int(population.ranked_teams.notna().sum()),
        "EligibleEditions": int(main.editions),
        "AnalyzedTeams": int(main.n),
        "AllComplete": complete,
        "CoveredRanked": int(current.ranked_teams.sum()),
        "EraRanked": int(codeforces_era.ranked_teams.sum()),
        "EraCoverage": number(100 * complete / codeforces_era.ranked_teams.sum(), 1),
        "EligibleCoverage": number(100 * main.n / current.ranked_teams.sum(), 1),
        "MaxTau": number(main.tau_max),
        "MeanTau": number(main.tau_mean),
        "DeltaTau": number(main.delta_tau, plus=True),
        "DeltaInterval": interval(main.delta_tau_lo, main.delta_tau_hi),
        "MaxRho": number(main.rho_max),
        "MeanRho": number(main.rho_mean),
        "MaxPearson": number(main.pearson_max),
        "MeanPearson": number(main.pearson_mean),
        "Decisive": f"{int(pair.decisive):,}",
        "PairTies": f"{int(pair.official_ties):,}",
        "MaxCorrect": f"{int(pair.max_correct):,}",
        "MeanCorrect": f"{int(pair.mean_correct):,}",
        "MeanCorrectPct": number(pair.mean_fraction * 100, 1),
        "MeanPairInterval": interval(pair.mean_lo * 100, pair.mean_hi * 100, 1),
        "RepeatComponents": int(sample.component.value_counts().gt(1).sum()),
    }
    tables["numbers.tex"] = "\n".join(
        "\\newcommand{\\" + key + "}{" + str(value) + "}" for key, value in values.items()) + "\n"
    return tables


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("results/latex"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    coverage = pd.read_csv("data/metadata/coverage.csv")
    sample = pd.read_csv("data/processed/complete_cases.csv")
    for name, content in make_tables(Path("results/tables"), coverage, sample).items():
        (args.output / name).write_text(content)


if __name__ == "__main__":
    main()
