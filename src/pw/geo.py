"""Geospatial helpers: build point layers and find each port's nearest chokepoint.

Distances are great-circle (haversine) distances on a sphere of mean Earth radius: straight-line over the
Earth's surface, not along a shipping route. A flat projection such as EPSG:4087 was used before; it
overstated distances near the Gulf by up to about 150 km, which changed which ports fell inside a radius.
"""
from __future__ import annotations
import geopandas as gpd
import numpy as np
import pandas as pd

EARTH_RADIUS_KM = 6371.0088  # mean Earth radius (IUGG)


def to_points(df: pd.DataFrame, lat: str, lon: str) -> gpd.GeoDataFrame:
    d = df.dropna(subset=[lat, lon]).copy()
    return gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d[lon], d[lat]), crs="EPSG:4326")


def haversine_km(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Great-circle distance in km; arguments broadcast like numpy arrays (degrees)."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def nearest_chokepoint(ports: gpd.GeoDataFrame, chokes: gpd.GeoDataFrame, choke_name: str) -> gpd.GeoDataFrame:
    """Add the nearest chokepoint's name and the great-circle distance in km to each port."""
    p = ports.to_crs("EPSG:4326")
    c = chokes.to_crs("EPSG:4326")
    # every port against every chokepoint: about 2,000 x 28 distances, cheap and exact
    dist = haversine_km(p.geometry.y.values[:, None], p.geometry.x.values[:, None],
                        c.geometry.y.values[None, :], c.geometry.x.values[None, :])
    best = dist.argmin(axis=1)
    out = p.copy()
    out["nearest_chokepoint"] = c[choke_name].values[best]
    out["dist_km"] = dist[np.arange(len(p)), best].round(0)
    return out


def within_km(ports_nearest: gpd.GeoDataFrame, chokepoint: str, km: float) -> gpd.GeoDataFrame:
    m = ports_nearest["nearest_chokepoint"].str.contains(chokepoint, case=False, na=False)
    return ports_nearest[m & (ports_nearest["dist_km"] <= km)]
