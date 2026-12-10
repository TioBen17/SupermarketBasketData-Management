import unittest

from src.basket_analytics import BasketAnalytics
from src.exceptions import DataValidationError, ItemNotFoundError
from tests.sample_data import basket_items_frame


class TestBasketAnalytics(unittest.TestCase):

    def setUp(self):
        self.analytics = BasketAnalytics(basket_items_frame())

    def test_overview(self):
        overview = self.analytics.overview()
        self.assertEqual(overview["total_records"], 12)
        self.assertEqual(overview["unique_members"], 3)
        self.assertEqual(overview["unique_items"], 6)
        self.assertEqual(overview["baskets"], 5)
        self.assertEqual(overview["avg_basket_size"], 2.2)   # (3+2+2+2+2) / 5
        self.assertEqual(overview["max_basket_size"], 3)

    def test_most_popular_items_counted_by_basket(self):
        top = self.analytics.item_popularity(2)
        # bread and whole milk are both in 3 baskets -> tie broken alphabetically
        self.assertEqual(list(top["item_name"]), ["bread", "whole milk"])
        self.assertEqual(list(top["baskets"]), [3, 3])
        self.assertEqual(top.loc[1, "quantity"], 4)          # milk has a duplicate row
        self.assertEqual(top.loc[0, "support_pct"], 60.0)    # 3 of 5 baskets

    def test_least_popular_items(self):
        least = self.analytics.item_popularity(3, least=True)
        self.assertEqual(list(least["item_name"]), ["beer", "crisps", "eggs"])

    def test_most_active_members(self):
        members = self.analytics.most_active_members(3)
        self.assertEqual(list(members["member_id"]), [1, 2, 3])
        self.assertEqual(members.loc[0, "items_bought"], 6)

    def test_monthly_activity(self):
        monthly = self.analytics.activity_over_time("M")
        self.assertEqual(list(monthly["period"]), ["2015-01", "2015-02"])
        self.assertEqual(list(monthly["baskets"]), [4, 1])

    def test_weekday_activity_covers_all_days(self):
        weekdays = self.analytics.activity_by_weekday()
        self.assertEqual(len(weekdays), 7)
        self.assertEqual(weekdays["baskets"].sum(), 5)

    def test_basket_size_distribution(self):
        dist = self.analytics.basket_size_distribution()
        self.assertEqual(dict(zip(dist["basket_size"], dist["baskets"])), {2: 4, 3: 1})
        self.assertEqual(dist["percent"].sum(), 100.0)

    def test_common_pairs(self):
        pairs = self.analytics.common_pairs_scan(2)
        top_two = {(a, b) for a, b in zip(pairs["item_a"], pairs["item_b"])}
        self.assertEqual(top_two, {("bread", "butter"), ("bread", "whole milk")})
        self.assertEqual(list(pairs["baskets"]), [2, 2])

    def test_also_bought(self):
        also = self.analytics.also_bought_scan("Whole Milk")
        self.assertEqual(also.loc[0, "item"], "bread")
        self.assertEqual(also.loc[0, "baskets_together"], 2)
        self.assertEqual(also.loc[0, "confidence_pct"], 66.67)   # 2 of the 3 milk baskets

    def test_also_bought_unknown_item_raises(self):
        with self.assertRaises(ItemNotFoundError):
            self.analytics.also_bought_scan("caviar")

    # ---- Filtering ----
    def test_filter_by_date(self):
        self.assertEqual(self.analytics.filter(start_date="2015-02-01").overview()["baskets"], 1)

    def test_filter_by_item_keeps_whole_baskets(self):
        filtered = self.analytics.filter(item_name="butter")
        self.assertEqual(filtered.overview()["baskets"], 2)
        self.assertEqual(filtered.overview()["unique_items"], 3)   # bread, butter, whole milk

    def test_filter_by_member_and_size(self):
        self.assertEqual(self.analytics.filter(member_id=1, min_size=3).overview()["baskets"], 1)

    def test_filter_does_not_change_original(self):
        self.analytics.filter(member_id=3)
        self.assertEqual(self.analytics.overview()["baskets"], 5)

    # ---- Errors ----
    def test_filter_removing_everything_raises(self):
        with self.assertRaises(DataValidationError):
            self.analytics.filter(start_date="2020-01-01")

    def test_missing_columns_raise(self):
        with self.assertRaises(DataValidationError):
            BasketAnalytics(basket_items_frame().drop(columns="quantity"))

    def test_invalid_top_k_and_period_raise(self):
        for bad_call in (lambda: self.analytics.item_popularity(0),
                         lambda: self.analytics.item_popularity("5"),
                         lambda: self.analytics.activity_over_time("Y")):
            with self.assertRaises(DataValidationError):
                bad_call()


if __name__ == "__main__":
    unittest.main()