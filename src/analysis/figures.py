"""Draw the manuscript figures from the frozen team sample and result tables."""
import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

NAVY = "#152c48"
TEAL = "#087d88"
GRAY = "#657489"


def write_figure(fig, output, stem):
    fig.savefig(output / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.06,
                metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)


def scatter(sample, out):
    fig, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(7.4, 3.35),
                             layout="constrained")
    years = sorted(sample["edition"].unique())
    old, new = (min(years), max(years)) if years else (2000, 2001)
    norm = matplotlib.colors.Normalize(old, max(old + 1, new))
    # Keep the lightest colors sufficiently dark against white paper.
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list(
        "edition_colors", matplotlib.colormaps["viridis"](np.linspace(0.08, 0.78, 256)))
    markers = ["o", "s", "^", "D", "v", "P"]
    for ax, column, label in zip(axes, ("score_max", "score_mean"),
                                 ("Maximum Codeforces rating", "Mean Codeforces rating")):
        for i, (year, block) in enumerate(sample.groupby("edition")):
            ax.scatter(block[column], block["performance"], s=17, alpha=0.74,
                       color=cmap(norm(year)), marker=markers[i % len(markers)],
                       linewidths=0.22, edgecolors="white", rasterized=False)
        ax.set_xlabel(label)
        ax.set_ylim(-0.035, 1.035)
        ax.set_yticks(np.linspace(0, 1, 5))
        ax.grid(color="#d9e2ea", linewidth=0.65, zorder=0)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Normalized World Finals placement")
    if len(years) > 1:
        ticks = sorted({old, years[len(years) // 2], new})
        scale = fig.colorbar(matplotlib.cm.ScalarMappable(norm, cmap), ax=axes,
                             label="World Finals edition", ticks=ticks,
                             fraction=0.035, pad=0.026)
        scale.outline.set_visible(False)
    write_figure(fig, out, "rating_vs_placement")


def forest(primary, out):
    data = primary.loc[primary["edition"].ne("Weighted") & primary["delta_tau"].notna()]
    fig, ax = plt.subplots(figsize=(7.15, max(2.35, 0.22 * len(data) + 1.10)),
                           layout="constrained")
    ax.axvline(0, color=GRAY, linestyle="--", linewidth=1)
    for y, row in enumerate(data.itertuples()):
        aggregate = row.edition == "Macro"
        color = TEAL if aggregate else NAVY
        if np.isfinite(row.delta_tau_lo) and np.isfinite(row.delta_tau_hi):
            ax.hlines(y, row.delta_tau_lo, row.delta_tau_hi, color=color, linewidth=1.25)
        ax.scatter(row.delta_tau, y, c=color, s=30 if aggregate else 21,
                   marker="D" if aggregate else "o", zorder=3)
    ax.set_yticks(range(len(data)), [
        "Edition macro-average" if r.edition == "Macro" else f"{r.edition}  (n={r.n})"
        for r in data.itertuples()])
    ax.invert_yaxis()
    ax.set_xlabel(r"Difference in Kendall's $\tau_b$  (mean rating $-$ maximum rating)")
    ax.xaxis.grid(color="#d9e2ea", linewidth=0.65)
    ax.set_axisbelow(True)
    write_figure(fig, out, "kendall_difference")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/processed/complete_cases.csv"))
    parser.add_argument("--results", type=Path, default=Path("results/tables/primary.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/figures"))
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                         "text.color": NAVY, "axes.labelcolor": NAVY,
                         "xtick.color": NAVY, "ytick.color": NAVY,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42})
    scatter(pd.read_csv(args.input), args.output)
    forest(pd.read_csv(args.results), args.output)


if __name__ == "__main__":
    main()
