import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.basket_repository import BasketRepository
from src.database_manager import DatabaseManager
from src.exceptions import (
    BasketNotFoundError,
    DatabaseError,
    DataValidationError,
    ItemNotFoundError,
    MemberNotFoundError,
)
from tests.sample_data import clean_dataframe


class RepositoryTestCase(unittest.TestCase):
    """Builds a fresh database from the sample data before every test."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(Path(self._tmp.name) / "test.db")
        self.db.load_clean_data(clean_dataframe())
        self.repo = BasketRepository(self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def ids(self, rows):
        return [row["basket_id"] for row in rows]


class TestDatabaseManager(RepositoryTestCase):

    def test_table_counts(self):
        self.assertEqual(self.db.table_counts(),
                         {"members": 3, "items": 6, "baskets": 5, "basket_items": 11})

    def test_reloading_replaces_data(self):
        self.db.load_clean_data(clean_dataframe())   # load twice
        self.assertEqual(self.db.table_counts()["baskets"], 5)

    def test_foreign_keys_are_enforced(self):
        with self.assertRaises(DatabaseError):
            with self.db.connect() as conn:
                conn.execute("INSERT INTO basket_items VALUES ('no_such_basket', 1, 1)")

    def test_failed_transaction_is_rolled_back(self):
        with self.assertRaises(DatabaseError):
            with self.db.connect() as conn:
                conn.execute("INSERT INTO members (member_id) VALUES (99)")
                conn.execute("INSERT INTO members (member_id) VALUES (99)")   # duplicate -> error
        self.assertEqual(self.db.table_counts()["members"], 3)   # first insert undone too

    def test_connection_is_closed_after_use(self):
        with self.db.connect() as conn:
            pass
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")


class TestSearch(RepositoryTestCase):

    def test_no_filters_returns_all_baskets(self):
        self.assertEqual(len(self.repo.search_baskets()), 5)

    def test_filter_by_member(self):
        self.assertEqual(self.ids(self.repo.search_baskets(member_id=1)), ["1_20150101", "1_20150102"])

    def test_filter_by_item_keeps_whole_basket(self):
        rows = self.repo.search_baskets(item_name="BUTTER")      # any capitalisation
        self.assertEqual(self.ids(rows), ["1_20150101", "2_20150105"])
        self.assertEqual(rows[0]["basket_size"], 3)               # all 3 items, not just butter

    def test_filter_by_date_range_is_inclusive(self):
        rows = self.repo.search_baskets(start_date="2015-01-02", end_date="2015-01-05")
        self.assertEqual(self.ids(rows), ["1_20150102", "2_20150105"])

    def test_filter_by_basket_size(self):
        self.assertEqual(self.ids(self.repo.search_baskets(min_size=3)), ["1_20150101"])
        self.assertEqual(len(self.repo.search_baskets(max_size=2)), 4)

    def test_combined_filters(self):
        rows = self.repo.search_baskets(member_id=1, item_name="bread", start_date="2015-01-02")
        self.assertEqual(self.ids(rows), ["1_20150102"])

    def test_limit(self):
        self.assertEqual(len(self.repo.search_baskets(limit=2)), 2)

    def test_quantity_is_totalled(self):
        row = self.repo.search_baskets(member_id=1, start_date="2015-01-02")[0]
        self.assertEqual(row["total_quantity"], 3)   # milk x2 + bread x1

    def test_bad_date_format_raises(self):
        with self.assertRaises(DataValidationError):
            self.repo.search_baskets(start_date="01/01/2015")

    def test_start_after_end_raises(self):
        with self.assertRaises(DataValidationError):
            self.repo.search_baskets(start_date="2015-02-01", end_date="2015-01-01")

    def test_invalid_member_raises(self):
        for bad in ("abc", 0, -1):
            with self.subTest(member=bad), self.assertRaises(DataValidationError):
                self.repo.search_baskets(member_id=bad)

    def test_sql_injection_is_harmless(self):
        rows = self.repo.search_baskets(item_name="bread'; DROP TABLE baskets; --")
        self.assertEqual(rows, [])
        self.assertEqual(self.db.table_counts()["baskets"], 5)   # table still there


class TestRead(RepositoryTestCase):

    def test_get_basket(self):
        basket = self.repo.get_basket("1_20150102")
        self.assertEqual(basket["member_id"], 1)
        self.assertEqual(basket["items"], {"bread": 1, "whole milk": 2})

    def test_get_missing_basket_raises(self):
        with self.assertRaises(BasketNotFoundError):
            self.repo.get_basket("nope")

    def test_member_summary(self):
        summary = self.repo.get_member_summary(1)
        self.assertEqual(summary["baskets"], 2)
        self.assertEqual(summary["items_bought"], 6)
        self.assertEqual(summary["first_visit"], "2015-01-01")

    def test_missing_member_raises(self):
        with self.assertRaises(MemberNotFoundError):
            self.repo.get_member_summary(999)

    def test_summary_counts(self):
        counts = self.repo.summary_counts()
        self.assertEqual(counts["total_records"], 12)
        self.assertEqual(counts["baskets"], 5)

    def test_items_frame_has_expected_columns(self):
        df = self.repo.get_basket_items_frame()
        self.assertEqual(list(df.columns), ["basket_id", "member_id", "purchase_date", "item_name", "quantity"])
        self.assertEqual(len(df), 11)


class TestCreateUpdateDelete(RepositoryTestCase):

    def test_add_basket(self):
        basket_id = self.repo.add_basket(1, "2015-03-01", {"Eggs": 2, "beer": 1})
        self.assertEqual(basket_id, "1_20150301")
        self.assertEqual(self.repo.get_basket(basket_id)["items"], {"beer": 1, "eggs": 2})

    def test_add_basket_for_new_member_creates_member(self):
        self.repo.add_basket(50, "2015-03-01", {"eggs": 1})
        self.assertEqual(self.repo.get_member_summary(50)["baskets"], 1)

    def test_add_basket_rejects_bad_input(self):
        cases = {
            "duplicate basket": (1, "2015-01-01", {"eggs": 1}),
            "no items": (1, "2015-03-01", {}),
            "zero quantity": (1, "2015-03-01", {"eggs": 0}),
            "bad date": (1, "2015-13-01", {"eggs": 1}),
        }
        for label, args in cases.items():
            with self.subTest(label), self.assertRaises(DataValidationError):
                self.repo.add_basket(*args)

    def test_add_basket_with_unknown_item_saves_nothing(self):
        with self.assertRaises(ItemNotFoundError):
            self.repo.add_basket(1, "2015-03-01", {"eggs": 1, "caviar": 1})
        self.assertEqual(self.db.table_counts()["baskets"], 5)

    def test_adding_existing_item_increases_quantity(self):
        self.repo.add_item_to_basket("1_20150101", "bread", 2)
        self.assertEqual(self.repo.get_basket("1_20150101")["items"]["bread"], 3)

    def test_update_quantity(self):
        self.repo.update_quantity("1_20150101", "butter", 5)
        self.assertEqual(self.repo.get_basket("1_20150101")["items"]["butter"], 5)

    def test_update_item_not_in_basket_raises(self):
        with self.assertRaises(ItemNotFoundError):
            self.repo.update_quantity("1_20150101", "beer", 2)

    def test_remove_item(self):
        self.repo.remove_item_from_basket("1_20150101", "butter")
        self.assertNotIn("butter", self.repo.get_basket("1_20150101")["items"])

    def test_removing_last_item_deletes_basket(self):
        self.repo.remove_item_from_basket("3_20150210", "beer")
        self.repo.remove_item_from_basket("3_20150210", "crisps")
        with self.assertRaises(BasketNotFoundError):
            self.repo.get_basket("3_20150210")

    def test_delete_basket_cascades_to_items(self):
        self.repo.delete_basket("1_20150101")
        self.assertEqual(self.db.table_counts()["basket_items"], 8)   # 11 - 3

    def test_delete_missing_basket_raises(self):
        with self.assertRaises(BasketNotFoundError):
            self.repo.delete_basket("nope")

    def test_add_and_rename_item(self):
        self.repo.add_item("Cheese")
        self.repo.rename_item("cheese", "cheddar")
        self.assertIn("cheddar", self.repo.list_items())
        self.assertNotIn("cheese", self.repo.list_items())

    def test_rename_updates_every_basket(self):
        self.repo.rename_item("bread", "white bread")
        self.assertEqual(len(self.repo.search_baskets(item_name="white bread")), 3)

    def test_add_duplicate_item_raises(self):
        with self.assertRaises(DataValidationError):
            self.repo.add_item("BREAD")

    def test_rename_to_existing_name_raises(self):
        with self.assertRaises(DataValidationError):
            self.repo.rename_item("bread", "butter")


if __name__ == "__main__":
    unittest.main()