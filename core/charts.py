"""Plotly-Charts: Kerzen + Durchschnitte + Bollinger, Signal-Marker, RSI, MACD."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Farbenblind-taugliche Paare (blau = steigend, orange = fallend), Linien aus fester Reihenfolge
UP, DOWN = "#257de0", "#f47230"
SERIES = {"sma20": "#00b894", "sma50": "#6a4ce2", "sma200": "#191919"}
GRID, MUTED = "rgba(128,128,128,0.18)", "#9c9c9c"


def price_chart(ind: pd.DataFrame, signals: pd.Series, title: str, dark: bool = False) -> go.Figure:
    sma200_col = "#efefef" if dark else SERIES["sma200"]
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        row_heights=[0.62, 0.19, 0.19],
                        subplot_titles=(title, "RSI (14)", "MACD (12/26/9)"))
    fig.add_trace(go.Candlestick(
        x=ind.index, open=ind["Open"], high=ind["High"], low=ind["Low"], close=ind["Close"],
        name="Kurs", increasing_line_color=UP, increasing_fillcolor=UP,
        decreasing_line_color=DOWN, decreasing_fillcolor=DOWN), row=1, col=1)
    fig.add_trace(go.Scatter(x=ind.index, y=ind["bb_upper"], line=dict(width=1, color=MUTED, dash="dot"),
                             name="Bollinger oben", hovertemplate="%{y:.2f}"), row=1, col=1)
    fig.add_trace(go.Scatter(x=ind.index, y=ind["bb_lower"], line=dict(width=1, color=MUTED, dash="dot"),
                             name="Bollinger unten", fill="tonexty", fillcolor="rgba(156,156,156,0.08)",
                             hovertemplate="%{y:.2f}"), row=1, col=1)
    for col, label in [("sma20", "SMA 20"), ("sma50", "SMA 50"), ("sma200", "SMA 200")]:
        color = sma200_col if col == "sma200" else SERIES[col]
        fig.add_trace(go.Scatter(x=ind.index, y=ind[col], line=dict(width=2, color=color),
                                 name=label, hovertemplate="%{y:.2f}"), row=1, col=1)

    # Einstiege (▲ Kauf Long, ▼ Einstieg Short) und Ausstiege (✕ Verkaufssignal) aus dem Zustand
    prev = signals.shift(1)
    marks = [
        ("Kauf Long", (signals == "LONG") & (prev != "LONG"), "triangle-up", UP, "Low", 0.985),
        ("Einstieg Short", (signals == "SHORT") & (prev != "SHORT"), "triangle-down", DOWN, "High", 1.015),
        ("Verkauf (Long beendet)", (prev == "LONG") & (signals != "LONG") & signals.notna(),
         "x", MUTED, "High", 1.03),
        ("Short eindecken", (prev == "SHORT") & (signals != "SHORT") & signals.notna(),
         "x", MUTED, "Low", 0.97),
    ]
    for name, m, sym, color, ycol, off in marks:
        if m.any():
            fig.add_trace(go.Scatter(
                x=ind.index[m], y=ind.loc[m, ycol] * off, mode="markers", name=name,
                marker=dict(symbol=sym, size=12, color=color,
                            line=dict(width=2, color="#191919" if dark else "#ffffff")),
                hovertemplate=f"{name}<br>%{{x|%d.%m.%Y}}<extra></extra>"), row=1, col=1)

    fig.add_trace(go.Scatter(x=ind.index, y=ind["rsi"], line=dict(width=2, color=SERIES["sma50"]),
                             name="RSI", hovertemplate="%{y:.1f}"), row=2, col=1)
    for lvl in (30, 70):
        fig.add_hline(y=lvl, line=dict(width=1, dash="dash", color=MUTED), row=2, col=1)

    colors = [UP if v >= 0 else DOWN for v in ind["macd_hist"].fillna(0)]
    fig.add_trace(go.Bar(x=ind.index, y=ind["macd_hist"], marker_color=colors, name="MACD-Histogramm",
                         hovertemplate="%{y:.2f}"), row=3, col=1)
    fig.add_trace(go.Scatter(x=ind.index, y=ind["macd"], line=dict(width=2, color=UP), name="MACD",
                             hovertemplate="%{y:.2f}"), row=3, col=1)
    fig.add_trace(go.Scatter(x=ind.index, y=ind["macd_signal"], line=dict(width=2, color=DOWN),
                             name="Signallinie", hovertemplate="%{y:.2f}"), row=3, col=1)

    fig.update_layout(
        height=820, hovermode="x unified", xaxis_rangeslider_visible=False,
        template="plotly_dark" if dark else "plotly_white",
        legend=dict(orientation="h", yanchor="top", y=-0.04, x=0),
        margin=dict(l=10, r=10, t=40, b=10))
    fig.update_xaxes(showgrid=False, rangebreaks=[dict(bounds=["sat", "mon"])])
    fig.update_yaxes(gridcolor=GRID)
    fig.update_yaxes(range=[0, 100], row=2, col=1)
    return fig
