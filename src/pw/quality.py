"""Data-quality profiling and cleaning for daily count series.

Rules (each one is logged with how many values it changed):
  1. duplicate (id, date) rows  -> keep the last
  2. missing calendar days      -> reindex to a full daily range, mark as gaps
  3. outliers                   -> |value - rolling median| > k * rolling MAD (robust, not mean/std)
  4. short gaps and removed outliers (<= max_fill days) -> filled by time interpolation; longer gaps stay missing
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
import pandas as pd


@dataclass
class QualityReport:
    rule_counts: dict = field(default_factory=dict)
    per_series: pd.DataFrame | None = None


def _mad(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    return float(np.median(np.abs(x - np.median(x)))) if len(x) else np.nan


def clean_series(df: pd.DataFrame, id_col: str, date_col: str, value_col: str,
                 window: int = 29, k: float = 6.0, max_fill: int = 3) -> tuple[pd.DataFrame, QualityReport]:
    """Return a tidy long frame with columns id, date, raw, clean, flag plus a QualityReport."""
    d = df[[id_col, date_col, value_col]].copy()
    d.columns = ["id", "date", "raw"]
    d["date"] = pd.to_datetime(d["date"]).dt.normalize()
    d["raw"] = pd.to_numeric(d["raw"], errors="coerce")

    rep = QualityReport()
    before = len(d)
    d = d.drop_duplicates(["id", "date"], keep="last")
    rep.rule_counts["duplicate_rows_dropped"] = before - len(d)

    out = []
    n_gap = n_zero = n_out = n_filled = 0
    stats = []
    for sid, g in d.groupby("id"):
        full = pd.date_range(g["date"].min(), g["date"].max(), freq="D")
        s = g.set_index("date")["raw"].reindex(full)
        gap = s.isna()
        zero = s.eq(0)
        med = s.rolling(window, center=True, min_periods=window // 2).median()
        mad = s.rolling(window, center=True, min_periods=window // 2).apply(_mad, raw=True)
        floor = np.maximum(mad, 1.0)  # avoid flagging tiny wobbles on flat series
        outlier = (s - med).abs() > k * 1.4826 * floor
        outlier &= s.notna()
        clean = s.copy()
        clean[outlier] = np.nan
        filled = clean.interpolate(method="time", limit=max_fill, limit_area="inside")
        n_filled_series = int((clean.isna() & filled.notna()).sum())
        flag = pd.Series("ok", index=full)
        flag[gap] = "gap"
        flag[outlier] = "outlier"
        flag[zero & ~outlier] = "zero"
        out.append(pd.DataFrame({"id": sid, "date": full, "raw": s.values,
                                 "clean": filled.values, "flag": flag.values}))
        n_gap += int(gap.sum()); n_zero += int(zero.sum()); n_out += int(outlier.sum()); n_filled += n_filled_series
        stats.append({"id": sid, "days": len(full), "gaps": int(gap.sum()), "zeros": int(zero.sum()),
                      "outliers": int(outlier.sum()),
                      "pct_flagged": round(100 * float((gap | zero | outlier).mean()), 2)})
    res = pd.concat(out, ignore_index=True)
    rep.rule_counts.update({"missing_days_found": n_gap, "zero_days_found": n_zero,
                            "outliers_removed": n_out, "values_filled_by_interpolation": n_filled})
    rep.per_series = pd.DataFrame(stats).sort_values("pct_flagged", ascending=False)
    return res, rep


def window_change(clean: pd.DataFrame, event_start: str, event_end: str,
                  baseline_start: str | None = None, baseline_end: str | None = None,
                  value: str = "clean") -> pd.DataFrame:
    """Mean daily count in the event window vs a baseline (default: same dates one year earlier)."""
    es, ee = pd.Timestamp(event_start), pd.Timestamp(event_end)
    bs = pd.Timestamp(baseline_start) if baseline_start else es - pd.DateOffset(years=1)
    be = pd.Timestamp(baseline_end) if baseline_end else ee - pd.DateOffset(years=1)
    ev = clean[(clean.date >= es) & (clean.date <= ee)].groupby("id")[value].mean().rename("event_mean")
    bl = clean[(clean.date >= bs) & (clean.date <= be)].groupby("id")[value].mean().rename("baseline_mean")
    out = pd.concat([ev, bl], axis=1).dropna()
    out = out[out.baseline_mean > 0]
    out["pct_change"] = 100 * (out.event_mean / out.baseline_mean - 1)
    return out.reset_index()


def cleaning_impact(clean: pd.DataFrame, event_start: str, event_end: str, **kw) -> pd.DataFrame:
    """Show how the headline % change moves when you use raw vs cleaned values."""
    a = window_change(clean, event_start, event_end, value="raw", **kw).set_index("id")["pct_change"].rename("pct_change_raw")
    b = window_change(clean, event_start, event_end, value="clean", **kw).set_index("id")["pct_change"].rename("pct_change_clean")
    x = pd.concat([a, b], axis=1).dropna()
    x["difference_pts"] = x.pct_change_clean - x.pct_change_raw
    return x.reset_index().sort_values("difference_pts", key=lambda s: s.abs(), ascending=False)
