"""Synthetic data for tests ONLY. It mimics the shape of daily count tables, not real traffic."""
import numpy as np
import pandas as pd


def make(seed=0, n_ports=40, days=700, start="2024-09-01", shock=("2026-01-10", "2026-02-20")):
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, periods=days, freq="D")
    rows, meta = [], []
    for i in range(n_ports):
        base = rng.uniform(5, 80)
        s = base * (1 + 0.15 * np.sin(np.arange(days) * 2 * np.pi / 7)) + rng.normal(0, base * 0.05, days)
        s = np.clip(s, 0, None)
        if i % 3 == 0:  # a third of the ports are hit by the shock
            m = (dates >= shock[0]) & (dates <= shock[1])
            s[m] *= 0.5
        rows.append(pd.DataFrame({"date": dates, "portid": f"port{i}", "portcalls": np.round(s)}))
        meta.append({"portid": f"port{i}", "portname": f"Port {i}", "lat": rng.uniform(-40, 60), "lon": rng.uniform(-120, 140)})
    d = pd.concat(rows, ignore_index=True)
    return d, pd.DataFrame(meta)


def inject_problems(d, seed=1):
    rng = np.random.default_rng(seed)
    d = d.copy()
    idx = rng.choice(len(d), 30, replace=False)
    d.loc[idx, "portcalls"] = 0                      # 30 impossible zero days
    spikes = rng.choice(len(d), 15, replace=False)
    d.loc[spikes, "portcalls"] = d.loc[spikes, "portcalls"] * 20 + 200   # 15 spikes
    dup = d.sample(10, random_state=2)
    d = pd.concat([d, dup], ignore_index=True)       # 10 duplicate rows
    drop = d.sample(25, random_state=3).index
    d = d.drop(drop)                                  # ~25 missing days
    return d
