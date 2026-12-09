"""Item co-occurrence graph: the advanced data structure for this project.

Nodes  = items
Edges  = two items were bought in the same basket
Weight = number of baskets containing both items

Stored as a weighted adjacency list (a dict of dicts), adapted from the
adjacency-list graph in Activity 1, so looking up an item's neighbours is
O(1) on average instead of scanning every basket.
"""

import heapq
import logging
from collections import deque
from itertools import combinations

from src.exceptions import DataValidationError, ItemNotFoundError

logger = logging.getLogger(__name__)


class CoOccurrenceGraph:
    """Weighted, undirected graph of items bought together.

    Algorithms provided:
        recommend()          - top-k related items using a heap      O(d log k)
        top_pairs()          - strongest edges in the whole graph    O(E log k)
        most_connected()     - items with the most neighbours        O(V log k)
        related_items_bfs()  - items within n steps (breadth-first)  O(V + E)
        shortest_path_bfs()  - fewest steps between two items        O(V + E)
        item_groups_dfs()    - clusters of strongly linked items     O(V + E)
    where V = items, E = edges, d = neighbours of one item, k = results wanted.
    """

    METRICS = ("count", "confidence", "lift")

    def __init__(self):
        self._adjacency = {}      # {item: {neighbour: baskets_together}}
        self._item_counts = {}    # {item: baskets containing item}
        self._basket_count = 0

    # ================================================================
    # Building the graph
    # ================================================================

    def add_basket(self, items):
        """Add one basket to the graph. O(s^2) where s = distinct items in the basket."""
        unique_items = sorted({str(item) for item in items})
        if not unique_items:
            return
        self._basket_count += 1
        for item in unique_items:
            self._item_counts[item] = self._item_counts.get(item, 0) + 1
            self._adjacency.setdefault(item, {})
        for a, b in combinations(unique_items, 2):
            # undirected: store the edge in both directions
            self._adjacency[a][b] = self._adjacency[a].get(b, 0) + 1
            self._adjacency[b][a] = self._adjacency[b].get(a, 0) + 1

    @classmethod
    def from_dataframe(cls, basket_items_df):
        """Build the graph from a basket-items DataFrame (basket_id, item_name columns).

        Total cost O(B * s^2): B baskets, s average distinct items per basket.

        Baskets are collected into a plain dict first. Profiling showed that
        looping over pandas groupby() took ~70% of the build time, because
        pandas creates a new Series object for each of the ~15,000 baskets.
        """
        if not {"basket_id", "item_name"} <= set(basket_items_df.columns):
            raise DataValidationError("DataFrame needs 'basket_id' and 'item_name' columns")

        baskets = {}
        for basket_id, item in zip(basket_items_df["basket_id"].tolist(),
                                   basket_items_df["item_name"].tolist()):
            baskets.setdefault(basket_id, []).append(item)

        graph = cls()
        for items in baskets.values():
            graph.add_basket(items)
        logger.info(
            "Built co-occurrence graph: %d items, %d edges, from %d baskets",
            graph.node_count, graph.edge_count, graph.basket_count,
        )
        return graph

    # ================================================================
    # Basic information
    # ================================================================

    @property
    def node_count(self):
        return len(self._adjacency)

    @property
    def edge_count(self):
        # each edge is stored twice (a->b and b->a)
        return sum(len(neighbours) for neighbours in self._adjacency.values()) // 2

    @property
    def basket_count(self):
        return self._basket_count

    def density(self):
        """Fraction of all possible item pairs that are actually connected."""
        n = self.node_count
        return 0.0 if n < 2 else self.edge_count / (n * (n - 1) / 2)

    def _check_item(self, item):
        item = " ".join(str(item).lower().split())
        if item not in self._adjacency:
            raise ItemNotFoundError(f"Item '{item}' is not in the graph")
        return item

    @staticmethod
    def _check_positive_int(value, name):
        if not isinstance(value, int) or value < 1:
            raise DataValidationError(f"{name} must be a whole number of at least 1, got {value!r}")

    def neighbours(self, item):
        """All items bought with this item, and how often. O(1) lookup."""
        return dict(self._adjacency[self._check_item(item)])

    def degree(self, item):
        return len(self._adjacency[self._check_item(item)])

    # ================================================================
    # Association measures
    # ================================================================

    def support(self, item):
        """Fraction of baskets containing the item."""
        return self._item_counts[self._check_item(item)] / self._basket_count

    def confidence(self, a, b):
        """Of the baskets containing a, the fraction that also contain b."""
        a, b = self._check_item(a), self._check_item(b)
        return self._adjacency[a].get(b, 0) / self._item_counts[a]

    def lift(self, a, b):
        """How much more often a and b appear together than if they were independent.

        lift = P(a and b) / (P(a) * P(b))
          > 1  bought together more than chance
          = 1  no relationship
          < 1  bought together less than chance
        """
        a, b = self._check_item(a), self._check_item(b)
        together = self._adjacency[a].get(b, 0)
        return together * self._basket_count / (self._item_counts[a] * self._item_counts[b])

    def _score(self, a, b, together, metric):
        if metric == "count":
            return together
        if metric == "confidence":
            return together / self._item_counts[a]
        return together * self._basket_count / (self._item_counts[a] * self._item_counts[b])

    def _check_metric(self, metric):
        if metric not in self.METRICS:
            raise DataValidationError(f"metric must be one of {self.METRICS}, got {metric!r}")

    # ================================================================
    # Ranking algorithms (heap)
    # ================================================================

    def recommend(self, item, top_k=10, metric="count", min_together=1):
        """'Customers who bought X also bought...' - top_k neighbours of an item.

        Uses a heap of size k while scanning the d neighbours: O(d log k)
        instead of sorting all of them (O(d log d)). heapq.nsmallest on the
        NEGATIVE score gives the highest scores, with ties broken
        alphabetically so results are always in the same order.

        min_together ignores pairs seen in fewer baskets than this. Lift is
        unreliable for rare pairs (an item bought once gets a huge lift from
        a single basket), so a minimum is important when metric='lift'.
        """
        item = self._check_item(item)
        self._check_positive_int(top_k, "top_k")
        self._check_positive_int(min_together, "min_together")
        self._check_metric(metric)

        candidates = (
            (self._score(item, other, together, metric), other, together)
            for other, together in self._adjacency[item].items()
            if together >= min_together
        )
        best = heapq.nsmallest(top_k, candidates, key=lambda c: (-c[0], c[1]))
        return [
            {
                "item": other,
                "baskets_together": together,
                "confidence_pct": round(together / self._item_counts[item] * 100, 2),
                "lift": round(self._score(item, other, together, "lift"), 2),
            }
            for _, other, together in best
        ]

    def top_pairs(self, top_k=10, metric="count", min_together=1):
        """Strongest item pairs in the whole graph. O(E log k)."""
        self._check_positive_int(top_k, "top_k")
        self._check_positive_int(min_together, "min_together")
        self._check_metric(metric)

        def edges():
            for a, neighbours in self._adjacency.items():
                for b, together in neighbours.items():
                    if a < b and together >= min_together:   # visit each edge once
                        yield self._score(a, b, together, metric), a, b, together

        best = heapq.nsmallest(top_k, edges(), key=lambda e: (-e[0], e[1], e[2]))
        return [
            {
                "item_a": a,
                "item_b": b,
                "baskets_together": together,
                "support_pct": round(together / self._basket_count * 100, 2),
                "lift": round(self._score(a, b, together, "lift"), 2),
            }
            for _, a, b, together in best
        ]

    def most_connected(self, top_k=10):
        """Items bought with the widest range of other items (highest degree). O(V log k)."""
        self._check_positive_int(top_k, "top_k")
        best = heapq.nsmallest(top_k, self._adjacency.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        return [{"item": item, "connections": len(neighbours),
                 "baskets": self._item_counts[item]} for item, neighbours in best]

    # ================================================================
    # Traversal algorithms (BFS / DFS)
    # ================================================================

    def _strong_neighbours(self, item, min_lift, min_together):
        """Neighbours joined by a 'strong' edge: often enough AND more than chance."""
        for other, together in self._adjacency[item].items():
            if together >= min_together and self._score(item, other, together, "lift") >= min_lift:
                yield other

    def related_items_bfs(self, item, max_depth=2, min_lift=1.0, min_together=10):
        """Breadth-first search: items reachable within max_depth strong links.

        Returns {item: depth}. Depth 1 = directly linked; depth 2 = linked
        through one other item (a 'friend of a friend' recommendation).
        Only strong edges are followed - in this data almost every item is
        linked to almost every other, so following all edges finds everything.
        """
        start = self._check_item(item)
        self._check_positive_int(max_depth, "max_depth")
        depths = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if depths[current] == max_depth:
                continue
            for neighbour in self._strong_neighbours(current, min_lift, min_together):
                if neighbour not in depths:
                    depths[neighbour] = depths[current] + 1
                    queue.append(neighbour)
        del depths[start]
        return dict(sorted(depths.items(), key=lambda kv: (kv[1], kv[0])))

    def shortest_path_bfs(self, start, goal, min_lift=1.0, min_together=10):
        """Fewest strong links connecting two items (BFS gives the shortest path
        in an unweighted graph, as in Activity 1). Returns [] if unreachable."""
        start, goal = self._check_item(start), self._check_item(goal)
        previous = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                path = []
                while current is not None:
                    path.append(current)
                    current = previous[current]
                return path[::-1]
            for neighbour in self._strong_neighbours(current, min_lift, min_together):
                if neighbour not in previous:
                    previous[neighbour] = current
                    queue.append(neighbour)
        return []

    def item_groups_dfs(self, min_lift=1.0, min_together=10, min_group_size=2):
        """Depth-first search (with a stack) to find groups of strongly linked items.

        Each group is a connected component of the 'strong edge' graph:
        items that are linked to each other, directly or indirectly.
        """
        visited, groups = set(), []
        for start in sorted(self._adjacency):
            if start in visited:
                continue
            group, stack = [], [start]
            visited.add(start)
            while stack:
                current = stack.pop()
                group.append(current)
                for neighbour in self._strong_neighbours(current, min_lift, min_together):
                    if neighbour not in visited:
                        visited.add(neighbour)
                        stack.append(neighbour)
            if len(group) >= min_group_size:
                groups.append(sorted(group))
        return sorted(groups, key=len, reverse=True)
    
    def strong_edges_within(self, items, min_lift=1.0, min_together=10):
        """The strong links between a given set of items (each pair listed once).

        Used to draw one group found by item_groups_dfs().
        """
        group = {self._check_item(i) for i in items}
        edges = []
        for a in sorted(group):
            for b in self._strong_neighbours(a, min_lift, min_together):
                if a < b and b in group:
                    edges.append({"item_a": a, "item_b": b,
                                  "lift": round(self._score(a, b, self._adjacency[a][b], "lift"), 2)})
        return edges