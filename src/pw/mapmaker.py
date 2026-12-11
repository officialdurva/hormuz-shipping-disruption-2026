"""Build the interactive HTML map with folium."""
from __future__ import annotations
import html as _html
import folium
import numpy as np
import pandas as pd

NEG, MID, POS = "#b2182b", "#f7f7f7", "#2166ac"   # diverging: fall (red), no change (grey), rise (blue)


def _spark(values: list[float], w: int = 160, h: int = 36, max_points: int = 30) -> str:
    """A tiny SVG line of recent values, averaged down to at most `max_points` points to keep the file small."""
    v = np.array([x for x in values if x == x], dtype=float)
    if len(v) < 2:
        return ""
    if len(v) > max_points:
        v = np.array([c.mean() for c in np.array_split(v, max_points)])
    lo, hi = v.min(), v.max()
    span = (hi - lo) or 1.0
    pts = " ".join(f"{i * w / (len(v) - 1):.0f},{h - (x - lo) / span * h:.0f}" for i, x in enumerate(v))
    return f'<svg width="{w}" height="{h}"><polyline fill="none" stroke="#333" stroke-width="1.5" points="{pts}"/></svg>'


def _colour(pct: float, lim: float) -> str:
    """Interpolate the diverging scale; values beyond +-lim take the end colours."""
    t = float(np.clip(pct / lim, -1, 1))
    a, b = (MID, NEG) if t < 0 else (MID, POS)
    t = abs(t)
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]; cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


def _legend(lim: float, event_label: str, own_traffic: bool) -> str:
    what = "each port's own change" if own_traffic else "nearest chokepoint's change (exposure proxy)"
    return f"""
<div style="position:fixed;bottom:28px;left:10px;z-index:9999;background:rgba(255,255,255,.95);padding:8px 10px;
            border:1px solid #bbb;border-radius:4px;font:12px/1.4 Arial,sans-serif;color:#191919;max-width:300px">
  <b>Change in daily calls</b><br><span style="color:#666">{_html.escape(event_label)}, against the same dates a year
  earlier; colour shows {what}</span>
  <div style="margin:6px 0 2px;height:10px;width:220px;background:linear-gradient(to right,{NEG},{MID},{POS});
              border:1px solid #ccc"></div>
  <div style="display:flex;justify-content:space-between;width:222px;color:#666">
    <span>-{lim:.0f}% or less</span><span>0</span><span>+{lim:.0f}% or more</span></div>
  <div style="margin-top:6px;color:#666">Circle size: baseline calls a day.
  <span style="display:inline-block;width:9px;height:9px;border:2.5px solid #191919;border-radius:50%;
               vertical-align:middle"></span> chokepoint (transits).<br>Click a circle for figures and the last
  120 days.</div>
  <div style="margin-top:4px;color:#666">Source: International Monetary Fund, PortWatch.</div>
</div>"""


def build_map(ports: pd.DataFrame, chokes: pd.DataFrame, port_series: dict,
              choke_series: dict, out_html: str, title: str, event_label: str,
              ports_layer_name: str = "Ports: change vs baseline") -> str:
    """ports/chokes need: id, name, lat, lon (+ pct_change, baseline_mean, event_mean; ports also pct_flagged)."""
    m = folium.Map(location=[20, 20], zoom_start=2, tiles="Esri.WorldGrayCanvas")  # no API key needed
    both = pd.concat([ports["pct_change"], chokes["pct_change"]]).dropna()
    lim = max(float(np.nanpercentile(np.abs(both), 90)) if len(both) else 50, 10)
    lim = float(np.ceil(lim / 10) * 10)  # a round number for the legend
    own = "popup_html" not in ports.columns

    g_ports = folium.FeatureGroup(name=ports_layer_name, show=True)
    scale = max(float(ports["baseline_mean"].max()), 1.0)
    for _, r in ports.sort_values("baseline_mean", ascending=False).iterrows():  # small ports drawn on top
        if r["pct_change"] != r["pct_change"]:
            continue
        rad = 2 + 10 * np.sqrt(r["baseline_mean"] / scale)
        name = _html.escape(str(r["name"]))
        if not own and isinstance(r.get("popup_html"), str):
            html = r["popup_html"]
        else:
            html = (f"<b>{name}</b><br>Baseline: {r['baseline_mean']:.1f} calls/day<br>"
                    f"Event window: {r['event_mean']:.1f} calls/day<br>Change: {r['pct_change']:+.0f}%<br>"
                    f"Days flagged by QA: {r.get('pct_flagged', float('nan')):.1f}%<br>"
                    f"{_spark(port_series.get(r['id'], []))}")
        folium.CircleMarker([r["lat"], r["lon"]], radius=rad, color=_colour(r["pct_change"], lim), fill=True,
                            fill_opacity=0.8, weight=0.5, tooltip=f"{name}: {r['pct_change']:+.0f}%",
                            popup=folium.Popup(html, max_width=220)).add_to(g_ports)
    g_ports.add_to(m)

    g_choke = folium.FeatureGroup(name="Chokepoints (transits)", show=True)
    for _, r in chokes.iterrows():
        name = _html.escape(str(r["name"]))
        html = (f"<b>{name}</b><br>Baseline: {r['baseline_mean']:.1f} transits/day<br>"
                f"Event window: {r['event_mean']:.1f} transits/day<br>Change: {r['pct_change']:+.0f}%<br>"
                f"{_spark(choke_series.get(r['id'], []))}")
        folium.CircleMarker([r["lat"], r["lon"]], radius=8, color="#191919", weight=2.5, fill=True,
                            fill_color=_colour(r["pct_change"], lim), fill_opacity=1,
                            tooltip=f"{name}: {r['pct_change']:+.0f}%",
                            popup=folium.Popup(html, max_width=220)).add_to(g_choke)
    g_choke.add_to(m)

    if "pct_flagged" in ports.columns:
        g_qa = folium.FeatureGroup(name="QA: 25 ports with most flagged days", show=False)
        for _, r in ports.nlargest(25, "pct_flagged").iterrows():
            folium.CircleMarker([r["lat"], r["lon"]], radius=7, color="#e08214", fill=False, weight=2,
                                tooltip=f"{_html.escape(str(r['name']))}: {r['pct_flagged']:.1f}% of days flagged"
                                ).add_to(g_qa)
        g_qa.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    m.get_root().html.add_child(folium.Element(
        f'<div style="position:fixed;top:10px;left:50px;z-index:9999;background:white;padding:6px 10px;'
        f'border:1px solid #bbb;border-radius:4px;font:14px Arial,sans-serif;color:#191919">'
        f'<b>{_html.escape(title)}</b></div>'))
    m.get_root().html.add_child(folium.Element(_legend(lim, event_label, own)))
    m.save(out_html)
    return out_html
