# Supermarket Basket Data Management and AI-Ready Analytics System
 
A Python application that loads supermarket basket data, cleans it, stores it in an
SQLite database and analyses shopping behaviour, including an item co-occurrence graph
that powers "customers who bought X also bought Y" recommendations.
 
---
 
## Contents
 
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [How to run](#how-to-run)
- [Running the tests](#running-the-tests)
- [Project structure](#project-structure)
- [Design](#design)
- [Configuration](#configuration)
- [Known limitations](#known-limitations)
 
---
 
## Features
 
| Area | What it does |
|---|---|
| **Data cleaning** | Validates columns, removes invalid rows, parses day-first dates, standardises item names, merges duplicate rows into a quantity, groups items into baskets (member + date) |
| **Database** | Normalised SQLite schema (4 tables) with primary/foreign keys, indexes and cascading deletes |
| **Search & CRUD** | Search by member, item, date range and basket size (any combination); add, update and delete baskets and items. All queries are parameterised to prevent SQL injection |
| **Analytics** | Most/least popular items, most active members, monthly and weekday activity, basket sizes, common item pairs; every analysis can be filtered |
| **Co-occurrence graph** | Weighted adjacency-list graph of items bought together; heap-based top-k recommendations ranked by count, confidence or lift; BFS (related items, shortest path) and DFS (item groups) |
| **Charts** | 6 PNG charts saved to `outputs/charts/` |
| **Interfaces** | A command-line menu (`main.py`) and a Streamlit web dashboard (`app.py`), both built on the same classes |
| **Extensions** | CSV and Excel export, activity log file, input validation, configuration file, 141 unit tests (over 90% coverage) |
 
---
 
## Requirements
 
- Python 3.10 or newer
- The packages in `requirements.txt` (pandas, matplotlib, networkx, openpyxl, coverage, streamlit)
 
---
 
## Installation
 
From the project folder:
 
**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
 
**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
 
The raw dataset must be at `data/raw/Supermarket_dataset_PAI.csv`
(columns: `Member_number`, `Date` as DD/MM/YYYY, `itemDescription`).
 
---
 
## How to run
 
Run every command from the project root with the virtual environment active.
 
### 1. Build the database
```bash
python prepare_data.py
```
Loads and cleans the CSV, prints a cleaning report, saves `data/processed/cleaned_basket_data.csv`
and builds `data/basket.db`. (Both interfaces also offer to do this if the database is missing.)
 
### 2a. Command-line menu
```bash
python main.py
```
 
### 2b. Streamlit dashboard
```bash
streamlit run app.py
```
Opens in the browser at http://localhost:8501. Press **Ctrl+C** in the terminal to stop it.
 
### Other scripts
 
| Command | Purpose |
|---|---|
| `python make_charts.py` | Save all 6 charts to `outputs/charts/` |
| `python demo_repository.py` | Demonstrate every search and CRUD operation, including an SQL-injection test |
| `python demo_analytics.py` | Print every analysis |
| `python demo_graph.py` | Run the graph algorithms and compare their speed with a full scan |
 
---
 
## Running the tests
 
```bash
python -m unittest discover -s tests -v
```
 
With a coverage report:
```bash
python -m coverage run --source=src -m unittest discover -s tests
python -m coverage report
python -m coverage html        # detailed report in htmlcov/index.html
```
 
The dashboard tests in `tests/test_app.py` use the real database and are skipped
until `prepare_data.py` has been run.
 
---
 
## Project structure
 
```
├── app.py                      Streamlit dashboard
├── main.py                     Command-line menu
├── prepare_data.py             Load, clean and build the database
├── make_charts.py              Save all charts
├── demo_*.py                   Demonstration scripts (evidence for the report)
├── config.ini                  Settings: file paths, date format, top-k, log level
├── requirements.txt
├── .streamlit/config.toml      Dashboard theme; usage statistics turned off
├── sql/
│   └── schema.sql              Database tables and indexes
├── src/
│   ├── config.py               AppConfig - loads and validates config.ini
│   ├── exceptions.py           Custom exception hierarchy
│   ├── data_loader.py          DataLoader - reads the CSV and checks its structure
│   ├── data_cleaner.py         DataCleaner - fixes values, builds baskets
│   ├── database_manager.py     DatabaseManager - connection, schema, bulk loading
│   ├── basket_repository.py    BasketRepository - all search and CRUD SQL
│   ├── basket_analytics.py     BasketAnalytics - behavioural statistics
│   ├── cooccurrence_graph.py   CoOccurrenceGraph - data structure and algorithms
│   ├── visualisation_service.py VisualisationService - charts
│   ├── report_exporter.py      ReportExporter - CSV and Excel files
│   ├── activity_logger.py      ActivityLogger - log file of user actions and errors
│   └── user_interface.py       UserInterface - command-line menu
├── tests/                      Unit tests (unittest) and a hand-checkable sample dataset
├── data/
│   ├── raw/                    Original dataset (never modified)
│   └── processed/              Cleaned CSV (generated)
└── outputs/
    ├── charts/                 PNG charts
    ├── exports/                CSV and Excel exports (timestamped)
    └── logs/                   activity.log
```
 
Generated files (`data/basket.db`, `data/processed/`, exports, logs) are not committed;
running `prepare_data.py` recreates them.
 
---
 
## Design
 
### Classes
 
Each class has one responsibility. Both interfaces only call these classes, so the
logic is written once and shared.
 
```
main.py ─► UserInterface ─┐
                          ├─► DataLoader ─► DataCleaner ─► DatabaseManager
app.py  ──────────────────┤                                     │
                          ├─► BasketRepository (search, CRUD) ◄─┘
                          ├─► BasketAnalytics (statistics)
                          ├─► CoOccurrenceGraph (recommendations)
                          ├─► VisualisationService (charts)
                          ├─► ReportExporter (CSV / Excel)
                          └─► ActivityLogger (log file)
```
 
### Data cleaning decisions
 
| Issue in the raw data | Decision |
|---|---|
| Dates stored as DD/MM/YYYY | Parsed with an explicit format so day and month are never swapped |
| Inconsistent item names (`'cream cheese '`, `'UHT-milk'`, `'artif. sweetener'`) | Lower-cased, extra spaces removed, abbreviations expanded (650 rows changed) |
| 759 repeated member-date-item rows | Unclear whether errors or real repeat purchases, so merged into a `quantity` column rather than deleted; quantities still sum to the original 38,765 rows |
| Order of steps | Names standardised **before** duplicates are merged, so different spellings merge correctly |
| Basket definition | Everything one member bought on one date (14,963 baskets) |
 
### Database schema
 
```
members (member_id PK)
baskets (basket_id PK, member_id FK -> members, purchase_date, UNIQUE(member_id, purchase_date))
items (item_id PK, item_name UNIQUE)
basket_items (basket_id FK -> baskets ON DELETE CASCADE,
              item_id FK -> items ON DELETE RESTRICT,
              quantity CHECK > 0, PRIMARY KEY(basket_id, item_id))
```
Indexes on `baskets(purchase_date)` and `basket_items(item_id)`; member searches use
the index created by `UNIQUE(member_id, purchase_date)`. Dates are stored as ISO text
(`YYYY-MM-DD`) so text order matches date order.
 
### Co-occurrence graph
 
Items are nodes; an edge joins two items bought in the same basket, weighted by the
number of baskets containing both. Stored as a dictionary of dictionaries
`{item: {neighbour: count}}` (167 nodes, 6,260 edges, 45% density).
 
| Method | Algorithm | Complexity |
|---|---|---|
| `from_dataframe` | Build from all baskets | O(B·s²) — B baskets, s items per basket |
| `recommend` | Top-k neighbours with a heap (`heapq`) | O(d log k) — d neighbours |
| `top_pairs` | Top-k edges with a heap | O(E log k) |
| `related_items_bfs`, `shortest_path_bfs` | Breadth-first search (queue) | O(V + E) |
| `item_groups_dfs` | Depth-first search (stack) | O(V + E) |
 
Recommendations can be ranked by **lift**, because raw counts favour items that are
popular anyway: whole milk's top five items by count all have lift below 1.
A minimum number of shared baskets is applied because lift is unreliable for rare pairs.
Compared with scanning every basket, a graph lookup is roughly 40–80x faster per query.
 
### Security
 
- Every user value reaches SQLite through `?` placeholders; a test confirms that
  `"bread'; DROP TABLE baskets; --"` returns no rows and leaves the table intact.
- Inputs (member numbers, dates, quantities, item names) are validated before use.
- Errors shown to the user are short messages; full tracebacks go only to the log file.
- Streamlit's anonymous usage statistics are turned off.
 
---
 
## Configuration
 
Settings are in `config.ini`; paths are relative to that file.
 
| Section | Setting | Default | Meaning |
|---|---|---|---|
| `[paths]` | `raw_data` | `data/raw/Supermarket_dataset_PAI.csv` | Input CSV |
| | `database` | `data/basket.db` | SQLite database file |
| | `output_dir` | `outputs` | Charts, exports and logs |
| | `log_file` | `outputs/logs/activity.log` | Activity log |
| `[data]` | `date_format` | `%d/%m/%Y` | Date format in the CSV |
| | `required_columns` | `Member_number, Date, itemDescription` | Columns that must exist |
| `[analytics]` | `top_k` | `10` | Results shown in rankings |
| `[logging]` | `level` | `INFO` | Log detail level |
 
---
 
## Known limitations
 
- The dataset has no prices, quantities or customer details, so analysis is behavioural only.
- Item associations are weak (strongest lift about 1.65) and shopping is spread almost evenly
  across weekdays, which suggests the data may be synthetic or sampled.
- The co-occurrence graph is rebuilt in memory when the data changes; for much larger data
  it could be updated incrementally (`add_basket`) or precomputed and stored.
- SQLite suits a single user; several people editing at once would need a server database
  such as PostgreSQL.