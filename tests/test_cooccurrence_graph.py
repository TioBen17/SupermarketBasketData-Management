import unittest

from src.basket_analytics import BasketAnalytics
from src.cooccurrence_graph import CoOccurrenceGraph
from src.exceptions import DataValidationError, ItemNotFoundError
from tests.sample_data import basket_items_frame

# Thresholds that treat every link with lift >= 1 as 'strong' in the tiny sample
LOOSE = {"min_lift": 1.0, "min_together": 1}


class TestGraphStructure(unittest.TestCase):

    def setUp(self):
        self.graph = CoOccurrenceGraph.from_dataframe(basket_items_frame())

    def test_counts(self):
        self.assertEqual(self.graph.node_count, 6)
        self.assertEqual(self.graph.edge_count, 5)
        self.assertEqual(self.graph.basket_count, 5)
        self.assertAlmostEqual(self.graph.density(), 5 / 15)   # 5 of 15 possible pairs

    def test_edge_weights(self):
        self.assertEqual(self.graph.neighbours("whole milk"), {"bread": 2, "butter": 1, "eggs": 1})

    def test_edges_are_symmetric(self):
        self.assertEqual(self.graph.neighbours("bread")["butter"], self.graph.neighbours("butter")["bread"])

    def test_duplicate_items_in_a_basket_count_once(self):
        graph = CoOccurrenceGraph()
        graph.add_basket(["milk", "milk", "bread"])
        self.assertEqual(graph.neighbours("milk"), {"bread": 1})

    def test_empty_basket_is_ignored(self):
        graph = CoOccurrenceGraph()
        graph.add_basket([])
        self.assertEqual(graph.basket_count, 0)

    def test_item_lookup_ignores_case_and_spaces(self):
        self.assertEqual(self.graph.degree("  WHOLE   milk "), 3)

    def test_unknown_item_raises(self):
        with self.assertRaises(ItemNotFoundError):
            self.graph.neighbours("caviar")

    def test_missing_columns_raise(self):
        with self.assertRaises(DataValidationError):
            CoOccurrenceGraph.from_dataframe(basket_items_frame().drop(columns="item_name"))


class TestAssociationMeasures(unittest.TestCase):

    def setUp(self):
        self.graph = CoOccurrenceGraph.from_dataframe(basket_items_frame())

    def test_support(self):
        self.assertAlmostEqual(self.graph.support("whole milk"), 3 / 5)

    def test_confidence(self):
        self.assertAlmostEqual(self.graph.confidence("whole milk", "bread"), 2 / 3)
        self.assertAlmostEqual(self.graph.confidence("eggs", "whole milk"), 1.0)

    def test_lift(self):
        self.assertAlmostEqual(self.graph.lift("bread", "butter"), 10 / 6)
        self.assertAlmostEqual(self.graph.lift("whole milk", "butter"), 5 / 6)
        self.assertAlmostEqual(self.graph.lift("beer", "crisps"), 5.0)

    def test_lift_of_unconnected_items_is_zero(self):
        self.assertEqual(self.graph.lift("beer", "bread"), 0)


class TestRankingAlgorithms(unittest.TestCase):

    def setUp(self):
        self.graph = CoOccurrenceGraph.from_dataframe(basket_items_frame())

    def test_recommend_by_count_breaks_ties_alphabetically(self):
        names = [r["item"] for r in self.graph.recommend("whole milk", metric="count")]
        self.assertEqual(names, ["bread", "butter", "eggs"])   # butter and eggs tie on 1

    def test_recommend_by_lift_changes_the_order(self):
        names = [r["item"] for r in self.graph.recommend("whole milk", metric="lift")]
        self.assertEqual(names, ["eggs", "bread", "butter"])   # 1.67, 1.11, 0.83

    def test_recommend_top_k_and_min_together(self):
        self.assertEqual(len(self.graph.recommend("whole milk", top_k=1)), 1)
        names = [r["item"] for r in self.graph.recommend("whole milk", min_together=2)]
        self.assertEqual(names, ["bread"])

    def test_recommend_matches_scanning_approach(self):
        scan = BasketAnalytics(basket_items_frame()).also_bought_scan("whole milk")
        graph = self.graph.recommend("whole milk")
        self.assertEqual(dict(zip(scan["item"], scan["baskets_together"])),
                         {r["item"]: r["baskets_together"] for r in graph})

    def test_top_pairs_by_lift(self):
        best = self.graph.top_pairs(1, metric="lift")[0]
        self.assertEqual((best["item_a"], best["item_b"]), ("beer", "crisps"))
        self.assertEqual(best["lift"], 5.0)

    def test_most_connected(self):
        self.assertEqual(self.graph.most_connected(1)[0]["item"], "whole milk")

    def test_invalid_arguments_raise(self):
        for bad_call in (lambda: self.graph.recommend("whole milk", top_k=0),
                         lambda: self.graph.recommend("whole milk", metric="magic"),
                         lambda: self.graph.top_pairs(min_together=0)):
            with self.assertRaises(DataValidationError):
                bad_call()


class TestTraversalAlgorithms(unittest.TestCase):

    def setUp(self):
        self.graph = CoOccurrenceGraph.from_dataframe(basket_items_frame())

    def test_bfs_finds_items_by_depth(self):
        # eggs -> whole milk (1) -> bread (2) -> butter (3, beyond max_depth)
        related = self.graph.related_items_bfs("eggs", max_depth=2, **LOOSE)
        self.assertEqual(related, {"whole milk": 1, "bread": 2})

    def test_bfs_ignores_weak_links(self):
        # milk+butter has lift 0.83, so butter is only reached via bread
        related = self.graph.related_items_bfs("whole milk", max_depth=1, **LOOSE)
        self.assertNotIn("butter", related)

    def test_shortest_path(self):
        path = self.graph.shortest_path_bfs("eggs", "butter", **LOOSE)
        self.assertEqual(path, ["eggs", "whole milk", "bread", "butter"])

    def test_no_path_returns_empty_list(self):
        self.assertEqual(self.graph.shortest_path_bfs("eggs", "beer", **LOOSE), [])

    def test_dfs_groups(self):
        groups = self.graph.item_groups_dfs(**LOOSE)
        self.assertEqual(groups, [["bread", "butter", "eggs", "whole milk"], ["beer", "crisps"]])

    def test_bfs_finds_the_shorter_of_two_routes(self):
        # a - b - d   (2 links)   and   a - c - e - d   (3 links)
        # Only a true breadth-first search (queue) is guaranteed to find the
        # 2-link route; a depth-first search (stack) explores c first here.
        graph = CoOccurrenceGraph()
        for basket in (["a", "b"], ["a", "c"], ["b", "d"], ["c", "e"], ["e", "d"]):
            graph.add_basket(basket)
        self.assertEqual(graph.shortest_path_bfs("a", "d", **LOOSE), ["a", "b", "d"])
        self.assertEqual(graph.related_items_bfs("a", max_depth=2, **LOOSE)["d"], 2)

    def test_strong_edges_within_group(self):
        edges = self.graph.strong_edges_within(["bread", "butter", "whole milk"], **LOOSE)
        pairs = {(e["item_a"], e["item_b"]) for e in edges}
        self.assertEqual(pairs, {("bread", "butter"), ("bread", "whole milk")})


if __name__ == "__main__":
    unittest.main()