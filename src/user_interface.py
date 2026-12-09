"""Command-line menu that lets a user run every part of the system."""

import logging
from datetime import datetime

import pandas as pd

from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.cooccurrence_graph import CoOccurrenceGraph
from src.data_cleaner import DataCleaner
from src.data_loader import DataLoader
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError, DataValidationError
from src.report_exporter import ReportExporter
from src.visualisation_service import VisualisationService

logger = logging.getLogger(__name__)

LINE = "-" * 60


class UserInterface:
    """Text menu. Holds no business logic: it asks for input, calls the
    other classes, and shows their results.

    Analytics and the graph are built on first use and kept (cached).
    After any change to the data (CRUD or reload) the cache is cleared,
    so results are never out of date.
    """

    def __init__(self, config, activity_logger):
        self._config = config
        self._activity = activity_logger
        self._db = DatabaseManager(config.database_path)
        self._repo = BasketRepository(self._db)
        self._exporter = ReportExporter(config.output_dir / "exports")
        self._charts = VisualisationService(config.output_dir / "charts")
        self._analytics = None
        self._graph = None
        self._last_results = None   # most recent table shown, for export

    # ================================================================
    # Main loop
    # ================================================================

    def run(self):
        print("\n" + "=" * 60)
        print("  SUPERMARKET BASKET DATA MANAGEMENT & ANALYTICS SYSTEM")
        print("=" * 60)

        if not self._config.database_path.is_file():
            print("\nNo database found. Building it from the raw CSV first...")
            self._safe_run(self.load_data)

        menu = {
            "1": ("Load / rebuild database from CSV", self.load_data),
            "2": ("Summary statistics", self.show_summary),
            "3": ("Search baskets (filters)", self.search_baskets),
            "4": ("View one basket", self.view_basket),
            "5": ("Manage baskets (add / update / delete)", self.manage_menu),
            "6": ("Analytics", self.analytics_menu),
            "7": ("Recommendations & item graph", self.graph_menu),
            "8": ("Create charts", self.create_charts),
            "9": ("Export results (CSV / Excel)", self.export_menu),
            "0": ("Exit", None),
        }

        while True:
            print(f"\n{LINE}\nMAIN MENU\n{LINE}")
            for key, (label, _) in menu.items():
                print(f"  {key}. {label}")
            choice = self._ask("Choose an option")
            if choice is None or choice == "0":
                self._activity.log_action("exit")
                print("Goodbye.")
                return
            if choice not in menu:
                print("Please enter a number from the menu.")
                continue
            label, action = menu[choice]
            self._activity.log_action("menu", option=label)
            self._safe_run(action)

    def _safe_run(self, action):
        """Run a menu action; show errors to the user instead of crashing."""
        try:
            action()
        except BasketSystemError as exc:
            # expected problems (bad input, not found, ...) - explain and carry on
            print(f"\n  ! {exc}")
            # INFO, not WARNING: the user has already seen the message, so only log it to the file
            logger.info("Handled %s: %s", type(exc).__name__, exc)
        except Exception as exc:  # noqa: BLE001 - last-resort safety net for the menu
            print("\n  ! Something unexpected went wrong. Details were written to the log file:")
            print(f"    {self._activity.log_file}")
            self._activity.log_error("Unexpected error", exc)

    # ================================================================
    # Input helpers
    # ================================================================

    @staticmethod
    def _ask(prompt, optional=False):
        """Read a line of input. Returns None if left blank (optional) or on Ctrl+D/Ctrl+Z."""
        suffix = " (or press Enter to skip)" if optional else ""
        try:
            value = input(f"{prompt}{suffix}: ").strip()
        except EOFError:
            return None
        return value or None

    def _ask_int(self, prompt, optional=False, default=None):
        while True:
            value = self._ask(prompt + (f" [{default}]" if default is not None else ""), optional)
            if value is None:
                if default is not None:
                    return default
                if optional:
                    return None
                raise DataValidationError("No value entered")
            try:
                return int(value)
            except ValueError:
                print("  Please enter a whole number.")

    def _ask_required(self, prompt):
        value = self._ask(prompt)
        if value is None:
            raise DataValidationError(f"{prompt} is required")
        return value

    def _show(self, data, title=None):
        """Print a DataFrame or list of dicts as a table, and remember it for export."""
        df = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
        if title:
            print(f"\n{title}")
        if df.empty:
            print("  (no results)")
            return
        with pd.option_context("display.max_colwidth", 70, "display.width", 200):
            print(df.to_string(index=False))
        self._last_results = (title or "results", df)

    # ================================================================
    # Cached analytics and graph
    # ================================================================

    def _get_analytics(self):
        if self._analytics is None:
            self._analytics = BasketAnalytics(self._repo.get_basket_items_frame())
        return self._analytics

    def _get_graph(self):
        if self._graph is None:
            self._graph = CoOccurrenceGraph.from_dataframe(self._repo.get_basket_items_frame())
        return self._graph

    def _data_changed(self):
        """Clear cached results after the data changes."""
        self._analytics = None
        self._graph = None

    # ================================================================
    # 1. Load data
    # ================================================================

    def load_data(self):
        config = self._config
        raw_df = DataLoader(config.raw_data_path, config.required_columns).load()
        cleaner = DataCleaner(config.date_format)
        clean_df = cleaner.clean(raw_df)
        self._db.load_clean_data(clean_df)

        processed = config.raw_data_path.parent.parent / "processed" / "cleaned_basket_data.csv"
        processed.parent.mkdir(parents=True, exist_ok=True)
        clean_df.to_csv(processed, index=False)

        self._data_changed()
        self._activity.log_action("load_data", rows=len(clean_df))
        print(f"\n{cleaner.report}\n\nDatabase built at {config.database_path}")

    # ================================================================
    # 2. Summary
    # ================================================================

    def show_summary(self):
        overview = self._get_analytics().overview()
        print(f"\n{LINE}\nSUMMARY\n{LINE}")
        for key, value in overview.items():
            print(f"  {key.replace('_', ' '):<16}: {value}")

    # ================================================================
    # 3-4. Search and view
    # ================================================================

    def search_baskets(self):
        print("\nEnter any filters. Leave a filter blank to ignore it.")
        filters = {
            "member_id": self._ask("Member number", optional=True),
            "item_name": self._ask("Contains item", optional=True),
            "start_date": self._ask("From date (YYYY-MM-DD)", optional=True),
            "end_date": self._ask("To date (YYYY-MM-DD)", optional=True),
            "min_size": self._ask("Minimum items in basket", optional=True),
            "max_size": self._ask("Maximum items in basket", optional=True),
        }
        filters = {k: v for k, v in filters.items() if v is not None}
        limit = self._ask_int("Maximum results", default=20)
        rows = self._repo.search_baskets(**filters, limit=limit)
        self._activity.log_action("search", **filters, results=len(rows))
        self._show(rows, f"{len(rows)} basket(s) found")

    def view_basket(self):
        basket_id = self._ask_required("Basket ID (e.g. 1000_20150315)")
        basket = self._repo.get_basket(basket_id)
        print(f"\nBasket {basket['basket_id']}  |  member {basket['member_id']}  |  {basket['purchase_date']}")
        for item, qty in basket["items"].items():
            print(f"  - {item} x{qty}")

    # ================================================================
    # 5. CRUD
    # ================================================================

    def manage_menu(self):
        actions = {
            "1": ("Add a new basket", self._add_basket),
            "2": ("Add an item to a basket", self._add_item_to_basket),
            "3": ("Change an item's quantity", self._update_quantity),
            "4": ("Remove an item from a basket", self._remove_item),
            "5": ("Delete a basket", self._delete_basket),
            "6": ("Add a new product to the catalogue", self._add_catalogue_item),
            "7": ("Rename a product", self._rename_item),
        }
        self._submenu("MANAGE BASKETS", actions)

    def _add_basket(self):
        # check member and date BEFORE asking for items, so a typo is caught straight away
        member = self._ask_int("Member number")
        date = self._ask_required("Date (YYYY-MM-DD)")
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError as exc:
            raise DataValidationError(f"Date must be in YYYY-MM-DD format, got {date!r}") from exc
        print("Enter items one at a time. Leave the item name blank when finished.")
        items = {}
        while True:
            name = self._ask("Item name", optional=True)
            if name is None:
                break
            items[name] = self._ask_int("Quantity", default=1)
        basket_id = self._repo.add_basket(member, date, items)
        self._data_changed()
        self._activity.log_action("add_basket", basket_id=basket_id, items=len(items))
        print(f"  Created basket {basket_id}")

    def _add_item_to_basket(self):
        basket_id = self._ask_required("Basket ID")
        item = self._ask_required("Item name")
        qty = self._ask_int("Quantity", default=1)
        self._repo.add_item_to_basket(basket_id, item, qty)
        self._data_changed()
        self._activity.log_action("add_item_to_basket", basket_id=basket_id, item=item, quantity=qty)
        print("  Done.")

    def _update_quantity(self):
        basket_id = self._ask_required("Basket ID")
        item = self._ask_required("Item name")
        qty = self._ask_int("New quantity")
        self._repo.update_quantity(basket_id, item, qty)
        self._data_changed()
        self._activity.log_action("update_quantity", basket_id=basket_id, item=item, quantity=qty)
        print("  Done.")

    def _remove_item(self):
        basket_id = self._ask_required("Basket ID")
        item = self._ask_required("Item name")
        self._repo.remove_item_from_basket(basket_id, item)
        self._data_changed()
        self._activity.log_action("remove_item", basket_id=basket_id, item=item)
        print("  Done.")

    def _delete_basket(self):
        basket_id = self._ask_required("Basket ID")
        if (self._ask(f"Type YES to permanently delete {basket_id}") or "").upper() != "YES":
            print("  Cancelled.")
            return
        self._repo.delete_basket(basket_id)
        self._data_changed()
        self._activity.log_action("delete_basket", basket_id=basket_id)
        print("  Deleted.")

    def _add_catalogue_item(self):
        name = self._repo.add_item(self._ask_required("New product name"))
        self._activity.log_action("add_item", item=name)
        print(f"  Added '{name}'.")

    def _rename_item(self):
        old = self._ask_required("Current name")
        new = self._ask_required("New name")
        self._repo.rename_item(old, new)
        self._data_changed()
        self._activity.log_action("rename_item", old=old, new=new)
        print("  Renamed.")

    # ================================================================
    # 6. Analytics
    # ================================================================

    def analytics_menu(self):
        k = self._config.top_k
        a = self._get_analytics
        actions = {
            "1": (f"Top {k} most popular items", lambda: self._show(a().item_popularity(k), f"Top {k} items")),
            "2": (f"{k} least popular items",
                  lambda: self._show(a().item_popularity(k, least=True), f"{k} least popular items")),
            "3": (f"Top {k} most active members", lambda: self._show(a().most_active_members(k), "Most active members")),
            "4": ("Activity per month", lambda: self._show(a().activity_over_time("M"), "Activity per month")),
            "5": ("Activity by weekday", lambda: self._show(a().activity_by_weekday(), "Baskets by weekday")),
            "6": ("Basket size distribution", lambda: self._show(a().basket_size_distribution(), "Basket sizes")),
            "7": (f"Top {k} item pairs", lambda: self._show(self._get_graph().top_pairs(k), "Most common pairs")),
            "8": ("Analyse a date range only", self._filtered_analytics),
        }
        self._submenu("ANALYTICS", actions)

    def _filtered_analytics(self):
        start = self._ask("From date (YYYY-MM-DD)", optional=True)
        end = self._ask("To date (YYYY-MM-DD)", optional=True)
        filtered = self._get_analytics().filter(start_date=start, end_date=end)
        overview = filtered.overview()
        print(f"\n  {overview['baskets']} baskets from {overview['first_date']} to {overview['last_date']}")
        self._show(filtered.item_popularity(self._config.top_k), "Top items in this period")

    # ================================================================
    # 7. Graph
    # ================================================================

    def graph_menu(self):
        actions = {
            "1": ("Customers who bought X also bought... (by count)", lambda: self._recommend("count")),
            "2": ("Strongest associations for an item (by lift)", lambda: self._recommend("lift")),
            "3": ("Related items within 2 links (BFS)", self._related_items),
            "4": ("Shortest link between two items (BFS)", self._shortest_path),
            "5": ("Groups of strongly linked items (DFS)", self._item_groups),
            "6": ("Graph statistics", self._graph_stats),
        }
        self._submenu("RECOMMENDATIONS & ITEM GRAPH", actions)

    def _recommend(self, metric):
        item = self._ask_required("Item name")
        min_together = 10 if metric == "lift" else 1
        rows = self._get_graph().recommend(item, self._config.top_k, metric=metric, min_together=min_together)
        self._activity.log_action("recommend", item=item, metric=metric)
        self._show(rows, f"Bought with '{item}' (ranked by {metric})")

    def _related_items(self):
        item = self._ask_required("Item name")
        related = self._get_graph().related_items_bfs(item, max_depth=2)
        self._show([{"item": i, "links_away": d} for i, d in related.items()], f"Items related to '{item}'")

    def _shortest_path(self):
        start = self._ask_required("From item")
        goal = self._ask_required("To item")
        path = self._get_graph().shortest_path_bfs(start, goal)
        print("\n  " + (" -> ".join(path) if path else "No path of strong links between these items."))

    def _item_groups(self):
        groups = self._get_graph().item_groups_dfs(min_lift=1.3, min_together=10)
        rows = [{"group": i, "size": len(g), "items": ", ".join(g)} for i, g in enumerate(groups, 1)]
        self._show(rows, "Groups of strongly linked items (lift >= 1.3, 10+ baskets together)")

    def _graph_stats(self):
        g = self._get_graph()
        print(f"\n  Items (nodes): {g.node_count}\n  Pairs (edges): {g.edge_count}\n  Density: {g.density():.1%}")
        self._show(g.most_connected(self._config.top_k), "Most connected items")

    # ================================================================
    # 8. Charts
    # ================================================================

    def create_charts(self):
        paths = self._charts.create_all_charts(self._get_analytics(), self._get_graph(), self._config.top_k)
        self._activity.log_action("create_charts", count=len(paths))
        print(f"\n  {len(paths)} charts saved:")
        for path in paths:
            print(f"    {path}")

    # ================================================================
    # 9. Export
    # ================================================================

    def export_menu(self):
        actions = {
            "1": ("Export the last table shown (CSV)", self._export_last),
            "2": ("Export a full analytics report (Excel)", self._export_report),
            "3": ("Export the cleaned dataset (CSV)", self._export_dataset),
        }
        self._submenu("EXPORT", actions)

    def _export_last(self):
        if self._last_results is None:
            raise DataValidationError("No results to export yet - run a search or analysis first")
        title, df = self._last_results
        path = self._exporter.export_csv(df, title)
        self._activity.log_action("export_csv", file=path.name)
        print(f"  Saved {path}")

    def _export_report(self):
        a, g, k = self._get_analytics(), self._get_graph(), self._config.top_k
        overview = pd.DataFrame(list(a.overview().items()), columns=["measure", "value"])
        sheets = {
            "Overview": overview,
            "Top items": a.item_popularity(k),
            "Least popular items": a.item_popularity(k, least=True),
            "Active members": a.most_active_members(k),
            "Monthly activity": a.activity_over_time("M"),
            "Weekday activity": a.activity_by_weekday(),
            "Basket sizes": a.basket_size_distribution(),
            "Top pairs (count)": g.top_pairs(k),
            "Top pairs (lift)": g.top_pairs(k, metric="lift", min_together=15),
        }
        path = self._exporter.export_excel(sheets, "basket_analytics_report")
        self._activity.log_action("export_excel", file=path.name)
        print(f"  Saved {path}")

    def _export_dataset(self):
        path = self._exporter.export_csv(self._repo.get_basket_items_frame(), "cleaned_basket_data")
        self._activity.log_action("export_dataset", file=path.name)
        print(f"  Saved {path}")

    # ================================================================
    # Shared sub-menu loop
    # ================================================================

    def _submenu(self, title, actions):
        while True:
            print(f"\n{LINE}\n{title}\n{LINE}")
            for key, (label, _) in actions.items():
                print(f"  {key}. {label}")
            print("  0. Back")
            choice = self._ask("Choose an option")
            if choice is None or choice == "0":
                return
            if choice not in actions:
                print("Please enter a number from the menu.")
                continue
            label, action = actions[choice]
            self._activity.log_action("submenu", menu=title, option=label)
            self._safe_run(action)