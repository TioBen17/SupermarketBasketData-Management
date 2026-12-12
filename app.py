import altair as alt
import pandas as pd
import streamlit as st

from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.config import AppConfig
from src.cooccurrence_graph import CoOccurrenceGraph
from src.data_cleaner import DataCleaner
from src.data_loader import DataLoader
from src.database_manager import DatabaseManager
from src.exceptions import BasketSystemError
from src.report_exporter import ReportExporter
from src.visualisation_service import VisualisationService

PRIMARY = "#257de0"     # same colours as the saved PNG charts
HIGHLIGHT = "#f47230"

st.set_page_config(page_title="Supermarket Basket Analytics", page_icon="🛒", layout="wide")


# ====================================================================
# Cached set-up
# ====================================================================

@st.cache_resource
def get_services():
    """Create the long-lived objects once per server, not on every click."""
    config = AppConfig()
    db = DatabaseManager(config.database_path)
    return config, db, BasketRepository(db), ReportExporter(config.output_dir / "exports")


@st.cache_data(show_spinner="Loading baskets...")
def load_basket_items(db_path, db_modified):
    """All basket items from the database.

    db_modified (the database file's last-modified time) is not used inside
    the function: it is part of the cache key. Any change to the database
    changes it, so every browser tab gets fresh data. (A per-tab counter is
    not enough: Streamlit's cache is shared by all tabs.)
    """
    return BasketRepository(DatabaseManager(db_path)).get_basket_items_frame()


def database_modified_time():
    return config.database_path.stat().st_mtime_ns


@st.cache_resource(show_spinner="Building item graph...")
def build_graph(_basket_items, cache_key):
    """Build the co-occurrence graph once for each combination of data + filters.

    The leading underscore tells Streamlit not to hash the DataFrame;
    cache_key (database modified time + filters) identifies it instead.
    """
    return CoOccurrenceGraph.from_dataframe(_basket_items)


def data_changed(message):
    """Call after any change to the data: show a message and redraw the page.

    The redraw reloads the data, because the database file's modified time changed.
    """
    st.session_state.flash = message
    st.rerun()


# ====================================================================
# Small chart helpers (Altair: interactive, with tooltips)
# ====================================================================

def bar_chart(df, category, value, title, color=PRIMARY, sort="-x", height=None):
    """Horizontal bar chart, largest first."""
    chart = (
        alt.Chart(df, title=title)
        .mark_bar(color=color, cornerRadiusEnd=3)
        .encode(
            x=alt.X(f"{value}:Q", title=value.replace("_", " ")),
            y=alt.Y(f"{category}:N", sort=sort, title=None, axis=alt.Axis(labelLimit=250)),
            tooltip=list(df.columns),
        )
    )
    if height:
        chart = chart.properties(height=height)
    st.altair_chart(chart, width="stretch")


def column_chart(df, category, value, title, color=PRIMARY):
    """Vertical bar chart in the order the categories are given."""
    chart = (
        alt.Chart(df, title=title)
        .mark_bar(color=color, cornerRadiusEnd=3)
        .encode(
            x=alt.X(f"{category}:O", sort=None, title=category.replace("_", " "),
                    axis=alt.Axis(labelAngle=0)),
            y=alt.Y(f"{value}:Q", title=value.replace("_", " ")),
            tooltip=list(df.columns),
        )
    )
    st.altair_chart(chart, width="stretch")


def line_chart(df, x, y, title, color=PRIMARY):
    chart = (
        alt.Chart(df, title=title)
        .mark_line(color=color, point=True, strokeWidth=2)
        .encode(
            x=alt.X(f"{x}:N", title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y(f"{y}:Q", title=y.replace("_", " "), scale=alt.Scale(zero=True)),
            tooltip=list(df.columns),
        )
    )
    st.altair_chart(chart, width="stretch")


# ====================================================================
# Start-up: services, database, session state
# ====================================================================

try:
    config, db, repo, exporter = get_services()
except BasketSystemError as exc:
    st.error(f"Configuration problem: {exc}")
    st.stop()

st.session_state.setdefault("flash", None)

st.title("🛒 Supermarket Basket Analytics")

if st.session_state.flash:
    st.success(st.session_state.flash)
    st.session_state.flash = None


def rebuild_database():
    raw_df = DataLoader(config.raw_data_path, config.required_columns).load()
    cleaner = DataCleaner(config.date_format)
    db.load_clean_data(cleaner.clean(raw_df))
    return cleaner.report


if not config.database_path.is_file():
    st.info("No database yet. Build it from the raw CSV to get started.")
    if st.button("Build database", type="primary"):
        try:
            report = rebuild_database()
            data_changed(f"Database built: {report.baskets:,} baskets.")
        except BasketSystemError as exc:
            st.error(str(exc))
    st.stop()

db_modified = database_modified_time()
all_items = load_basket_items(str(config.database_path), db_modified)


# ====================================================================
# Sidebar: filters
# ====================================================================

with st.sidebar:
    st.header("Filters")
    st.caption("Every tab except 'Search & manage' uses these filters.")

    first, last = all_items["purchase_date"].min().date(), all_items["purchase_date"].max().date()
    date_range = st.date_input("Date range", value=(first, last), min_value=first, max_value=last)
    # while the user is picking, date_input briefly returns only one date
    start_date, end_date = (date_range if len(date_range) == 2 else (date_range[0], last))

    member_text = st.text_input("Member number", placeholder="All members")
    min_size = st.slider("Minimum items in basket", 1, 10, 1)

    st.divider()
    st.header("Data")
    if st.button("Rebuild database from CSV", help="Re-run loading and cleaning; undoes any edits"):
        try:
            report = rebuild_database()
            data_changed(f"Database rebuilt: {report.baskets:,} baskets.")
        except BasketSystemError as exc:
            st.error(str(exc))

try:
    member_id = int(member_text) if member_text.strip() else None
except ValueError:
    st.sidebar.error("Member number must be a whole number.")
    st.stop()

try:
    analytics = BasketAnalytics(all_items).filter(
        start_date=start_date, end_date=end_date, member_id=member_id,
        min_size=min_size if min_size > 1 else None,
    )
except BasketSystemError:
    st.warning("No baskets match these filters. Try widening them.")
    st.stop()

filter_key = (db_modified, str(start_date), str(end_date), member_id, min_size)
graph = build_graph(analytics.data, filter_key)
k = config.top_k


# ====================================================================
# Tabs
# ====================================================================

tab_overview, tab_items, tab_trends, tab_recs, tab_manage, tab_export = st.tabs(
    ["Overview", "Items & members", "Trends", "Recommendations", "Search & manage", "Export"]
)

# ---- Overview ----
with tab_overview:
    overview = analytics.overview()
    cols = st.columns(5)
    cols[0].metric("Baskets", f"{overview['baskets']:,}")
    cols[1].metric("Members", f"{overview['unique_members']:,}")
    cols[2].metric("Products", overview["unique_items"])
    cols[3].metric("Avg items per basket", overview["avg_basket_size"])
    cols[4].metric("Items bought", f"{overview['total_records']:,}")
    st.caption(f"{overview['first_date']} to {overview['last_date']}")

    left, right = st.columns(2)
    with left:
        bar_chart(analytics.item_popularity(k), "item_name", "baskets", f"Top {k} items by baskets")
    with right:
        sizes = analytics.basket_size_distribution()
        column_chart(sizes, "basket_size", "baskets", "Baskets by number of distinct items")

# ---- Items & members ----
with tab_items:
    left, right = st.columns(2)
    with left:
        st.subheader("Most popular items")
        st.dataframe(analytics.item_popularity(k), hide_index=True, width="stretch")
        st.subheader("Least popular items")
        st.dataframe(analytics.item_popularity(k, least=True), hide_index=True, width="stretch")
    with right:
        st.subheader("Most active members")
        st.dataframe(analytics.most_active_members(k), hide_index=True, width="stretch")
        st.subheader("Most common pairs")
        st.dataframe(pd.DataFrame(graph.top_pairs(k)), hide_index=True, width="stretch")

# ---- Trends ----
with tab_trends:
    monthly = analytics.activity_over_time("M")
    monthly["items_per_basket"] = (monthly["items"] / monthly["baskets"]).round(2)
    left, right = st.columns(2)
    with left:
        line_chart(monthly, "period", "baskets", "Baskets per month")
    with right:
        line_chart(monthly, "period", "items_per_basket", "Average items per basket", color=HIGHLIGHT)
    column_chart(analytics.activity_by_weekday(), "weekday", "baskets", "Baskets by day of the week")

# ---- Recommendations ----
with tab_recs:
    stats = st.columns(3)
    stats[0].metric("Items (nodes)", graph.node_count)
    stats[1].metric("Pairs (edges)", f"{graph.edge_count:,}")
    stats[2].metric("Density", f"{graph.density():.1%}")

    popular = list(analytics.item_popularity(graph.node_count)["item_name"])
    left, right = st.columns([1, 2])
    with left:
        item = st.selectbox("Customers who bought...", popular)
        metric = st.radio("Rank by", ["lift", "count", "confidence"], horizontal=True,
                          help="Lift > 1 means bought together more often than chance. "
                               "Count favours items that are popular anyway.")
        # fixed default: if the default changed with the metric, Streamlit would treat it
        # as a new widget and reset the user's choice every time they switched
        min_together = st.slider("Minimum baskets together", 1, 50, 10, key="min_together",
                                 help="Ignore pairs seen in fewer baskets (lift is unreliable for rare pairs)")
    with right:
        recs = pd.DataFrame(graph.recommend(item, k, metric=metric, min_together=min_together))
        if recs.empty:
            st.info("No items meet these settings. Lower 'Minimum baskets together'.")
        else:
            score = {"lift": "lift", "count": "baskets_together", "confidence": "confidence_pct"}[metric]
            bar_chart(recs, "item", score, f"...also bought (ranked by {metric})",
                      color=HIGHLIGHT if metric == "count" else PRIMARY)
            st.dataframe(recs, hide_index=True, width="stretch")

    st.divider()
    st.subheader("Exploring the graph")
    st.caption("These follow only strong links: lift ≥ 1 and bought together in at least 10 baskets.")
    col_bfs, col_path = st.columns(2)
    with col_bfs:
        related = graph.related_items_bfs(item, max_depth=2)
        st.markdown(f"**Related to _{item}_ within 2 links (breadth-first search)**")
        if related:
            st.dataframe(pd.DataFrame({"item": related.keys(), "links_away": related.values()}),
                         hide_index=True, width="stretch", height=250)
        else:
            st.write("No strong links.")
    with col_path:
        goal = st.selectbox("Shortest link from the item above to...", popular, index=min(1, len(popular) - 1))
        path = graph.shortest_path_bfs(item, goal)
        st.markdown(" → ".join(f"**{p}**" for p in path) if path else "No path of strong links.")

    with st.expander("Groups of strongly linked items (depth-first search)"):
        groups = graph.item_groups_dfs(min_lift=1.3, min_together=10)
        st.dataframe(pd.DataFrame([{"size": len(g), "items": ", ".join(g)} for g in groups]),
                     hide_index=True, width="stretch")

# ---- Search & manage ----
with tab_manage:
    st.caption("Searches and changes here work on the whole database, not the sidebar filters.")
    item_names = repo.list_items()

    with st.form("search"):
        st.subheader("Search baskets")
        c1, c2, c3 = st.columns(3)
        s_member = c1.text_input("Member number")
        s_item = c2.selectbox("Contains item", ["(any)"] + item_names)
        s_limit = c3.number_input("Maximum results", 1, 1000, 50)
        c4, c5, c6, c7 = st.columns(4)
        s_from = c4.text_input("From date", placeholder="YYYY-MM-DD")
        s_to = c5.text_input("To date", placeholder="YYYY-MM-DD")
        s_min = c6.number_input("Min items", 0, 20, 0, help="0 = no minimum")
        s_max = c7.number_input("Max items", 0, 20, 0, help="0 = no maximum")
        if st.form_submit_button("Search", type="primary"):
            try:
                rows = repo.search_baskets(
                    member_id=s_member or None,
                    item_name=None if s_item == "(any)" else s_item,
                    start_date=s_from or None, end_date=s_to or None,
                    min_size=s_min or None, max_size=s_max or None, limit=int(s_limit),
                )
                st.write(f"{len(rows)} basket(s) found")
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            except BasketSystemError as exc:
                st.error(str(exc))

    st.subheader("Manage baskets")
    add_col, edit_col = st.columns(2)

    with add_col, st.form("add_basket", clear_on_submit=True):
        st.markdown("**Add a new basket**")
        a_member = st.number_input("Member number", 1, 999_999, 1000)
        a_date = st.date_input("Date", value=last)
        a_items = st.multiselect("Items (quantity 1 each - change it on the right)", item_names)
        if st.form_submit_button("Add basket"):
            try:
                basket_id = repo.add_basket(int(a_member), a_date.isoformat(), {i: 1 for i in a_items})
                data_changed(f"Created basket {basket_id}.")
            except BasketSystemError as exc:
                st.error(str(exc))

    with edit_col, st.form("edit_basket"):
        st.markdown("**Change an existing basket**")
        e_basket = st.text_input("Basket ID", placeholder="e.g. 1000_20150315")
        e_action = st.radio("Action", ["Add item", "Set quantity", "Remove item", "Delete basket"],
                            horizontal=True)
        e_item = st.selectbox("Item", item_names)
        e_qty = st.number_input("Quantity", 1, 100, 1)
        e_confirm = st.checkbox("I understand deleting a basket cannot be undone")
        if st.form_submit_button("Apply"):
            try:
                if e_action == "Add item":
                    repo.add_item_to_basket(e_basket, e_item, int(e_qty))
                elif e_action == "Set quantity":
                    repo.update_quantity(e_basket, e_item, int(e_qty))
                elif e_action == "Remove item":
                    repo.remove_item_from_basket(e_basket, e_item)
                elif not e_confirm:
                    raise BasketSystemError("Tick the box to confirm the deletion")
                else:
                    repo.delete_basket(e_basket)
                data_changed(f"{e_action}: done for basket {e_basket}.")
            except BasketSystemError as exc:
                st.error(str(exc))

    with st.expander("View one basket"):
        v_basket = st.text_input("Basket ID to view", placeholder="e.g. 1000_20150315")
        if v_basket:
            try:
                basket = repo.get_basket(v_basket)
                st.write(f"Member **{basket['member_id']}**, {basket['purchase_date']}")
                st.dataframe(pd.DataFrame({"item": basket["items"].keys(),
                                           "quantity": basket["items"].values()}), hide_index=True)
            except BasketSystemError as exc:
                st.error(str(exc))

# ---- Export ----
with tab_export:
    st.subheader("Download the filtered data")
    st.download_button("Download CSV", analytics.data.to_csv(index=False).encode("utf-8"),
                       file_name="filtered_basket_data.csv", mime="text/csv")

    st.subheader("Full analytics report")
    if st.button("Create Excel report"):
        try:
            overview_table = pd.DataFrame(list(analytics.overview().items()), columns=["measure", "value"])
            st.session_state.report_path = exporter.export_excel({
                "Overview": overview_table.astype(str),
                "Top items": analytics.item_popularity(k),
                "Least popular items": analytics.item_popularity(k, least=True),
                "Active members": analytics.most_active_members(k),
                "Monthly activity": analytics.activity_over_time("M"),
                "Weekday activity": analytics.activity_by_weekday(),
                "Basket sizes": analytics.basket_size_distribution(),
                "Top pairs (count)": graph.top_pairs(k),
                "Top pairs (lift)": graph.top_pairs(k, metric="lift", min_together=15),
            }, "basket_analytics_report")
        except BasketSystemError as exc:
            st.error(str(exc))
    report_path = st.session_state.get("report_path")
    if report_path and report_path.is_file():
        st.download_button("Download Excel report", report_path.read_bytes(), file_name=report_path.name,
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    st.subheader("Chart images for the report")
    if st.button("Save PNG charts"):
        try:
            paths = VisualisationService(config.output_dir / "charts").create_all_charts(analytics, graph, k)
            st.success(f"{len(paths)} charts saved to {config.output_dir / 'charts'}")
        except BasketSystemError as exc:
            st.error(str(exc))