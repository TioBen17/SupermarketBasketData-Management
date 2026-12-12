import logging
from collections import Counter
from itertools import combinations

import pandas as pd

from src.exceptions import DataValidationError, ItemNotFoundError

logger = logging.getLogger(__name__)


class BasketAnalytics:

    REQUIRED_COLUMNS = {"basket_id", "member_id", "purchase_date", "item_name", "quantity"}
    VALID_PERIODS = {"D": "day", "W": "week", "M": "month"}

    def __init__(self, basket_items_df):
        missing = self.REQUIRED_COLUMNS - set(basket_items_df.columns)
        if missing:
            raise DataValidationError(f"Analytics data is missing columns: {sorted(missing)}")
        if basket_items_df.empty:
            raise DataValidationError("No data to analyse (the filters may have removed every basket)")

        self._df = basket_items_df.copy()
        self._df["purchase_date"] = pd.to_datetime(self._df["purchase_date"])
        self._basket_contents = None   # built only when first needed (see _baskets)

    # ================================================================
    # Helpers
    # ================================================================
    @property
    def data(self):
        """A copy of the (possibly filtered) basket items, e.g. to build a graph from."""
        return self._df.copy()
    
    @property
    def total_baskets(self):
        return self._df["basket_id"].nunique()

    def _baskets(self):
        """Dict of {basket_id: sorted list of distinct items}. Built once, then reused."""
        if self._basket_contents is None:
            self._basket_contents = (
                self._df.groupby("basket_id")["item_name"].apply(lambda s: sorted(set(s))).to_dict()
            )
        return self._basket_contents

    @staticmethod
    def _normalise(item_name):
        return " ".join(str(item_name).lower().split())

    @staticmethod
    def _check_top_k(top_k):
        if not isinstance(top_k, int) or top_k < 1:
            raise DataValidationError(f"top_k must be a whole number of at least 1, got {top_k!r}")

    # ================================================================
    # Filtering
    # ================================================================

    def filter(self, start_date=None, end_date=None, member_id=None, item_name=None, min_size=None):
        """Return a new BasketAnalytics containing only the matching baskets.

        Every other method can then be run on the filtered data,
        e.g. analytics.filter(start_date="2015-01-01").item_popularity()
        """
        df = self._df
        if start_date is not None:
            df = df[df["purchase_date"] >= pd.to_datetime(start_date)]
        if end_date is not None:
            df = df[df["purchase_date"] <= pd.to_datetime(end_date)]
        if member_id is not None:
            df = df[df["member_id"] == int(member_id)]
        if item_name is not None:
            # keep WHOLE baskets that contain the item, not just that item's rows
            wanted = df.loc[df["item_name"] == self._normalise(item_name), "basket_id"]
            df = df[df["basket_id"].isin(wanted)]
        if min_size is not None:
            sizes = df.groupby("basket_id")["item_name"].transform("count")
            df = df[sizes >= int(min_size)]
        return BasketAnalytics(df)

    # ================================================================
    # Overview
    # ================================================================

    def overview(self):
        """Headline numbers for the (possibly filtered) data."""
        sizes = self._df.groupby("basket_id")["item_name"].count()
        return {
            "total_records": int(self._df["quantity"].sum()),
            "unique_members": int(self._df["member_id"].nunique()),
            "unique_items": int(self._df["item_name"].nunique()),
            "baskets": int(self.total_baskets),
            "avg_basket_size": round(float(sizes.mean()), 2),
            "max_basket_size": int(sizes.max()),
            "first_date": self._df["purchase_date"].min().date(),
            "last_date": self._df["purchase_date"].max().date(),
        }

    # ================================================================
    # Items
    # ================================================================

    def item_popularity(self, top_k=10, least=False):
        """Most (or least) popular items.

        baskets  = number of baskets containing the item
        support% = baskets / all baskets * 100  (used again for association rules)
        quantity = total units, counting repeated rows
        """
        self._check_top_k(top_k)
        stats = (
            self._df.groupby("item_name")
            .agg(baskets=("basket_id", "nunique"), quantity=("quantity", "sum"))
            .reset_index()
        )
        stats["support_pct"] = (stats["baskets"] / self.total_baskets * 100).round(2)
        # item_name as a tie-breaker so results are always in the same order
        stats = stats.sort_values(["baskets", "item_name"], ascending=[least, True])
        return stats.head(top_k).reset_index(drop=True)

    # ================================================================
    # Members
    # ================================================================

    def most_active_members(self, top_k=10):
        """Members with the most baskets (shopping trips)."""
        self._check_top_k(top_k)
        stats = (
            self._df.groupby("member_id")
            .agg(
                baskets=("basket_id", "nunique"),
                items_bought=("quantity", "sum"),
                distinct_items=("item_name", "nunique"),
            )
            .reset_index()
            .sort_values(["baskets", "items_bought", "member_id"], ascending=[False, False, True])
        )
        return stats.head(top_k).reset_index(drop=True)

    # ================================================================
    # Time
    # ================================================================

    def activity_over_time(self, period="M"):
        """Baskets, items and active members per day ('D'), week ('W') or month ('M')."""
        if period not in self.VALID_PERIODS:
            raise DataValidationError(f"period must be one of {list(self.VALID_PERIODS)}, got {period!r}")
        periods = self._df["purchase_date"].dt.to_period(period)
        stats = (
            self._df.assign(period=periods)
            .groupby("period")
            .agg(
                baskets=("basket_id", "nunique"),
                items=("quantity", "sum"),
                active_members=("member_id", "nunique"),
            )
            .reset_index()
        )
        stats["period"] = stats["period"].astype(str)
        return stats

    def activity_by_weekday(self):
        """Number of baskets on each day of the week."""
        baskets = self._df.drop_duplicates("basket_id")
        order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        counts = baskets["purchase_date"].dt.day_name().value_counts().reindex(order, fill_value=0)
        return counts.rename_axis("weekday").reset_index(name="baskets")

    # ================================================================
    # Baskets
    # ================================================================

    def basket_size_distribution(self):
        """How many baskets have 1, 2, 3, ... distinct items."""
        sizes = self._df.groupby("basket_id")["item_name"].count()
        dist = sizes.value_counts().sort_index().rename_axis("basket_size").reset_index(name="baskets")
        dist["percent"] = (dist["baskets"] / dist["baskets"].sum() * 100).round(2)
        return dist

    # ================================================================
    # Co-purchases (simple scanning versions)
    # These scan every basket on every call. Step 7 replaces them with a
    # co-occurrence graph and compares the speed of the two approaches.
    # ================================================================

    def common_pairs_scan(self, top_k=10):
        """Pairs of items most often bought in the same basket."""
        self._check_top_k(top_k)
        counter = Counter()
        for items in self._baskets().values():
            counter.update(combinations(items, 2))   # items are sorted, so (a, b) never also (b, a)
        rows = [
            {"item_a": a, "item_b": b, "baskets": n,
             "support_pct": round(n / self.total_baskets * 100, 2)}
            for (a, b), n in counter.most_common(top_k)
        ]
        return pd.DataFrame(rows, columns=["item_a", "item_b", "baskets", "support_pct"])

    def also_bought_scan(self, item_name, top_k=10):
        """'Customers who bought X also bought Y'.

        confidence% = of the baskets containing X, the percentage that also contain Y.
        """
        self._check_top_k(top_k)
        target = self._normalise(item_name)
        with_target = [items for items in self._baskets().values() if target in items]
        if not with_target:
            raise ItemNotFoundError(f"No baskets contain '{target}'")

        counter = Counter()
        for items in with_target:
            counter.update(i for i in items if i != target)
        rows = [
            {"item": other, "baskets_together": n,
             "confidence_pct": round(n / len(with_target) * 100, 2)}
            for other, n in counter.most_common(top_k)
        ]
        logger.info("also_bought_scan('%s'): %d baskets contain it", target, len(with_target))
        return pd.DataFrame(rows, columns=["item", "baskets_together", "confidence_pct"])