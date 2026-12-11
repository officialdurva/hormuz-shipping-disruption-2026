import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
import pandas as pd
import synthetic as syn
from pw.quality import clean_series, window_change, cleaning_impact
from pw import run, charts, io as pwio, geo
from pw import sql as pwsql
from pw import rerouting
import pytest


def test_flags_injected_problems():
    d, _ = syn.make()
    dirty = syn.inject_problems(d)
    clean, rep = clean_series(dirty, "portid", "date", "portcalls")
    assert rep.rule_counts["duplicate_rows_dropped"] == 10
    assert rep.rule_counts["outliers_removed"] >= 10      # most injected spikes caught
    assert rep.rule_counts["missing_days_found"] >= 15
    assert clean["clean"].notna().mean() > 0.97


def test_shock_is_visible_after_cleaning():
    d, _ = syn.make()
    clean, _ = clean_series(syn.inject_problems(d), "portid", "date", "portcalls")
    ch = window_change(clean, "2026-01-10", "2026-02-20")
    hit = ch[ch.id.str.replace("port", "").astype(int) % 3 == 0]["pct_change"].median()
    other = ch[ch.id.str.replace("port", "").astype(int) % 3 != 0]["pct_change"].median()
    assert hit < -35 and abs(other) < 10


def test_cleaning_changes_a_headline_number():
    d, _ = syn.make()
    clean, _ = clean_series(syn.inject_problems(d), "portid", "date", "portcalls")
    imp = cleaning_impact(clean, "2026-01-10", "2026-02-20")
    assert imp.difference_pts.abs().max() > 1


def test_end_to_end_makes_map(tmp_path):
    d, meta = syn.make()
    d = syn.inject_problems(d)
    chd, chm = syn.make(seed=5, n_ports=6)
    chd = chd.rename(columns={"portcalls": "n_total", "portid": "portid"})
    chm = chm.assign(portname=["Strait A", "Strait B", "Hormuz test", "Strait D", "Strait E", "Strait F"])
    d.to_csv(tmp_path / "pd.csv", index=False); meta.to_csv(tmp_path / "pm.csv", index=False)
    chd.to_csv(tmp_path / "cd.csv", index=False); chm.to_csv(tmp_path / "cm.csv", index=False)
    out = tmp_path / "out"; out.mkdir()
    run.main(["--ports-daily", str(tmp_path / "pd.csv"), "--ports-meta", str(tmp_path / "pm.csv"),
              "--choke-daily", str(tmp_path / "cd.csv"), "--choke-meta", str(tmp_path / "cm.csv"),
              "--event-start", "2026-01-10", "--event-end", "2026-02-20",
              "--focus-chokepoint", "Hormuz", "--focus-km", "20000", "--out", str(out)])
    assert (out / "map.html").stat().st_size > 20000
    for f in ["ports_table.csv", "cleaning_impact.csv", "qa_rule_counts.json", "chokepoint_changes.csv"]:
        assert (out / f).exists()


def test_exposure_mode_without_daily_ports(tmp_path):
    _, meta = syn.make()
    chd, chm = syn.make(seed=5, n_ports=6)
    chd = chd.rename(columns={"portcalls": "n_total"})
    chm = chm.assign(portname=["Strait A", "Strait B", "Hormuz test", "Strait D", "Strait E", "Strait F"])
    # a byte-order mark at the start of the file, as in the real PortWatch downloads
    (tmp_path / "cd.csv").write_text(chd.to_csv(index=False), encoding="utf-8-sig")
    meta.to_csv(tmp_path / "pm.csv", index=False, encoding="utf-8-sig"); chm.to_csv(tmp_path / "cm.csv", index=False)
    out = tmp_path / "out"; out.mkdir()
    run.main(["--ports-meta", str(tmp_path / "pm.csv"), "--choke-daily", str(tmp_path / "cd.csv"),
              "--choke-meta", str(tmp_path / "cm.csv"), "--event-start", "2026-01-10", "--event-end", "2026-02-20",
              "--focus-chokepoint", "Hormuz", "--focus-km", "20000", "--out", str(out)])
    assert (out / "map.html").stat().st_size > 10000
    assert (out / "chokepoint_changes.csv").exists()


def test_run_creates_missing_output_folder(tmp_path):
    _, meta = syn.make()
    chd, chm = syn.make(seed=5, n_ports=6)
    chd = chd.rename(columns={"portcalls": "n_total"})
    meta.to_csv(tmp_path / "pm.csv", index=False); chd.to_csv(tmp_path / "cd.csv", index=False)
    chm.to_csv(tmp_path / "cm.csv", index=False)
    out = tmp_path / "not" / "yet" / "there"
    run.main(["--ports-meta", str(tmp_path / "pm.csv"), "--choke-daily", str(tmp_path / "cd.csv"),
              "--choke-meta", str(tmp_path / "cm.csv"), "--event-start", "2026-01-10", "--event-end", "2026-02-20",
              "--out", str(out)])
    assert (out / "chokepoint_changes.csv").exists()


def _named_chokepoints():
    chd, chm = syn.make(seed=5, n_ports=6)
    chm = chm.assign(portname=["Strait A", "Strait B", "Hormuz test", "Strait D", "Strait E", "Strait F"])
    return chd.rename(columns={"portcalls": "n_total"}).merge(chm[["portid", "portname"]], on="portid")


def test_before_after_chart_reports_the_shock(tmp_path):
    # port0 ("Strait A") is halved in the shock window; port1 ("Strait B") is not
    df = _named_chokepoints()
    png = tmp_path / "charts" / "a.png"
    hit = charts.before_after(df, "Strait A", "2026-01-10", "2026-02-20", ["n_total"], str(png))
    calm = charts.before_after(df, "Strait B", "2026-01-10", "2026-02-20", ["n_total"], str(tmp_path / "b.png"))
    assert png.stat().st_size > 20000
    assert -60 < hit["pct_change"].iloc[0] < -40
    assert abs(calm["pct_change"].iloc[0]) < 10


def test_before_after_chart_refuses_an_ambiguous_name(tmp_path):
    with pytest.raises(ValueError, match="more specific"):
        charts.before_after(_named_chokepoints(), "Strait", "2026-01-10", "2026-02-20", ["n_total"],
                            str(tmp_path / "x.png"))


class _FakeServer:
    """Stands in for an ArcGIS /query endpoint: 2,500 rows, at most `limit` per page."""
    def __init__(self, limit=1000):
        self.rows = [{"ObjectId": i, "date": "2026-01-01", "portid": f"port{i % 7}", "portcalls": i % 5}
                     for i in range(2500)]
        self.limit, self.calls = limit, []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params)))
        if params.get("returnCountOnly") == "true":
            return _Resp({"count": len(self.rows)})
        start, n = params["resultOffset"], min(params["resultRecordCount"], self.limit)
        page = self.rows[start:start + n]
        return _Resp({"features": [{"attributes": r} for r in page],
                      "exceededTransferLimit": start + n < len(self.rows)})


class _Resp:
    def __init__(self, js): self._js = js
    def raise_for_status(self): pass
    def json(self): return self._js


def test_fetch_pages_through_everything_once(tmp_path, monkeypatch):
    srv = _FakeServer(limit=1000)
    monkeypatch.setattr(pwio.requests, "get", srv.get)
    url = "https://example.test/arcgis/rest/services/X/FeatureServer/0/query?where=1%3D1&outFields=*&f=json"
    df = pwio.fetch_arcgis(url, str(tmp_path / "x.csv"), where="portcalls > 0", pause=0)
    assert len(df) == 2500 and df["ObjectId"].is_unique
    assert len(srv.calls) == 3
    called_url, params = srv.calls[0]
    assert called_url == "https://example.test/arcgis/rest/services/X/FeatureServer/0/query"  # query string dropped
    assert params["where"] == "portcalls > 0" and params["orderByFields"] == "ObjectId"
    assert pwio.count_rows(url) == 2500


def test_fetch_standard_mode_uses_big_pages(tmp_path, monkeypatch):
    srv = _FakeServer(limit=32000)
    monkeypatch.setattr(pwio.requests, "get", srv.get)
    df = pwio.fetch_arcgis("https://example.test/FeatureServer/0/query", str(tmp_path / "x.csv"),
                           page_size=32000, standard=True, pause=0)
    assert len(df) == 2500 and len(srv.calls) == 1
    assert srv.calls[0][1]["resultType"] == "standard"


def test_distances_are_great_circle():
    import geopandas as gpd
    from pw import geo
    # one degree of longitude on the equator is about 111.2 km; at 60N it is half that
    assert abs(geo.haversine_km(0, 0, 0, 1) - 111.2) < 0.1
    assert abs(geo.haversine_km(60, 0, 60, 1) - 55.6) < 0.1
    ports = geo.to_points(pd.DataFrame({"id": ["a", "b"], "lat": [60.0, 0.0], "lon": [1.0, 2.0]}), "lat", "lon")
    chokes = geo.to_points(pd.DataFrame({"name": ["North", "South"], "lat": [60.0, 0.0], "lon": [0.0, 0.0]}),
                           "lat", "lon")
    near = geo.nearest_chokepoint(ports, chokes, "name")
    assert list(near["nearest_chokepoint"]) == ["North", "South"]
    assert list(near["dist_km"]) == [56.0, 222.0]  # a flat projection would give about 111 km for port a


def _sql_inputs(tmp_path):
    """Synthetic daily ports (with duplicates, spikes, gaps) plus port and chokepoint tables, as CSVs.

    The last port's name contains a comma, and its rows come after DuckDB's 20,480-row format sample,
    as "Jimenez, Ozamis" does in the real file."""
    d, meta = syn.make()
    d = syn.inject_problems(d).sort_values(["portid", "date"], key=lambda s: s.str.replace("port", "").astype(int)
                                           if s.name == "portid" else s)
    meta = meta.assign(country="Testland")
    meta.loc[meta.portid == "port39", "portname"] = "Jimenez, Ozamis"
    d = d.merge(meta[["portid", "portname"]], on="portid")
    _, chm = syn.make(seed=5, n_ports=6)
    chm = chm.assign(portname=["Strait A", "Strait B", "Hormuz test", "Strait D", "Strait E", "Strait F"])
    paths = {k: tmp_path / f"{k}.csv" for k in ("daily", "ports", "chokes")}
    d.to_csv(paths["daily"], index=False); meta.to_csv(paths["ports"], index=False)
    chm.to_csv(paths["chokes"], index=False)
    return d, meta, chm, paths


def test_sql_matches_pandas(tmp_path):
    d, meta, chm, p = _sql_inputs(tmp_path)
    assert (d.iloc[:20480]["portname"] != "Jimenez, Ozamis").all()   # the quoted name is outside the sample
    con = pwsql.connect(str(p["daily"]), str(p["ports"]), str(p["chokes"]))
    q = pwsql.port_changes(con, "2026-01-10", "2026-02-20", "Hormuz", 5000).set_index("portid")

    clean, _ = clean_series(d, "portid", "date", "portcalls")
    expected = window_change(clean, "2026-01-10", "2026-02-20", value="raw").set_index("id")
    assert sorted(q.index) == sorted(expected.index)
    diff = (q["pct_change"] - expected.loc[q.index, "pct_change"]).abs()
    assert diff.max() < 1e-9
    assert q.loc["port39", "portname"] == "Jimenez, Ozamis"

    near = geo.nearest_chokepoint(geo.to_points(meta.rename(columns={"portid": "id"}), "lat", "lon"),
                                  geo.to_points(chm, "lat", "lon"), "portname").set_index("id")
    assert (q["nearest_chokepoint"] == near.loc[q.index, "nearest_chokepoint"]).all()
    assert (q["dist_km"] - near.loc[q.index, "dist_km"]).abs().max() <= 0.5


def test_sql_summary_groups_add_up(tmp_path):
    _, _, _, p = _sql_inputs(tmp_path)
    con = pwsql.connect(str(p["daily"]), str(p["ports"]), str(p["chokes"]))
    q = pwsql.port_changes(con, "2026-01-10", "2026-02-20", "Hormuz", 5000)
    s = pwsql.summary(con).set_index("port_group")
    assert s.loc["all ports", "ports"] == len(q)
    assert s.loc["near focus", "ports"] + s.loc["elsewhere", "ports"] == len(q)
    assert abs(s.loc["all ports", "median_pct_change"] - q["pct_change"].median()) < 1e-9
    near = q[q["near_focus"]]
    combined = 100 * (near.event_mean.sum() / near.baseline_mean.sum() - 1)
    assert abs(s.loc["near focus", "combined_pct_change"] - combined) < 1e-9


def test_two_baselines_and_summary():
    # synthetic series start 2024-09-01, so use an event in 2026 with baselines 2025 and 2024 inside the range
    d, _ = syn.make(days=900, start="2023-11-01", shock=("2026-01-10", "2026-02-20"))
    clean, _ = clean_series(d, "portid", "date", "portcalls")
    t = rerouting.two_baselines(clean, "2026-01-10", "2026-02-20")
    assert t["pct_vs_1y"].notna().all() and t["pct_vs_2y"].notna().all()
    hit = t["id"].str.replace("port", "").astype(int) % 3 == 0
    assert t.loc[hit, "pct_vs_2y"].median() < -35 and abs(t.loc[~hit, "pct_vs_2y"].median()) < 10
    t["group"] = ["hit" if h else "other" for h in hit]
    s = rerouting.summarise(t, "group").set_index("group")
    assert s.loc["all ports", "ports"] == len(t)
    expected = 100 * (t.loc[hit, "event_mean"].sum() / t.loc[hit, "baseline_2y"].sum() - 1)
    assert abs(s.loc["hit", "combined_pct_vs_2y"] - expected) < 1e-9


def test_history_range_flags_the_shock_only():
    d, _ = syn.make(days=1300, start="2022-09-01", shock=("2026-01-10", "2026-02-20"))
    clean, _ = clean_series(d, "portid", "date", "portcalls")
    h = rerouting.history_range(clean, "2026-01-10", "2026-02-20").set_index("id")
    assert (h["past_years"] == 3).all()                      # 2023, 2024, 2025
    hit = h.index.str.replace("port", "").astype(int) % 3 == 0
    assert h.loc[hit, "outside_past_range"].all() and (h.loc[hit, "z_score"] < -3).all()
    assert h.loc[~hit, "z_score"].abs().median() < 3


def test_window_volumes_sums_groups():
    dates = pd.date_range("2024-01-01", "2026-03-31", freq="D")
    d = pd.DataFrame({"date": list(dates) * 2, "portid": ["a"] * len(dates) + ["b"] * len(dates),
                      "import": [10.0] * len(dates) + [5.0] * len(dates)})
    d.loc[(d.portid == "a") & (d.date >= "2026-03-01"), "import"] = 4.0
    v = rerouting.window_volumes(d, pd.Series({"a": "near", "b": "far"}), ["import"], "2026-03-01", "2026-03-31")
    v = v.set_index("group")
    assert abs(v.loc["near", "pct_vs_1y"] - (-60)) < 1e-9 and abs(v.loc["far", "pct_vs_2y"]) < 1e-9
