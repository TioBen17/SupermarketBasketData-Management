"""Load and clean the raw dataset, then save the cleaned version.
Run from the project root:  python prepare_data.py
"""

import logging
import sys

from src.config import AppConfig
from src.data_cleaner import DataCleaner
from src.data_loader import DataLoader
from src.exceptions import BasketSystemError


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")

    try:
        config = AppConfig()
        raw_df = DataLoader(config.raw_data_path, config.required_columns).load()

        cleaner = DataCleaner(config.date_format)
        clean_df = cleaner.clean(raw_df)
        baskets = DataCleaner.group_into_baskets(clean_df)
    except BasketSystemError as exc:
        print(f"Error: {exc}")
        return 1

    print()
    print(cleaner.report)
    print("\nFirst 5 cleaned rows:")
    print(clean_df.head().to_string(index=False))
    print("\nFirst 5 baskets:")
    print(baskets.head().to_string(index=False))

    output_path = config.raw_data_path.parent.parent / "processed" / "cleaned_basket_data.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(output_path, index=False)
    print(f"\nSaved cleaned data to {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())