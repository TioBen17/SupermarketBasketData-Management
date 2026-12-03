import sys

from src.basket_repository import BasketRepository
from src.config import AppConfig
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError


def show(title, rows):
    print(f"\n--- {title} ({len(rows)} rows) ---")
    for row in rows:
        print(f"  {row['basket_id']}  {row['purchase_date']}  size={row['basket_size']}  {row['items']}")


def main():
    config = AppConfig()
    if not config.database_path.is_file():
        print("Database not found - run 'python prepare_data.py' first.")
        return 1

    repo = BasketRepository(DatabaseManager(config.database_path))

    print("=== SUMMARY ===")
    for key, value in repo.summary_counts().items():
        print(f"  {key:<17}: {value}")

    print("\n=== READ / SEARCH ===")
    show("Member 1000", repo.search_baskets(member_id=1000))
    show("Baskets with 'whole milk' in January 2015",
         repo.search_baskets(item_name="Whole Milk", start_date="2015-01-01", end_date="2015-01-31", limit=5))
    show("Baskets with 8 or more items", repo.search_baskets(min_size=8, limit=5))
    print("\n--- Member 1000 summary ---")
    print(" ", repo.get_member_summary(1000))

    print("\n=== CREATE ===")
    basket_id = repo.add_basket(1000, "2016-01-15", {"whole milk": 2, "Rolls/Buns": 1})
    print("  Created:", repo.get_basket(basket_id))
    repo.add_item_to_basket(basket_id, "yogurt")
    repo.add_item_to_basket(basket_id, "whole milk", 1)   # already there -> quantity goes up
    print("  After adding yogurt + 1 more milk:", repo.get_basket(basket_id)["items"])

    print("\n=== UPDATE ===")
    repo.update_quantity(basket_id, "yogurt", 4)
    print("  Yogurt quantity set to 4:", repo.get_basket(basket_id)["items"])

    print("\n=== DELETE ===")
    repo.remove_item_from_basket(basket_id, "rolls/buns")
    print("  Removed rolls/buns:", repo.get_basket(basket_id)["items"])
    repo.delete_basket(basket_id)
    print(f"  Deleted basket {basket_id}")

    print("\n=== ERROR HANDLING ===")
    attempts = [
        ("Get deleted basket", lambda: repo.get_basket(basket_id)),
        ("Unknown item", lambda: repo.search_baskets(item_name="caviar")),
        ("Bad date", lambda: repo.search_baskets(start_date="21/07/2015")),
        ("Start after end", lambda: repo.search_baskets(start_date="2015-12-01", end_date="2015-01-01")),
        ("Negative quantity", lambda: repo.add_basket(1000, "2016-01-15", {"whole milk": -1})),
        ("Item not in catalogue", lambda: repo.add_basket(1000, "2016-01-15", {"wholemilk": 1})),
    ]
    for label, action in attempts:
        try:
            result = action()
            print(f"  {label:<22}-> returned {len(result)} rows")
        except BasketSystemError as exc:
            print(f"  {label:<22}-> {type(exc).__name__}: {exc}")

    print("\n=== SQL INJECTION TEST ===")
    malicious = "whole milk'; DROP TABLE baskets; --"
    rows = repo.search_baskets(item_name=malicious)
    print(f"  Searched for {malicious!r} -> {len(rows)} rows")
    print(f"  Baskets table still has {repo.summary_counts()['baskets']} rows - injection had no effect")
    return 0


if __name__ == "__main__":
    sys.exit(main())