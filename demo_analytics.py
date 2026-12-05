import sys
import time

from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.config import AppConfig
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError


def section(title, df):
    print(f"\n=== {title} ===")
    print(df.to_string(index=False))


def main():
    config = AppConfig()
    if not config.database_path.is_file():
        print("Database not found - run 'python prepare_data.py' first.")
        return 1

    try:
        repo = BasketRepository(DatabaseManager(config.database_path))
        analytics = BasketAnalytics(repo.get_basket_items_frame())
        k = config.top_k

        print("=== OVERVIEW ===")
        for key, value in analytics.overview().items():
            print(f"  {key:<16}: {value}")

        section(f"Top {k} most popular items", analytics.item_popularity(k))
        section("5 least popular items", analytics.item_popularity(5, least=True))
        section(f"Top {k} most active members", analytics.most_active_members(k))
        section("Baskets per month", analytics.activity_over_time("M"))
        section("Baskets by weekday", analytics.activity_by_weekday())
        section("Basket size distribution", analytics.basket_size_distribution())

        start = time.perf_counter()
        pairs = analytics.common_pairs_scan(k)
        pairs_time = time.perf_counter() - start
        section(f"Top {k} item pairs bought together", pairs)

        start = time.perf_counter()
        also = analytics.also_bought_scan("whole milk", k)
        also_time = time.perf_counter() - start
        section("Customers who bought whole milk also bought", also)

        print("\n=== FILTERED: 2015 only, baskets with 4+ items ===")
        filtered = analytics.filter(start_date="2015-01-01", end_date="2015-12-31", min_size=4)
        print(f"  {filtered.overview()['baskets']} baskets match")
        print(filtered.item_popularity(5).to_string(index=False))

        print("\n=== TIMING (scanning approach, baseline for Step 7) ===")
        print(f"  common_pairs_scan : {pairs_time * 1000:.1f} ms")
        print(f"  also_bought_scan  : {also_time * 1000:.1f} ms")
    except BasketSystemError as exc:
        print(f"Error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())