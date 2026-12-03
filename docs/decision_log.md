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