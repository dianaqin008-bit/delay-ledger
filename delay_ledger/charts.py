"""Plotly figures for the app. Each function takes a query result and returns a figure.

Every chart shows the same measure, train-delay minutes, so every chart uses
the same blue. Grey marks context: the lines or the year not selected.
"""

from __future__ import annotations

import textwrap

import pandas as pd
import plotly.graph_objects as go

BLUE = "#257de0"
NEUTRAL = "#9c9c9c"  # context: the other lines, the other year
GRID = "rgba(128,128,128,0.2)"
# One hue, light to dark, for the heatmap: more minutes is darker.
BLUE_RAMP = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]

DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _base_layout(fig: go.Figure, height: int = 360) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        showlegend=False,
    )
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def _wrap(label: str, width: int = 30) -> str:
    """Break a long axis label over at most two lines."""
    lines = textwrap.wrap(label, width=width, max_lines=2, placeholder="...")
    return "<br>".join(lines)


def ranked_bars(
    table: pd.DataFrame,
    label_column: str,
    label_title: str,
    highlight: list[bool] | None = None,
) -> go.Figure:
    """Horizontal bars of delay minutes, in the order of the table (largest first).

    `table` needs `delay_minutes`, `delays` and the column named by
    `label_column` (a station, a cause or a line). Every bar is blue because
    every bar is the same measure. Pass `highlight`, one True or False per
    row, to grey out the rows that are only there for context.
    """
    if highlight is None:
        highlight = [True] * len(table)
    colours = [BLUE if keep else NEUTRAL for keep in highlight]
    labels = [_wrap(str(label)) for label in table[label_column]]
    fig = go.Figure(
        go.Bar(
            x=table["delay_minutes"],
            y=labels,
            orientation="h",
            marker=dict(color=colours, cornerradius=4),
            text=[f"{minutes:,.0f}" for minutes in table["delay_minutes"]],
            textposition="outside",
            textfont=dict(size=12),
            cliponaxis=False,
            customdata=table["delays"],
            hovertemplate="%{x:,.0f} delay minutes from %{customdata:,} delays<extra></extra>",
        )
    )
    fig.update_layout(bargap=0.35)
    fig.update_xaxes(
        title_text="Train-delay minutes",
        tickformat=",.0f",
        showgrid=True,
        gridcolor=GRID,
        range=[0, float(table["delay_minutes"].max()) * 1.15],
    )
    # autorange="reversed" puts the first row of the table at the top
    fig.update_yaxes(
        title_text=label_title,
        showgrid=False,
        type="category",
        autorange="reversed",
        tickfont=dict(size=11),
    )
    # 30 pixels a row keeps the bars thin however many rows there are
    return _base_layout(fig, height=30 * len(table) + 90)


def hour_day_heatmap(table: pd.DataFrame) -> go.Figure:
    """Delay minutes by hour of day (across) and day of week (down)."""
    grid = (
        table.pivot(index="day_of_week", columns="hour", values="delay_minutes")
        .reindex(index=DAY_ORDER, columns=range(24))
        .fillna(0)
        .astype(float)
    )
    fig = go.Figure(
        go.Heatmap(
            z=grid.values,
            x=[f"{hour:02d}" for hour in grid.columns],
            y=list(grid.index),
            colorscale=[[i / (len(BLUE_RAMP) - 1), c] for i, c in enumerate(BLUE_RAMP)],
            zmin=0,
            xgap=2,
            ygap=2,
            colorbar=dict(title=dict(text="Delay<br>minutes"), thickness=12, tickformat=",.0f"),
            hovertemplate="%{y} %{x}:00 to %{x}:59<br>%{z:,.0f} delay minutes<extra></extra>",
        )
    )
    fig.update_xaxes(title_text="Hour the delay started (24-hour clock)", type="category")
    fig.update_yaxes(autorange="reversed", showgrid=False)  # Monday at the top
    return _base_layout(fig, height=330)


def running_total(table: pd.DataFrame, selected_year: int) -> go.Figure:
    """Running total of delay minutes through the year, one line per year.

    The selected year is blue and the other years are grey context.
    """
    fig = go.Figure()
    years = sorted(table["year"].unique(), key=lambda year: year == selected_year)
    for year in years:  # the selected year is drawn last, on top
        rows = table[table["year"] == year].sort_values("month")
        selected = year == selected_year
        colour = BLUE if selected else NEUTRAL
        # Only the selected year gets an end dot and an end label. The yearly
        # totals are close, so two labels would sit on top of each other; the
        # legend, the hover and the table carry the other year.
        end_label = f"{rows['running_total'].iloc[-1]:,.0f}" if selected else ""
        fig.add_trace(
            go.Scatter(
                x=[MONTH_LABELS[month - 1] for month in rows["month"]],
                y=rows["running_total"],
                name=str(year),
                mode="lines+markers+text",
                line=dict(color=colour, width=2),
                marker=dict(size=[0] * (len(rows) - 1) + [8 if selected else 0], color=colour),
                text=[""] * (len(rows) - 1) + [end_label],
                textposition="middle right",
                textfont=dict(size=12),
                cliponaxis=False,
                customdata=rows["delay_minutes"],
                hovertemplate=(
                    f"{year}: " + "%{y:,.0f} so far, %{customdata:,.0f} this month<extra></extra>"
                ),
            )
        )
    fig.update_xaxes(categoryorder="array", categoryarray=MONTH_LABELS)
    fig.update_yaxes(
        title_text="Train-delay minutes since January",
        tickformat=",.0f",
        rangemode="tozero",
    )
    fig = _base_layout(fig)
    fig.update_layout(
        hovermode="x unified",
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        margin=dict(l=10, r=60, t=50, b=10),
    )
    return fig
