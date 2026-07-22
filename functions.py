import pandas as pd
import mplfinance as mpf
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from datetime import datetime, timedelta
import numpy as np


# ── CONFIG ──────────────────────────────────────────────────────────────────
PRICE_CSV    = r"C:\Users\izzet.ahmet\Desktop\Izzet\Kodlarım\news_trading\Data\NAS100_M1_GMT3.csv"
CALENDAR_CSV = r"C:\Users\izzet.ahmet\Desktop\Izzet\Kodlarım\news_trading\Data\ff_calendar.csv"
LIMIT_DAYS   = 10   # <-- change this to however many days you want

KILLZONES = {
    "Asia":    ("03:00", "07:00", "#1a3a5c"),
    "London":  ("09:00", "12:00", "#1a4a2e"),
    "NY AM":   ("16:30", "18:00", "#4a2e1a"),
    "NY PM":   ("20:30", "23:00", "#3a1a4a"),
}
# ────────────────────────────────────────────────────────────────────────────

from datetime import datetime
import pytz

def get_ny_open_gmt3(date):
    """Returns NY AM open time in GMT+3 for a given date."""
    eastern = pytz.timezone("America/New_York")
    gmt3 = pytz.timezone("Etc/GMT-3")  # fixed offset, no DST
    
    # NY open is always 09:30 Eastern
    ny_open = eastern.localize(datetime(date.year, date.month, date.day, 9, 30))
    gmt3_open = ny_open.astimezone(gmt3)
    return gmt3_open.strftime("%H:%M")  # returns "15:30" or "16:30"

def load_price(path):
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip().str.lower()
    df["datetime"] = pd.to_datetime(df["date"] + " " + df["time"])
    df = df.set_index("datetime").sort_index()
    df = df[["open", "high", "low", "close", "tickvol"]].rename(columns={"tickvol": "volume"})
    df = df.resample("5min").agg({
        "open":   "first",
        "high":   "max",
        "low":    "min",
        "close":  "last",
        "volume": "sum",
    }).dropna()
    return df


def load_calendar(path):
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip()
    df["datetime"] = pd.to_datetime(df["Date"].str.strip() + " " + df["Time"].str.strip(),
                                    errors="coerce")
    df = df.dropna(subset=["datetime"])
    return df


def get_news_days(calendar, limit):
    dates = sorted(calendar["datetime"].dt.date.unique(), reverse=True)
    return dates[:limit]


def plot_day(price_df, calendar_df, day):
    day_dt = pd.Timestamp(day)
    start  = day_dt
    end    = day_dt + timedelta(days=1) - timedelta(seconds=1)

    day_price = price_df.loc[start:end].copy()
    if day_price.empty:
        print(f"  No price data for {day}, skipping.")
        return

    # news events for this day
    day_news = calendar_df[calendar_df["datetime"].dt.date == day].copy()

    fig, axes = plt.subplots(
        2, 1,
        figsize=(20, 10),
        gridspec_kw={"height_ratios": [4, 1]},
        facecolor="#0d0d0d"
    )
    ax_candle = axes[0]
    ax_vol    = axes[1]

    for ax in axes:
        ax.set_facecolor("#ffffffff")
        ax.tick_params(colors="#888888")
        ax.spines[:].set_color("#333333")

    # ── draw killzones ───────────────────────────────────────────────────────
    kz_patches = []
    for label, (t_start, t_end, color) in KILLZONES.items():
        kz_s = pd.Timestamp(f"{day} {t_start}")
        kz_e = pd.Timestamp(f"{day} {t_end}")

        # get x positions (index positions in the 5m data)
        idx = day_price.index
        x_s = idx.searchsorted(kz_s)
        x_e = idx.searchsorted(kz_e)
        if x_s >= len(idx):
            continue

        for ax in axes:
            ax.axvspan(x_s, x_e, alpha=0.18, color=color, zorder=0)

        kz_patches.append(mpatches.Patch(color=color, alpha=0.6, label=label))

    # ── plot candles manually (mplfinance into axes) ─────────────────────────
    mc = mpf.make_marketcolors(
        up="#26a69a", down="#ef5350",
        wick={"up": "#26a69a", "down": "#ef5350"},
        volume={"up": "#26a69a", "down": "#ef5350"},
        edge="inherit",
    )
    style = mpf.make_mpf_style(
        marketcolors=mc,
        facecolor="#0d0d0d",
        gridcolor="#1e1e1e",
        gridstyle="--",
    )

    # use mplfinance returnfig=False, pass our axes
    mpf.plot(
        day_price,
        type="candle",
        ax=ax_candle,
        volume=ax_vol,
        style=style,
        datetime_format="%H:%M",
        xrotation=0,
        warn_too_much_data=99999,
    )

    # ── news event vertical lines ────────────────────────────────────────────
    idx = day_price.index
    for _, row in day_news.iterrows():
        ts = row["datetime"]
        x_pos = idx.searchsorted(ts)
        if x_pos >= len(idx):
            continue
        ax_candle.axvline(x=x_pos, color="#000000", linewidth=1.2,
                          linestyle="--", alpha=0.85, zorder=5)
        news_label = f"{row['News'][:22]}\n{row['Currency']} {row['Time']}"
        y_top = ax_candle.get_ylim()[1]
        ax_candle.text(x_pos + 0.3, y_top * 0.998, news_label,
                       color="#000000", fontsize=6.5, va="top",
                       rotation=90, alpha=0.9, zorder=6)

    # ── legends & title ──────────────────────────────────────────────────────
    news_patch = mpatches.Patch(color="#000000", label="News Event")
    all_patches = kz_patches + [news_patch]
    ax_candle.legend(handles=all_patches, loc="upper left",
                     facecolor="#1a1a1a", edgecolor="#444", labelcolor="white",
                     fontsize=8)

    ax_candle.set_title(
        f"NAS100  |  {day}  |  5-min  (GMT+3)",
        color="white", fontsize=13, pad=10
    )
    ax_candle.set_ylabel("Price", color="#888888")
    ax_vol.set_ylabel("Vol", color="#888888")

    # x-axis labels: show HH:MM every ~12 bars (1h)
    tick_every = 12
    tick_positions = range(0, len(idx), tick_every)
    ax_vol.set_xticks(list(tick_positions))
    ax_vol.set_xticklabels(
        [idx[i].strftime("%H:%M") for i in tick_positions],
        color="#888888", fontsize=7, rotation=45
    )
    ax_candle.set_xticks([])

    plt.tight_layout()
    plt.show()


def main():
    print("Loading price data...")
    price_df = load_price(PRICE_CSV)

    print("Loading calendar data...")
    calendar_df = load_calendar(CALENDAR_CSV)

    news_days = get_news_days(calendar_df, LIMIT_DAYS)
    print(f"Plotting {len(news_days)} days (most recent first): {news_days}\n")

    for day in news_days:
        print(f"Plotting {day}...")
        plot_day(price_df, calendar_df, day)
