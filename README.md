# Shipping around the Strait of Hormuz in 2026: what changed, and how much is data quality?

![tests](../../actions/workflows/tests.yml/badge.svg)

A geospatial analysis of IMF PortWatch data. It measures how daily vessel traffic at ports and chokepoints
changed during the 2026 disruption at the Strait of Hormuz, **after** cleaning each series, and shows how much
the answers move because of data-quality problems (gaps, zeros, duplicates, spikes).

## Key findings
1 Mar to 4 Dec 2026, against the same dates in 2025, checked against 2024 as well.
- **Strait of Hormuz transits fell 94%**, from about 91 a day to about 6, almost overnight around 1 March. In
  the same months of 2019 to 2025 the strait never averaged fewer than 73 a day. Measured by vessel capacity
  (deadweight tonnes) the fall is 96%, and 97% for tankers.
- **The 28 ports within 600 km fell 60% combined** (median -49%), against -3% for ports elsewhere. Ports behind
  the strait fell 67%; ports on the Gulf of Oman coast, reached without passing through it, fell 31%.
  Estimated trade volumes at the ports behind the strait fell further, by 80% (imports and exports together).
- **Far outside normal variation**: between 2024 and 2025, when nothing unusual happened, nine in ten busy ports
  changed by between -26% and +18%, and the ports behind the strait together rose 9%.
- **A second baseline changes some conclusions**: apparent rises elsewhere (India +22%, Korea +11% against 2025)
  mostly disappear against 2024 (+1%, -7%). A few ports on the Indian subcontinent rose against both years.
- **Cleaning matters in places**: most headlines move by under 2 points, but Abu Dhabi looks unchanged on raw
  counts (-0.3%) and down 11% once two one-day spikes are removed.
- **SQL and pandas agree**: the per-port comparison written in DuckDB SQL matches the pandas pipeline for all
  1,988 ports.

![Map of ports around the Strait of Hormuz coloured by change in daily port calls](output/map_gulf.png)

Interactive world map: `output/map.html` (download it and open it in a browser; GitHub does not display it).

![Strait of Hormuz daily vessel transits, 2026 against the same dates in 2025: all vessels and dry bulk](output/hormuz_before_after.png)

> Status: 16 tests pass (synthetic data). All data is downloaded through PortWatch's public API (retrieved
> 11 Dec 2026, see `data/manifest.json`). Every figure below comes from that run and was recomputed
> independently from the raw tables with plain pandas.

## Questions
1. How did daily port calls and chokepoint transits change from 1 Mar to 4 Dec 2026, compared with the same
   dates in 2025 (and, as a check, in 2024)?
2. Do ports close to the Strait of Hormuz behave differently from the rest?
3. How much do those answers change once gaps, zeros, duplicates and spikes are handled?
4. Did traffic rise elsewhere in the same window?

## Findings
Window: 1 Mar to 4 Dec 2026 (the daily ports table ends on 4 Dec), against the same dates in 2025.
Metric: mean vessel transits (chokepoints) or port calls (ports) a day, after cleaning unless stated.

**Strait of Hormuz**
- Transits fell from about 91 a day to about 6, a fall of 94%. The break is abrupt: 57 on 28 Feb, 20 on
  1 Mar and 4 on 2 Mar. The first four days of December read 1, 1, 6 and 0.
- By vessel type (raw counts): tankers fell 96%, container ships 97% and dry bulk 86%.
- In February 2026, before the break, traffic ran above the 2025 level (7-day mean peaking at about 105 a day).
- One sustained partial recovery: from 22 Jun to 14 Jul 2026 transits averaged about 21 a day (highest single
  day 51, on 24 Jun) before falling back to single figures. The cleaning rules flag none of these days. The
  data does not say why.

**Ports near Hormuz (28 ports within 600 km, great-circle distance)**
- Median change: **-49% near Hormuz against -3% for all 1,988 ports** with traffic in the baseline. Counting only
  ports with at least one call a day in the baseline: -53% (18 ports) against -4% (873 ports).
- Combined, the 28 ports fell from about 113 calls a day to about 45 (-60%, raw counts), against -4% for all
  other ports combined. By vessel type:
  container ships -74%, tankers -66%, dry bulk -51%.
- The largest ports: Jebel Ali -84% (25 to 4 calls a day), Khalifa Port -84%, Fujairah -50%, Dubai -37%,
  Port of Sohar -30%, Abu Dhabi -11%.
- Not every nearby port fell. Khor Fakkan rose 34%, from about 1.1 to 1.5 calls a day; several very small
  ports show large percentage swings on fewer than one call a day, so they are listed in
  `output/focus_ports.csv` but not interpreted here.

**Other chokepoints** moved far less: Malacca -7%, Bab el-Mandeb -6%, Suez +6.5%, Cape of Good Hope -2%. Some
smaller straits look large against 2025 but not against 2024: Kerch is -64% against 2025 yet +24% against 2024
(2025 was an unusually busy year there), and Mindoro +49% becomes +16%. Bosporus is down against both (-26%, -30%).
The causes are not in this data, so no explanation is offered.

**Did traffic go elsewhere?**

![Ports near the Strait of Hormuz: change in daily port calls, by side of the strait, against 2025 and 2024](output/rerouting_near_ports.png)

- Ports on the far side of the strait (the Gulf of Oman coast, east of 56.3°E), which ships reach without passing
  through it, fell much less than ports behind it: combined -31% against -67% (against 2024: -29% and -64%).
  Fujairah fell 50% and Sohar 30%; Khor Fakkan rose 34%. They still fell; they did not gain.
- Against 2025 several countries look busier, for example India +22% and Korea +11%. Against 2024 India is +1% and
  Korea -7%, so most of that apparent gain reflects a quieter 2025, not a busier 2026.
- A few ports rose against both years, mostly on the Indian subcontinent: Karachi +58% against 2025 and +36% against
  2024, Kandla +45% and +27%, Visakhapatnam +62% and +28%, Haldia +61% and +24%. This is consistent with some
  traffic moving there, but port-call counts carry no cargo origin, so the data cannot show the cause.
- The Gulf has no sea route around Hormuz, so Suez, the Cape of Good Hope and Bab el-Mandeb would not carry
  diverted Gulf cargo; they are within a few per cent of both 2025 and 2024, so the main global routes were largely
  unaffected. The alternatives to the strait are overland, to ports outside the Gulf: see the Red Sea and Arabian
  Sea ports below.
- Outside the Gulf, Red Sea and Arabian Sea ports moved differently. On the Red Sea, Jeddah fell 28% against 2025
  (33% against 2024) and Yanbu's King Fahd Port fell 10% (24%). On the Arabian Sea coast of Oman, Duqm rose 51%
  against 2025 (78% against 2024) and Salalah 20% (24%). The data shows the changes, not their cause.
- Tables: `output/rerouting_*.csv` (ports, chokepoints, countries, largest gainers, summary).

**How unusual is it?**
- *A normal year for comparison.* Comparing the two baseline years with each other (2025 against 2024, same dates)
  shows how much ports move when nothing unusual happens. Across all ports the median change was -2%; for
  ports with at least one call a day, 90% changed by between -26% and +18%. The ports behind the strait together
  rose 9% and the far-side ports 4%. The 2026 falls (-67% and -31% combined; Jebel Ali and Khalifa Port both -84%)
  are far outside that range. Tables: `output/rerouting_normal_variation.csv` and the `placebo_1y_vs_2y` column of
  `output/rerouting_ports.csv`.
- *Seven earlier years at the chokepoints.* For the same dates in 2019 to 2025, Hormuz averaged between 72.7 and
  97.0 transits a day; in 2026 it averaged 5.6, more than 8 standard deviations below the 2019-2025 mean. The
  Bosporus (69.8 a day against a 2019-2025 range of 88.2 to 104.9) and the Korea Strait (210.2 against 221.8 to
  239.7) were also below their past range. Table: `output/rerouting_chokepoint_history.csv`.

**Ships against cargo**
- Port calls count ships of any size equally. PortWatch also estimates vessel capacity at chokepoints and trade
  volumes at ports (both estimates, from vessel type, size and draught).
- Hormuz vessel capacity fell 95.5% against 2025: from 3.44 million deadweight tonnes a day to 0.16 million.
  Tanker capacity fell 97.2%, container 99.1% and dry bulk 90.4%. Against 2024 the falls are within a point.
- Estimated volumes at the ports behind the strait: exports fell 81.5% and imports 78.0% against 2025 (77% and 74%
  against 2024), more than the 67% fall in calls. Far-side ports: exports -35%, imports -15%. Ports elsewhere:
  -4% and -3%. Tables: `output/rerouting_chokepoint_capacity.csv` and `output/rerouting_volumes.csv`.

**Cross-check in SQL**: the per-port comparison is also written as two DuckDB SQL queries (`sql/`). On raw counts
they give the same result as the pandas pipeline for all 1,988 ports (largest difference 0.0 points), the same
nearest chokepoints and the same 28 ports near Hormuz. Summary: `output/port_summary_sql.csv`.

**Data quality**
- Cleaning barely moves the chokepoint headlines: the largest raw-against-cleaned difference is 1.9 points
  (Luzon: 26.7% raw, 28.6% cleaned). The real Hormuz collapse is *not* treated as an outlier.
- For ports, cleaning changes the result by more than 1 point for 33 of 1,988 ports. Abu Dhabi is the clearest
  case: two single days with 95 and 74 calls (4 and 10 Jun 2026), against a usual level of about 5, are removed
  as spikes. On raw counts Abu Dhabi looks unchanged (-0.3%); cleaned, it fell 11%.
- Zero days are common: 1,060,921 of 2,213,899 port-days, because many PortWatch ports see no calls on most days.
  This is why medians and combined totals are used above rather than averages of percentage changes.

## Data
- **Source: International Monetary Fund, PortWatch, https://portwatch.imf.org.** Daily port calls and chokepoint
  transits derived from satellite AIS vessel data, plus tables of port and chokepoint locations.
- **Transformations:** the figures here are derived, not PortWatch's own: series are cleaned (spikes removed,
  short gaps filled) and averaged over date windows, as described under Method. This project is independent and
  not endorsed by or affiliated with the IMF. Reuse of the data is subject to the
  [IMF copyright and usage terms](https://www.imf.org/en/about/copyright-and-terms). The MIT licence in `LICENSE` covers the code only, not the data.
- Five tables, all through the public ArcGIS API (`python -m pw.get_data`): `PortWatch_ports_database`,
  `PortWatch_chokepoints_database`, `Daily_Chokepoints_Data`, `Daily_Ports_Data` (from 1 Jan 2024 only: the
  full table is about 6 million rows; calls by vessel type plus estimated import and export tonnes) and `portwatch_disruptions_database`.
- `data/manifest.json` records each query, row count, date range and retrieval time. PortWatch revises past
  figures, so a later download may differ slightly.
- Raw downloads go to `data/raw/` and are not committed.

## Method
1. `pw.get_data` downloads the five tables through the API, in pages of up to 32,000 rows, filtering on the
   server, and checks each download against the server's row count.
2. `pw.quality` profiles and cleans each daily series. Each rule is logged with a count: duplicate rows dropped,
   missing days found, zero days found, outliers removed (more than 6 robust standard deviations from a 29-day
   rolling median, using the median absolute deviation), short gaps (up to 3 days) filled by interpolation.
   Longer gaps stay missing. Zero days are counted but kept. A sustained shift is not removed as an outlier: no
   Hormuz day from 15 Feb to 31 Mar 2026 is flagged, because the 29-day median moves with the new level. The
   limit of the rule is the other way round: a genuine one- or two-day surge is removed as a spike.
3. Mean daily calls in the event window against a baseline (default: the same dates one year earlier), on raw
   and on cleaned values, to show the effect of cleaning.
4. `pw.geo` finds each port's nearest chokepoint by great-circle (haversine) distance.
5. `pw.mapmaker` writes an interactive HTML map (`output/map.html`): ports coloured by % change and sized by
   baseline volume, chokepoint markers with recent trend.
6. `pw.charts` draws the before/after chart for one chokepoint.
7. `sql/port_changes.sql` and `sql/summary.sql` repeat the per-port comparison in SQL: window averages with
   `FILTER`, haversine distances with a `CROSS JOIN` and `arg_min`, and near/elsewhere/all groups with
   `GROUPING SETS`. `pw.sql` runs them in DuckDB (in-process, no database server) straight from the CSVs.
8. `pw.rerouting` measures every port and chokepoint against both baselines (2025 and 2024), splits the ports near
   the focus chokepoint by side, lists the largest risers and fallers, and draws the near-ports chart. It also
   compares the two baseline years with each other (normal variation), compares each chokepoint with the same
   dates in every earlier year from 2019, and repeats the comparison on vessel capacity and on estimated trade
   volumes.
9. `pw.staticmap` draws the regional PNG map from the output tables over a grey basemap (Esri tiles, fetched when
   the map is drawn), for places such as GitHub that cannot show the interactive map.

## Run
```bash
pip install -r requirements.txt
export PYTHONPATH=src
python -m pw.get_data
python -m pw.run --ports-daily data/raw/Daily_Ports_Data.csv --ports-meta data/raw/PortWatch_ports_database.csv \
  --choke-daily data/raw/Daily_Chokepoints_Data.csv --choke-meta data/raw/PortWatch_chokepoints_database.csv \
  --event-start 2026-03-01 --event-end 2026-12-04 --event-label "Hormuz disruption, 1 Mar to 4 Dec 2026" \
  --focus-chokepoint Hormuz --focus-km 600
python -m pw.charts --choke-daily data/raw/Daily_Chokepoints_Data.csv --chokepoint Hormuz \
  --event-start 2026-03-01 --event-end 2026-12-04 --values n_total n_dry_bulk --out output/hormuz_before_after.png
python -m pw.sql --ports-daily data/raw/Daily_Ports_Data.csv --ports-meta data/raw/PortWatch_ports_database.csv \
  --choke-meta data/raw/PortWatch_chokepoints_database.csv --event-start 2026-03-01 --event-end 2026-12-04 \
  --focus Hormuz --radius-km 600
python -m pw.rerouting --ports-daily data/raw/Daily_Ports_Data.csv --ports-meta data/raw/PortWatch_ports_database.csv \
  --choke-daily data/raw/Daily_Chokepoints_Data.csv --choke-meta data/raw/PortWatch_chokepoints_database.csv \
  --event-start 2026-03-01 --event-end 2026-12-04 --focus Hormuz --radius-km 600 --outside-east-of 56.3
python -m pw.staticmap --ports output/ports_table.csv --chokes output/chokepoint_changes.csv \
  --bbox 47.3 21.8 61.5 30.6 --zoom 6 \
  --title "Ports around the Strait of Hormuz: change in daily port calls, 1 Mar to 4 Dec 2026" --out output/map_gulf.png
pytest -q tests
```
If a column is not found, the error lists the real column names; use `--ports-value` / `--choke-value` to choose
one. `python -m pw.fetch` downloads any other PortWatch table or date range.

## Troubleshooting
- **SSL certificate errors when downloading** (common behind antivirus software or company proxies): install
  `truststore` (in `requirements.txt`); the download commands then use the operating system's certificate store.
- **Windows: "No such file or directory" for a file that exists, or failed installs**: the path is longer than
  Windows' 260-character limit. Keep the project at a short path such as `C:\code\portwatch`.

## Limitations
- Satellite-derived counts are estimates and depend on vessel-tracking coverage. **In a conflict zone this matters
  more**: ships may switch off their AIS transponders, and AIS signals may be jammed or spoofed. Part of the fall at
  Hormuz and in the Gulf could be ships that are present but not visible in the data; PortWatch counts cannot tell
  the two apart.
- Port calls count ships, not cargo: a very large crude carrier and a small feeder each count as one call. The
  capacity and volume figures above address this in part; they are PortWatch estimates too.
- Fujairah is a major bunkering (refuelling) hub with large anchorages, so its calls mix cargo calls with ships
  stopping for fuel or waiting; read its figures with that in mind.
- What counts as a "call" or a "transit" is PortWatch's definition; read their methodology page before
  interpreting.
- Baselines: results are shown against 2025 and 2024. Where the two disagree (Kerch, Abu Dhabi, Bandar-E Pars),
  the baseline year matters more than the event.
- "Nearest chokepoint" and the 600 km radius use straight-line distance over the Earth's surface, not shipping
  routes. "Far side" of Hormuz is a simple longitude rule (east of 56.3°E), checked by hand for the 28 ports.
- Percentage changes for ports with very little traffic are unstable; read them with the baseline volume.
- The PortWatch disruptions table covers natural hazards such as cyclones and earthquakes, so it does not define
  the Hormuz window. The window comes from the break in the data itself (early March 2026).
- The tests use synthetic data to check the code, not to say anything about shipping.

## What this data cannot show
Why traffic changed. Port-call and transit counts carry no cargo origin or destination, so diverted voyages cannot be
told apart from other changes. Voyage-level data would be needed for that.

## Possible extensions
- A forecast baseline: model each series on 2019-2025 (trend and seasonality) and compare 2026 with the forecast
  and its prediction interval, instead of with single earlier years.
- Uncertainty ranges for the headline changes, for example by resampling days within each window.
