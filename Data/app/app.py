"""News-event backtesting UI.

Run with:
    streamlit run app.py

By default it looks for data one directory above this file (Data/), i.e.
Data/ff_news.csv and Data/<SYMBOL>/<SYMBOL>_M1.csv etc. Override with the
FF_DATA_DIR environment variable if your data lives elsewhere.
"""
import os
from datetime import date

import streamlit as st

from charting import PLOTLY_CONFIG, build_candlestick, get_window
from data_loader import list_symbols, load_news, load_price, symbols_for_currency
from filters import filter_news

DATA_DIR = os.environ.get(
    "FF_DATA_DIR", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

st.set_page_config(page_title="News Event Backtester", layout="wide")


@st.cache_data(show_spinner="Loading news calendar...")
def get_news(data_dir):
    return load_news(data_dir)


@st.cache_data(show_spinner=False)
def get_symbols(data_dir):
    return list_symbols(data_dir)


@st.cache_data(show_spinner="Loading price data...")
def get_price(data_dir, symbol, timeframe):
    return load_price(data_dir, symbol, timeframe)


def parse_float_or_none(s):
    s = (s or "").strip()
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def build_range(min_str, max_str):
    """Returns (lo, hi) with -inf/inf for a blank side, or None if both sides are blank
    (meaning: don't apply this filter at all)."""
    lo = parse_float_or_none(min_str)
    hi = parse_float_or_none(max_str)
    if lo is None and hi is None:
        return None
    return (lo if lo is not None else float("-inf"), hi if hi is not None else float("inf"))


def main():
    st.title("News Event Backtester")

    if not os.path.isdir(DATA_DIR):
        st.error(f"Data directory not found: {DATA_DIR}")
        return

    news_df = get_news(DATA_DIR)
    symbols = get_symbols(DATA_DIR)

    if news_df.empty:
        st.error("News calendar loaded but has no rows.")
        return
    if not symbols:
        st.error(f"No symbol folders found under {DATA_DIR}.")
        return

    source_path = news_df.attrs.get("source_path")
    if source_path:
        st.caption(f"News source: {source_path} ({len(news_df):,} chartable events)")

    st.subheader("Filters")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        currency = st.selectbox("Currency *", sorted(news_df["Currency"].dropna().unique()))
    with c2:
        news_options = sorted(
            news_df.loc[news_df["Currency"] == currency, "News"].dropna().unique()
        )
        news_type = st.selectbox("News *", news_options)
    with c3:
        bar_range = st.number_input("Bar Range", min_value=1, max_value=500, value=20, step=1)
    with c4:
        timeframes = st.multiselect("Graph Timeframe", ["M1", "M5", "H1"], default=["M5"])

    matching_symbols = symbols_for_currency(currency, symbols)
    if not matching_symbols:
        st.error(f"No price data found for currency {currency}.")
        return

    symbol_choice = st.multiselect(
        "Pair(s) to Visualize *",
        matching_symbols,
        default=[],
        help="Required — pick at least one symbol before applying filters.",
    )
    if not symbol_choice:
        st.warning("Select at least one pair to visualize before applying filters.")

    c5, c6 = st.columns(2)
    min_dt = news_df["Datetime"].min().date()
    max_dt = news_df["Datetime"].max().date()
    default_start = date(2020, 1, 3)
    if default_start < min_dt:
        default_start = min_dt
    elif default_start > max_dt:
        default_start = max_dt
    with c5:
        start_date = st.date_input(
            "Start Date", value=default_start, min_value=min_dt, max_value=max_dt
        )
    with c6:
        end_date = st.date_input("End Date", value=max_dt, min_value=min_dt, max_value=max_dt)

    st.caption("Acceptable value ranges — leave a box blank to skip that filter")
    c7, c8, c9 = st.columns(3)
    with c7:
        st.markdown("**Actual Value Range**")
        ac1, ac2 = st.columns(2)
        a_min_str = ac1.text_input("Min", key="actual_min", placeholder="min")
        a_max_str = ac2.text_input("Max", key="actual_max", placeholder="max")
    with c8:
        st.markdown("**Forecast Value Range**")
        fc1, fc2 = st.columns(2)
        f_min_str = fc1.text_input("Min", key="forecast_min", placeholder="min")
        f_max_str = fc2.text_input("Max", key="forecast_max", placeholder="max")
    with c9:
        st.markdown("**Forecast − Actual Range**")
        dc1, dc2 = st.columns(2)
        d_min_str = dc1.text_input("Min", key="diff_min", placeholder="min")
        d_max_str = dc2.text_input("Max", key="diff_max", placeholder="max")

    actual_range = build_range(a_min_str, a_max_str)
    forecast_range = build_range(f_min_str, f_max_str)
    diff_range = build_range(d_min_str, d_max_str)

    max_events = st.number_input(
        "Max events to chart (performance guard, full match list is always shown below)",
        min_value=1,
        max_value=300,
        value=20,
        step=1,
    )

    search = st.button("Apply Filters", type="primary", disabled=not symbol_choice)

    if not search:
        st.info("Set your filters and click Apply Filters.")
        return

    if not timeframes:
        st.warning("Select at least one Graph Timeframe.")
        return

    matched = filter_news(
        news_df,
        currency,
        news_type,
        start_date,
        end_date,
        actual_range=actual_range,
        forecast_range=forecast_range,
        diff_range=diff_range,
    )

    st.subheader(f"Matched Events ({len(matched)})")
    st.dataframe(
        matched[["Date", "Time", "Currency", "News", "Actual", "Forecast", "Previous"]],
        use_container_width=True,
    )

    if matched.empty:
        st.warning("No events match these filters.")
        return

    st.subheader("Event Charts")
    st.caption(
        f"Each chart shows {bar_range} bars before and {bar_range} bars after the event "
        "(orange dashed line = event bar). Scroll to zoom, drag to pan, use the draw-line "
        "tool in the chart toolbar to measure price/time changes."
    )

    to_chart = matched.head(int(max_events))
    if len(to_chart) < len(matched):
        st.info(
            f"Charting the first {len(to_chart)} of {len(matched)} matched events. "
            "Increase 'Max events to chart' to see more."
        )

    for _, row in to_chart.iterrows():
        event_label = (
            f"{row['Date']} {row['Time']} — {row['Currency']} {row['News']} "
            f"(A: {row['Actual']}, F: {row['Forecast']}, P: {row['Previous']})"
        )
        with st.expander(event_label, expanded=False):
            for symbol in symbol_choice:
                for tf in timeframes:
                    price_df = get_price(DATA_DIR, symbol, tf)
                    if price_df is None:
                        st.warning(f"No {tf} data file for {symbol}.")
                        continue
                    window, event_idx = get_window(price_df, row["Datetime"], int(bar_range))
                    if window is None or window.empty:
                        st.warning(f"No price bars around this event for {symbol} {tf}.")
                        continue
                    if len(window) < 2 * int(bar_range) + 1:
                        st.caption(
                            f"{symbol} {tf}: only {len(window)} bars available near this event "
                            "(data edge / gap)."
                        )
                    fig = build_candlestick(window, event_idx, f"{symbol} {tf}")
                    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


if __name__ == "__main__":
    main()
