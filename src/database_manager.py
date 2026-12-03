"""Creates the SQLite database and loads cleaned data into it."""

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from src.exceptions import DatabaseError

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"

# Child tables first, so foreign keys are not broken when dropping
TABLES_IN_DROP_ORDER = ["basket_items", "baskets", "items", "members"]


class DatabaseManager:
    """Owns the database connection, the schema and bulk loading.

    Searching and CRUD queries live in BasketRepository; this class only
    sets the database up and fills it.
    """

    def __init__(self, db_path, schema_path=SCHEMA_PATH):
        self._db_path = Path(db_path)
        self._schema_path = Path(schema_path)

    @contextmanager
    def connect(self):
        """Open a connection, commit on success, roll back on error, always close.

        yield: sqlite3.Connection with row_factory=sqlite3.Row and foreign keys on.
        Note: sqlite3's own 'with connection:' commits or rolls back but does
        NOT close the connection, so this wrapper closes it in 'finally'.

        """
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row            # rows behave like dicts: row["item_name"]
        conn.execute("PRAGMA foreign_keys = ON")  # SQLite ignores foreign keys unless this is on
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise DatabaseError(f"Database operation failed: {exc}") from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def create_schema(self):
        """Create all tables and indexes (safe to run more than once)."""
        try:
            schema_sql = self._schema_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise DatabaseError(f"Could not read schema file {self._schema_path}: {exc}") from exc

        with self.connect() as conn:
            conn.executescript(schema_sql)
        logger.info("Schema created in %s", self._db_path.name)

    def reset(self):
        """Drop every table and recreate an empty schema."""
        with self.connect() as conn:
            for table in TABLES_IN_DROP_ORDER:
                conn.execute(f"DROP TABLE IF EXISTS {table}")  # fixed table names, not user input
        self.create_schema()
        logger.info("Database reset")

    def load_clean_data(self, clean_df):
        """Replace the database contents with the cleaned DataFrame.

        Everything is inserted inside one transaction: if any insert fails,
        nothing is saved, so the database is never left half-loaded.
        """
        self.reset()

        members = [(int(m),) for m in sorted(clean_df["member_number"].unique())]
        items = [(name,) for name in sorted(clean_df["item_name"].unique())]

        baskets_df = clean_df[["basket_id", "member_number", "purchase_date"]].drop_duplicates()
        baskets = [
            (row.basket_id, int(row.member_number), row.purchase_date.strftime("%Y-%m-%d"))
            for row in baskets_df.itertuples(index=False)
        ]

        with self.connect() as conn:
            conn.executemany("INSERT INTO members (member_id) VALUES (?)", members)
            conn.executemany("INSERT INTO items (item_name) VALUES (?)", items)
            conn.executemany(
                "INSERT INTO baskets (basket_id, member_id, purchase_date) VALUES (?, ?, ?)",
                baskets,
            )

            # Look up the item_id the database gave each item name
            item_ids = {row["item_name"]: row["item_id"]
                        for row in conn.execute("SELECT item_id, item_name FROM items")}
            basket_items = [
                (row.basket_id, item_ids[row.item_name], int(row.quantity))
                for row in clean_df.itertuples(index=False)
            ]
            conn.executemany(
                "INSERT INTO basket_items (basket_id, item_id, quantity) VALUES (?, ?, ?)",
                basket_items,
            )

        logger.info(
            "Loaded %d members, %d items, %d baskets, %d basket items",
            len(members), len(items), len(baskets), len(basket_items),
        )

    def table_counts(self):
        """Return the number of rows in each table."""
        counts = {}
        with self.connect() as conn:
            for table in reversed(TABLES_IN_DROP_ORDER):
                counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return counts