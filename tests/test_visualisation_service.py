"""Unit tests for VisualisationService: each chart is created as a real PNG file."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.basket_analytics import BasketAnalytics
from src.cooccurrence_graph import CoOccurrenceGraph
from src.exceptions import DataValidationError
from src.visualisation_service import VisualisationService
from tests.sample_data import basket_items_frame

PNG_SIGNATURE = b"\x89PNG"


class TestVisualisationService(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.charts = VisualisationService(Path(self._tmp.name) / "charts", dpi=50)
        self.analytics = BasketAnalytics(basket_items_frame())
        self.graph = CoOccurrenceGraph.from_dataframe(basket_items_frame())

    def tearDown(self):
        self._tmp.cleanup()

    def assert_png(self, path):
        self.assertTrue(path.is_file(), f"{path.name} was not created")
        self.assertEqual(path.read_bytes()[:4], PNG_SIGNATURE)

    def test_each_chart_creates_a_png(self):
        loose = {"min_together": 1}
        paths = [
            self.charts.top_items_chart(self.analytics.item_popularity(5)),
            self.charts.monthly_activity_chart(self.analytics.activity_over_time("M")),
            self.charts.basket_size_chart(self.analytics.basket_size_distribution()),
            self.charts.count_vs_lift_chart(self.graph.recommend("whole milk"), "whole milk"),
            self.charts.top_pairs_chart(self.graph.top_pairs(3, metric="lift", **loose)),
            self.charts.cluster_network_chart(
                self.graph.strong_edges_within(["bread", "butter", "whole milk"], min_lift=1.0, **loose),
                "test cluster"),
        ]
        for path in paths:
            with self.subTest(chart=path.name):
                self.assert_png(path)

    def test_create_all_charts(self):
        paths = self.charts.create_all_charts(self.analytics, self.graph, top_k=5,
                                              min_lift=1.0, min_together=1, pairs_min_together=1)
        self.assertEqual(len(paths), 6)

    def test_create_all_charts_skips_charts_without_enough_data(self):
        # default thresholds are for the full dataset; the tiny sample has no pair in 15+ baskets.
        # assertLogs checks the warnings are logged (and stops them printing during the tests)
        with self.assertLogs("src.visualisation_service", level="WARNING") as logs:
            paths = self.charts.create_all_charts(self.analytics, self.graph, top_k=5)
        self.assertEqual(len(paths), 4)
        self.assertEqual(len(logs.records), 2)   # pairs chart and network chart both skipped

    def test_empty_data_raises(self):
        empty = pd.DataFrame()
        for bad_call in (lambda: self.charts.top_items_chart(empty),
                         lambda: self.charts.monthly_activity_chart(empty),
                         lambda: self.charts.basket_size_chart(empty),
                         lambda: self.charts.count_vs_lift_chart([], "milk"),
                         lambda: self.charts.top_pairs_chart([]),
                         lambda: self.charts.cluster_network_chart([], "empty")):
            with self.assertRaises(DataValidationError):
                bad_call()


if __name__ == "__main__":
    unittest.main()