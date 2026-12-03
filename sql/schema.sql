-- Supermarket Basket database schema (SQLite)
-- A basket (transaction) = everything one member bought on one date.

PRAGMA foreign_keys = ON;

-- One row per registered member
CREATE TABLE IF NOT EXISTS members (
    member_id     INTEGER PRIMARY KEY
);

-- One row per distinct product
CREATE TABLE IF NOT EXISTS items (
    item_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    item_name     TEXT    NOT NULL UNIQUE
);

-- One row per basket (member + date)
CREATE TABLE IF NOT EXISTS baskets (
    basket_id     TEXT    PRIMARY KEY,               
    member_id     INTEGER NOT NULL,
    purchase_date TEXT    NOT NULL,                 
    FOREIGN KEY (member_id) REFERENCES members (member_id) ON DELETE CASCADE,
    UNIQUE (member_id, purchase_date)              
);

-- Which items are in which basket (many-to-many link table)
CREATE TABLE IF NOT EXISTS basket_items (
    basket_id     TEXT    NOT NULL,
    item_id       INTEGER NOT NULL,
    quantity      INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    PRIMARY KEY (basket_id, item_id),                
    FOREIGN KEY (basket_id) REFERENCES baskets (basket_id) ON DELETE CASCADE,
    FOREIGN KEY (item_id)   REFERENCES items (item_id)     ON DELETE RESTRICT
);

-- Indexes for common searches.
CREATE INDEX IF NOT EXISTS idx_baskets_date       ON baskets (purchase_date);
CREATE INDEX IF NOT EXISTS idx_basket_items_item  ON basket_items (item_id);