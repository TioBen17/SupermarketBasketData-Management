"""Unit tests for AppConfig."""

import logging
import tempfile
import unittest
from pathlib import Path

from src.config import AppConfig
from src.exceptions import ConfigError

VALID_CONFIG = """
[paths]
raw_data = data/raw/test.csv
database = data/test.db
output_dir = outputs
log_file = outputs/logs/test.log

[data]
date_format = %d/%m/%Y
required_columns = Member_number, Date, itemDescription

[analytics]
top_k = 10

[logging]
level = INFO
"""


class TestAppConfig(unittest.TestCase):

    def setUp(self):
        # Each test gets its own temporary folder, deleted afterwards
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write_config(self, text):
        path = self.tmp_dir / "config.ini"
        path.write_text(text, encoding="utf-8")
        return path

    # ---- Works correctly ----
    def test_valid_config_loads(self):
        config = AppConfig(self.write_config(VALID_CONFIG))
        self.assertEqual(config.top_k, 10)
        self.assertEqual(config.date_format, "%d/%m/%Y")
        self.assertEqual(config.log_level, logging.INFO)

    def test_required_columns_are_split_and_trimmed(self):
        config = AppConfig(self.write_config(VALID_CONFIG))
        self.assertEqual(config.required_columns, ["Member_number", "Date", "itemDescription"])

    def test_paths_are_relative_to_config_file(self):
        config = AppConfig(self.write_config(VALID_CONFIG))
        expected = (self.tmp_dir / "data/raw/test.csv").resolve()
        self.assertEqual(config.raw_data_path, expected)

    def test_log_level_is_case_insensitive(self):
        config = AppConfig(self.write_config(VALID_CONFIG.replace("level = INFO", "level = debug")))
        self.assertEqual(config.log_level, logging.DEBUG)

    # ---- Fails correctly ----
    def test_missing_file_raises(self):
        with self.assertRaises(ConfigError):
            AppConfig(self.tmp_dir / "does_not_exist.ini")

    def test_missing_section_raises(self):
        text = VALID_CONFIG.replace("[analytics]\ntop_k = 10\n", "")
        with self.assertRaises(ConfigError):
            AppConfig(self.write_config(text))

    def test_empty_setting_raises(self):
        text = VALID_CONFIG.replace("database = data/test.db", "database =")
        with self.assertRaises(ConfigError):
            AppConfig(self.write_config(text))

    def test_non_numeric_top_k_raises(self):
        text = VALID_CONFIG.replace("top_k = 10", "top_k = ten")
        with self.assertRaises(ConfigError):
            AppConfig(self.write_config(text))

    # ---- Edge cases: boundary of top_k (0 invalid, 1 valid) ----
    def test_top_k_zero_raises(self):
        text = VALID_CONFIG.replace("top_k = 10", "top_k = 0")
        with self.assertRaises(ConfigError):
            AppConfig(self.write_config(text))

    def test_top_k_one_is_allowed(self):
        config = AppConfig(self.write_config(VALID_CONFIG.replace("top_k = 10", "top_k = 1")))
        self.assertEqual(config.top_k, 1)

    def test_invalid_log_level_raises(self):
        text = VALID_CONFIG.replace("level = INFO", "level = LOUD")
        with self.assertRaises(ConfigError):
            AppConfig(self.write_config(text))


if __name__ == "__main__":
    unittest.main()