"""Loads the raw basket CSV and checks it has the expected structure."""

import logging
from pathlib import Path

import pandas as pd

from src.exceptions import DataValidationError

logger = logging.getLogger(__name__)


class DataLoader:
    """Reads the supermarket basket CSV file into a pandas DataFrame.

    Only checks the file's structure (does it exist, can it be read,
    are the required columns present). Fixing the values inside the
    data is the job of DataCleaner.
    """

    def __init__(self, file_path, required_columns):
        self._file_path = Path(file_path)
        self._required_columns = list(required_columns)

    def load(self):
        """Read the CSV and return it as a DataFrame of strings.

        Every column is read as text (dtype=str) so pandas does not guess
        types. DataCleaner converts each column deliberately instead.
        """
        if not self._file_path.is_file():
            raise DataValidationError(f"Data file not found: {self._file_path}")

        try:
            df = pd.read_csv(self._file_path, dtype=str, keep_default_na=False)
        except pd.errors.EmptyDataError as exc:
            raise DataValidationError(f"Data file is empty: {self._file_path}") from exc
        except pd.errors.ParserError as exc:
            raise DataValidationError(f"Data file is not valid CSV: {exc}") from exc
        except UnicodeDecodeError as exc:
            raise DataValidationError(f"Data file has an unreadable text encoding: {exc}") from exc

        # Remove accidental spaces around column names, e.g. " Date"
        df.columns = [str(col).strip() for col in df.columns]

        self._validate_columns(df)

        if df.empty:
            raise DataValidationError("Data file has column headers but no rows")

        logger.info("Loaded %d rows from %s", len(df), self._file_path.name)
        return df

    def _validate_columns(self, df):
        """Raise an error if any required column is missing."""
        missing = [col for col in self._required_columns if col not in df.columns]
        if missing:
            raise DataValidationError(
                f"Missing required column(s): {missing}. Found: {list(df.columns)}"
            )