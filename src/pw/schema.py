"""Find the columns we need, tolerating small naming differences. Fails loudly if it cannot."""
from __future__ import annotations
import re
import pandas as pd


def find_col(df: pd.DataFrame, patterns: list[str], what: str, override: str | None = None) -> str:
    """Return the first column matching any regex in `patterns` (in priority order)."""
    if override:
        if override not in df.columns:
            raise KeyError(f"--{what} '{override}' not in columns: {list(df.columns)}")
        return override
    for p in patterns:
        for c in df.columns:
            if re.fullmatch(p, c, flags=re.I):
                return c
    raise KeyError(f"Could not find a column for {what}. Looked for {patterns}. Columns are: {list(df.columns)}")


DATE = [r"date"]
ID = [r"portid", r"port_id", r"id"]
NAME = [r"portname", r"port_name", r"name", r"fullname"]
LAT = [r"lat", r"latitude", r"y"]
LON = [r"lon", r"long", r"longitude", r"x"]
# total vessel calls / transits per day, in order of preference
VALUE = [r"portcalls", r"n_total", r"portcalls_cargo", r"n_cargo", r"total"]


def describe(df: pd.DataFrame, label: str) -> str:
    return f"{label}: {len(df):,} rows; columns = {list(df.columns)}"
