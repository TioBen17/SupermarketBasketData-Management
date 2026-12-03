"""Cleans and prepares the raw basket data for storage and analysis."""

import logging

import pandas as pd

from src.exceptions import DataValidationError

logger = logging.getLogger(__name__)


class CleaningReport:
    """Records what happened at each cleaning step, for the user and the report."""

    def __init__(self):
        self.rows_in = 0
        self.missing_values_removed = 0
        self.invalid_members_removed = 0
        self.invalid_dates_removed = 0
        self.item_names_changed = 0
        self.duplicate_rows_merged = 0
        self.rows_out = 0
        self.baskets = 0
        self.date_range = None

    def __str__(self):
        start, end = self.date_range if self.date_range else ("-", "-")
        return (
            "Cleaning report\n"
            f"  Rows loaded                  : {self.rows_in}\n"
            f"  Rows with missing values     : {self.missing_values_removed} removed\n"
            f"  Rows with invalid member no. : {self.invalid_members_removed} removed\n"
            f"  Rows with invalid dates      : {self.invalid_dates_removed} removed\n"
            f"  Item names standardised      : {self.item_names_changed} rows changed\n"
            f"  Duplicate rows merged        : {self.duplicate_rows_merged} (kept as quantity)\n"
            f"  Rows after cleaning          : {self.rows_out}\n"
            f"  Baskets (member + date)      : {self.baskets}\n"
            f"  Date range                   : {start} to {end}"
        )


class DataCleaner:
    """Turns the raw CSV data into a clean, consistent table.

    Output columns:
        basket_id, member_number, purchase_date, item_name, quantity
    """

    # Abbreviations found in the dataset, mapped to their full names.
    # Applied after lower-casing, so keys must be lower case.
    ITEM_NAME_FIXES = {
        "artif. sweetener": "artificial sweetener",
        "misc. beverages": "miscellaneous beverages",
    }

    def __init__(self, date_format):
        self._date_format = date_format
        self.report = CleaningReport()

    def clean(self, raw_df):
        """Run every cleaning step in order and return the cleaned DataFrame."""
        self.report = CleaningReport()
        self.report.rows_in = len(raw_df)

        df = raw_df[["Member_number", "Date", "itemDescription"]].copy()
        df = self._remove_missing_values(df)
        df = self._clean_member_numbers(df)
        df = self._convert_dates(df)
        df = self._standardise_item_names(df)
        df = self._merge_duplicates(df)
        df = self._add_basket_id(df)

        if df.empty:
            raise DataValidationError("No valid rows left after cleaning")

        self.report.rows_out = len(df)
        self.report.baskets = df["basket_id"].nunique()
        self.report.date_range = (
            df["purchase_date"].min().date(),
            df["purchase_date"].max().date(),
        )
        logger.info("Cleaning finished: %d rows, %d baskets", self.report.rows_out, self.report.baskets)
        return df

    # ---- Cleaning steps ----

    def _remove_missing_values(self, df):
        """Treat blank or whitespace-only cells as missing, then drop those rows."""
        df = df.apply(lambda col: col.str.strip())
        df = df.replace("", pd.NA)
        before = len(df)
        df = df.dropna()
        self.report.missing_values_removed = before - len(df)
        return df

    def _clean_member_numbers(self, df):
        """Member numbers must be positive whole numbers."""
        numbers = pd.to_numeric(df["Member_number"], errors="coerce")
        is_valid = numbers.notna() & (numbers > 0) & (numbers % 1 == 0)
        self.report.invalid_members_removed = int((~is_valid).sum())
        df = df[is_valid].copy()
        df["member_number"] = numbers[is_valid].astype(int)
        return df.drop(columns="Member_number")

    def _convert_dates(self, df):
        """Convert text dates (day/month/year) into real dates.

        An explicit format is used because pandas would otherwise guess,
        and could read 05/01/2015 as 1 May instead of 5 January.
        """
        dates = pd.to_datetime(df["Date"], format=self._date_format, errors="coerce")
        is_valid = dates.notna()
        self.report.invalid_dates_removed = int((~is_valid).sum())
        df = df[is_valid].copy()
        df["purchase_date"] = dates[is_valid]
        return df.drop(columns="Date")

    def _standardise_item_names(self, df):
        """Lower-case, tidy spaces and expand known abbreviations."""
        original = df["itemDescription"]
        cleaned = (
            original.str.lower()
            .str.replace(r"\s+", " ", regex=True)  # collapse repeated spaces
            .str.strip()
            .replace(self.ITEM_NAME_FIXES)
        )
        self.report.item_names_changed = int((original != cleaned).sum())
        df["item_name"] = cleaned
        return df.drop(columns="itemDescription")

    def _merge_duplicates(self, df):
        """Merge repeated member-date-item rows into one row with a quantity.

        The dataset cannot tell us whether a repeated row is a data-entry
        error or a genuine second purchase. Keeping a quantity means no
        information is thrown away, and later analysis can choose whether
        to count quantity or just presence.
        """
        before = len(df)
        df = (
            df.groupby(["member_number", "purchase_date", "item_name"], as_index=False)
            .size()
            .rename(columns={"size": "quantity"})
        )
        self.report.duplicate_rows_merged = before - len(df)
        return df

    def _add_basket_id(self, df):
        """A basket = everything one member bought on one date, e.g. '1808_20150721'."""
        df["basket_id"] = (
            df["member_number"].astype(str) + "_" + df["purchase_date"].dt.strftime("%Y%m%d")
        )
        columns = ["basket_id", "member_number", "purchase_date", "item_name", "quantity"]
        return df[columns].sort_values(["purchase_date", "member_number", "item_name"]).reset_index(drop=True)

    # ---- Basket grouping ----

    @staticmethod
    def group_into_baskets(clean_df):
        """Group cleaned rows into one row per basket, with its list of items."""
        baskets = (
            clean_df.groupby(["basket_id", "member_number", "purchase_date"])
            .agg(items=("item_name", list), basket_size=("item_name", "count"))
            .reset_index()
        )
        return baskets