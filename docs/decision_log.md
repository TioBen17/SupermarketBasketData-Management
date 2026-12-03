# Decision Log

## 2026-12-03: Project setup
- Chose a src/ + tests/ layout to keep application code and tests separate.
- Raw dataset kept untouched in data/raw/; cleaned data will be generated separately.
- Using a virtual environment and requirements.txt so the project installs the same way on any machine.

## 2026-12-03: Config and exceptions
- Settings moved into config.ini so paths and parameters can change without editing code.
- Config is validated at start-up (fail fast) and raises ConfigError with a clear message.
- Custom exception hierarchy with one base class (BasketSystemError) so the UI can catch all app errors in one place.

### Bug found during testing
- configparser crashed with InterpolationSyntaxError on `date_format = %d/%m/%Y`,
  because it treats `%` as a special interpolation character.
- Fix: ConfigParser(interpolation=None). Found by unit tests (9 of 11 failed before the fix).

## Data loading and cleaning
- DataLoader checks structure only; DataCleaner fixes values (one responsibility each).
- Read all columns as text, then convert each deliberately, so pandas doesn't guess types.
- Dates parsed with explicit format %d/%m/%Y to avoid day/month being swapped.
- Item names: lower-cased, extra spaces removed ('cream cheese ', 'roll products '),
  abbreviations expanded ('artif. sweetener', 'misc. beverages'). 650 rows changed.
- Duplicates: 759 repeated member-date-item rows. Can't tell if they are errors or
  real repeat purchases, so merged into a quantity column instead of deleting.
  Check: quantities sum to 38,765 = original row count, so no data lost.
- Standardise names BEFORE merging duplicates, so different spellings merge correctly.
- Basket = member + date (14,963 baskets).
- Note: basket_size counts distinct items, so a basket of [milk, milk] has size 1.

## 2026-12-03: Database design
- 4 tables: members, items, baskets (= transactions), basket_items (link table).
- Item names stored once in items; basket_items stores item_id + quantity (no repetition).
- Dates stored as ISO text 'YYYY-MM-DD' (SQLite has no date type; ISO sorts correctly).
- UNIQUE(member_id, purchase_date) enforces one basket per member per day, and its
  index also serves member searches, so no separate member index needed
  (confirmed with EXPLAIN QUERY PLAN).
- Indexes on baskets(purchase_date) and basket_items(item_id) for date/item searches.
- ON DELETE CASCADE (basket -> its items), RESTRICT (can't delete an item still in baskets).
- PRAGMA foreign_keys = ON on every connection (SQLite ignores FKs otherwise).
- All inserts parameterised (?); bulk load in one transaction with executemany.
- connect() closes the connection in finally - sqlite3's own context manager doesn't close.
- Check: 3,898 members, 167 items, 14,963 baskets, 38,006 basket_items; sum(quantity) = 38,765.