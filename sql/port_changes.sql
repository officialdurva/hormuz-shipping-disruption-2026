-- Per-port change in mean daily port calls: event window against the same dates one year earlier,
-- with each port's nearest chokepoint by great-circle distance.
--
-- Views (created by pw.sql from the PortWatch CSVs):
--   daily_ports(date, portid, portcalls, ...)   ports(portid, portname, country, lat, lon)
--   chokepoints(portname, lat, lon)
-- Parameters: $event_start, $event_end (dates), $focus (chokepoint name fragment), $radius_km
--
-- Uses raw counts, so it should match pw.quality.window_change(..., value="raw") exactly.

WITH daily AS (                    -- exact duplicate rows count once
    SELECT DISTINCT portid, CAST(date AS DATE) AS date, portcalls
    FROM daily_ports
),

windows AS (
    SELECT
        portid,
        avg(portcalls) FILTER (WHERE date BETWEEN $event_start - INTERVAL 1 YEAR
                                              AND $event_end   - INTERVAL 1 YEAR) AS baseline_mean,
        avg(portcalls) FILTER (WHERE date BETWEEN $event_start AND $event_end)   AS event_mean
    FROM daily
    GROUP BY portid
),

distances AS (                     -- every port against every chokepoint (haversine, km)
    SELECT
        p.portid,
        c.portname AS chokepoint,
        2 * 6371.0088 * asin(sqrt(
              pow(sin(radians(c.lat - p.lat) / 2), 2)
            + cos(radians(p.lat)) * cos(radians(c.lat)) * pow(sin(radians(c.lon - p.lon) / 2), 2)
        )) AS km
    FROM ports AS p
    CROSS JOIN chokepoints AS c
),

nearest AS (
    SELECT portid, arg_min(chokepoint, km) AS nearest_chokepoint, min(km) AS dist_km
    FROM distances
    GROUP BY portid
)

SELECT
    w.portid,
    p.portname,
    p.country,
    n.nearest_chokepoint,
    n.dist_km,
    w.baseline_mean,
    w.event_mean,
    100 * (w.event_mean / w.baseline_mean - 1)                                        AS pct_change,
    n.nearest_chokepoint ILIKE '%' || $focus || '%' AND n.dist_km <= $radius_km       AS near_focus
FROM windows AS w
JOIN ports   AS p USING (portid)
JOIN nearest AS n USING (portid)
WHERE w.baseline_mean > 0
  AND w.event_mean IS NOT NULL
ORDER BY pct_change, portid;
