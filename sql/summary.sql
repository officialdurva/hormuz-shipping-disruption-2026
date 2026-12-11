-- Ports near the focus chokepoint against everyone else, plus all ports together.
--
-- View: port_changes (the result of port_changes.sql)
-- Parameter: $min_baseline (minimum baseline calls a day; 0 keeps every port with traffic)
--
-- Two measures, because percentage changes of small ports are unstable:
--   median_pct_change    the typical port
--   combined_pct_change  all calls added up first, so big ports weigh more

SELECT
    CASE
        WHEN grouping(near_focus) = 1 THEN 'all ports'
        WHEN near_focus               THEN 'near focus'
        ELSE                               'elsewhere'
    END                                                      AS port_group,
    count(*)                                                 AS ports,
    median(pct_change)                                       AS median_pct_change,
    sum(baseline_mean)                                       AS combined_baseline_calls,
    sum(event_mean)                                          AS combined_event_calls,
    100 * (sum(event_mean) / sum(baseline_mean) - 1)         AS combined_pct_change
FROM port_changes
WHERE baseline_mean >= $min_baseline
GROUP BY GROUPING SETS ((near_focus), ())
ORDER BY grouping(near_focus), near_focus DESC;
