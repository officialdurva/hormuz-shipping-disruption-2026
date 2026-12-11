"""Run the SQL version of the per-port comparison with DuckDB (no database server needed).

The queries live in sql/*.sql at the top of the repository. This module only loads the CSVs as views and
passes the parameters, so the SQL can be read and reused on its own.

Example:
  python -m pw.sql --ports-daily data/raw/Daily_Ports_Data.csv --ports-meta data/raw/PortWatch_ports_database.csv \
      --choke-meta data/raw/PortWatch_chokepoints_database.csv --event-start 2026-03-01 --event-end 2026-12-04 \
      --focus Hormuz --radius-km 600 --out output
"""
from __future__ import annotations
import argparse
import datetime as dt
import os
from pathlib import Path
import duckdb
import pandas as pd

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def _query(name: str) -> str:
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")


def connect(ports_daily: str, ports_meta: str, choke_meta: str) -> duckdb.DuckDBPyConnection:
    """An in-memory DuckDB with the three CSVs as views: daily_ports, ports, chokepoints."""
    con = duckdb.connect()
    # State the quoting: DuckDB guesses the format from the first rows, and in the daily ports file the first
    # quoted name ("Jimenez, Ozamis") only appears after row 150,000.
    for path, view in [(ports_daily, "daily_ports"), (ports_meta, "ports"), (choke_meta, "chokepoints")]:
        con.read_csv(path, header=True, quotechar='"', escapechar='"').create_view(view)
    return con


def port_changes(con, event_start: str, event_end: str, focus: str, radius_km: float) -> pd.DataFrame:
    params = {"event_start": dt.date.fromisoformat(event_start), "event_end": dt.date.fromisoformat(event_end),
              "focus": focus, "radius_km": float(radius_km)}
    df = con.execute(_query("port_changes"), params).df()
    con.register("port_changes", df)
    return df


def summary(con, min_baseline: float = 0.0) -> pd.DataFrame:
    """Needs port_changes() to have run on the same connection."""
    return con.execute(_query("summary"), {"min_baseline": float(min_baseline)}).df()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ports-daily", required=True); ap.add_argument("--ports-meta", required=True)
    ap.add_argument("--choke-meta", required=True)
    ap.add_argument("--event-start", required=True); ap.add_argument("--event-end", required=True)
    ap.add_argument("--focus", required=True, help="chokepoint name fragment, e.g. 'Hormuz'")
    ap.add_argument("--radius-km", type=float, default=600)
    ap.add_argument("--out", default="output")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    con = connect(a.ports_daily, a.ports_meta, a.choke_meta)
    pc = port_changes(con, a.event_start, a.event_end, a.focus, a.radius_km)
    pc.to_csv(f"{a.out}/port_changes_sql.csv", index=False)
    parts = []
    for mb in (0.0, 1.0):
        s = summary(con, mb)
        s.insert(0, "min_baseline_calls", mb)
        parts.append(s)
    summ = pd.concat(parts, ignore_index=True)
    summ.to_csv(f"{a.out}/port_summary_sql.csv", index=False)
    pd.set_option("display.width", 200)
    print(f"{len(pc):,} ports with traffic in the baseline; {int(pc['near_focus'].sum())} within "
          f"{a.radius_km:.0f} km of '{a.focus}'\n")
    print(summ.round(1).to_string(index=False))
    print(f"\nWrote {a.out}/port_changes_sql.csv and {a.out}/port_summary_sql.csv")


if __name__ == "__main__":
    main()
