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

## 2026-12-03: BasketRepository (search + CRUD)
- Repository pattern: all search/CRUD SQL in one class; UI and analytics never write SQL.
- search_baskets supports 6 combinable filters: member, item, start date, end date,
  min size, max size. WHERE clause built only from fixed strings; all values use '?'.
- Tested SQL injection ("whole milk'; DROP TABLE baskets; --") -> 0 rows, table intact.
- Inputs validated before reaching the database (member no., YYYY-MM-DD dates,
  quantity >= 1, item names normalised the same way as the cleaner).
- Items must exist in the catalogue before going in a basket (prevents typos creating products).
- Removing a basket's last item deletes the basket (no empty baskets).
- Adding an item already in a basket increases quantity (ON CONFLICT DO UPDATE).
- Bug found: first demo version created test member 9999, which stayed in the
  members table after its basket was deleted (3,899 members instead of 3,898).
  Fixed by using an existing member for the demo. Possible future work:
  a delete_member operation, or removing members left with no baskets.

  ## 2026-12-03: Analytics
- Repository loads data with one JOIN; BasketAnalytics analyses in pandas (SQL stays in repository).
- Popularity measured by number of baskets (not quantity) because duplicates are ambiguous;
  quantity shown alongside.
- filter() returns a new BasketAnalytics, so every analysis works on filtered data.
- Support% and confidence% used (association-rule measures) -> AI relevance.
- Findings: whole milk in 15.8% of baskets; 67% of baskets have 2 items; 205 single-item
  baskets created by duplicate merging; basket size grew in 2015; weekdays almost flat
  (dataset may be synthetic); raw "also bought" is biased toward popular items
  (other vegetables: 9.39% with milk vs 12.21% overall) -> need lift (Step 7).
- Scanning approach timings recorded as baseline for the graph comparison.

## 2026-12-05: Co-occurrence graph (Option A)
- Weighted adjacency list {item: {neighbour: count}}, extended from Activity 1.
- 167 nodes, 6,260 edges, 45.2% density.
- recommend()/top_pairs()/most_connected() use heapq for top-k: O(d log k) vs sort O(d log d).
- Lift added because raw counts are biased: whole milk's top-5 'also bought' by count all
  have lift < 1 (e.g. other vegetables 0.77). Lift ranking: brandy 2.17, softener 1.85.
- min_together threshold because lift is unstable for rare pairs.
- BFS/DFS follow only 'strong' edges (lift >= 1, 10+ baskets): with 45% density,
  unfiltered BFS reaches everything within 2 hops (meaningless).
- Correctness: graph counts identical to also_bought_scan (check = True).
- Speed: 50 queries ~83 ms (scan) vs ~2 ms (graph), ~40x faster; one-off build ~200 ms.
- First tie-break attempt (negated character codes) was hard to read and ordered
  names wrongly; replaced with heapq.nsmallest on (-score, name).
- Strongest lift only 1.65 -> associations weak; with flat weekdays, suggests synthetic data.

## 2026-12-09: Optimising the graph build
- Build took 2,223 ms on my laptop. Profiled with cProfile: ~70% of the time was
  pandas groupby iteration (a new Series per basket), not the graph code.
- Replaced with one pass over two plain lists into a dict of baskets.
- Same graph (6,260 edges, check = True); build time 2,223 ms -> <94> ms.
- Big-O unchanged; the improvement was in constant overhead.

## 2026-12-09: Charts
- 6 charts in outputs/charts/ (brief requires 3).
- One colour-blind-safe scheme: blue = data, orange = highlight only.
- Titles say what the chart shows; notes on each chart give caveats.
- Monthly chart uses two panels, not a dual y-axis (different scales mislead on one chart).
- First network chart (top 30 pairs) was unreadable: the strongest pairs mostly don't
  connect, so it was scattered lines with overlapping labels. Replaced with a bar chart
  of top pairs + a network of one DFS cluster (8 linked items).
- Tried kamada_kawai_layout but it needs scipy (not in requirements) -> spring_layout with fixed seed.
- networkx used ONLY for drawing; all graph algorithms are my own CoOccurrenceGraph.
- matplotlib 'Agg' backend + plt.close() so charts save without windows or memory leaks.

## 2026-12-09: Menu application
- main.py -> UserInterface, which holds no business logic (calls the other classes).
- _safe_run: expected errors (BasketSystemError) shown as '!' messages; unexpected errors
  logged with traceback to activity.log; the menu never crashes.
- Analytics and graph cached; cache cleared after any CRUD/reload (no stale results).
- ActivityLogger: everything to the log file, only warnings/errors to the screen.
  Existing classes needed no changes because they already used logging.getLogger(__name__).
- ReportExporter: timestamped CSV/Excel files; safe file and sheet names; clear error if
  the file is open in Excel. Full report = 9 sheets.
- Delete requires typing YES.
- Testing found: (1) invalid member number only rejected after entering all items ->
  now checked first; (2) each error printed twice (menu + logger to console) ->
  handled errors now logged at INFO (file only).
- Refactor: create_all_charts() in VisualisationService and strong_edges_within() in
  the graph, so make_charts.py and the menu share code instead of duplicating it.