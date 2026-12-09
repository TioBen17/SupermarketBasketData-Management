"""Creates every chart and saves them in outputs/charts/.

Run AFTER prepare_data.py:  python make_charts.py
"""

import logging
import sys

from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.config import AppConfig
from src.cooccurrence_graph import CoOccurrenceGraph
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError
from src.visualisation_service import VisualisationService

# Thresholds for a 'strong' link between two items
MIN_LIFT = 1.3
MIN_TOGETHER = 10


def cluster_edges(graph, group):
    """Strong links between items inside one DFS group (each pair listed once)."""
    edges = []
    for a in group:
        for b, together in graph.neighbours(a).items():
            if a < b and b in group and together >= MIN_TOGETHER and graph.lift(a, b) >= MIN_LIFT:
                edges.append({"item_a": a, "item_b": b, "lift": round(graph.lift(a, b), 2)})
    return edges


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
    config = AppConfig()
    if not config.database_path.is_file():
        print("Database not found - run 'python prepare_data.py' first.")
        return 1

    try:
        df = BasketRepository(DatabaseManager(config.database_path)).get_basket_items_frame()
        analytics = BasketAnalytics(df)
        graph = CoOccurrenceGraph.from_dataframe(df)
        charts = VisualisationService(config.output_dir / "charts")

        # Pick the largest DFS group that is still small enough to draw clearly
        groups = graph.item_groups_dfs(min_lift=MIN_LIFT, min_together=MIN_TOGETHER, min_group_size=4)
        group = next(g for g in groups if len(g) <= 12)

        paths = [
            charts.top_items_chart(analytics.item_popularity(config.top_k)),
            charts.monthly_activity_chart(analytics.activity_over_time("M")),
            charts.basket_size_chart(analytics.basket_size_distribution()),
            charts.count_vs_lift_chart(graph.recommend("whole milk", 8, metric="count"), "whole milk"),
            charts.top_pairs_chart(graph.top_pairs(10, metric="lift", min_together=15)),
            charts.cluster_network_chart(
                cluster_edges(graph, set(group)),
                f"A cluster of {len(group)} strongly linked items (found by depth-first search)",
            ),
        ]
    except (BasketSystemError, StopIteration) as exc:
        print(f"Error: {exc or 'no suitable item group found'}")
        return 1

    print("\nCharts saved:")
    for path in paths:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())