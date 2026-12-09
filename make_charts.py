"""Creates every chart and saves them in outputs/charts/.

Run AFTER prepare_data.py:  python make_charts.py
"""

import logging
import sys

from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.config import AppConfig
from src.cooccurrence_graph import CoOccurrenceGraph
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError
from src.visualisation_service import VisualisationService


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
    config = AppConfig()
    if not config.database_path.is_file():
        print("Database not found - run 'python prepare_data.py' first.")
        return 1

    try:
        df = BasketRepository(DatabaseManager(config.database_path)).get_basket_items_frame()
        analytics = BasketAnalytics(df)
        graph = CoOccurrenceGraph.from_dataframe(df)
        paths = VisualisationService(config.output_dir / "charts").create_all_charts(
            analytics, graph, config.top_k
        )
    except BasketSystemError as exc:
        print(f"Error: {exc}")
        return 1

    print("\nCharts saved:")
    for path in paths:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())