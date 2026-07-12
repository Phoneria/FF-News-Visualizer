"""Filtering logic for the news calendar."""
from datetime import date

import pandas as pd


def filter_news(
    df: pd.DataFrame,
    currency: str,
    news: str,
    start_date: date,
    end_date: date,
    actual_range: tuple[float, float] | None = None,
    forecast_range: tuple[float, float] | None = None,
    diff_range: tuple[float, float] | None = None,
) -> pd.DataFrame:
    out = df[(df["Currency"] == currency) & (df["News"] == news)].copy()

    if start_date is not None:
        out = out[out["Datetime"].dt.date >= start_date]
    if end_date is not None:
        out = out[out["Datetime"].dt.date <= end_date]

    if actual_range is not None:
        lo, hi = actual_range
        out = out[out["ActualNum"].between(lo, hi)]
    if forecast_range is not None:
        lo, hi = forecast_range
        out = out[out["ForecastNum"].between(lo, hi)]
    if diff_range is not None:
        lo, hi = diff_range
        out = out[out["Diff"].between(lo, hi)]

    return out.sort_values("Datetime").reset_index(drop=True)
