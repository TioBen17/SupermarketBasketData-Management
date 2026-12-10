"""Tests for the menu, by feeding it typed answers with unittest.mock.

patch("builtins.input") replaces the keyboard: each call to input()
returns the next answer from a list, so a whole session can be scripted.
patch("sys.stdout") captures what the menu prints so it can be checked.
"""

import io
import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.activity_logger import ActivityLogger
from src.config import AppConfig
from src.database_manager import DatabaseManager
from src.user_interface import UserInterface
from tests.sample_data import RAW_ROWS


class TestUserInterface(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)

        # a small raw CSV and a config file pointing at the temporary folder
        (root / "data" / "raw").mkdir(parents=True)
        csv_lines = ["Member_number,Date,itemDescription"] + [",".join(row) for row in RAW_ROWS]
        (root / "data" / "raw" / "sample.csv").write_text("\n".join(csv_lines), encoding="utf-8")
        (root / "config.ini").write_text(
            "[paths]\nraw_data = data/raw/sample.csv\ndatabase = data/test.db\n"
            "output_dir = outputs\nlog_file = outputs/logs/test.log\n"
            "[data]\ndate_format = %d/%m/%Y\nrequired_columns = Member_number, Date, itemDescription\n"
            "[analytics]\ntop_k = 5\n[logging]\nlevel = INFO\n",
            encoding="utf-8",
        )
        self.config = AppConfig(root / "config.ini")
        self.activity = ActivityLogger(self.config.log_file)

    def tearDown(self):
        for handler in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(handler)
            handler.close()
        self._tmp.cleanup()

    def run_session(self, *answers):
        """Run the menu with the given answers typed in, then exit. Returns the printed text."""
        with patch("builtins.input", side_effect=list(answers) + ["0"] * 5), \
             patch("sys.stdout", new_callable=io.StringIO) as output:
            UserInterface(self.config, self.activity).run()
        return output.getvalue()

    def basket_count(self):
        return DatabaseManager(self.config.database_path).table_counts()["baskets"]

    # ---- Start-up ----
    def test_database_is_built_automatically_on_first_run(self):
        output = self.run_session()
        self.assertIn("Cleaning report", output)
        self.assertEqual(self.basket_count(), 5)

    # ---- Read ----
    def test_summary(self):
        self.assertIn("baskets         : 5", self.run_session("2"))

    def test_search_by_member(self):
        # member 1, skip the other 5 filters, default limit
        output = self.run_session("3", "1", "", "", "", "", "", "")
        self.assertIn("2 basket(s) found", output)

    def test_view_basket(self):
        self.assertIn("whole milk x2", self.run_session("4", "1_20150102"))

    # ---- Errors are shown, not crashed on ----
    def test_bad_input_shows_message_and_carries_on(self):
        output = self.run_session("4", "nope", "x", "2")
        self.assertIn("! Basket 'nope' does not exist", output)
        self.assertIn("Please enter a number from the menu", output)
        self.assertIn("baskets         : 5", output)   # still working afterwards

    # ---- Create / delete ----
    def test_add_then_delete_basket(self):
        output = self.run_session(
            "5", "1", "1", "2015-03-01", "eggs", "2", "",     # add basket with 2 eggs
            "5", "1_20150301", "YES",                         # delete it
        )
        self.assertIn("Created basket 1_20150301", output)
        self.assertIn("Deleted", output)
        self.assertEqual(self.basket_count(), 5)

    def test_delete_needs_yes(self):
        output = self.run_session("5", "5", "1_20150101", "no")
        self.assertIn("Cancelled", output)
        self.assertEqual(self.basket_count(), 5)

    def test_analytics_refresh_after_change(self):
        # summary (cached), add a basket, summary again -> must show 6
        output = self.run_session("2", "5", "1", "1", "2015-03-01", "eggs", "1", "", "0", "2")
        self.assertIn("baskets         : 6", output)

    # ---- Graph and export ----
    def test_recommendation(self):
        self.assertIn("bread", self.run_session("7", "1", "whole milk"))

    def test_excel_export(self):
        self.run_session("9", "2")
        exports = list((self.config.output_dir / "exports").glob("*.xlsx"))
        self.assertEqual(len(exports), 1)


if __name__ == "__main__":
    unittest.main()
