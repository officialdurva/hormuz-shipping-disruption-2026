"""Where else did traffic change? Rerouting checks and a second baseline.

Three questions, answered descriptively (the data shows where traffic changed, not why):
  1. Does the result hold against a second baseline (same dates two years earlier)?
  2. Near the focus chokepoint, do ports on the far side of it (reached without passing through) differ from
     ports behind it?
  3. Which ports and chokepoints gained the most traffic in the event window?

Example:
  python -m pw.rerouting --ports-daily data/raw/Daily_Ports_Data.csv --ports-meta data/raw/PortWatch_ports_database.csv \
      --choke-daily data/raw/Daily_Chokepoints_Data.csv --choke-meta data/raw/PortWatch_chokepoints_database.csv \
      --event-start 2026-03-01 --event-end 2026-12-04 --focus Hormuz --radius-km 600 --outside-east-of 56.3
"""
from __future__ import annotations
import argparse
import os
import pandas as pd
from . import charts, geo, io, schema as S
from .quality import clean_series, window_change


def _meta(path: str) -> pd.DataFrame:
    m = io.load_csv(path)
    out = pd.DataFrame({"id": m[S.find_col(m, S.ID, "meta id")], "name": m[S.find_col(m, S.NAME, "meta name")],
                        "lat": pd.to_numeric(m[S.find_col(m, S.LAT, "latitude")], errors="coerce"),
                        "lon": pd.to_numeric(m[S.find_col(m, S.LON, "longitude")], errors="coerce")})
    if "country" in m.columns:
        out["country"] = m["country"]
    return out.dropna(subset=["lat", "lon"]).drop_duplicates("id")


def two_baselines(clean: pd.DataFrame, event_start: str, event_end: str) -> pd.DataFrame:
    """Each series' change against the same dates one year and two years earlier (cleaned values)."""
    es, ee = pd.Timestamp(event_start), pd.Timestamp(event_end)
    y1 = window_change(clean, event_start, event_end)
    y2 = window_change(clean, event_start, event_end,
                       baseline_start=str((es - pd.DateOffset(years=2)).date()),
                       baseline_end=str((ee - pd.DateOffset(years=2)).date()))
    y1 = y1.rename(columns={"baseline_mean": "baseline_1y", "pct_change": "pct_vs_1y"})
    y2 = y2.rename(columns={"baseline_mean": "baseline_2y", "pct_change": "pct_vs_2y"})
    out = y1.merge(y2[["id", "baseline_2y", "pct_vs_2y"]], on="id", how="outer")
    out["change_calls_per_day"] = out["event_mean"] - out["baseline_1y"]
    # placebo: the two baseline years against each other, when nothing unusual happened
    out["placebo_1y_vs_2y"] = 100 * (out["baseline_1y"] / out["baseline_2y"] - 1)
    return out


def history_range(clean: pd.DataFrame, event_start: str, event_end: str, value: str = "clean") -> pd.DataFrame:
    """Mean over the same calendar dates in the event year and in every earlier year the data fully covers,
    so the event can be compared with the normal range of past years."""
    es, ee = pd.Timestamp(event_start), pd.Timestamp(event_end)
    cols = {}
    for y in sorted(clean["date"].dt.year.unique()):
        off = pd.DateOffset(years=es.year - y)
        s, e = es - off, ee - off
        if s < clean["date"].min() or e > clean["date"].max():
            continue
        cols[y] = clean[(clean["date"] >= s) & (clean["date"] <= e)].groupby("id")[value].mean()
    t = pd.DataFrame(cols)
    past = t.drop(columns=es.year)
    out = pd.DataFrame({"event_mean": t[es.year], "past_min": past.min(axis=1), "past_max": past.max(axis=1),
                        "past_mean": past.mean(axis=1), "past_sd": past.std(axis=1),
                        "past_years": past.notna().sum(axis=1),
                        "first_past_year": min(past.columns), "last_past_year": max(past.columns)})
    out["z_score"] = (out["event_mean"] - out["past_mean"]) / out["past_sd"]
    out["outside_past_range"] = (out["event_mean"] < out["past_min"]) | (out["event_mean"] > out["past_max"])
    out.index.name = "id"
    return out.reset_index()


def window_volumes(daily: pd.DataFrame, groups: pd.Series, columns: list[str], event_start: str,
                   event_end: str) -> pd.DataFrame:
    """Combined mean daily volume per group (raw values) in the event window and the two baseline windows."""
    es, ee = pd.Timestamp(event_start), pd.Timestamp(event_end)
    d = daily.assign(date=pd.to_datetime(daily["date"]), group=daily["portid"].map(groups)).dropna(subset=["group"])
    rows = []
    for label, k in [("2 years earlier", 2), ("1 year earlier", 1), ("event", 0)]:
        s, e = es - pd.DateOffset(years=k), ee - pd.DateOffset(years=k)
        w = d[(d["date"] >= s) & (d["date"] <= e)]
        days = (e - s).days + 1
        for col in columns:
            for g, x in w.groupby("group"):
                rows.append({"window": label, "group": g, "measure": col, "mean_per_day": x[col].sum() / days})
    out = pd.DataFrame(rows).pivot_table(index=["group", "measure"], columns="window", values="mean_per_day")
    out["pct_vs_1y"] = 100 * (out["event"] / out["1 year earlier"] - 1)
    out["pct_vs_2y"] = 100 * (out["event"] / out["2 years earlier"] - 1)
    return out.reset_index()


def summarise(df: pd.DataFrame, group: str, min_baseline: float = 0.0) -> pd.DataFrame:
    """Median and combined change per group, against both baselines."""
    d = df[(df["baseline_1y"] >= min_baseline)]
    rows = []
    def combined(ev, base):
        return 100 * (ev.sum() / base.sum() - 1) if base.sum() > 0 else float("nan")

    for g, x in list(d.groupby(group)) + [("all ports", d)]:
        both = x.dropna(subset=["pct_vs_1y", "pct_vs_2y"])  # same ports for both baselines
        rows.append({"group": g, "ports": len(x),
                     "median_pct_vs_1y": x["pct_vs_1y"].median(),
                     "median_pct_vs_2y": both["pct_vs_2y"].median(),
                     "combined_pct_vs_1y": combined(x["event_mean"], x["baseline_1y"]),
                     "combined_pct_vs_2y": combined(both["event_mean"], both["baseline_2y"]),
                     "ports_with_both_baselines": len(both),
                     "placebo_median_1y_vs_2y": both["placebo_1y_vs_2y"].median(),
                     "placebo_combined_1y_vs_2y": combined(both["baseline_1y"], both["baseline_2y"])})
    return pd.DataFrame(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ports-daily", required=True); ap.add_argument("--ports-meta", required=True)
    ap.add_argument("--choke-daily", required=True); ap.add_argument("--choke-meta", required=True)
    ap.add_argument("--event-start", required=True); ap.add_argument("--event-end", required=True)
    ap.add_argument("--focus", required=True, help="chokepoint name fragment, e.g. 'Hormuz'")
    ap.add_argument("--radius-km", type=float, default=600)
    ap.add_argument("--outside-east-of", type=float, required=True,
                    help="longitude east of which a nearby port is on the far side of the focus chokepoint "
                         "(56.3 for Hormuz: the Gulf of Oman coast). Check the printed list by hand.")
    ap.add_argument("--min-baseline", type=float, default=1.0, help="calls a day, for the 'sizeable ports' tables")
    ap.add_argument("--out", default="output")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    pd.set_option("display.width", 220)

    # chokepoints
    cd = io.load_csv(a.choke_daily)
    c_clean, _ = clean_series(cd, S.find_col(cd, S.ID, "id"), S.find_col(cd, S.DATE, "date"),
                              S.find_col(cd, S.VALUE, "value"))
    chokes = _meta(a.choke_meta)
    c = two_baselines(c_clean, a.event_start, a.event_end).merge(chokes[["id", "name"]], on="id")
    c = c.sort_values("change_calls_per_day")
    c.to_csv(f"{a.out}/rerouting_chokepoints.csv", index=False)
    print("Chokepoints: change in mean daily transits against both baselines")
    print(c[["name", "baseline_2y", "baseline_1y", "event_mean", "pct_vs_1y", "pct_vs_2y"]].round(1).to_string(index=False))

    hist = history_range(c_clean, a.event_start, a.event_end).merge(chokes[["id", "name"]], on="id")
    hist.sort_values("z_score").to_csv(f"{a.out}/rerouting_chokepoint_history.csv", index=False)
    print("\nChokepoints: event window against the same dates in every earlier year")
    print(hist.sort_values("z_score")[["name", "event_mean", "past_min", "past_max", "past_years", "z_score",
                                       "outside_past_range"]].round(1).to_string(index=False))

    cap_cols = [col for col in ["capacity", "capacity_tanker", "capacity_container", "capacity_dry_bulk"]
                if col in cd.columns]
    caps = []
    for col in cap_cols:  # vessel capacity (deadweight tonnes) instead of vessel counts
        cc, _ = clean_series(cd, S.find_col(cd, S.ID, "id"), S.find_col(cd, S.DATE, "date"), col)
        caps.append(two_baselines(cc, a.event_start, a.event_end).merge(chokes[["id", "name"]], on="id")
                    .assign(measure=col))
    if caps:
        cap = pd.concat(caps, ignore_index=True)
        cap.to_csv(f"{a.out}/rerouting_chokepoint_capacity.csv", index=False)
        focus_cap = cap[cap["name"].str.contains(a.focus, case=False)]
        print(f"\n{a.focus}: vessel capacity (tonnes a day) against both baselines")
        print(focus_cap[["measure", "baseline_2y", "baseline_1y", "event_mean", "pct_vs_1y", "pct_vs_2y"]]
              .round(1).to_string(index=False))

    # ports
    pdf = io.load_csv(a.ports_daily)
    p_clean, _ = clean_series(pdf, S.find_col(pdf, S.ID, "id"), S.find_col(pdf, S.DATE, "date"),
                              S.find_col(pdf, S.VALUE, "value"))
    meta = _meta(a.ports_meta)
    near = geo.nearest_chokepoint(geo.to_points(meta, "lat", "lon"), geo.to_points(chokes, "lat", "lon"), "name")
    p = two_baselines(p_clean, a.event_start, a.event_end).merge(
        pd.DataFrame(near.drop(columns="geometry")), on="id")
    is_near = p["nearest_chokepoint"].str.contains(a.focus, case=False) & (p["dist_km"] <= a.radius_km)
    p["group"] = "elsewhere"
    p.loc[is_near & (p["lon"] <= a.outside_east_of), "group"] = f"near {a.focus}: behind it"
    p.loc[is_near & (p["lon"] > a.outside_east_of), "group"] = f"near {a.focus}: far side"
    p.to_csv(f"{a.out}/rerouting_ports.csv", index=False)

    vol_cols = [col for col in ["import", "export"] if col in pdf.columns]
    if vol_cols:
        vol = window_volumes(pdf, p.set_index("id")["group"], vol_cols, a.event_start, a.event_end)
        vol.to_csv(f"{a.out}/rerouting_volumes.csv", index=False)
        print("\nEstimated trade volumes (tonnes a day, raw) by group")
        print(vol.round(1).to_string(index=False))

    print(f"\nPorts within {a.radius_km:.0f} km of '{a.focus}', split at {a.outside_east_of} deg E")
    cols = ["name", "country", "lon", "group", "baseline_2y", "baseline_1y", "event_mean", "pct_vs_1y", "pct_vs_2y"]
    print(p[is_near].sort_values(["group", "baseline_1y"], ascending=[True, False])[cols].round(1).to_string(index=False))

    summ = pd.concat([summarise(p, "group").assign(min_baseline=0.0),
                      summarise(p, "group", a.min_baseline).assign(min_baseline=a.min_baseline)], ignore_index=True)
    summ.to_csv(f"{a.out}/rerouting_summary.csv", index=False)
    print("\nSummary (median and combined change; 1y = same dates a year earlier, 2y = two years earlier)")
    print(summ.round(1).to_string(index=False))

    normal = p[(p["baseline_2y"] >= a.min_baseline) & (p["group"] == "elsewhere")]["placebo_1y_vs_2y"]
    print(f"\nNormal year-to-year change (baseline years against each other), ports elsewhere with >= "
          f"{a.min_baseline:g} call a day: 5th to 95th percentile {normal.quantile(.05):+.1f}% to {normal.quantile(.95):+.1f}%")
    pd.DataFrame({"measure": ["p05", "p25", "median", "p75", "p95"],
                  "placebo_1y_vs_2y": normal.quantile([.05, .25, .5, .75, .95]).values}).to_csv(
        f"{a.out}/rerouting_normal_variation.csv", index=False)

    big = p[(p["baseline_1y"] >= a.min_baseline)].dropna(subset=["change_calls_per_day"])
    gain = big.sort_values("change_calls_per_day", ascending=False)
    gain.to_csv(f"{a.out}/rerouting_port_gainers.csv", index=False)
    cols = ["name", "country", "nearest_chokepoint", "baseline_2y", "baseline_1y", "event_mean",
            "change_calls_per_day", "pct_vs_1y", "pct_vs_2y"]
    print(f"\nLargest rises in calls a day (ports with >= {a.min_baseline:g} a day in the baseline)")
    print(gain.head(15)[cols].round(1).to_string(index=False))
    print("\nLargest falls")
    print(gain.tail(10)[cols].round(1).to_string(index=False))

    charts.near_ports_chart(p, f"{a.out}/rerouting_near_ports.png", a.focus, a.event_start, a.event_end, a.min_baseline)
    print(f"\nWrote {a.out}/rerouting_near_ports.png")

    by_c = big.groupby("country")[["baseline_1y", "event_mean", "baseline_2y"]].sum()
    by_c["change_calls_per_day"] = by_c["event_mean"] - by_c["baseline_1y"]
    by_c["pct_vs_1y"] = 100 * (by_c["event_mean"] / by_c["baseline_1y"] - 1)
    by_c = by_c.sort_values("change_calls_per_day", ascending=False)
    by_c.to_csv(f"{a.out}/rerouting_countries.csv")
    print("\nCountries: largest rises and falls in combined calls a day")
    print(pd.concat([by_c.head(8), by_c.tail(8)]).round(1).to_string())


if __name__ == "__main__":
    main()
