import logging
from datetime import datetime

import pandas as pd

from src.exceptions import (
    BasketNotFoundError,
    DataValidationError,
    ItemNotFoundError,
    MemberNotFoundError,
)

logger = logging.getLogger(__name__)

# Shared query: one row per basket with its size and item list.
# {where} and {having} are only ever filled with the fixed clause strings
# written in search_baskets(), never with user input.
BASKET_SUMMARY_SQL = """
    SELECT b.basket_id,
           b.member_id,
           b.purchase_date,
           COUNT(bi.item_id)                AS basket_size,
           SUM(bi.quantity)                 AS total_quantity,
           GROUP_CONCAT(i.item_name, ', ')  AS items
    FROM baskets AS b
    INNER JOIN basket_items AS bi ON b.basket_id = bi.basket_id
    INNER JOIN items        AS i  ON bi.item_id  = i.item_id
    {where}
    GROUP BY b.basket_id
    {having}
    ORDER BY b.purchase_date, b.member_id
    LIMIT ?
"""


class BasketRepository:
    """Reads and changes basket data in the database."""

    DATE_FORMAT = "%Y-%m-%d"   # format users type dates in, e.g. 2015-07-21
    MAX_LIMIT = 10_000

    def __init__(self, db_manager):
        self._db = db_manager

    # ================================================================
    # Input validation helpers
    # ================================================================

    @staticmethod
    def _normalise_item_name(name):
        """Match the cleaning rules: lower case, single spaces, trimmed."""
        if not isinstance(name, str) or not name.strip():
            raise DataValidationError("Item name must be a non-empty piece of text")
        return " ".join(name.lower().split())

    @staticmethod
    def _validate_member_id(member_id):
        try:
            member_id = int(member_id)
        except (TypeError, ValueError) as exc:
            raise DataValidationError(f"Member number must be a whole number, got {member_id!r}") from exc
        if member_id <= 0:
            raise DataValidationError(f"Member number must be positive, got {member_id}")
        return member_id

    @classmethod
    def _validate_date(cls, date_text):
        """Accept 'YYYY-MM-DD' and return it unchanged (ISO text, as stored)."""
        try:
            return datetime.strptime(str(date_text).strip(), cls.DATE_FORMAT).strftime(cls.DATE_FORMAT)
        except ValueError as exc:
            raise DataValidationError(f"Date must be in YYYY-MM-DD format, got {date_text!r}") from exc

    @staticmethod
    def _validate_positive_int(value, name):
        try:
            value = int(value)
        except (TypeError, ValueError) as exc:
            raise DataValidationError(f"{name} must be a whole number, got {value!r}") from exc
        if value < 1:
            raise DataValidationError(f"{name} must be at least 1, got {value}")
        return value

    @staticmethod
    def make_basket_id(member_id, purchase_date):
        """Same format as DataCleaner: '<member>_<YYYYMMDD>'."""
        return f"{member_id}_{purchase_date.replace('-', '')}"

    def _get_item_id(self, conn, item_name):
        row = conn.execute("SELECT item_id FROM items WHERE item_name = ?", (item_name,)).fetchone()
        if row is None:
            raise ItemNotFoundError(f"Item '{item_name}' does not exist")
        return row["item_id"]

    @staticmethod
    def _require_basket(conn, basket_id):
        row = conn.execute("SELECT 1 FROM baskets WHERE basket_id = ?", (basket_id,)).fetchone()
        if row is None:
            raise BasketNotFoundError(f"Basket '{basket_id}' does not exist")

    # ================================================================
    # READ / SEARCH
    # ================================================================

    def search_baskets(self, member_id=None, item_name=None, start_date=None,
                       end_date=None, min_size=None, max_size=None, limit=100):
        """Find baskets matching any combination of filters.

        Filters (all optional, combined with AND):
            member_id            - baskets of one member
            item_name            - baskets that contain this item
            start_date, end_date - date range, inclusive (YYYY-MM-DD)
            min_size, max_size   - number of distinct items in the basket
        """
        conditions, having, params, having_params = [], [], [], []

        if member_id is not None:
            conditions.append("b.member_id = ?")
            params.append(self._validate_member_id(member_id))
        if item_name is not None:
            conditions.append(
                "b.basket_id IN (SELECT bi2.basket_id FROM basket_items AS bi2 "
                "INNER JOIN items AS i2 ON bi2.item_id = i2.item_id WHERE i2.item_name = ?)"
            )
            params.append(self._normalise_item_name(item_name))
        start = self._validate_date(start_date) if start_date is not None else None
        end = self._validate_date(end_date) if end_date is not None else None
        if start and end and start > end:
            raise DataValidationError("Start date must be on or before end date")
        if start:
            conditions.append("b.purchase_date >= ?")
            params.append(start)
        if end:
            conditions.append("b.purchase_date <= ?")
            params.append(end)
        if min_size is not None:
            having.append("COUNT(bi.item_id) >= ?")
            having_params.append(self._validate_positive_int(min_size, "Minimum basket size"))
        if max_size is not None:
            having.append("COUNT(bi.item_id) <= ?")
            having_params.append(self._validate_positive_int(max_size, "Maximum basket size"))

        limit = min(self._validate_positive_int(limit, "Limit"), self.MAX_LIMIT)

        sql = BASKET_SUMMARY_SQL.format(
            where="WHERE " + " AND ".join(conditions) if conditions else "",
            having="HAVING " + " AND ".join(having) if having else "",
        )
        with self._db.connect() as conn:
            rows = conn.execute(sql, params + having_params + [limit]).fetchall()

        logger.info("search_baskets returned %d rows", len(rows))
        return [dict(row) for row in rows]

    def get_basket(self, basket_id):
        """Return one basket with its items and quantities."""
        with self._db.connect() as conn:
            basket = conn.execute(
                "SELECT basket_id, member_id, purchase_date FROM baskets WHERE basket_id = ?",
                (basket_id,),
            ).fetchone()
            if basket is None:
                raise BasketNotFoundError(f"Basket '{basket_id}' does not exist")
            items = conn.execute(
                """
                SELECT i.item_name, bi.quantity
                FROM basket_items AS bi
                INNER JOIN items AS i ON bi.item_id = i.item_id
                WHERE bi.basket_id = ?
                ORDER BY i.item_name
                """,
                (basket_id,),
            ).fetchall()
        result = dict(basket)
        result["items"] = {row["item_name"]: row["quantity"] for row in items}
        return result

    def get_member_summary(self, member_id):
        """Number of baskets and items bought by one member."""
        member_id = self._validate_member_id(member_id)
        with self._db.connect() as conn:
            row = conn.execute(
                """
                SELECT m.member_id,
                       COUNT(DISTINCT b.basket_id) AS baskets,
                       COALESCE(SUM(bi.quantity), 0) AS items_bought,
                       MIN(b.purchase_date) AS first_visit,
                       MAX(b.purchase_date) AS last_visit
                FROM members AS m
                LEFT JOIN baskets      AS b  ON m.member_id = b.member_id
                LEFT JOIN basket_items AS bi ON b.basket_id = bi.basket_id
                WHERE m.member_id = ?
                GROUP BY m.member_id
                """,
                (member_id,),
            ).fetchone()
        if row is None:
            raise MemberNotFoundError(f"Member {member_id} does not exist")
        return dict(row)

    def get_basket_items_frame(self):
        """Every item in every basket as a DataFrame, for BasketAnalytics.

        One JOIN query loads the data; the analysis is then done in pandas.
        """
        sql = """
            SELECT b.basket_id, b.member_id, b.purchase_date, i.item_name, bi.quantity
            FROM baskets AS b
            INNER JOIN basket_items AS bi ON b.basket_id = bi.basket_id
            INNER JOIN items        AS i  ON bi.item_id  = i.item_id
            ORDER BY b.purchase_date, b.basket_id
        """
        with self._db.connect() as conn:
            df = pd.read_sql_query(sql, conn, parse_dates=["purchase_date"])
        logger.info("Loaded %d basket items for analysis", len(df))
        return df

    def list_items(self):
        """All item names in the catalogue, alphabetically."""
        with self._db.connect() as conn:
            rows = conn.execute("SELECT item_name FROM items ORDER BY item_name").fetchall()
        return [row["item_name"] for row in rows]

    def summary_counts(self):
        """Headline numbers for the whole database."""
        with self._db.connect() as conn:
            row = conn.execute(
                """
                SELECT (SELECT COALESCE(SUM(quantity), 0) FROM basket_items) AS total_records,
                       (SELECT COUNT(*) FROM basket_items)                  AS basket_item_rows,
                       (SELECT COUNT(*) FROM members)                       AS unique_members,
                       (SELECT COUNT(*) FROM items)                         AS unique_items,
                       (SELECT COUNT(*) FROM baskets)                       AS baskets
                """
            ).fetchone()
        return dict(row)

    # ================================================================
    # CREATE
    # ================================================================

    def add_item(self, item_name):
        """Add a new product to the catalogue."""
        item_name = self._normalise_item_name(item_name)
        with self._db.connect() as conn:
            if conn.execute("SELECT 1 FROM items WHERE item_name = ?", (item_name,)).fetchone():
                raise DataValidationError(f"Item '{item_name}' already exists")
            conn.execute("INSERT INTO items (item_name) VALUES (?)", (item_name,))
        logger.info("Added item '%s'", item_name)
        return item_name

    def add_basket(self, member_id, purchase_date, items):
        """Create a new basket.

        items: dict of {item_name: quantity}. Items must already exist in the
        catalogue (use add_item first), so typos don't create fake products.
        A new member number is added automatically.
        """
        member_id = self._validate_member_id(member_id)
        purchase_date = self._validate_date(purchase_date)
        if not items:
            raise DataValidationError("A basket must contain at least one item")
        clean_items = {}
        for name, qty in items.items():
            clean_items[self._normalise_item_name(name)] = self._validate_positive_int(qty, "Quantity")

        basket_id = self.make_basket_id(member_id, purchase_date)

        with self._db.connect() as conn:
            if conn.execute("SELECT 1 FROM baskets WHERE basket_id = ?", (basket_id,)).fetchone():
                raise DataValidationError(
                    f"Basket {basket_id} already exists - add items to it instead"
                )
            item_ids = {name: self._get_item_id(conn, name) for name in clean_items}

            conn.execute("INSERT OR IGNORE INTO members (member_id) VALUES (?)", (member_id,))
            conn.execute(
                "INSERT INTO baskets (basket_id, member_id, purchase_date) VALUES (?, ?, ?)",
                (basket_id, member_id, purchase_date),
            )
            conn.executemany(
                "INSERT INTO basket_items (basket_id, item_id, quantity) VALUES (?, ?, ?)",
                [(basket_id, item_ids[name], qty) for name, qty in clean_items.items()],
            )
        logger.info("Created basket %s with %d items", basket_id, len(clean_items))
        return basket_id

    def add_item_to_basket(self, basket_id, item_name, quantity=1):
        """Add an item to an existing basket, or increase its quantity if already there."""
        item_name = self._normalise_item_name(item_name)
        quantity = self._validate_positive_int(quantity, "Quantity")
        with self._db.connect() as conn:
            self._require_basket(conn, basket_id)
            item_id = self._get_item_id(conn, item_name)
            conn.execute(
                """
                INSERT INTO basket_items (basket_id, item_id, quantity) VALUES (?, ?, ?)
                ON CONFLICT (basket_id, item_id) DO UPDATE SET quantity = quantity + excluded.quantity
                """,
                (basket_id, item_id, quantity),
            )
        logger.info("Added %d x '%s' to basket %s", quantity, item_name, basket_id)

    # ================================================================
    # UPDATE
    # ================================================================

    def update_quantity(self, basket_id, item_name, quantity):
        """Set the quantity of an item in a basket."""
        item_name = self._normalise_item_name(item_name)
        quantity = self._validate_positive_int(quantity, "Quantity")
        with self._db.connect() as conn:
            self._require_basket(conn, basket_id)
            item_id = self._get_item_id(conn, item_name)
            cursor = conn.execute(
                "UPDATE basket_items SET quantity = ? WHERE basket_id = ? AND item_id = ?",
                (quantity, basket_id, item_id),
            )
            if cursor.rowcount == 0:
                raise ItemNotFoundError(f"'{item_name}' is not in basket {basket_id}")
        logger.info("Set '%s' quantity to %d in basket %s", item_name, quantity, basket_id)

    def rename_item(self, old_name, new_name):
        """Correct an item name everywhere (it is stored once, in the items table)."""
        old_name = self._normalise_item_name(old_name)
        new_name = self._normalise_item_name(new_name)
        with self._db.connect() as conn:
            self._get_item_id(conn, old_name)
            if conn.execute("SELECT 1 FROM items WHERE item_name = ?", (new_name,)).fetchone():
                raise DataValidationError(f"An item called '{new_name}' already exists")
            conn.execute("UPDATE items SET item_name = ? WHERE item_name = ?", (new_name, old_name))
        logger.info("Renamed item '%s' to '%s'", old_name, new_name)

    # ================================================================
    # DELETE
    # ================================================================

    def remove_item_from_basket(self, basket_id, item_name):
        """Remove one item from a basket. An empty basket is deleted too."""
        item_name = self._normalise_item_name(item_name)
        with self._db.connect() as conn:
            self._require_basket(conn, basket_id)
            item_id = self._get_item_id(conn, item_name)
            cursor = conn.execute(
                "DELETE FROM basket_items WHERE basket_id = ? AND item_id = ?",
                (basket_id, item_id),
            )
            if cursor.rowcount == 0:
                raise ItemNotFoundError(f"'{item_name}' is not in basket {basket_id}")

            remaining = conn.execute(
                "SELECT COUNT(*) FROM basket_items WHERE basket_id = ?", (basket_id,)
            ).fetchone()[0]
            if remaining == 0:
                conn.execute("DELETE FROM baskets WHERE basket_id = ?", (basket_id,))
                logger.info("Basket %s was empty and has been deleted", basket_id)
        logger.info("Removed '%s' from basket %s", item_name, basket_id)

    def delete_basket(self, basket_id):
        """Delete a basket; its items are removed automatically (ON DELETE CASCADE)."""
        with self._db.connect() as conn:
            cursor = conn.execute("DELETE FROM baskets WHERE basket_id = ?", (basket_id,))
            if cursor.rowcount == 0:
                raise BasketNotFoundError(f"Basket '{basket_id}' does not exist")
        logger.info("Deleted basket %s", basket_id)