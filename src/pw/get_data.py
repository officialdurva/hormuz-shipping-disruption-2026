"""Download every PortWatch table this project uses, through the public ArcGIS API.

  python -m pw.get_data                       # all five tables into data/raw/
  python -m pw.get_data --ports-from 2023-01-01   # a longer history

Each file is named after its PortWatch service. The daily ports table is large (about 6 million rows
since 2019), so only the dates from --ports-from onwards are downloaded, with the columns the analysis
uses. A record of what was downloaded and when goes to data/manifest.json, because PortWatch revises
past figures and results should be traceable to a retrieval date.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
try:  # verify HTTPS against the operating system's certificate store (needed behind some antivirus/proxies)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass
from .io import count_rows, fetch_arcgis

SERVER = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
PORT_FIELDS = ("date,portid,portname,portcalls,portcalls_tanker,portcalls_dry_bulk,portcalls_container,"
               "import,export")  # import/export: estimated volumes (metric tonnes)


def tables(ports_from: str) -> list[dict]:
    return [
        {"service": "PortWatch_ports_database", "page_size": 16000},
        {"service": "PortWatch_chokepoints_database", "page_size": 16000},
        {"service": "Daily_Chokepoints_Data", "page_size": 32000},
        {"service": "Daily_Ports_Data", "page_size": 32000, "fields": PORT_FIELDS,
         "where": f"date >= DATE '{ports_from}'"},
        {"service": "portwatch_disruptions_database", "page_size": 2000},
    ]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="data/raw")
    ap.add_argument("--manifest", default="data/manifest.json")
    ap.add_argument("--ports-from", default="2024-01-01", help="first date of the daily ports table to download")
    ap.add_argument("--only", nargs="+", help="download only these services")
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    records = []
    for t in tables(a.ports_from):
        if a.only and t["service"] not in a.only:
            continue
        url = f"{SERVER}/{t['service']}/FeatureServer/0/query"
        where, fields = t.get("where", "1=1"), t.get("fields", "*")
        out = os.path.join(a.out_dir, t["service"] + ".csv")
        expected = count_rows(url, where)
        print(f"{t['service']}: {expected:,} rows ({where})", flush=True)
        df = fetch_arcgis(url, out, where=where, out_fields=fields, page_size=t["page_size"], standard=True)
        if len(df) != expected:
            raise SystemExit(f"{t['service']}: server reported {expected:,} rows, downloaded {len(df):,}")
        rec = {"service": t["service"], "file": os.path.basename(out), "query_url": url, "where": where,
               "fields": fields, "rows": len(df),
               "retrieved_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        if "date" in df.columns:
            rec["first_date"], rec["last_date"] = str(df["date"].min())[:10], str(df["date"].max())[:10]
        records.append(rec)
        print(f"  saved {out}", flush=True)
    os.makedirs(os.path.dirname(a.manifest) or ".", exist_ok=True)
    if a.only and os.path.exists(a.manifest):  # keep the record of tables not downloaded this time
        with open(a.manifest) as fh:
            kept = [r for r in json.load(fh).get("tables", []) if r["service"] not in a.only]
        order = [t["service"] for t in tables(a.ports_from)]
        records = sorted(kept + records, key=lambda r: order.index(r["service"]) if r["service"] in order else 99)
    with open(a.manifest, "w") as fh:
        json.dump({"source": "IMF PortWatch (https://portwatch.imf.org), public ArcGIS API", "tables": records},
                  fh, indent=2)
    print(f"Wrote {a.manifest}")


if __name__ == "__main__":
    main()
