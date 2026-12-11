"""A static regional map (PNG) of port changes, for places that cannot show the interactive map, such as GitHub.

Example:
  python -m pw.staticmap --ports output/ports_table.csv --chokes output/chokepoint_changes.csv \
      --bbox 47 21 63 31 --zoom 6 --title "Ports around the Strait of Hormuz" --out output/map_gulf.png
"""
from __future__ import annotations
import argparse
import io as _io
import math
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
try:  # verify HTTPS against the operating system's certificate store (needed behind some antivirus/proxies)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass
from PIL import Image
from .mapmaker import _colour

TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
CREDIT = "Basemap: Esri, HERE, Garmin, © OpenStreetMap contributors"
TEXT, TEXT_2 = "#191919", "#666666"


def _xy(lon, lat, z):
    """Web Mercator pixel coordinates at zoom z (256-pixel tiles)."""
    n = 256 * 2 ** z
    lat = np.clip(np.asarray(lat, float), -85.05, 85.05)
    x = (np.asarray(lon, float) + 180) / 360 * n
    y = (1 - np.log(np.tan(np.radians(lat)) + 1 / np.cos(np.radians(lat))) / math.pi) / 2 * n
    return x, y


def basemap(lon0, lat0, lon1, lat1, z):
    """Stitch the tiles covering the box; returns the image and its pixel origin."""
    x0, y1 = _xy(lon0, lat0, z); x1, y0 = _xy(lon1, lat1, z)
    tx = range(int(x0 // 256), int(x1 // 256) + 1); ty = range(int(y0 // 256), int(y1 // 256) + 1)
    img = Image.new("RGB", (256 * len(tx), 256 * len(ty)))
    for i, x in enumerate(tx):
        for j, y in enumerate(ty):
            r = requests.get(TILES.format(z=z, x=x, y=y), timeout=30, headers={"User-Agent": "portwatch-analysis"})
            r.raise_for_status()
            img.paste(Image.open(_io.BytesIO(r.content)).convert("RGB"), (256 * i, 256 * j))
    return img, tx[0] * 256, ty[0] * 256, (x0, x1, y0, y1)


def draw(ports: pd.DataFrame, chokes: pd.DataFrame, bbox, zoom: int, title: str, subtitle: str, out_png: str,
         lim: float = 70):
    lon0, lat0, lon1, lat1 = bbox
    img, ox, oy, (x0, x1, y0, y1) = basemap(lon0, lat0, lon1, lat1, zoom)
    W, head, foot = 9.0, 0.85, 0.75                       # inches: width, title band, key and source band
    mw = W - 0.3; mh = mw * (y1 - y0) / (x1 - x0)
    H = mh + head + foot
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0.15 / W, foot / H, mw / W, mh / H])
    ax.imshow(img, extent=(ox, ox + img.width, oy + img.height, oy))
    ax.set_xlim(x0, x1); ax.set_ylim(y1, y0); ax.set_axis_off()
    p = ports.dropna(subset=["pct_change"])
    p = p[(p["lon"].between(lon0, lon1)) & (p["lat"].between(lat0, lat1))].sort_values("baseline_mean", ascending=False)
    px, py = _xy(p["lon"], p["lat"], zoom)
    size = 12 + 260 * np.sqrt(p["baseline_mean"] / max(p["baseline_mean"].max(), 1))
    ax.scatter(px, py, s=size, c=[_colour(v, lim) for v in p["pct_change"]], edgecolors="#555555", linewidths=0.5,
               zorder=3)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed = []

    def place(text, x, y, **kw):
        """Try a few positions around the point; keep the first that overlaps no earlier label."""
        for dx, dy, ha in [(8, 2, "left"), (8, -9, "left"), (-8, 2, "right"), (-8, -9, "right"),
                           (8, 11, "left"), (-8, 11, "right"), (8, -18, "left"), (-8, -18, "right")]:
            a = ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha, va="center",
                            zorder=6, **kw)
            bb = a.get_window_extent(renderer).expanded(1.05, 1.15)
            inside = ax.get_window_extent(renderer).contains(bb.x0, bb.y0) and ax.get_window_extent(renderer).contains(bb.x1, bb.y1)
            if inside and not any(bb.overlaps(o) for o in placed):
                placed.append(bb); return True
            a.remove()
        return False

    c = chokes[(chokes["lon"].between(lon0, lon1)) & (chokes["lat"].between(lat0, lat1))]
    for _, r in c.iterrows():  # chokepoints first, so their labels win
        x, y = _xy(r["lon"], r["lat"], zoom)
        ax.scatter([x], [y], s=150, facecolors=_colour(r["pct_change"], lim), edgecolors=TEXT, linewidths=2.2, zorder=5)
        place(f"{r['name']}: {r['pct_change']:+.0f}% transits", x, y, fontsize=8.5, color=TEXT, fontweight="bold")
    for _, r in p[p["baseline_mean"] >= 3].iterrows():  # busier ports first; skip a label if there is no room
        x, y = _xy(r["lon"], r["lat"], zoom)
        place(f"{r['name']} {r['pct_change']:+.0f}%", x, y, fontsize=7.5, color=TEXT)
    # colour key, under the map
    cax = fig.add_axes([0.6, 0.42 / H, 0.3, 0.13 / H])
    grad = np.linspace(-lim, lim, 256)
    cax.imshow([[tuple(int(_colour(v, lim)[i:i + 2], 16) / 255 for i in (1, 3, 5)) for v in grad]], aspect="auto",
               extent=(-lim, lim, 0, 1))
    cax.set_yticks([]); cax.set_xticks([-lim, 0, lim], [f"-{lim:.0f}% or less", "0", f"+{lim:.0f}% or more"],
                                         fontsize=7.5, color=TEXT_2)
    cax.tick_params(length=0)
    for s in cax.spines.values():
        s.set_visible(False)
    fig.text(0.15 / W, 1 - 0.3 / H, title, fontsize=12.5, color=TEXT, fontweight="bold", ha="left", va="center")
    fig.text(0.15 / W, 1 - 0.62 / H, subtitle, fontsize=8.5, color=TEXT_2, ha="left", va="center")
    fig.text(0.15 / W, 0.12 / H, "Source: International Monetary Fund, PortWatch (cleaned daily port calls). " + CREDIT,
             fontsize=7, color=TEXT_2, ha="left")
    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    fig.savefig(out_png, dpi=150, facecolor="white")
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ports", required=True, help="ports_table.csv from pw.run")
    ap.add_argument("--chokes", required=True, help="chokepoint_changes.csv from pw.run")
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("LON0", "LAT0", "LON1", "LAT1"))
    ap.add_argument("--zoom", type=int, default=6)
    ap.add_argument("--title", default="Change in daily port calls")
    ap.add_argument("--subtitle", default="Colour: change against the same dates a year earlier. "
                                          "Size: baseline calls a day. Ringed circle: chokepoint.")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    draw(pd.read_csv(a.ports), pd.read_csv(a.chokes), a.bbox, a.zoom, a.title, a.subtitle, a.out)
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
