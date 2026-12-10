import pandas as pd

from src.data_cleaner import DataCleaner

DATE_FORMAT = "%d/%m/%Y"
REQUIRED_COLUMNS = ["Member_number", "Date", "itemDescription"]

# Raw rows, deliberately messy in the same ways as the real data
RAW_ROWS = [
    ("1", "01/01/2015", "whole milk"),
    ("1", "01/01/2015", "BREAD"),            # upper case
    ("1", "01/01/2015", "butter "),          # trailing space
    ("1", "02/01/2015", "whole milk"),
    ("1", "02/01/2015", "whole milk"),       # duplicate row -> quantity 2
    ("1", "02/01/2015", "bread"),
    ("2", "01/01/2015", " Whole  Milk"),     # leading space, double space, capitals
    ("2", "01/01/2015", "eggs"),
    ("2", "05/01/2015", "bread"),
    ("2", "05/01/2015", "butter"),
    ("3", "10/02/2015", "beer"),
    ("3", "10/02/2015", "crisps"),
]


def raw_dataframe(rows=None):
    """Raw data as DataLoader would return it (all text columns)."""
    return pd.DataFrame(rows if rows is not None else RAW_ROWS, columns=REQUIRED_COLUMNS)


def clean_dataframe():
    """The sample data after cleaning."""
    return DataCleaner(DATE_FORMAT).clean(raw_dataframe())


def basket_items_frame():
    """The sample data in the shape BasketRepository.get_basket_items_frame() returns."""
    df = clean_dataframe().rename(columns={"member_number": "member_id"})
    return df[["basket_id", "member_id", "purchase_date", "item_name", "quantity"]]
