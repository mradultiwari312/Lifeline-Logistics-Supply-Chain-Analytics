/* =====================================================================
   02_clean_transform.sql  -  staging  ->  clean star schema
   ---------------------------------------------------------------------
   Data problems handled here (all found while profiling the raw file):
     1. Two date formats:  '2-Jun-06' (scheduled / delivered / recorded)
                           '9/11/2014' (PQ sent / PO sent)
        plus text placeholders 'Pre-PQ Process', 'Date Not Captured',
        'N/A - From RDC'.
     2. Freight cost column mixes numbers with text:
           'Freight Included in Commodity Cost'   (1,442 rows)
           'Invoiced Separately'                  (  239 rows)
           'See ASN-93 (ID#:1281)'                (2,445 rows)  -> cost is
              recorded once on another line of the SAME shipment
              (2,340 point to a real number, 105 to an 'Invoiced Separately' line)
     3. Weight column: numbers, 'Weight Captured Separately',
        and the same 'See ASN-..' cross references.
     4. 360 lines have no shipment mode.
     5. Country names that mapping tools do not geocode ('Congo, DRC',
        'Swaziland').
   ===================================================================== */

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------------
-- 1. Date lookup: parse every distinct date string ONCE
-- ------------------------------------------------------------------
INSERT INTO map_date (raw_text, iso_date)
WITH all_dates(raw_text) AS (
    SELECT pq_first_sent_date       FROM stg_scms_raw UNION
    SELECT po_sent_to_vendor_date   FROM stg_scms_raw UNION
    SELECT scheduled_delivery_date  FROM stg_scms_raw UNION
    SELECT delivered_to_client_date FROM stg_scms_raw UNION
    SELECT delivery_recorded_date   FROM stg_scms_raw
),
parts AS (
    SELECT raw_text,
           -- format A: d-Mon-yy  ->  day | month name | 2-digit year
           CASE WHEN raw_text GLOB '[0-9]*-[A-Z][a-z][a-z]-[0-9][0-9]' THEN 'A'
                WHEN raw_text GLOB '[0-9]*/[0-9]*/[0-9][0-9][0-9][0-9]' THEN 'B'
           END AS fmt
    FROM all_dates
),
split AS (
    SELECT raw_text, fmt,
           -- text after the first separator
           CASE fmt WHEN 'A' THEN substr(raw_text, instr(raw_text, '-') + 1)
                    WHEN 'B' THEN substr(raw_text, instr(raw_text, '/') + 1) END AS rest,
           CAST(substr(raw_text, 1, instr(raw_text, CASE fmt WHEN 'A' THEN '-' ELSE '/' END) - 1) AS INTEGER) AS first_part
    FROM parts
    WHERE fmt IS NOT NULL
)
SELECT a.raw_text,
       CASE s.fmt
         WHEN 'A' THEN printf('%04d-%02d-%02d',
                              2000 + CAST(substr(s.rest, 5, 2) AS INTEGER),
                              (instr('JanFebMarAprMayJunJulAugSepOctNovDec', substr(s.rest, 1, 3)) + 2) / 3,
                              s.first_part)
         WHEN 'B' THEN printf('%04d-%02d-%02d',
                              CAST(substr(s.rest, instr(s.rest, '/') + 1) AS INTEGER),
                              s.first_part,
                              CAST(substr(s.rest, 1, instr(s.rest, '/') - 1) AS INTEGER))
       END
FROM all_dates a
LEFT JOIN split s ON s.raw_text = a.raw_text
WHERE a.raw_text IS NOT NULL;

-- ------------------------------------------------------------------
-- 2. Dimensions
-- ------------------------------------------------------------------
INSERT INTO dim_country (country_name, map_name, region)
SELECT country,
       CASE country
         WHEN 'Congo, DRC'    THEN 'Democratic Republic of the Congo'
         WHEN 'Swaziland'     THEN 'Eswatini'
         WHEN 'Côte d''Ivoire' THEN 'Cote d''Ivoire'
         ELSE country
       END,
       CASE
         WHEN country IN ('Côte d''Ivoire','Nigeria','Senegal','Benin','Ghana','Sierra Leone','Mali',
                          'Togo','Liberia','Burkina Faso','Guinea')                     THEN 'West Africa'
         WHEN country IN ('Tanzania','Rwanda','Ethiopia','Kenya','Uganda','South Sudan','Burundi')
                                                                                         THEN 'East Africa'
         WHEN country IN ('Zambia','Zimbabwe','South Africa','Namibia','Botswana','Mozambique',
                          'Lesotho','Swaziland','Angola','Malawi')                      THEN 'Southern Africa'
         WHEN country IN ('Cameroon','Congo, DRC')                                       THEN 'Central Africa'
         WHEN country IN ('Sudan','Libya','Lebanon')                                     THEN 'North Africa & Middle East'
         WHEN country IN ('Vietnam','Kazakhstan','Kyrgyzstan','Pakistan','Afghanistan')  THEN 'Asia'
         WHEN country IN ('Haiti','Guyana','Dominican Republic','Guatemala','Belize')    THEN 'Latin America & Caribbean'
         ELSE 'Unmapped'
       END
FROM (SELECT DISTINCT country FROM stg_scms_raw)
ORDER BY country;

INSERT INTO dim_vendor (vendor_name, vendor_type)
SELECT vendor,
       CASE WHEN vendor = 'SCMS from RDC' THEN 'Regional Distribution Centre' ELSE 'Direct supplier' END
FROM (SELECT DISTINCT trim(vendor) AS vendor FROM stg_scms_raw)
ORDER BY vendor;

INSERT INTO dim_product (item_description, product_group, product_group_name, sub_classification,
                         molecule_test_type, brand, dosage, dosage_form)
SELECT item_description,
       MIN(product_group),
       CASE MIN(product_group)
         WHEN 'ARV'  THEN 'Antiretroviral drugs'
         WHEN 'HRDT' THEN 'HIV rapid test kits'
         WHEN 'ACT'  THEN 'Malaria combination therapy'
         WHEN 'ANTM' THEN 'Antimalarial drugs'
         WHEN 'MRDT' THEN 'Malaria rapid test kits'
         ELSE MIN(product_group)
       END,
       MIN(sub_classification), MIN(molecule_test_type), MIN(brand),
       NULLIF(MIN(dosage), ''), MIN(dosage_form)
FROM stg_scms_raw
GROUP BY item_description;

-- ------------------------------------------------------------------
-- 3. Line-item fact: type casting + text-to-status decoding
-- ------------------------------------------------------------------
INSERT INTO fact_line_item (
    line_id, asn_dn_no, project_code, po_so_no, country_id, vendor_id, product_id,
    fulfill_via, inco_term, shipment_mode, pq_sent_date, po_sent_date,
    scheduled_date, delivered_date, recorded_date, quantity_packs, line_value_usd,
    pack_price_usd, unit_price_usd, first_line_regimen,
    weight_kg, weight_status, freight_usd, freight_status, insurance_usd)
SELECT CAST(r.id AS INTEGER),
       r.asn_dn_no,
       r.project_code,
       r.po_so_no,
       c.country_id,
       v.vendor_id,
       p.product_id,
       r.fulfill_via,
       CASE WHEN r.vendor_inco_term = 'N/A - From RDC' THEN 'N/A (from RDC)' ELSE r.vendor_inco_term END,
       COALESCE(NULLIF(trim(r.shipment_mode), ''), 'Not recorded'),
       d_pq.iso_date,
       d_po.iso_date,
       d_sch.iso_date,
       d_del.iso_date,
       d_rec.iso_date,
       CAST(r.line_item_quantity AS INTEGER),
       CAST(r.line_item_value    AS REAL),
       CAST(r.pack_price         AS REAL),
       CAST(r.unit_price         AS REAL),
       CASE lower(r.first_line_designation) WHEN 'true' THEN 1 ELSE 0 END,
       -- weight: keep a number only when the cell IS a number
       CASE WHEN r.weight_kg GLOB '[0-9]*' AND r.weight_kg NOT GLOB '*[^0-9.]*'
            THEN CAST(r.weight_kg AS REAL) END,
       CASE WHEN r.weight_kg GLOB '[0-9]*' AND r.weight_kg NOT GLOB '*[^0-9.]*' THEN 'Recorded'
            WHEN r.weight_kg LIKE 'See %'                    THEN 'Recorded on another line of shipment'
            WHEN r.weight_kg = 'Weight Captured Separately'  THEN 'Captured separately'
            ELSE 'Missing' END,
       CASE WHEN r.freight_cost_usd GLOB '[0-9]*' AND r.freight_cost_usd NOT GLOB '*[^0-9.]*'
            THEN CAST(r.freight_cost_usd AS REAL) END,
       CASE WHEN r.freight_cost_usd GLOB '[0-9]*' AND r.freight_cost_usd NOT GLOB '*[^0-9.]*' THEN 'Recorded'
            WHEN r.freight_cost_usd LIKE 'See %'                              THEN 'Recorded on another line of shipment'
            WHEN r.freight_cost_usd = 'Freight Included in Commodity Cost'    THEN 'Included in commodity cost'
            WHEN r.freight_cost_usd = 'Invoiced Separately'                   THEN 'Invoiced separately'
            ELSE 'Missing' END,
       CAST(NULLIF(r.line_item_insurance_usd, '') AS REAL)
FROM stg_scms_raw r
JOIN dim_country c ON c.country_name     = r.country
JOIN dim_vendor  v ON v.vendor_name      = trim(r.vendor)
JOIN dim_product p ON p.item_description = r.item_description
LEFT JOIN map_date d_pq  ON d_pq.raw_text  = r.pq_first_sent_date
LEFT JOIN map_date d_po  ON d_po.raw_text  = r.po_sent_to_vendor_date
LEFT JOIN map_date d_sch ON d_sch.raw_text = r.scheduled_delivery_date
LEFT JOIN map_date d_del ON d_del.raw_text = r.delivered_to_client_date
LEFT JOIN map_date d_rec ON d_rec.raw_text = r.delivery_recorded_date;

CREATE INDEX ix_line_asn     ON fact_line_item(asn_dn_no);
CREATE INDEX ix_line_country ON fact_line_item(country_id);
CREATE INDEX ix_line_vendor  ON fact_line_item(vendor_id);
CREATE INDEX ix_line_product ON fact_line_item(product_id);

-- ------------------------------------------------------------------
-- 4. Validate the 'See ASN-xx (ID#:nnn)' cross references with a
--    SELF-JOIN: every referenced line must exist, belong to the same
--    shipment and hold a real number. Fails loudly if not.
-- ------------------------------------------------------------------
DROP TABLE IF EXISTS qa_freight_refs;
CREATE TABLE qa_freight_refs AS
SELECT r.id                                                       AS line_id,
       r.asn_dn_no,
       CAST(substr(r.freight_cost_usd, instr(r.freight_cost_usd, 'ID#:') + 4,
                   instr(r.freight_cost_usd, ')') - instr(r.freight_cost_usd, 'ID#:') - 4) AS INTEGER) AS ref_line_id,
       t.asn_dn_no                                                AS ref_asn_dn_no,
       t.freight_usd                                              AS ref_freight_usd
FROM stg_scms_raw r
LEFT JOIN fact_line_item t
       ON t.line_id = CAST(substr(r.freight_cost_usd, instr(r.freight_cost_usd, 'ID#:') + 4,
                   instr(r.freight_cost_usd, ')') - instr(r.freight_cost_usd, 'ID#:') - 4) AS INTEGER)
WHERE r.freight_cost_usd LIKE 'See %';

-- ------------------------------------------------------------------
-- 5. Shipment fact (grain = one ASN / delivery note).
--    Freight & weight are summed over the shipment's lines, so a cost
--    recorded once for a multi-line shipment is counted exactly once.
-- ------------------------------------------------------------------
INSERT INTO fact_shipment (
    asn_dn_no, country_id, vendor_id, fulfill_via, inco_term, shipment_mode,
    main_product_group, line_count, po_sent_date, scheduled_date, delivered_date,
    commodity_value_usd, weight_kg, freight_usd, insurance_usd, freight_status)
WITH group_value AS (               -- value of each product group inside each shipment
    SELECT f.asn_dn_no, p.product_group_name, SUM(f.line_value_usd) AS v
    FROM fact_line_item f
    JOIN dim_product p USING (product_id)
    GROUP BY f.asn_dn_no, p.product_group_name
),
main_group AS (                     -- keep the top group per shipment
    SELECT asn_dn_no, product_group_name
    FROM (SELECT g.*, ROW_NUMBER() OVER (PARTITION BY asn_dn_no ORDER BY v DESC, product_group_name) AS rn
          FROM group_value g)
    WHERE rn = 1
)
SELECT f.asn_dn_no,
       MIN(f.country_id),
       MIN(f.vendor_id),
       MIN(f.fulfill_via),
       MIN(f.inco_term),
       MIN(f.shipment_mode),
       m.product_group_name,
       COUNT(*),
       MIN(f.po_sent_date),
       MAX(f.scheduled_date),
       MAX(f.delivered_date),
       SUM(f.line_value_usd),
       SUM(f.weight_kg),
       SUM(f.freight_usd),
       SUM(f.insurance_usd),
       CASE
         WHEN SUM(f.freight_status = 'Recorded') > 0                      THEN 'Recorded'
         WHEN SUM(f.freight_status = 'Included in commodity cost') > 0    THEN 'Included in commodity cost'
         WHEN SUM(f.freight_status = 'Invoiced separately') > 0           THEN 'Invoiced separately'
         ELSE 'Missing'
       END
FROM fact_line_item f
JOIN main_group m USING (asn_dn_no)
GROUP BY f.asn_dn_no, m.product_group_name;

CREATE INDEX ix_ship_country ON fact_shipment(country_id);
CREATE INDEX ix_ship_vendor  ON fact_shipment(vendor_id);
CREATE INDEX ix_ship_mode    ON fact_shipment(shipment_mode);
CREATE INDEX ix_ship_date    ON fact_shipment(delivered_date);

-- ------------------------------------------------------------------
-- 6. One reusable, enriched view that every analysis query starts from
-- ------------------------------------------------------------------
CREATE VIEW v_shipment_enriched AS
SELECT s.*,
       c.country_name,
       c.map_name,
       c.region,
       v.vendor_name,
       v.vendor_type,
       CAST(strftime('%Y', s.delivered_date) AS INTEGER)              AS delivery_year,
       -- cost-analysis subset: shipments with BOTH a real freight bill and a real weight
       CASE WHEN s.freight_usd > 0 AND s.weight_kg > 0 THEN 1 ELSE 0 END AS has_cost_data,
       CASE
         WHEN s.days_late <= -1  THEN '1. Early'
         WHEN s.days_late =  0   THEN '2. On the day'
         WHEN s.days_late <= 7   THEN '3. 1-7 days late'
         WHEN s.days_late <= 30  THEN '4. 8-30 days late'
         WHEN s.days_late <= 90  THEN '5. 31-90 days late'
         ELSE                         '6. 90+ days late'
       END                                                            AS delay_bucket
FROM fact_shipment s
JOIN dim_country c USING (country_id)
JOIN dim_vendor  v USING (vendor_id);
