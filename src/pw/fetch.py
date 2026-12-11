"""Download a PortWatch table from its ArcGIS query URL (the portal's "Access API" button).

Examples:
  python -m pw.fetch "<chokepoints daily query URL>" data/raw/Daily_Chokepoints_Data.csv
  python -m pw.fetch "<ports daily query URL>" data/raw/Daily_Ports_Data_2025_2026.csv \\
      --where "date >= DATE '2025-01-01' AND date <= DATE '2026-12-06'" \\
      --fields date,portid,portname,portcalls,portcalls_tanker,portcalls_dry_bulk,portcalls_container \\
      --page-size 32000 --standard
"""
import argparse
import os
try:  # verify HTTPS against the operating system's certificate store (needed behind some antivirus/proxies)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass
from .io import count_rows, fetch_arcgis


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url"); ap.add_argument("out_csv")
    ap.add_argument("--where", default="1=1", help="server-side SQL filter (default: every row)")
    ap.add_argument("--fields", default="*", help="comma-separated columns (default: all)")
    ap.add_argument("--page-size", type=int, default=1000)
    ap.add_argument("--standard", action="store_true", help="resultType=standard: allows pages up to 32,000 rows")
    a = ap.parse_args(argv)
    expected = count_rows(a.url, a.where)
    print(f"Server reports {expected:,} rows for: {a.where}")
    os.makedirs(os.path.dirname(a.out_csv) or ".", exist_ok=True)
    df = fetch_arcgis(a.url, a.out_csv, where=a.where, out_fields=a.fields, page_size=a.page_size,
                      standard=a.standard, verbose=True)
    print(f"Saved {len(df):,} rows to {a.out_csv}; columns: {list(df.columns)}")
    if len(df) != expected:
        raise SystemExit(f"Row count mismatch: server reported {expected:,}, downloaded {len(df):,}")


if __name__ == "__main__":
    main()
