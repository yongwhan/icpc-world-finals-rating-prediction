"""Verify published Kendall estimates without importing the production analysis."""

import json
from pathlib import Path
import unittest

import numpy as np
import pandas as pd


def weighted_tau(weights, ratings, placements):
    # Ordered pairs count twice in both sides of the tau-b ratio.
    score_order = np.sign(ratings[:, None] - ratings)
    finish_order = np.sign(placements - placements[:, None])
    paired_sign = score_order * finish_order
    numerator = np.einsum("bi,ij,bj->b", weights, paired_sign, weights, optimize=True)

    def comparable_mass(values):
        _, groups = np.unique(values, return_inverse=True)
        membership = groups[:, None] == np.arange(groups.max() + 1)
        group_weights = weights @ membership
        return weights.sum(axis=1) ** 2 - (group_weights ** 2).sum(axis=1)

    return numerator / np.sqrt(comparable_mass(ratings) * comparable_mass(placements))


class PublicKendallResults(unittest.TestCase):
    def setUp(self):
        self.teams = pd.read_csv("data/processed/complete_cases.csv")
        config = json.loads(Path("configs/analysis.json").read_text(encoding="utf-8"))
        self.component_weights = np.random.default_rng(config["seed"]).exponential(
            size=(config["bootstrap_replicates"], self.teams.component.nunique())
        )

    def draws(self, teams, calibration=1):
        weights = self.component_weights[:, teams.component.to_numpy()]
        # The leading draw evaluates the point estimate with unit bootstrap weights.
        weights = np.vstack((np.ones(len(teams)), weights)) * calibration
        ranks = teams["rank"].to_numpy()
        maximum = weighted_tau(weights, teams.score_max.to_numpy(), ranks)
        # Every mean is taken over exactly three integer ratings.
        mean = weighted_tau(weights, (teams.score_mean.to_numpy() * 3).round(), ranks)
        return np.array([maximum, mean, mean - maximum])

    def assert_estimate(self, row, columns, draws):
        expected = [draws[0], *np.quantile(draws[1:], [0.025, 0.975])]
        np.testing.assert_allclose(row[list(columns)].to_numpy(float), expected,
                                   rtol=1e-9, atol=1e-10)

    def test_primary_estimates_and_intervals(self):
        table = pd.read_csv("results/tables/primary.csv").set_index("edition")
        editions = []
        sizes = []
        for edition, teams in self.teams.groupby("edition"):
            editions.append((str(edition), self.draws(teams)))
            sizes.append(len(teams))
        self.assertEqual(set(table.index), {label for label, _ in editions} | {"Macro", "Weighted"})
        self.assertEqual(list(table.loc[[label for label, _ in editions], "n"]), sizes)
        self.assertTrue(table.loc[[label for label, _ in editions], "editions"].eq(1).all())
        estimates = [draws for _, draws in editions]
        for label in ("Macro", "Weighted"):
            self.assertEqual(table.loc[label, "n"], sum(sizes))
            self.assertEqual(table.loc[label, "editions"], len(editions))
        editions.extend([
            ("Macro", np.mean(estimates, axis=0)),
            ("Weighted", np.average(estimates, axis=0, weights=sizes)),
        ])
        for label, draws in editions:
            with self.subTest(edition=label):
                for column, values in zip(("tau_max", "tau_mean", "delta_tau"), draws, strict=True):
                    self.assert_estimate(table.loc[label], (column, column + "_lo", column + "_hi"),
                                         values)

    def test_placement_weighted_estimates_and_intervals(self):
        table = pd.read_csv("results/tables/placement_sensitivity.csv").set_index("edition")
        counts = pd.read_csv("data/processed/selection_placement.csv")
        bands = ["0-25", "25-50", "50-75", "75-100"]
        expected = []
        for edition, teams in self.teams.groupby("edition"):
            field = counts[counts.edition == edition]
            ranked = field.groupby("placement_group").teams.sum().reindex(bands, fill_value=0)
            # Compare integer ranks against the exact quarter boundaries.
            points = 4 * (teams.field_n - teams["rank"])
            span = teams.field_n - 1
            quarter = sum((points > cut * span).astype(int) for cut in (1, 2, 3))
            linked = np.bincount(quarter, minlength=4)
            reported = field[field.included].set_index("placement_group").teams
            np.testing.assert_array_equal(linked, reported.reindex(bands, fill_value=0))
            if np.any(linked == 0):
                continue
            weights = (ranked.to_numpy() / linked)[quarter]
            calibrated = np.stack((self.draws(teams)[2], self.draws(teams, weights)[2]))
            expected.append((str(edition), len(teams), 1, calibrated))
        expected.append(("Equal-edition average", sum(row[1] for row in expected),
                         len(expected), np.mean([row[3] for row in expected], axis=0)))
        self.assertEqual(set(table.index), {label for label, *_ in expected})
        for label, teams, editions, draws in expected:
            with self.subTest(edition=label):
                row = table.loc[label]
                self.assertEqual(row.teams, teams)
                self.assertEqual(row.editions, editions)
                for prefix, values in zip(("unweighted", "placement_weighted"), draws, strict=True):
                    columns = (prefix + "_delta_tau", prefix + "_lo", prefix + "_hi")
                    self.assert_estimate(row, columns, values)
