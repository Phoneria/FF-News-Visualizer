"""Data loading utilities for the news-event backtester.

Handles:
  - loading the news calendar CSV (Currency, News, Actual, Forecast, Previous, Date, Time)
  - parsing Actual/Forecast/Previous strings ("57K", "0.5%", "<0.75%", "382B") into floats
  - discovering available symbols under Data/<SYMBOL>/
  - mapping a currency code (USD, EUR, ...) to every symbol that contains it
  - loading a symbol's M1/M5/H1 OHLCV CSV
"""
import glob
import os

import numpy as np
import pandas as pd

NEWS_CSV_CANDIDATES = [
    "forex_factory_calendar.csv",
    "ff_news.csv",
    "ff_calendar_merged.csv",
    "ff_calendar.csv",
]
TIMEFRAMES = ("M1", "M5", "H1")


def find_news_csv(data_dir: str) -> str:
    # The newly generated calendar lives in the project root, one level above Data/.
    # Keep Data/ff_news.csv as a fallback so older setups continue to work.
    locations = [data_dir, os.path.dirname(os.path.abspath(data_dir))]
    for name in NEWS_CSV_CANDIDATES:
        for location in locations:
            p = os.path.join(location, name)
            if os.path.exists(p):
                return p
    for location in locations:
        matches = glob.glob(os.path.join(location, "*news*.csv")) + glob.glob(
            os.path.join(location, "*calendar*.csv")
        )
        if matches:
            return matches[0]
    raise FileNotFoundError(f"No news calendar CSV found in {data_dir}")


def parse_numeric(val):
    """Turn '57K', '0.5%', '<0.75%', '382B', 'Pass', '' -> float or NaN."""
    if val is None:
        return np.nan
    s = str(val).strip()
    if s == "" or s.lower() == "nan":
        return np.nan
    s = s.replace("<", "").replace(">", "").replace(",", "")
    mult = 1.0
    if s.endswith("%"):
        s = s[:-1]
    elif s and s[-1] in "KMBT":
        mult = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}[s[-1]]
        s = s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return np.nan


def load_news(data_dir: str) -> pd.DataFrame:
    path = find_news_csv(data_dir)
    df = pd.read_csv(path, dtype=str)

    # Accept both the original app schema and the normalized CSV generated from
    # forex_factory_calendar.txt.
    aliases = {
        "date": "Date",
        "time": "Time",
        "currency": "Currency",
        "event": "News",
        "actual": "Actual",
        "forecast": "Forecast",
        "previous": "Previous",
    }
    df = df.rename(columns={col: aliases.get(col.strip().lower(), col) for col in df.columns})
    required = ["Date", "Time", "Currency", "News", "Actual", "Forecast", "Previous"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"News CSV is missing required columns: {', '.join(missing)}")

    df["Date"] = df["Date"].str.strip()
    df["Time"] = df["Time"].str.strip()
    combined = df["Date"] + " " + df["Time"]
    iso_dates = df["Date"].str.match(r"^\d{4}-\d{2}-\d{2}$", na=False)
    df["Datetime"] = pd.NaT
    df.loc[iso_dates, "Datetime"] = pd.to_datetime(
        combined[iso_dates], format="%Y-%m-%d %H:%M", errors="coerce"
    )
    df.loc[~iso_dates, "Datetime"] = pd.to_datetime(
        combined[~iso_dates], format="%b %d, %Y %I:%M%p", errors="coerce"
    )
    df["ActualNum"] = df["Actual"].apply(parse_numeric)
    df["ForecastNum"] = df["Forecast"].apply(parse_numeric)
    df["PreviousNum"] = df["Previous"].apply(parse_numeric)
    df["Diff"] = df["ForecastNum"] - df["ActualNum"]
    df = df.dropna(subset=["Datetime"]).sort_values("Datetime").reset_index(drop=True)
    # Use one consistent display format regardless of which source schema was loaded.
    df["Date"] = df["Datetime"].dt.strftime("%b %d, %Y")
    df["Time"] = df["Datetime"].dt.strftime("%I:%M%p").str.lstrip("0").str.lower()
    df.attrs["source_path"] = path
    return df


def list_symbols(data_dir: str) -> list[str]:
    symbols = []
    if not os.path.isdir(data_dir):
        return symbols
    for name in sorted(os.listdir(data_dir)):
        full = os.path.join(data_dir, name)
        if not os.path.isdir(full):
            continue
        if any(os.path.exists(os.path.join(full, f"{name}_{tf}.csv")) for tf in TIMEFRAMES):
            symbols.append(name)
    return symbols


# Extra symbols to associate with a currency beyond plain substring matching
# (e.g. indices whose ticker doesn't contain the currency code).
EXTRA_CURRENCY_SYMBOLS = {
    "USD": ["NAS100", "SP500"],
    "JPY": ["JPN225"],
    "GBP": ["UK100"],
}


def symbols_for_currency(currency: str, symbols: list[str]) -> list[str]:
    currency = currency.upper()
    matched = [s for s in symbols if currency in s.upper()]
    for extra in EXTRA_CURRENCY_SYMBOLS.get(currency, []):
        if extra in symbols and extra not in matched:
            matched.append(extra)
    return matched


def price_path(data_dir: str, symbol: str, timeframe: str) -> str:
    return os.path.join(data_dir, symbol, f"{symbol}_{timeframe}.csv")


def load_price(data_dir: str, symbol: str, timeframe: str) -> pd.DataFrame | None:
    path = price_path(data_dir, symbol, timeframe)
    if not os.path.exists(path):
        return None
    df = pd.read_csv(
        path,
        dtype={
            "OPEN": "float64",
            "HIGH": "float64",
            "LOW": "float64",
            "CLOSE": "float64",
            "TICKVOL": "float64",
            "VOL": "float64",
            "SPREAD": "float64",
        },
    )
    df["Datetime"] = pd.to_datetime(df["DATE"] + " " + df["TIME"], format="%Y.%m.%d %H:%M:%S")
    df = df.sort_values("Datetime").reset_index(drop=True)
    return df
