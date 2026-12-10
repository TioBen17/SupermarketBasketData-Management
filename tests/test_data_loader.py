import tempfile
import unittest
from pathlib import Path

from src.data_loader import DataLoader
from src.exceptions import DataValidationError
from tests.sample_data import REQUIRED_COLUMNS

class TestDataLoader(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write_csv(self, text):
        path = self.tmp_dir / "data.csv"
        path.write_text(text, encoding="utf-8")
        return path

    def load(self, path):
        return DataLoader(path, REQUIRED_COLUMNS).load()

    # ---- Works correctly ----
    def test_valid_file_loads_all_rows_as_text(self):
        df = self.load(self.write_csv("Member_number,Date,itemDescription\n1808,21/07/2015,tropical fruit\n"))
        self.assertEqual(len(df), 1)
        self.assertEqual(df.loc[0, "Member_number"], "1808")   # text, not a number
        self.assertEqual(df.loc[0, "Date"], "21/07/2015")       # text, not a guessed date

    def test_spaces_around_column_names_are_removed(self):
        df = self.load(self.write_csv(" Member_number , Date ,itemDescription\n1,01/01/2015,milk\n"))
        self.assertEqual(list(df.columns), REQUIRED_COLUMNS)

    def test_extra_columns_are_allowed(self):
        df = self.load(self.write_csv("Member_number,Date,itemDescription,store\n1,01/01/2015,milk,A\n"))
        self.assertIn("store", df.columns)

    # ---- Fails correctly ----
    def test_missing_file_raises(self):
        with self.assertRaises(DataValidationError):
            self.load(self.tmp_dir / "missing.csv")

    def test_empty_file_raises(self):
        with self.assertRaises(DataValidationError):
            self.load(self.write_csv(""))

    def test_missing_column_raises_and_names_it(self):
        with self.assertRaises(DataValidationError) as ctx:
            self.load(self.write_csv("Member_number,Date\n1,01/01/2015\n"))
        self.assertIn("itemDescription", str(ctx.exception))

    # ---- Edge case ----
    def test_headers_but_no_rows_raises(self):
        with self.assertRaises(DataValidationError):
            self.load(self.write_csv("Member_number,Date,itemDescription\n"))


if __name__ == "__main__":
    unittest.main()