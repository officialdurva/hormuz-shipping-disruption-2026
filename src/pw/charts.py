"""Before/after chart for one chokepoint: the event year against the same dates a year earlier.

One panel per value column (for example n_total and n_dry_bulk), stacked, sharing the date axis.
Thin lines are the raw daily counts; thick lines are a trailing 7-day mean.

Example:
  python -m pw.charts --choke-daily data/raw/Daily_Chokepoints_Data.csv --chokepoint Hormuz \
      --event-start 2026-03-01 --event-end 2026-12-06 --values n_total n_dry_bulk \
      --out output/hormuz_before_after.png
"""
from __future__ import annotations
import argparse
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.lines
import matplotlib.patches
import matplotlib.ticker
import matplotlib.pyplot as plt
import pandas as pd
from . import io, schema as S

# Reference palette, categorical slots 1 and 2 (validated pair), plus text and grid inks.
BASE_COLOUR, EVENT_COLOUR = "#257de0", "#f47230"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"

LABELS = {"n_total": "All vessels", "n_tanker": "Tankers", "n_dry_bulk": "Dry bulk",
          "n_container": "Container ships", "n_general_cargo": "General cargo", "n_roro": "Ro-ro",
          "n_cargo": "All cargo vessels"}


def window_means(s: pd.Series, es, ee) -> tuple[float, float]:
    """Mean daily value in the event window and in the same dates one year earlier (raw values)."""
    bs, be = es - pd.DateOffset(years=1), ee - pd.DateOffset(years=1)
    return float(s[bs:be].mean()), float(s[es:ee].mean())


def before_after(df: pd.DataFrame, chokepoint: str, event_start: str, event_end: str,
                 values: list[str], out_png: str, plot_start: str | None = None) -> pd.DataFrame:
    """Draw the chart and return the window means it printed on it, so they can be checked."""
    idc, namec, dc = S.find_col(df, S.ID, "id column"), S.find_col(df, S.NAME, "name column"), S.find_col(df, S.DATE, "date column")
    hit = df[df[namec].astype(str).str.contains(chokepoint, case=False, regex=False)]
    if hit[idc].nunique() != 1:
        raise ValueError(f"'{chokepoint}' matches {sorted(hit[namec].unique())}; give a more specific name")
    name = hit[namec].iloc[0]
    d = hit.assign(date=pd.to_datetime(hit[dc])).drop_duplicates("date", keep="last").set_index("date").sort_index()

    es, ee = pd.Timestamp(event_start), pd.Timestamp(event_end)
    ps = pd.Timestamp(plot_start) if plot_start else pd.Timestamp(year=es.year, month=1, day=1)
    year_ago = pd.DateOffset(years=1)

    fig, axes = plt.subplots(len(values), 1, figsize=(9, 3.1 * len(values) + 1.1), sharex=True, squeeze=False)
    rows = []
    for ax, col in zip(axes[:, 0], values):
        s = pd.to_numeric(d[col], errors="coerce").asfreq("D")
        base_mean, event_mean = window_means(s, es, ee)
        pct = 100 * (event_mean / base_mean - 1)
        rows.append({"value": col, "baseline_mean": base_mean, "event_mean": event_mean, "pct_change": pct})

        now = s[ps:ee]
        before = s[ps - year_ago:ee - year_ago]
        before.index = before.index + year_ago  # place last year's dates on this year's calendar
        for ser, colour, yr in [(before, BASE_COLOUR, (es - year_ago).year), (now, EVENT_COLOUR, es.year)]:
            ax.plot(ser.index, ser.values, color=colour, lw=0.8, alpha=0.35, solid_joinstyle="round")
            m = ser.rolling(7, min_periods=7).mean()
            ax.plot(m.index, m.values, color=colour, lw=2, solid_capstyle="round", solid_joinstyle="round",
                    label=f"{yr} (7-day mean)")
            last = m.dropna()
            ax.annotate(str(yr), (last.index[-1], last.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                        va="center", ha="left", fontsize=9, color=TEXT)

        ax.axvline(es, color=TEXT_2, lw=1)
        ax.text(es, 1.0, f"  {es.day} {es:%b} {es.year}", transform=ax.get_xaxis_transform(), va="top",
                ha="left", fontsize=8.5, color=TEXT_2)
        ax.set_title(f"{LABELS.get(col, col)}: mean {base_mean:.1f} a day → {event_mean:.1f} ({pct:+.0f}%), "
                     f"{es.day} {es:%b}–{ee.day} {ee:%b}", loc="left", fontsize=10.5, color=TEXT, pad=8)
        ax.set_ylim(bottom=0)
        ax.set_ylabel("Transits per day", fontsize=9, color=TEXT_2)
        ax.grid(axis="y", color=GRID, lw=1)
        ax.set_axisbelow(True)
        for side in ["top", "right", "left"]:
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(colors=TEXT_2, labelsize=8.5, length=0)

    last_ax = axes[-1, 0]
    last_ax.set_xlim(ps, ee + pd.Timedelta(days=12))
    last_ax.xaxis.set_major_locator(mdates.MonthLocator())
    last_ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    axes[0, 0].legend(loc="upper right", frameon=False, fontsize=8.5, labelcolor=TEXT)

    fig.suptitle(f"{name}: daily vessel transits, {es.year} vs the same dates in {(es - year_ago).year}",
                 x=0.02, ha="left", fontsize=13, color=TEXT, fontweight="bold")
    fig.text(0.02, 0.01, "Source: IMF PortWatch daily chokepoint transits (estimates from satellite AIS vessel data). "
             "Thin lines: raw daily counts. Thick lines: trailing 7-day mean.\nMeans on each panel use raw counts "
             f"for {es.day} {es:%b}–{ee.day} {ee:%b} against the same dates a year earlier.",
             fontsize=8, color=TEXT_2, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.06, 1, 0.97))
    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    fig.savefig(out_png, dpi=150, facecolor="white")
    plt.close(fig)
    return pd.DataFrame(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--choke-daily", required=True)
    ap.add_argument("--chokepoint", required=True, help="name fragment, e.g. 'Hormuz'")
    ap.add_argument("--event-start", required=True); ap.add_argument("--event-end", required=True)
    ap.add_argument("--values", nargs="+", default=["n_total"], help="value columns, one panel each")
    ap.add_argument("--plot-start", help="first date on the x axis (default: 1 Jan of the event year)")
    ap.add_argument("--out", required=True, help="PNG path")
    a = ap.parse_args(argv)
    res = before_after(io.load_csv(a.choke_daily), a.chokepoint, a.event_start, a.event_end, a.values, a.out,
                       a.plot_start)
    print(res.round(2).to_string(index=False))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()


def near_ports_chart(ports: pd.DataFrame, out_png: str, focus: str, event_start: str, event_end: str,
                     min_baseline: float = 1.0) -> pd.DataFrame:
    """Horizontal bars: each sizeable port near the focus chokepoint, % change against the same dates a year
    earlier (bar) and two years earlier (dot), coloured by side of the chokepoint.

    `ports` is rerouting_ports.csv: needs name, group, baseline_1y, pct_vs_1y, pct_vs_2y."""
    es, ee = pd.Timestamp(event_start), pd.Timestamp(event_end)
    d = ports[ports["group"].str.startswith("near") & (ports["baseline_1y"] >= min_baseline)].copy()
    d = d.sort_values(["group", "pct_vs_1y"], ascending=[True, False]).reset_index(drop=True)
    colours = {g: c for g, c in zip(sorted(d["group"].unique()), [BASE_COLOUR, EVENT_COLOUR])}
    fig, ax = plt.subplots(figsize=(9, 0.36 * len(d) + 1.9))
    y = range(len(d))[::-1]
    for yi, (_, r) in zip(y, d.iterrows()):
        ax.barh(yi, r["pct_vs_1y"], height=0.6, color=colours[r["group"]])
        ax.plot(r["pct_vs_2y"], yi, "o", ms=5, color=TEXT, zorder=3)
        ax.annotate(f"{r['pct_vs_1y']:+.0f}%", (min(r["pct_vs_1y"], r["pct_vs_2y"], 0), yi), xytext=(-9, 0),
                    textcoords="offset points", va="center", ha="right", fontsize=8.5, color=TEXT)
    ax.set_yticks(list(y), [f"{n}  ({b:.0f}/day)" for n, b in zip(d["name"], d["baseline_1y"])], fontsize=8.5)
    ax.axvline(0, color=TEXT_2, lw=1)
    lo = min(d["pct_vs_1y"].min(), d["pct_vs_2y"].min())
    ax.set_xlim(lo - 25, max(d["pct_vs_1y"].max(), d["pct_vs_2y"].max(), 0) + 10)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(decimals=0))
    ax.grid(axis="x", color=GRID, lw=1); ax.set_axisbelow(True)
    for side in ["top", "right", "left", "bottom"]:
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=TEXT_2, labelsize=8.5, length=0)
    names = {"behind it": "Behind the strait (Gulf side)", "far side": "Far side of the strait (Gulf of Oman)"}
    handles = [matplotlib.patches.Patch(color=c, label=names.get(g.replace(f"near {focus}: ", ""), g))
               for g, c in colours.items()]
    handles.append(matplotlib.lines.Line2D([], [], marker="o", ls="", color=TEXT, ms=5,
                                           label=f"Change against {(es - pd.DateOffset(years=2)).year}"))
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.015, 1 - 0.78 / fig.get_figheight()), ncol=3,
               frameon=False, fontsize=8.5, labelcolor=TEXT, handlelength=1.2, columnspacing=1.6)
    fig.suptitle(f"Ports near the Strait of {focus}: change in daily port calls, {es.day} {es:%b}\u2013{ee.day} {ee:%b} "
                 f"{es.year}", x=0.02, ha="left", fontsize=12.5, color=TEXT, fontweight="bold")
    fig.text(0.02, 1 - 0.62 / fig.get_figheight(), f"Bars: against the same dates in {(es - pd.DateOffset(years=1)).year}. "
             f"Ports within 600 km with at least {min_baseline:g} call a day; calls a day in brackets.",
             fontsize=8.5, color=TEXT_2, ha="left")
    fig.text(0.02, 0.01, "Source: International Monetary Fund, PortWatch (daily port calls, cleaned). "
             "Far side: east of 56.3\u00b0E, on the Gulf of Oman coast.", fontsize=8, color=TEXT_2, ha="left")
    ax.set_xticks([x for x in range(-100, 101, 20) if ax.get_xlim()[0] <= x <= ax.get_xlim()[1]])
    fig.tight_layout(rect=(0, 0.03, 1, 1 - 1.05 / fig.get_figheight()))
    fig.savefig(out_png, dpi=150, facecolor="white")
    plt.close(fig)
    return d
