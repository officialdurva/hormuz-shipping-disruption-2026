"""End-to-end pipeline: load -> profile and clean -> measure change -> map.

Example:
  python -m pw.run --ports-daily data/raw/ports_daily.csv --ports-meta data/raw/ports_meta.csv \
      --choke-daily data/raw/choke_daily.csv --choke-meta data/raw/choke_meta.csv \
      --event-start 2026-03-01 --event-end 2026-06-30 --event-label "Hormuz disruption"
"""
from __future__ import annotations
import argparse
import json
import os
import pandas as pd
from . import geo, io, schema as S
from .quality import clean_series, cleaning_impact, window_change
from .mapmaker import build_map


def prep_daily(path: str, label: str, value_override=None):
    df = io.load_csv(path)
    print(S.describe(df, label))
    idc = S.find_col(df, S.ID, "id column")
    dc = S.find_col(df, S.DATE, "date column")
    vc = S.find_col(df, S.VALUE, "value column", value_override)
    print(f"  using id={idc}, date={dc}, value={vc}")
    return df, idc, dc, vc


def prep_meta(path: str, label: str):
    df = io.load_csv(path)
    print(S.describe(df, label))
    out = pd.DataFrame({
        "id": df[S.find_col(df, S.ID, "meta id")],
        "name": df[S.find_col(df, S.NAME, "meta name")],
        "lat": pd.to_numeric(df[S.find_col(df, S.LAT, "latitude")], errors="coerce"),
        "lon": pd.to_numeric(df[S.find_col(df, S.LON, "longitude")], errors="coerce"),
    })
    return out.dropna(subset=["lat", "lon"]).drop_duplicates("id")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ports-daily", help="optional; without it the port layer shows exposure to the nearest chokepoint only")
    ap.add_argument("--ports-meta", required=True)
    ap.add_argument("--choke-daily", required=True); ap.add_argument("--choke-meta", required=True)
    ap.add_argument("--ports-value"); ap.add_argument("--choke-value")
    ap.add_argument("--event-start", required=True); ap.add_argument("--event-end", required=True)
    ap.add_argument("--baseline-start"); ap.add_argument("--baseline-end")
    ap.add_argument("--event-label", default="event window")
    ap.add_argument("--focus-chokepoint", default="", help="name fragment, e.g. 'Hormuz'")
    ap.add_argument("--focus-km", type=float, default=500)
    ap.add_argument("--out", default="output")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    cd_df, cid, cdt, cvl = prep_daily(a.choke_daily, "choke", a.choke_value)
    pm, cm_ = prep_meta(a.ports_meta, "ports_meta"), prep_meta(a.choke_meta, "choke_meta")
    c_clean, c_rep = clean_series(cd_df, cid, cdt, cvl)
    print("Chokepoints QA:", json.dumps(c_rep.rule_counts))
    p_clean = p_rep = None
    if a.ports_daily:
        pd_df, pid, pdt, pvl = prep_daily(a.ports_daily, "ports", a.ports_value)
        p_clean, p_rep = clean_series(pd_df, pid, pdt, pvl)
        print("Ports QA:", json.dumps(p_rep.rule_counts))

    kw = dict(baseline_start=a.baseline_start, baseline_end=a.baseline_end)
    c_chg = window_change(c_clean, a.event_start, a.event_end, **kw)
    chokes = c_chg.merge(cm_, on="id")
    gc = geo.to_points(chokes, "lat", "lon")
    impact_c = cleaning_impact(c_clean, a.event_start, a.event_end, **kw)
    impact_c.to_csv(f"{a.out}/cleaning_impact_chokepoints.csv", index=False)
    chokes.sort_values("pct_change").to_csv(f"{a.out}/chokepoint_changes.csv", index=False)
    c_rep.per_series.to_csv(f"{a.out}/qa_chokepoints_by_series.csv", index=False)
    counts = {"chokepoints": c_rep.rule_counts}

    if p_clean is not None:  # full mode: each port's own traffic
        p_chg = window_change(p_clean, a.event_start, a.event_end, **kw)
        ports = p_chg.merge(pm, on="id").merge(p_rep.per_series[["id", "pct_flagged"]], on="id", how="left")
        ports_layer_label = "Ports: own change vs baseline"
        impact = cleaning_impact(p_clean, a.event_start, a.event_end, **kw)
        impact.to_csv(f"{a.out}/cleaning_impact.csv", index=False)
        p_rep.per_series.to_csv(f"{a.out}/qa_ports_by_series.csv", index=False)
        counts["ports"] = p_rep.rule_counts
    else:  # exposure mode: only static port attributes + nearest chokepoint
        ports_layer_label = "Ports: nearest chokepoint's change (exposure proxy)"
        ports = pm.copy()

    gp = geo.to_points(ports, "lat", "lon")
    near = geo.nearest_chokepoint(gp, gc, "name")
    if p_clean is None:
        meta = pd.read_csv(a.ports_meta, encoding="utf-8-sig")
        size_col = "vessel_count_total" if "vessel_count_total" in meta.columns else None
        near = near.merge(chokes[["name", "pct_change"]].rename(columns={"name": "nearest_chokepoint"}),
                          on="nearest_chokepoint", how="left")
        if size_col:
            near = near.merge(meta[["portid", size_col]].rename(columns={"portid": "id"}), on="id", how="left")
            near["baseline_mean"] = near[size_col].fillna(1)
        else:
            near["baseline_mean"] = 1.0
        near["event_mean"] = float("nan")
        near["popup_html"] = ("<b>" + near["name"].astype(str) + "</b><br>Nearest chokepoint: " + near["nearest_chokepoint"].astype(str)
                              + " (~" + near["dist_km"].astype(int).astype(str) + " km)<br>That chokepoint's change: "
                              + near["pct_change"].map(lambda v: f"{v:+.0f}%") + "<br><i>Proxy: not this port's own traffic</i>")
        ports_for_map = near.drop(columns="geometry")
    else:
        ports_for_map = near.drop(columns="geometry")

    if a.focus_chokepoint:
        f = geo.within_km(near, a.focus_chokepoint, a.focus_km)
        print(f"\nPorts within {a.focus_km:.0f} km of '{a.focus_chokepoint}': {len(f)}")
        if p_clean is not None:
            print(f"  median change {f['pct_change'].median():+.1f}% vs {near['pct_change'].median():+.1f}% for all ports")
        else:
            print("  (exposure mode: these ports' own traffic is not in the data you supplied)")
        f.drop(columns="geometry").to_csv(f"{a.out}/focus_ports.csv", index=False)

    ports_for_map.to_csv(f"{a.out}/ports_table.csv", index=False)
    with open(f"{a.out}/qa_rule_counts.json", "w") as fh:
        json.dump(counts, fh, indent=2)

    def series(clean):  # last 120 days of cleaned values for popups
        end = clean.date.max()
        return {k: g.sort_values("date").tail(120)["clean"].tolist() for k, g in clean[clean.date > end - pd.Timedelta(days=120)].groupby("id")}
    build_map(ports_for_map, chokes, series(p_clean) if p_clean is not None else {}, series(c_clean),
              f"{a.out}/map.html",
              "Port calls and chokepoint transits: change against a year earlier" if p_clean is not None
              else "Chokepoint traffic and port exposure: change against a year earlier", a.event_label,
              ports_layer_name=ports_layer_label)
    print(f"\nWrote map and tables to {a.out}/")


if __name__ == "__main__":
    main()
