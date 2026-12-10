import unittest

import pandas as pd

from src.data_cleaner import DataCleaner
from src.exceptions import DataValidationError
from tests.sample_data import DATE_FORMAT, RAW_ROWS, clean_dataframe, raw_dataframe


class TestDataCleaner(unittest.TestCase):

    def setUp(self):
        self.cleaner = DataCleaner(DATE_FORMAT)
        self.clean = self.cleaner.clean(raw_dataframe())

    # ---- Item names ----
    def test_item_names_are_standardised(self):
        names = set(self.clean["item_name"])
        self.assertEqual(names, {"whole milk", "bread", "butter", "eggs", "beer", "crisps"})

    def test_known_abbreviations_are_expanded(self):
        df = self.cleaner.clean(raw_dataframe([("1", "01/01/2015", "artif. sweetener"),
                                               ("1", "01/01/2015", "Misc. Beverages")]))
        self.assertEqual(set(df["item_name"]), {"artificial sweetener", "miscellaneous beverages"})

    # ---- Dates ----
    def test_dates_are_read_day_first(self):
        # 05/01/2015 must be 5 January, not 1 May
        row = self.clean[self.clean["basket_id"] == "2_20150105"].iloc[0]
        self.assertEqual(row["purchase_date"], pd.Timestamp(2015, 1, 5))

    def test_invalid_dates_are_removed_and_counted(self):
        rows = RAW_ROWS + [("4", "31/02/2015", "milk"), ("4", "2015-01-01", "milk")]
        self.cleaner.clean(raw_dataframe(rows))
        self.assertEqual(self.cleaner.report.invalid_dates_removed, 2)

    # ---- Member numbers and missing values ----
    def test_invalid_member_numbers_are_removed(self):
        rows = RAW_ROWS + [("abc", "01/01/2015", "milk"), ("-5", "01/01/2015", "milk"),
                           ("2.5", "01/01/2015", "milk")]
        self.cleaner.clean(raw_dataframe(rows))
        self.assertEqual(self.cleaner.report.invalid_members_removed, 3)

    def test_blank_cells_are_removed(self):
        rows = RAW_ROWS + [("4", "", "milk"), ("4", "01/01/2015", "   ")]
        self.cleaner.clean(raw_dataframe(rows))
        self.assertEqual(self.cleaner.report.missing_values_removed, 2)

    # ---- Duplicates ----
    def test_duplicates_become_quantity(self):
        milk = self.clean[(self.clean["basket_id"] == "1_20150102") & (self.clean["item_name"] == "whole milk")]
        self.assertEqual(len(milk), 1)
        self.assertEqual(milk.iloc[0]["quantity"], 2)
        self.assertEqual(self.cleaner.report.duplicate_rows_merged, 1)

    def test_no_purchases_are_lost(self):
        # every raw row is still counted once in the quantities
        self.assertEqual(self.clean["quantity"].sum(), len(RAW_ROWS))

    def test_names_standardised_before_duplicates_merged(self):
        # 'Whole Milk' and 'whole milk' in the same basket must merge into one row
        df = self.cleaner.clean(raw_dataframe([("1", "01/01/2015", "Whole Milk"),
                                               ("1", "01/01/2015", "whole milk")]))
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["quantity"], 2)

    # ---- Baskets ----
    def test_basket_id_is_member_and_date(self):
        self.assertEqual(sorted(self.clean["basket_id"].unique()),
                         ["1_20150101", "1_20150102", "2_20150101", "2_20150105", "3_20150210"])

    def test_report_counts(self):
        report = self.cleaner.report
        self.assertEqual(report.rows_in, 12)
        self.assertEqual(report.rows_out, 11)
        self.assertEqual(report.baskets, 5)
        self.assertIn("Rows loaded", str(report))

    def test_group_into_baskets(self):
        baskets = DataCleaner.group_into_baskets(clean_dataframe())
        first = baskets[baskets["basket_id"] == "1_20150101"].iloc[0]
        self.assertEqual(sorted(first["items"]), ["bread", "butter", "whole milk"])
        self.assertEqual(first["basket_size"], 3)

    # ---- Edge case ----
    def test_all_rows_invalid_raises(self):
        with self.assertRaises(DataValidationError):
            self.cleaner.clean(raw_dataframe([("abc", "not a date", "milk")]))


if __name__ == "__main__":
    unittest.main()