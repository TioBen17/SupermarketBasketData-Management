"""Load and clean the raw dataset, save the cleaned CSV and build the database.

Run from the project root:  python prepare_data.py
"""

import logging
import sys

from src.config import AppConfig
from src.data_cleaner import DataCleaner
from src.data_loader import DataLoader
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")

    try:
        config = AppConfig()
        raw_df = DataLoader(config.raw_data_path, config.required_columns).load()

        cleaner = DataCleaner(config.date_format)
        clean_df = cleaner.clean(raw_df)

        db = DatabaseManager(config.database_path)
        db.load_clean_data(clean_df)
        counts = db.table_counts()

        # A quick check that joins across all four tables work
        with db.connect() as conn:
            sample = conn.execute(
                """
                SELECT b.basket_id, b.member_id, b.purchase_date, i.item_name, bi.quantity
                FROM baskets AS b
                INNER JOIN basket_items AS bi ON b.basket_id = bi.basket_id
                INNER JOIN items AS i ON bi.item_id = i.item_id
                WHERE b.member_id = ?
                ORDER BY b.purchase_date, i.item_name
                LIMIT 8
                """,
                (1000,),
            ).fetchall()
    except BasketSystemError as exc:
        print(f"Error: {exc}")
        return 1

    print()
    print(cleaner.report)

    output_path = config.raw_data_path.parent.parent / "processed" / "cleaned_basket_data.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(output_path, index=False)
    print(f"\nSaved cleaned data to {output_path}")

    print(f"\nDatabase built at {config.database_path}")
    for table, count in counts.items():
        print(f"  {table:<13}: {count} rows")

    print("\nSample JOIN query - baskets for member 1000:")
    for row in sample:
        print(f"  {row['basket_id']}  {row['purchase_date']}  {row['item_name']:<25} x{row['quantity']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())