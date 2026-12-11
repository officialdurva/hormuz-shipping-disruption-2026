"""Download tables from an ArcGIS FeatureServer layer (as used by IMF PortWatch) and load CSVs."""
from __future__ import annotations
import time
import pandas as pd
import requests


def _layer_url(query_url: str) -> str:
    """The layer URL (.../FeatureServer/<n>) from a query URL, with any query string dropped."""
    base = query_url.split("?", 1)[0].rstrip("/")
    return base[: -len("/query")] if base.endswith("/query") else base


def count_rows(query_url: str, where: str = "1=1") -> int:
    r = requests.get(_layer_url(query_url) + "/query",
                     params={"where": where, "returnCountOnly": "true", "f": "json"}, timeout=60)
    r.raise_for_status()
    js = r.json()
    if "error" in js:
        raise RuntimeError(f"ArcGIS error: {js['error']}")
    return int(js["count"])


def fetch_arcgis(query_url: str, out_csv: str, where: str = "1=1", out_fields: str = "*",
                 page_size: int = 1000, pause: float = 0.2, standard: bool = False,
                 order_by: str | None = "ObjectId", verbose: bool = False) -> pd.DataFrame:
    """Page through a FeatureServer /query endpoint and save the attributes to CSV.

    query_url: the layer's query URL (copy it from the portal's "Access API" button). Any query string
      already on it (?where=1%3D1&outFields=*...) is dropped; use `where` and `out_fields` instead.
    where: SQL filter run on the server, e.g. "date >= DATE '2025-01-01'" or "portid IN ('port1','port2')".
    standard: ask for resultType=standard, which lets ArcGIS Online return up to its
      standardMaxRecordCount (32,000 for PortWatch) rows per page instead of 1,000.
    order_by: a stable sort so pages neither repeat nor skip rows.
    """
    url = _layer_url(query_url) + "/query"
    rows, offset, page = [], 0, 0
    while True:
        params = {
            "where": where, "outFields": out_fields, "outSR": 4326, "f": "json",
            "resultOffset": offset, "resultRecordCount": page_size,
            "returnGeometry": "false",
        }
        if standard:
            params["resultType"] = "standard"
        if order_by:
            params["orderByFields"] = order_by
        for attempt in range(4):  # retry transient network or server errors
            try:
                r = requests.get(url, params=params, timeout=120)
                r.raise_for_status()
                js = r.json()
                break
            except (requests.RequestException, ValueError):
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
        if "error" in js:
            raise RuntimeError(f"ArcGIS error: {js['error']}")
        feats = js.get("features", [])
        rows.extend(f["attributes"] for f in feats)
        page += 1
        if verbose:
            print(f"  page {page}: {len(rows):,} rows so far", flush=True)
        if not feats or not js.get("exceededTransferLimit", False):
            break
        offset += len(feats)
        time.sleep(pause)
    df = pd.DataFrame(rows)
    for c in df.columns:  # ArcGIS dates arrive as epoch milliseconds (DateOnly fields arrive as text)
        if "date" in c.lower() and pd.api.types.is_numeric_dtype(df[c]):
            df[c] = pd.to_datetime(df[c], unit="ms", utc=True).dt.tz_localize(None)
    df.to_csv(out_csv, index=False)
    return df


def load_csv(path: str) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")  # PortWatch files start with a byte-order mark
