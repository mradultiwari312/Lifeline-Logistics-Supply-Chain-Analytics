/* =====================================================================
   03_analysis.sql  -  17 business questions
   ---------------------------------------------------------------------
   Each query starts with a marker line:   -- @qNN | Title | Question
   scripts/03_run_analysis.py runs them in order and saves outputs/qNN_*.csv
   Most queries read from v_shipment_enriched (grain = 1 shipment).
   Cost metrics use only shipments that have BOTH a freight bill and a
   weight (has_cost_data = 1), and are weighted:  SUM(freight)/SUM(kg).
   ===================================================================== */


-- @q01 | Executive summary | What is the size of the programme and how well did it deliver?
SELECT COUNT(*)                                                         AS shipments,
       (SELECT COUNT(*) FROM fact_line_item)                            AS line_items,
       COUNT(DISTINCT country_id)                                       AS countries,
       COUNT(DISTINCT CASE WHEN vendor_type = 'Direct supplier' THEN vendor_id END) AS direct_vendors,
       MIN(delivered_date)                                              AS first_delivery,
       MAX(delivered_date)                                              AS last_delivery,
       ROUND(SUM(commodity_value_usd) / 1e6, 1)                         AS commodity_value_usd_m,
       ROUND(SUM(freight_usd) / 1e6, 1)                                 AS freight_billed_usd_m,
       ROUND(SUM(weight_kg) / 1e6, 2)                                   AS weight_recorded_kt,
       ROUND(100.0 * AVG(is_on_time), 1)                                AS on_time_pct,
       ROUND(AVG(CASE WHEN days_late > 0 THEN days_late END), 1)        AS avg_days_late_when_late,
       ROUND(SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN weight_kg END), 2)  AS freight_usd_per_kg,
       ROUND(100.0 * SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN commodity_value_usd END), 1) AS freight_pct_of_value
FROM v_shipment_enriched;


-- @q02 | Data-quality audit | How much of the freight and weight data is actually usable?
SELECT 'Freight cost'                                         AS field,
       freight_status                                         AS status,
       COUNT(*)                                               AS line_items,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)     AS pct_of_lines
FROM fact_line_item
GROUP BY freight_status
UNION ALL
SELECT 'Weight', weight_status, COUNT(*),
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)
FROM fact_line_item
GROUP BY weight_status
ORDER BY field, line_items DESC;


-- @q03 | Year-over-year trend | How did volume, spend and reliability change each year?
WITH yearly AS (
    SELECT delivery_year,
           COUNT(*)                          AS shipments,
           SUM(commodity_value_usd) / 1e6    AS value_m,
           100.0 * AVG(is_on_time)           AS on_time_pct
    FROM v_shipment_enriched
    GROUP BY delivery_year
)
SELECT delivery_year,
       shipments,
       ROUND(value_m, 1)                                                        AS value_usd_m,
       ROUND(100.0 * (value_m - LAG(value_m) OVER (ORDER BY delivery_year))
                   / LAG(value_m) OVER (ORDER BY delivery_year), 1)             AS value_yoy_pct,
       ROUND(SUM(value_m) OVER (ORDER BY delivery_year), 1)                     AS cumulative_value_usd_m,
       ROUND(on_time_pct, 1)                                                    AS on_time_pct,
       ROUND(on_time_pct - LAG(on_time_pct) OVER (ORDER BY delivery_year), 1)   AS on_time_change_pts
FROM yearly
ORDER BY delivery_year;


-- @q04 | Shipment-mode economics | What does each transport mode cost, and how reliable is it?
WITH per_kg AS (          -- shipment-level $/kg, numbered for a true median
    SELECT shipment_mode,
           freight_usd / weight_kg AS usd_per_kg,
           ROW_NUMBER() OVER (PARTITION BY shipment_mode ORDER BY freight_usd / weight_kg) AS rn,
           COUNT(*)     OVER (PARTITION BY shipment_mode)                                  AS n
    FROM v_shipment_enriched
    WHERE has_cost_data = 1
),
median AS (
    SELECT shipment_mode, AVG(usd_per_kg) AS median_usd_per_kg
    FROM per_kg
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
    GROUP BY shipment_mode
)
SELECT s.shipment_mode,
       COUNT(*)                                                                   AS shipments,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                         AS share_of_shipments_pct,
       ROUND(SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN weight_kg END), 2)            AS weighted_usd_per_kg,
       ROUND(m.median_usd_per_kg, 2)                                              AS median_usd_per_kg,
       ROUND(100.0 * SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN commodity_value_usd END), 1)  AS freight_pct_of_value,
       ROUND(100.0 * AVG(is_on_time), 1)                                          AS on_time_pct,
       ROUND(AVG(CASE WHEN days_late > 0 THEN days_late END), 1)                  AS avg_days_late_when_late
FROM v_shipment_enriched s
LEFT JOIN median m USING (shipment_mode)
GROUP BY s.shipment_mode
ORDER BY weighted_usd_per_kg DESC;


-- @q05 | Air-to-ocean savings scenario | How much would moving air freight to ocean have saved, country by country?
WITH country_mode AS (
    SELECT country_name, shipment_mode,
           SUM(freight_usd)               AS freight,
           SUM(weight_kg)                 AS kg,
           SUM(freight_usd) / SUM(weight_kg) AS usd_per_kg
    FROM v_shipment_enriched
    WHERE has_cost_data = 1 AND shipment_mode IN ('Air', 'Ocean')
    GROUP BY country_name, shipment_mode
),
paired AS (               -- only countries that actually used BOTH modes
    SELECT a.country_name,
           a.kg          AS air_kg,
           a.freight     AS air_freight,
           a.usd_per_kg  AS air_usd_per_kg,
           o.usd_per_kg  AS ocean_usd_per_kg
    FROM country_mode a
    JOIN country_mode o ON o.country_name = a.country_name AND o.shipment_mode = 'Ocean'
    WHERE a.shipment_mode = 'Air'
)
SELECT country_name,
       ROUND(air_kg / 1000.0, 1)                                         AS air_tonnes,
       ROUND(air_usd_per_kg, 2)                                          AS air_usd_per_kg,
       ROUND(ocean_usd_per_kg, 2)                                        AS ocean_usd_per_kg,
       ROUND(air_usd_per_kg / ocean_usd_per_kg, 1)                       AS air_premium_x,
       ROUND(air_kg * (air_usd_per_kg - ocean_usd_per_kg) / 1e6, 2)      AS saving_if_100pct_shifted_usd_m,
       ROUND(0.25 * air_kg * (air_usd_per_kg - ocean_usd_per_kg) / 1e6, 2) AS saving_if_25pct_shifted_usd_m,
       ROUND(SUM(0.25 * air_kg * (air_usd_per_kg - ocean_usd_per_kg)) OVER () / 1e6, 2) AS total_saving_25pct_usd_m
FROM paired
WHERE air_usd_per_kg > ocean_usd_per_kg
ORDER BY saving_if_25pct_shifted_usd_m DESC;


-- @q06 | Country scorecard | Which destination countries are the largest, most expensive and least reliable?
WITH c AS (
    SELECT country_name, region,
           COUNT(*)                                                   AS shipments,
           SUM(commodity_value_usd) / 1e6                             AS value_m,
           SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN weight_kg END)    AS usd_per_kg,
           100.0 * AVG(is_on_time)                                    AS on_time_pct,
           AVG(CASE WHEN days_late > 0 THEN days_late END)            AS avg_days_late
    FROM v_shipment_enriched
    GROUP BY country_name, region
    HAVING COUNT(*) >= 30
)
SELECT RANK() OVER (ORDER BY value_m DESC)         AS value_rank,
       country_name, region, shipments,
       ROUND(value_m, 1)                           AS value_usd_m,
       ROUND(100.0 * value_m / SUM(value_m) OVER (), 1) AS share_of_value_pct,
       ROUND(usd_per_kg, 2)                        AS freight_usd_per_kg,
       ROUND(on_time_pct, 1)                       AS on_time_pct,
       RANK() OVER (ORDER BY on_time_pct ASC)      AS worst_on_time_rank,
       ROUND(avg_days_late, 1)                     AS avg_days_late_when_late
FROM c
ORDER BY value_rank;


-- @q07 | Vendor scorecard | Which direct suppliers deliver on time, and which drag performance down?
WITH v AS (
    SELECT vendor_name,
           COUNT(*)                                          AS shipments,
           SUM(commodity_value_usd) / 1e6                    AS value_m,
           100.0 * AVG(is_on_time)                           AS on_time_pct,
           SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END)    AS late_shipments,
           AVG(CASE WHEN days_late > 0 THEN days_late END)   AS avg_days_late,
           AVG(lead_time_days)                               AS avg_lead_time
    FROM v_shipment_enriched
    WHERE vendor_type = 'Direct supplier'
    GROUP BY vendor_name
    HAVING COUNT(*) >= 20
)
SELECT DENSE_RANK() OVER (ORDER BY on_time_pct DESC)  AS reliability_rank,
       vendor_name, shipments,
       ROUND(value_m, 1)                              AS value_usd_m,
       ROUND(on_time_pct, 1)                          AS on_time_pct,
       late_shipments,
       ROUND(avg_days_late, 1)                        AS avg_days_late_when_late,
       ROUND(avg_lead_time, 0)                        AS avg_po_to_delivery_days,
       CASE NTILE(4) OVER (ORDER BY on_time_pct DESC)
            WHEN 1 THEN 'Q1 - Strategic'
            WHEN 2 THEN 'Q2 - Reliable'
            WHEN 3 THEN 'Q3 - Monitor'
            ELSE        'Q4 - Improvement plan'
       END                                            AS vendor_tier
FROM v
ORDER BY reliability_rank, value_m DESC;


-- @q08 | Supplier spend Pareto | How concentrated is spend among direct suppliers?
WITH spend AS (
    SELECT vendor_name, SUM(commodity_value_usd) AS value
    FROM v_shipment_enriched
    WHERE vendor_type = 'Direct supplier'
    GROUP BY vendor_name
),
running AS (
    SELECT vendor_name, value,
           ROW_NUMBER() OVER (ORDER BY value DESC)                           AS vendor_rank,
           SUM(value) OVER (ORDER BY value DESC ROWS UNBOUNDED PRECEDING)
             / SUM(value) OVER ()                                            AS cum_share
    FROM spend
)
SELECT vendor_rank, vendor_name,
       ROUND(value / 1e6, 1)                     AS value_usd_m,
       ROUND(100.0 * cum_share, 1)               AS cumulative_share_pct,
       CASE WHEN cum_share - value / (SELECT SUM(value) FROM spend) < 0.80
            THEN 'A - top 80% of spend' ELSE 'B/C - long tail' END AS pareto_class
FROM running
WHERE vendor_rank <= 15 OR cum_share <= 0.95
ORDER BY vendor_rank;


-- @q09 | Fulfilment channel | Do Regional Distribution Centres beat direct-from-vendor shipping?
SELECT fulfill_via,
       COUNT(*)                                                          AS shipments,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                AS share_pct,
       ROUND(AVG(commodity_value_usd), 0)                                AS avg_shipment_value_usd,
       ROUND(SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN weight_kg END), 2)   AS freight_usd_per_kg,
       ROUND(100.0 * SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN commodity_value_usd END), 1) AS freight_pct_of_value,
       ROUND(100.0 * AVG(is_on_time), 1)                                 AS on_time_pct,
       ROUND(100.0 * AVG(CASE WHEN days_late > 30 THEN 1.0 ELSE 0 END), 1) AS pct_over_30_days_late
FROM v_shipment_enriched
GROUP BY fulfill_via;


-- @q10 | Incoterm impact | Which delivery terms give the cheapest freight for direct shipments?
SELECT inco_term,
       COUNT(*)                                                          AS shipments,
       SUM(has_cost_data)                                                AS shipments_with_cost,
       ROUND(SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN weight_kg END), 2)   AS freight_usd_per_kg,
       ROUND(100.0 * SUM(CASE WHEN has_cost_data = 1 THEN freight_usd END)
             / SUM(CASE WHEN has_cost_data = 1 THEN commodity_value_usd END), 1) AS freight_pct_of_value,
       ROUND(100.0 * AVG(is_on_time), 1)                                 AS on_time_pct,
       ROUND(100.0 * AVG(freight_status = 'Included in commodity cost'), 1) AS pct_freight_bundled
FROM v_shipment_enriched
WHERE fulfill_via = 'Direct Drop'
GROUP BY inco_term
HAVING COUNT(*) >= 10
ORDER BY shipments DESC;


-- @q11 | Order-to-delivery lead time | How long from purchase order to delivery, by mode (percentiles)?
WITH lt AS (
    SELECT shipment_mode, lead_time_days,
           ROW_NUMBER() OVER (PARTITION BY shipment_mode ORDER BY lead_time_days) AS rn,
           COUNT(*)     OVER (PARTITION BY shipment_mode)                         AS n
    FROM v_shipment_enriched
    WHERE fulfill_via = 'Direct Drop' AND lead_time_days BETWEEN 0 AND 730
)
SELECT shipment_mode,
       MAX(n)                                                              AS shipments,
       MAX(CASE WHEN rn = CAST(0.25 * n AS INTEGER) + 1 THEN lead_time_days END) AS p25_days,
       MAX(CASE WHEN rn = CAST(0.50 * n AS INTEGER) + 1 THEN lead_time_days END) AS median_days,
       MAX(CASE WHEN rn = CAST(0.75 * n AS INTEGER) + 1 THEN lead_time_days END) AS p75_days,
       MAX(CASE WHEN rn = CAST(0.90 * n AS INTEGER) + 1 THEN lead_time_days END) AS p90_days,
       ROUND(AVG(lead_time_days), 0)                                       AS mean_days
FROM lt
GROUP BY shipment_mode
ORDER BY median_days;


-- @q12 | Delay distribution | When shipments are late, how late are they?
SELECT delay_bucket,
       COUNT(*)                                                               AS shipments,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                     AS pct,
       ROUND(100.0 * SUM(COUNT(*)) OVER (ORDER BY delay_bucket)
             / SUM(COUNT(*)) OVER (), 1)                                      AS cumulative_pct,
       ROUND(SUM(commodity_value_usd) / 1e6, 1)                               AS value_usd_m
FROM v_shipment_enriched
GROUP BY delay_bucket
ORDER BY delay_bucket;


-- @q13 | Generic price erosion | How much did the price of the five most-shipped ARVs fall over time?
WITH top_items AS (
    SELECT product_id
    FROM fact_line_item f JOIN dim_product p USING (product_id)
    WHERE p.product_group = 'ARV'
    GROUP BY product_id
    ORDER BY COUNT(*) DESC
    LIMIT 5
),
yearly AS (
    SELECT p.item_description,
           CAST(strftime('%Y', f.delivered_date) AS INTEGER)  AS yr,
           SUM(f.line_value_usd) / SUM(f.quantity_packs)      AS usd_per_pack   -- volume-weighted
    FROM fact_line_item f
    JOIN dim_product p USING (product_id)
    WHERE f.product_id IN (SELECT product_id FROM top_items) AND f.quantity_packs > 0
    GROUP BY p.item_description, yr
)
SELECT item_description, yr AS year,
       ROUND(usd_per_pack, 2)                                                   AS usd_per_pack,
       ROUND(100.0 * (usd_per_pack / FIRST_VALUE(usd_per_pack)
             OVER (PARTITION BY item_description ORDER BY yr) - 1), 1)          AS change_vs_first_year_pct
FROM yearly
WHERE yr >= 2008
ORDER BY item_description, yr;


-- @q14 | Reliability hot-spot matrix | On-time % for the 12 biggest countries, by transport mode (pivot)
WITH top_c AS (
    SELECT country_name FROM v_shipment_enriched
    GROUP BY country_name ORDER BY SUM(commodity_value_usd) DESC LIMIT 12
)
SELECT country_name,
       COUNT(*)                                                                                  AS shipments,
       ROUND(100.0 * AVG(is_on_time), 1)                                                         AS all_modes,
       ROUND(100.0 * AVG(CASE WHEN shipment_mode = 'Air'         THEN is_on_time END), 1)        AS air,
       ROUND(100.0 * AVG(CASE WHEN shipment_mode = 'Air Charter' THEN is_on_time END), 1)        AS air_charter,
       ROUND(100.0 * AVG(CASE WHEN shipment_mode = 'Truck'       THEN is_on_time END), 1)        AS truck,
       ROUND(100.0 * AVG(CASE WHEN shipment_mode = 'Ocean'       THEN is_on_time END), 1)        AS ocean
FROM v_shipment_enriched
WHERE country_name IN (SELECT country_name FROM top_c)
GROUP BY country_name
ORDER BY all_modes;


-- @q15 | Problem lanes | Which country + mode + vendor lanes produce the most late deliveries?
SELECT country_name, shipment_mode, vendor_name,
       COUNT(*)                                          AS shipments,
       SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END)    AS late_shipments,
       ROUND(100.0 * AVG(is_on_time), 1)                 AS on_time_pct,
       ROUND(AVG(CASE WHEN days_late > 0 THEN days_late END), 1) AS avg_days_late_when_late,
       ROUND(100.0 * SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END)
             / SUM(SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END)) OVER (), 1) AS share_of_all_late_pct
FROM v_shipment_enriched
GROUP BY country_name, shipment_mode, vendor_name
HAVING COUNT(*) >= 20
ORDER BY late_shipments DESC
LIMIT 10;


-- @q16 | Economies of scale | Does freight per kg fall as shipments get heavier?
SELECT CASE
         WHEN weight_kg <    100 THEN '1. < 100 kg'
         WHEN weight_kg <    500 THEN '2. 100-499 kg'
         WHEN weight_kg <   2000 THEN '3. 500-1,999 kg'
         WHEN weight_kg <  10000 THEN '4. 2,000-9,999 kg'
         ELSE                         '5. 10,000+ kg'
       END                                                      AS weight_band,
       COUNT(*)                                                 AS shipments,
       ROUND(SUM(freight_usd) / SUM(weight_kg), 2)              AS freight_usd_per_kg,
       ROUND(100.0 * SUM(freight_usd) / SUM(commodity_value_usd), 1) AS freight_pct_of_value,
       ROUND(100.0 * AVG(shipment_mode IN ('Air', 'Air Charter')), 1) AS pct_by_air
FROM v_shipment_enriched
WHERE has_cost_data = 1
GROUP BY weight_band
ORDER BY weight_band;


-- @q17 | Insurance cost trend | What share of commodity value is spent on insurance each year?
SELECT CAST(strftime('%Y', delivered_date) AS INTEGER)                AS year,
       ROUND(SUM(insurance_usd) / 1e6, 2)                             AS insurance_usd_m,
       ROUND(100.0 * SUM(insurance_usd)
             / SUM(CASE WHEN insurance_usd IS NOT NULL THEN line_value_usd END), 3) AS insurance_pct_of_value
FROM fact_line_item
GROUP BY year
ORDER BY year;
