"""Builds the co-occurrence graph, runs its algorithms and compares it
with the scanning approach from BasketAnalytics.

Run AFTER prepare_data.py:  python demo_graph.py
"""

import sys
import time

from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.config import AppConfig
from src.cooccurrence_graph import CoOccurrenceGraph
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError


def show(title, rows):
    print(f"\n=== {title} ===")
    if not rows:
        print("  (none)")
        return
    headers = list(rows[0].keys())
    widths = [max(len(str(h)), *(len(str(r[h])) for r in rows)) for h in headers]
    print("  " + "  ".join(str(h).ljust(w) for h, w in zip(headers, widths)))
    for row in rows:
        print("  " + "  ".join(str(row[h]).ljust(w) for h, w in zip(headers, widths)))


def main():
    config = AppConfig()
    if not config.database_path.is_file():
        print("Database not found - run 'python prepare_data.py' first.")
        return 1

    try:
        df = BasketRepository(DatabaseManager(config.database_path)).get_basket_items_frame()
        analytics = BasketAnalytics(df)

        start = time.perf_counter()
        graph = CoOccurrenceGraph.from_dataframe(df)
        build_time = time.perf_counter() - start

        print("=== GRAPH ===")
        print(f"  items (nodes) : {graph.node_count}")
        print(f"  pairs (edges) : {graph.edge_count}")
        print(f"  density       : {graph.density():.1%} of all possible pairs are connected")
        print(f"  built in      : {build_time * 1000:.1f} ms")

        show("Most connected items", graph.most_connected(5))

        # ---- The bias problem and the fix ----
        show("Whole milk - ranked by COUNT (biased toward popular items)",
             graph.recommend("whole milk", 5, metric="count"))
        show("Whole milk - ranked by LIFT (bought together more than chance, min 10 baskets)",
             graph.recommend("whole milk", 5, metric="lift", min_together=10))
        show("Strongest pairs overall by LIFT (min 15 baskets together)",
             graph.top_pairs(5, metric="lift", min_together=15))

        # ---- Traversal ----
        print("\n=== BFS: items within 2 strong links of 'frozen fish' ===")
        for item, depth in graph.related_items_bfs("frozen fish", max_depth=2).items():
            print(f"  depth {depth}: {item}")

        path = graph.shortest_path_bfs("frozen fish", "red/blush wine")
        print(f"\n=== BFS shortest path: frozen fish -> red/blush wine ===\n  {' -> '.join(path) or 'no path'}")

        groups = graph.item_groups_dfs(min_lift=1.3, min_together=10)
        print(f"\n=== DFS: groups of strongly linked items (lift >= 1.3, 10+ baskets) ===")
        for i, group in enumerate(groups[:5], 1):
            print(f"  group {i} ({len(group)} items): {', '.join(group[:8])}{' ...' if len(group) > 8 else ''}")

        # ---- Correctness check ----
        scan = analytics.also_bought_scan("whole milk", 10)
        graph_result = graph.recommend("whole milk", 10, metric="count")
        same = list(scan["baskets_together"]) == [r["baskets_together"] for r in graph_result]
        print(f"\n=== CHECK: graph and scan give the same counts for whole milk: {same} ===")

        # ---- Speed comparison ----
        items = [r["item_name"] for r in analytics.item_popularity(50).to_dict("records")]

        start = time.perf_counter()
        for item in items:
            analytics.also_bought_scan(item, 10)
        scan_time = time.perf_counter() - start

        start = time.perf_counter()
        for item in items:
            graph.recommend(item, 10)
        graph_time = time.perf_counter() - start

        print(f"\n=== SPEED: 'also bought' for the top {len(items)} items ===")
        print(f"  scan every basket each time : {scan_time * 1000:8.1f} ms")
        print(f"  graph lookup + heap         : {graph_time * 1000:8.1f} ms")
        print(f"  graph is about {scan_time / graph_time:.0f}x faster per query "
              f"(after a one-off build of {build_time * 1000:.0f} ms)")
    except BasketSystemError as exc:
        print(f"Error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())