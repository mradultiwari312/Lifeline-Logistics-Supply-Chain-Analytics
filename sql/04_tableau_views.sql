/* =====================================================================
   04_tableau_views.sql  -  the single, analysis-ready table for Tableau
   ---------------------------------------------------------------------
   Grain: 1 row = 1 shipment (ASN / DN).  Friendly column names.
   "(cost sample)" columns are filled only for shipments that have BOTH
   a freight bill and a weight, so that in Tableau
       SUM([Freight USD (cost sample)]) / SUM([Weight KG (cost sample)])
   gives the correctly weighted freight cost per kg.
   Exported to tableau/data/shipments.csv by scripts/03_run_analysis.py
   ===================================================================== */

DROP VIEW IF EXISTS v_tableau_shipments;

CREATE VIEW v_tableau_shipments AS
WITH supplier_rank AS (       -- rank direct suppliers by total spend (used for a Top-10 filter)
    SELECT vendor_id,
           DENSE_RANK() OVER (ORDER BY SUM(commodity_value_usd) DESC) AS spend_rank
    FROM v_shipment_enriched
    WHERE vendor_type = 'Direct supplier'
    GROUP BY vendor_id
)
SELECT asn_dn_no                                                   AS "Shipment ID",
       map_name                                                    AS "Country",
       country_name                                                AS "Country (as reported)",
       region                                                      AS "Region",
       vendor_name                                                 AS "Vendor",
       CASE vendor_name
         WHEN 'SCMS from RDC'                                          THEN 'SCMS Regional DC'
         WHEN 'Orgenics, Ltd'                                          THEN 'Orgenics'
         WHEN 'Aurobindo Pharma Limited'                               THEN 'Aurobindo'
         WHEN 'MYLAN LABORATORIES LTD (FORMERLY MATRIX LABORATORIES)'  THEN 'Mylan'
         WHEN 'HETERO LABS LIMITED'                                    THEN 'Hetero Labs'
         WHEN 'CIPLA LIMITED'                                          THEN 'Cipla'
         WHEN 'ABBVIE LOGISTICS (FORMERLY ABBOTT LOGISTICS BV)'        THEN 'AbbVie'
         WHEN 'STRIDES ARCOLAB LIMITED'                                THEN 'Strides Arcolab'
         WHEN 'Trinity Biotech, Plc'                                   THEN 'Trinity Biotech'
         WHEN 'S. BUYS WHOLESALER'                                     THEN 'S. Buys'
         WHEN 'Standard Diagnostics, Inc.'                             THEN 'Standard Diagnostics'
         WHEN 'MERCK SHARP & DOHME IDEA GMBH (FORMALLY MERCK SHARP & DOHME B.V.)' THEN 'MSD (Merck)'
         WHEN 'CHEMBIO DIAGNOSTIC SYSTEMS, INC.'                       THEN 'Chembio'
         WHEN 'SHANGHAI KEHUA BIOENGINEERING CO.,LTD.  (KHB)'          THEN 'KHB Shanghai'
         WHEN 'EMCURE PHARMACEUTICALS LTD'                             THEN 'Emcure'
         WHEN 'ASPEN PHARMACARE'                                       THEN 'Aspen'
         ELSE vendor_name
       END                                                         AS "Vendor (short)",
       vendor_type                                                 AS "Vendor Type",
       CASE WHEN r.spend_rank <= 10 THEN 'Yes' ELSE 'No' END        AS "Top-10 Supplier",
       CASE fulfill_via WHEN 'From RDC' THEN 'Regional Distribution Centre'
                        ELSE 'Direct from vendor' END              AS "Fulfilment Channel",
       inco_term                                                   AS "Incoterm",
       shipment_mode                                               AS "Shipment Mode",
       main_product_group                                          AS "Product Group",
       scheduled_date                                              AS "Scheduled Date",
       delivered_date                                              AS "Delivered Date",
       CAST(delivery_year AS TEXT)                                 AS "Delivery Year",
       line_count                                                  AS "Line Items",
       ROUND(commodity_value_usd, 2)                               AS "Commodity Value USD",
       ROUND(freight_usd, 2)                                       AS "Freight USD",
       ROUND(weight_kg, 1)                                         AS "Weight KG",
       CASE WHEN has_cost_data = 1 THEN ROUND(freight_usd, 2) END        AS "Freight USD (cost sample)",
       CASE WHEN has_cost_data = 1 THEN ROUND(weight_kg, 1) END          AS "Weight KG (cost sample)",
       CASE WHEN has_cost_data = 1 THEN ROUND(commodity_value_usd, 2) END AS "Value USD (cost sample)",
       freight_status                                              AS "Freight Status",
       is_on_time                                                  AS "On Time Flag",
       CASE WHEN days_late > 0 THEN 1 ELSE 0 END                   AS "Late Flag",
       days_late                                                   AS "Days Late",
       substr(delay_bucket, 4)                                     AS "Delay Bucket",
       CAST(substr(delay_bucket, 1, 1) AS INTEGER)                 AS "Delay Bucket Order",
       CASE WHEN fulfill_via = 'Direct Drop' AND lead_time_days BETWEEN 0 AND 730
            THEN lead_time_days END                                AS "PO to Delivery Days",
       CASE WHEN has_cost_data = 0 THEN NULL
            WHEN weight_kg <    100 THEN '< 100 kg'
            WHEN weight_kg <    500 THEN '100-499 kg'
            WHEN weight_kg <   2000 THEN '500-1,999 kg'
            WHEN weight_kg <  10000 THEN '2-10 t'
            ELSE                         '10 t +'
       END                                                         AS "Weight Band",
       CASE WHEN has_cost_data = 0 THEN NULL
            WHEN weight_kg <    100 THEN 1
            WHEN weight_kg <    500 THEN 2
            WHEN weight_kg <   2000 THEN 3
            WHEN weight_kg <  10000 THEN 4
            ELSE                         5
       END                                                         AS "Weight Band Order"
FROM v_shipment_enriched s
LEFT JOIN supplier_rank r USING (vendor_id);
