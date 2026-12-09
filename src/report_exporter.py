"""Exports results to CSV and Excel files."""

import logging
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.exceptions import BasketSystemError, DataValidationError

logger = logging.getLogger(__name__)


class ReportExporter:
    """Saves tables of results as CSV or Excel files in the exports folder.

    Every file name gets a timestamp, so a new export never overwrites an old one.
    """

    EXCEL_SHEET_NAME_LIMIT = 31   # Excel refuses longer sheet names

    def __init__(self, output_dir):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _to_dataframe(data):
        """Accept a DataFrame or a list of dicts (as the graph methods return)."""
        if isinstance(data, pd.DataFrame):
            return data
        if isinstance(data, list):
            return pd.DataFrame(data)
        raise DataValidationError(f"Cannot export data of type {type(data).__name__}")

    @staticmethod
    def _safe_name(name):
        """Keep letters, numbers, '-' and '_' so the name is valid on any OS."""
        cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", str(name)).strip("_")
        return cleaned or "export"

    def _path(self, name, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return self._output_dir / f"{self._safe_name(name)}_{stamp}.{extension}"

    def export_csv(self, data, name):
        """Save one table as a CSV file and return its path."""
        df = self._to_dataframe(data)
        if df.empty:
            raise DataValidationError("Nothing to export - the table is empty")
        path = self._path(name, "csv")
        try:
            df.to_csv(path, index=False)
        except OSError as exc:
            raise BasketSystemError(f"Could not write {path.name}: {exc}") from exc
        logger.info("Exported %d rows to %s", len(df), path.name)
        return path

    def export_excel(self, sheets, name):
        """Save several tables as sheets in one Excel workbook.

        sheets: dict of {sheet name: DataFrame or list of dicts}
        """
        if not sheets:
            raise DataValidationError("Nothing to export - no sheets given")
        path = self._path(name, "xlsx")
        try:
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                for sheet_name, data in sheets.items():
                    df = self._to_dataframe(data)
                    safe_sheet = re.sub(r"[\[\]:*?/\\]", "", sheet_name)[: self.EXCEL_SHEET_NAME_LIMIT]
                    df.to_excel(writer, sheet_name=safe_sheet, index=False)
                    # widen each column to fit its longest value
                    worksheet = writer.sheets[safe_sheet]
                    for i, column in enumerate(df.columns, start=1):
                        longest = max([len(str(column))] + [len(str(v)) for v in df[column]])
                        worksheet.column_dimensions[worksheet.cell(1, i).column_letter].width = min(longest + 2, 60)
        except OSError as exc:
            raise BasketSystemError(
                f"Could not write {path.name} (is the file open in Excel?): {exc}"
            ) from exc
        logger.info("Exported %d sheets to %s", len(sheets), path.name)
        return path