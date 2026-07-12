"""Chart-window extraction + Plotly candlestick building."""
import pandas as pd
import plotly.graph_objects as go


def get_window(price_df: pd.DataFrame | None, event_dt: pd.Timestamp, bar_range: int):
    """Return (window_df, event_idx_in_window) with up to bar_range bars before
    and bar_range bars after the bar closest to event_dt (event bar included).
    Returns (None, None) if there is no price data at all.
    """
    if price_df is None or price_df.empty:
        return None, None

    idx = int(price_df["Datetime"].searchsorted(event_dt))
    idx = min(idx, len(price_df) - 1)

    lo = max(0, idx - bar_range)
    hi = min(len(price_df), idx + bar_range + 1)

    window = price_df.iloc[lo:hi].reset_index(drop=True)
    event_idx_in_window = idx - lo
    return window, event_idx_in_window


def build_candlestick(window: pd.DataFrame, event_idx: int | None, title: str) -> go.Figure:
    fig = go.Figure(
        data=[
            go.Candlestick(
                x=window["Datetime"],
                open=window["OPEN"],
                high=window["HIGH"],
                low=window["LOW"],
                close=window["CLOSE"],
                name=title,
            )
        ]
    )

    if event_idx is not None and 0 <= event_idx < len(window):
        event_time = window["Datetime"].iloc[event_idx]
        # add_shape (not add_vline) avoids known datetime-x-axis issues with add_vline
        fig.add_shape(
            type="line",
            xref="x",
            yref="paper",
            x0=event_time,
            x1=event_time,
            y0=0,
            y1=1,
            line=dict(color="orange", width=2, dash="dash"),
        )
        fig.add_annotation(
            x=event_time,
            y=1,
            yref="paper",
            text="event",
            showarrow=False,
            yshift=10,
            font=dict(color="orange"),
        )

    fig.update_layout(
        title=title,
        xaxis_rangeslider_visible=True,
        dragmode="zoom",
        hovermode="x unified",
        height=480,
        margin=dict(l=20, r=20, t=40, b=20),
    )
    fig.update_xaxes(rangeslider_thickness=0.08)
    return fig


PLOTLY_CONFIG = {
    "scrollZoom": True,
    "displaylogo": False,
    "modeBarButtonsToAdd": ["drawline", "drawopenpath", "eraseshape"],
}
