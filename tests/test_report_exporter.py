import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.exceptions import DataValidationError
from src.report_exporter import ReportExporter


class TestReportExporter(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.exporter = ReportExporter(Path(self._tmp.name) / "exports")
        self.table = pd.DataFrame({"item": ["bread", "milk"], "baskets": [3, 2]})

    def tearDown(self):
        self._tmp.cleanup()

    def test_csv_export_round_trip(self):
        path = self.exporter.export_csv(self.table, "top items")
        self.assertTrue(path.is_file())
        pd.testing.assert_frame_equal(pd.read_csv(path), self.table)

    def test_list_of_dicts_is_accepted(self):
        path = self.exporter.export_csv([{"item": "bread", "lift": 1.5}], "pairs")
        self.assertEqual(len(pd.read_csv(path)), 1)

    def test_unsafe_characters_removed_from_file_name(self):
        path = self.exporter.export_csv(self.table, "rolls/buns: top?")
        self.assertTrue(path.name.startswith("rolls_buns_top_"))

    def test_excel_export_has_every_sheet(self):
        path = self.exporter.export_excel(
            {"Top items": self.table, "A very long sheet name that Excel would reject": self.table},
            "report",
        )
        sheets = pd.read_excel(path, sheet_name=None)
        self.assertEqual(len(sheets), 2)
        self.assertTrue(all(len(name) <= 31 for name in sheets))

    def test_empty_exports_raise(self):
        with self.assertRaises(DataValidationError):
            self.exporter.export_csv(pd.DataFrame(), "empty")
        with self.assertRaises(DataValidationError):
            self.exporter.export_excel({}, "empty")

    def test_unsupported_type_raises(self):
        with self.assertRaises(DataValidationError):
            self.exporter.export_csv("not a table", "bad")


if __name__ == "__main__":
    unittest.main()
