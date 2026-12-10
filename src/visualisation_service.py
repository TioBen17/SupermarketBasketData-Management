"""Creates the charts for the basket analysis and saves them as PNG files."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files without needing a screen/window
import matplotlib.pyplot as plt  # noqa: E402  (must come after matplotlib.use)

from src.exceptions import DataValidationError  # noqa: E402

logger = logging.getLogger(__name__)

# One consistent, colour-blind-safe style for every chart
PRIMARY = "#257de0"     # blue  - the main data colour
HIGHLIGHT = "#f47230"   # orange - used only to draw attention
MUTED = "#b6d5f8"       # light blue - context / less important bars
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"

STYLE = {
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": AXIS,
    "axes.labelcolor": TEXT_SECONDARY,
    "axes.titlecolor": TEXT,
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.labelsize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": TEXT_SECONDARY,
    "ytick.color": TEXT_SECONDARY,
    "font.size": 10,
    "font.family": "sans-serif",
}


class VisualisationService:
    """Draws charts from BasketAnalytics and CoOccurrenceGraph results.

    Each method saves one PNG into the output folder and returns its path.
    Charts are titled with what they show; notes on the chart explain caveats.
    """

    def __init__(self, output_dir, dpi=150):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._dpi = dpi

    def _save(self, fig, filename):
        path = self._output_dir / filename
        fig.savefig(path, dpi=self._dpi, bbox_inches="tight")
        plt.close(fig)   # free memory - figures stay open otherwise
        logger.info("Saved chart %s", path.name)
        return path

    @staticmethod
    def _note(fig, text):
        fig.text(0.01, -0.02, text, fontsize=8, color=TEXT_SECONDARY, ha="left", va="top")

    # ================================================================
    # 1. Most popular items
    # ================================================================

    def top_items_chart(self, popularity_df, filename="01_top_items.png"):
        """Horizontal bar chart: number of baskets containing each top item."""
        if popularity_df.empty:
            raise DataValidationError("No item data to chart")
        data = popularity_df.iloc[::-1]   # largest at the top
        with plt.rc_context(STYLE):
            fig, ax = plt.subplots(figsize=(8, 5))
            bars = ax.barh(data["item_name"], data["baskets"], color=PRIMARY, height=0.65)
            ax.bar_label(bars, labels=[f"{b:,}  ({p:.1f}%)" for b, p in
                                       zip(data["baskets"], data["support_pct"])],
                         padding=4, fontsize=9, color=TEXT)
            ax.set_title(f"Top {len(data)} items by number of baskets")
            ax.set_xlabel("Baskets containing the item (share of all baskets)")
            ax.grid(axis="y", visible=False)
            ax.set_xlim(0, data["baskets"].max() * 1.25)
            ax.tick_params(axis="y", length=0)
            self._note(fig, "Counted once per basket, so repeated rows in the raw data do not inflate the total.")
            return self._save(fig, filename)

    # ================================================================
    # 2. Activity over time
    # ================================================================

    def monthly_activity_chart(self, monthly_df, filename="02_monthly_activity.png"):
        """Two panels sharing one time axis: baskets per month, and items per basket.

        Two separate panels (not one chart with two y-axes) because the
        measures have different scales.
        """
        if monthly_df.empty:
            raise DataValidationError("No monthly data to chart")
        months = monthly_df["period"]
        items_per_basket = monthly_df["items"] / monthly_df["baskets"]
        x = range(len(months))

        with plt.rc_context(STYLE):
            fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 6), sharex=True,
                                              gridspec_kw={"height_ratios": [3, 2]})
            top.plot(x, monthly_df["baskets"], color=PRIMARY, linewidth=2, marker="o", markersize=4)
            top.set_title("Baskets per month and average items per basket, 2014-2015")
            top.set_ylabel("Baskets")
            top.set_ylim(0, monthly_df["baskets"].max() * 1.15)

            bottom.plot(x, items_per_basket, color=HIGHLIGHT, linewidth=2, marker="o", markersize=4)
            bottom.set_ylabel("Items per basket")
            bottom.set_ylim(0, items_per_basket.max() * 1.3)

            # mark the change of year
            if "2015-01" in list(months):
                boundary = list(months).index("2015-01") - 0.5
                for ax in (top, bottom):
                    ax.axvline(boundary, color=AXIS, linestyle="--", linewidth=1)
                top.text(boundary + 0.3, monthly_df["baskets"].max() * 1.08, "2015",
                         color=TEXT_SECONDARY, fontsize=9)

            step = 3
            bottom.set_xticks(list(x)[::step])
            bottom.set_xticklabels(list(months)[::step])
            self._note(fig, "Fewer baskets in 2015, but each basket held more items.")
            return self._save(fig, filename)

    # ================================================================
    # 3. Basket sizes
    # ================================================================

    def basket_size_chart(self, size_df, filename="03_basket_sizes.png"):
        """Bar chart: how many baskets have 1, 2, 3, ... distinct items."""
        if size_df.empty:
            raise DataValidationError("No basket size data to chart")
        with plt.rc_context(STYLE):
            fig, ax = plt.subplots(figsize=(8, 4.5))
            colors = [HIGHLIGHT if s == 1 else PRIMARY for s in size_df["basket_size"]]
            bars = ax.bar(size_df["basket_size"], size_df["baskets"], color=colors, width=0.7)
            ax.set_xticks(size_df["basket_size"])
            ax.bar_label(bars, labels=[f"{p:.1f}%" if p >= 1 else "" for p in size_df["percent"]],
                         padding=3, fontsize=9, color=TEXT)
            ax.set_title("Baskets by number of distinct items")
            ax.set_xlabel("Distinct items in the basket")
            ax.set_ylabel("Baskets")
            ax.grid(axis="x", visible=False)
            self._note(fig, "Orange: 1-item baskets, created when repeated rows (e.g. milk, milk) "
                            "were merged into one item with quantity 2.")
            return self._save(fig, filename)

    # ================================================================
    # 4. Count vs lift - why raw 'also bought' counts mislead
    # ================================================================

    def count_vs_lift_chart(self, recommendations, item_name, filename="04_count_vs_lift.png"):
        """Side-by-side panels for the same items: times bought together, and lift.

        recommendations: output of CoOccurrenceGraph.recommend(item, metric='count').
        """
        if not recommendations:
            raise DataValidationError("No recommendations to chart")
        names = [r["item"] for r in recommendations][::-1]
        counts = [r["baskets_together"] for r in recommendations][::-1]
        lifts = [r["lift"] for r in recommendations][::-1]

        with plt.rc_context(STYLE):
            fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4.5), sharey=True)
            fig.suptitle(f"Items most often bought with {item_name}: count vs lift",
                         x=0.01, ha="left", fontsize=13, fontweight="bold", color=TEXT)

            bars = left.barh(names, counts, color=PRIMARY, height=0.65)
            left.bar_label(bars, padding=3, fontsize=9, color=TEXT)
            left.set_title("Baskets bought together", fontsize=10, fontweight="normal", color=TEXT_SECONDARY)
            left.set_xlim(0, max(counts) * 1.2)
            left.grid(axis="y", visible=False)
            left.tick_params(axis="y", length=0)

            colors = [HIGHLIGHT if v < 1 else PRIMARY for v in lifts]
            bars = right.barh(names, lifts, color=colors, height=0.65)
            right.bar_label(bars, labels=[f"{v:.2f}" for v in lifts], padding=3, fontsize=9, color=TEXT)
            right.axvline(1, color=TEXT, linewidth=1.2)
            right.text(1.02, len(names) - 0.4, "lift = 1\n(no link)", fontsize=8, color=TEXT_SECONDARY, va="top")
            right.set_title("Lift (above 1 = bought together more than chance)",
                            fontsize=10, fontweight="normal", color=TEXT_SECONDARY)
            right.set_xlim(0, max(1.4, max(lifts) * 1.2))
            right.grid(axis="y", visible=False)
            right.tick_params(axis="y", length=0)

            self._note(fig, "Orange: lift below 1. These items appear with "
                            f"{item_name} less often than chance; they top the count list only because they are popular.")
            fig.tight_layout()
            return self._save(fig, filename)

    # ================================================================
    # 5. Strongest pairs by lift
    # ================================================================

    def top_pairs_chart(self, pairs, min_together=15, filename="05_top_pairs_by_lift.png"):
        """Horizontal bars: item pairs most strongly associated (highest lift)."""
        if not pairs:
            raise DataValidationError("No item pairs to chart")
        labels = [f"{p['item_a']} + {p['item_b']}" for p in pairs][::-1]
        lifts = [p["lift"] for p in pairs][::-1]
        together = [p["baskets_together"] for p in pairs][::-1]

        with plt.rc_context(STYLE):
            fig, ax = plt.subplots(figsize=(9, 5))
            bars = ax.barh(labels, lifts, color=PRIMARY, height=0.65)
            ax.bar_label(bars, labels=[f"{v:.2f}  ({n} baskets)" for v, n in zip(lifts, together)],
                         padding=4, fontsize=9, color=TEXT)
            ax.axvline(1, color=TEXT, linewidth=1.2)
            ax.set_title(f"Top {len(pairs)} item pairs by lift")
            ax.set_xlabel("Lift (1 = no link; 1.5 = bought together 50% more often than chance)")
            ax.set_xlim(0, max(lifts) * 1.35)
            ax.grid(axis="y", visible=False)
            ax.tick_params(axis="y", length=0)
            self._note(fig, f"Only pairs bought together in at least {min_together} baskets, because lift is unreliable for rare pairs.")
            return self._save(fig, filename)

    # ================================================================
    # 6. Network of one cluster found by depth-first search
    # ================================================================

    def cluster_network_chart(self, edges, title, filename="06_item_cluster_network.png"):
        """Network drawing of one group of strongly linked items.

        edges: list of dicts with item_a, item_b, lift (the strong links inside
        a group found by CoOccurrenceGraph.item_groups_dfs).
        networkx is used only to position and draw the nodes; the graph
        itself and every algorithm are implemented in CoOccurrenceGraph.
        """
        if not edges:
            raise DataValidationError("No links to chart")
        import networkx as nx   # imported here: only this chart needs it

        g = nx.Graph()
        for e in edges:
            g.add_edge(e["item_a"], e["item_b"], lift=e["lift"])

        positions = nx.spring_layout(g, seed=7, k=1.6, iterations=300)  # fixed seed: same layout every run
        lifts = [g.edges[e]["lift"] for e in g.edges]
        low, high = min(lifts), max(lifts)
        widths = [1.5 + (v - low) / (high - low + 1e-9) * 5 for v in lifts]

        with plt.rc_context(STYLE):
            fig, ax = plt.subplots(figsize=(9, 6.5))
            ax.set_axis_off()
            nx.draw_networkx_edges(g, positions, ax=ax, width=widths, edge_color=MUTED)
            nx.draw_networkx_edge_labels(
                g, positions, ax=ax, font_size=7, font_color=TEXT_SECONDARY,
                edge_labels={e: f"{g.edges[e]['lift']:.2f}" for e in g.edges},
                bbox={"boxstyle": "round,pad=0.1", "fc": "white", "ec": "none"},
            )
            nx.draw_networkx_nodes(g, positions, ax=ax, node_size=[250 + 120 * g.degree(n) for n in g.nodes],
                                   node_color=PRIMARY, edgecolors="white", linewidths=2)
            for node, (x, y) in positions.items():
                ax.annotate(node, (x, y), xytext=(0, 12), textcoords="offset points",
                            ha="center", fontsize=9, color=TEXT,
                            bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.9})
            ax.margins(0.12)
            ax.set_title(title)
            self._note(fig, "Each line is a strong link (lift shown on the line; thicker = higher). "
                            "Larger dot = more strong links.")
            return self._save(fig, filename)
        
    # ================================================================
    # All charts at once
    # ================================================================

    def create_all_charts(self, analytics, graph, top_k=10, min_lift=1.3, min_together=10,
                          pairs_min_together=15):
        """Create every chart and return the list of saved file paths.

        Works on any dataset: the count-vs-lift chart uses the most popular
        item (not a fixed name), and the thresholds can be lowered for small data.
        """
        top_item = analytics.item_popularity(1).iloc[0]["item_name"]
        paths = [
            self.top_items_chart(analytics.item_popularity(top_k)),
            self.monthly_activity_chart(analytics.activity_over_time("M")),
            self.basket_size_chart(analytics.basket_size_distribution()),
            self.count_vs_lift_chart(graph.recommend(top_item, 8, metric="count"), top_item),
        ]
        strong_pairs = graph.top_pairs(10, metric="lift", min_together=pairs_min_together)
        if strong_pairs:
            paths.append(self.top_pairs_chart(strong_pairs, min_together=pairs_min_together))
        else:
            logger.warning("No pairs bought together in %d+ baskets - pairs chart skipped",
                           pairs_min_together)
            
        # the largest strongly linked group that is still small enough to draw clearly
        groups = graph.item_groups_dfs(min_lift=min_lift, min_together=min_together, min_group_size=4)
        drawable = [g for g in groups if len(g) <= 12]
        if drawable:
            group = drawable[0]
            paths.append(self.cluster_network_chart(
                graph.strong_edges_within(group, min_lift, min_together),
                f"A cluster of {len(group)} strongly linked items (found by depth-first search)",
            ))
        else:
            logger.warning("No item group small enough to draw - network chart skipped")
        return paths