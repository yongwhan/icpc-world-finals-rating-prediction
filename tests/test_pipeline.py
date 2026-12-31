import unittest
from itertools import combinations
from math import sqrt
from statistics import mean
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

from src.analysis.experiment import (component_labels, metric_vector, paired_counts,
                                     weighted_correlations)
from src.analysis.manuscript_tables import make_tables
from src.processing.assemble import complete_team, cutoff, performance, scoreboard_rows, select_rating


class HistoricalRatings(unittest.TestCase):
    def test_documented_start_and_date_only_cutoffs(self):
        self.assertEqual(cutoff("2025-09-04", 2025),
                         datetime.fromisoformat("2025-09-04T07:00:00+00:00").timestamp())
        self.assertEqual(cutoff("2011-05-30", 2011),
                         datetime.fromisoformat("2011-05-30T04:00:00+00:00").timestamp())
        with self.assertRaises(ValueError):
            cutoff("2025-09-05", 2025)

    def test_strict_cutoff_and_sort(self):
        before = cutoff("2024-04-18")
        history = [{"newRating": rating, "ratingUpdateTimeSeconds": before + offset}
                   for rating, offset in ((2300, 60), (2150, -5), (2400, 0), (2000, -200))]
        self.assertEqual(select_rating(history, before)["newRating"], 2150)
        self.assertIsNone(select_rating(history[0:1], before))

    def test_conflicting_update_times(self):
        history = [{"newRating": a, "ratingUpdateTimeSeconds": 100} for a in (1, 2)]
        self.assertIsNone(select_rating(history, 101))

    def test_exactly_three_distinct_verified_eligible(self):
        members = [dict(profile=str(i), handle=f"h{i}", identity_status="verified",
                        rating=1800 + i, rating_time=100, cutoff_utc_epoch=101) for i in range(3)]
        self.assertTrue(complete_team(members))
        self.assertFalse(complete_team(members[:2]))
        self.assertFalse(complete_team(members + [members[0]]))
        for field, invalid in [("rating", None), ("identity_status", "probable"),
                               ("rating_time", 101), ("profile", "0"), ("handle", "h0")]:
            self.assertFalse(complete_team([*members[:2], {**members[2], field: invalid}]))


class Ranking(unittest.TestCase):
    def test_published_region_uses_category_field(self):
        page = BeautifulSoup("""
            <table><tr id="team:1"><td class="scorepl">1</td>
            <td class="scoretn" title="Example University">
            <a data-bs-target="#team-modal-1">Example University</a></td>
            <td class="scorenc">10</td><td class="scorett">1000</td></tr></table>
            <div id="team-modal-1"><table>
            <tr><th>Name</th><td>Example University</td></tr>
            <tr><th>Category</th><td>Asia East</td></tr>
            </table></div>
        """, "html.parser")
        with patch("src.processing.assemble.html", return_value=page):
            row, = scoreboard_rows(2022, "https://example.test/scoreboard")
        self.assertEqual(row["region"], "Asia East")

    def test_direction_full_field_and_ties(self):
        self.assertEqual(performance(1, 11), 1)
        self.assertEqual(performance(11, 11), 0)
        self.assertAlmostEqual(performance(8, 11), .3)
        np.testing.assert_allclose(metric_vector([1, 2, 3], [3, 2, 1], [1, 2, 3])[:3],
                                   [1, -1, -2])
        np.testing.assert_allclose(paired_counts(np.array([3, 2, 1]), np.array([1, 2, 3]),
                                                 np.array([2, 2, 1])), [2, 0, 1, 0])
        with self.assertRaises(ValueError):
            performance(12, 11)

    def test_component_dependency(self):
        self.assertEqual(list(component_labels(["a|b|c", "x|y|z", "c|p|q", "z|p|j", "f|g|h"])),
                         [0, 0, 0, 0, 1])

    def test_unit_weights_reproduce_unweighted_metrics(self):
        x, z, y = map(np.array, ([1, 1, 3, 5], [2, 3, 4, 1], [3, 4, 4, 1]))
        obs, counts = weighted_correlations(np.ones((1, len(x))), x, z, y)
        np.testing.assert_allclose(obs[0], metric_vector(x, z, y), atol=1e-12)
        np.testing.assert_allclose(counts[0], paired_counts(x, z, y))


class FrozenOutputs(unittest.TestCase):
    def setUp(self):
        self.coverage = pd.read_csv("data/metadata/coverage.csv")
        self.sample = pd.read_csv("data/processed/complete_cases.csv")

    def test_sample_and_denominators(self):
        a = self.sample
        self.assertTrue(a.notna().all().all())
        self.assertFalse(self.coverage.edition.duplicated().any())
        self.assertTrue(a.score_max.ge(a.score_mean).all())
        self.assertTrue(a.score_max.mod(1).eq(0).all())
        np.testing.assert_allclose(a.score_mean * 3, np.round(a.score_mean * 3))
        for suffix in ("max", "mean"):
            expected = a.groupby("edition")["score_" + suffix].rank(method="min", ascending=False)
            np.testing.assert_array_equal(a["predicted_rank_" + suffix], expected)
        np.testing.assert_allclose(a.performance, 1 - (a["rank"] - 1) / (a.field_n - 1))
        comparable = self.coverage.set_index("edition").loc[a.edition.unique()]
        self.assertEqual(a.groupby("edition").size().to_dict(), comparable.complete_cases.to_dict())
        self.assertTrue(a.groupby("edition").field_n.nunique().eq(1).all())
        self.assertTrue(np.all(a.field_n.to_numpy() == a.edition.map(comparable.ranked_teams)))

    def test_primary_tau_with_independent_pair_counts(self):
        def tau(scores, placements):
            concordance = score_pairs = placement_pairs = 0
            for (x1, y1), (x2, y2) in combinations(zip(scores, placements), 2):
                score_order = int(x1 > x2) - int(x1 < x2)
                placement_order = int(y1 < y2) - int(y1 > y2)
                concordance += score_order * placement_order
                score_pairs += score_order != 0
                placement_pairs += placement_order != 0
            return concordance / sqrt(score_pairs * placement_pairs)

        reported = pd.read_csv("results/tables/primary.csv").set_index("edition")
        effects = []
        for edition, teams in self.sample.groupby("edition"):
            tau_max = tau(teams.score_max, teams["rank"])
            # Three integer ratings give an exact numerator for each team mean.
            tau_mean = tau((teams.score_mean * 3).round().astype(int), teams["rank"])
            effect = tau_mean - tau_max
            row = reported.loc[str(edition)]
            self.assertEqual(row.n, len(teams))
            self.assertAlmostEqual(row.tau_max, tau_max, places=9)
            self.assertAlmostEqual(row.tau_mean, tau_mean, places=9)
            self.assertAlmostEqual(row.delta_tau, effect, places=9)
            effects.append(effect)
        self.assertEqual(reported.loc["Macro", "editions"], len(effects))
        self.assertAlmostEqual(reported.loc["Macro", "delta_tau"], mean(effects), places=9)

    def test_private_audit_when_present(self):
        path = Path(".private/members.csv")
        if not path.exists():
            self.skipTest("Private linkage audit is available to authorized investigators")
        members = pd.read_csv(path).set_index("team_id")
        teams = pd.read_csv(".private/teams.csv")
        self.assertFalse(teams.team_id.duplicated().any())
        for row in teams.loc[teams.inclusion.eq("included")].itertuples():
            values = members.loc[row.team_id]
            self.assertEqual(len(values), 3)
            self.assertEqual(values.handle.nunique(), 3)
            self.assertTrue(values.identity_status.eq("verified").all())
            self.assertTrue(values.rating_time.lt(values.cutoff_utc_epoch).all())
            self.assertEqual(sorted(values.rating, reverse=True), [row.r1, row.r2, row.r3])
            self.assertEqual(values.rating.max(), row.score_max)
            self.assertAlmostEqual(values.rating.mean(), row.score_mean)

    def test_manuscript_fragments(self):
        generated = make_tables(Path("results/tables"), self.coverage, self.sample)
        for name, content in generated.items():
            self.assertEqual((Path("results/latex") / name).read_text(), content)
