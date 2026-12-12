/* =====================================================================
   01_schema.sql  -  Lifeline Logistics: USAID SCMS supply chain database
   ---------------------------------------------------------------------
   Layer 1  stg_scms_raw      : the CSV exactly as published (all TEXT)
   Layer 2  map_* tables      : lookup tables used while cleaning
   Layer 3  star schema       : dim_country, dim_vendor, dim_product,
                                fact_line_item (grain = 1 order line)
                                fact_shipment  (grain = 1 ASN / DN)
   Engine: SQLite 3.35+  (window functions, CTEs, generated columns)
   ===================================================================== */

PRAGMA foreign_keys = ON;

DROP VIEW  IF EXISTS v_tableau_shipments;
DROP VIEW  IF EXISTS v_shipment_enriched;
DROP TABLE IF EXISTS fact_shipment;
DROP TABLE IF EXISTS fact_line_item;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_vendor;
DROP TABLE IF EXISTS dim_country;
DROP TABLE IF EXISTS map_date;
DROP TABLE IF EXISTS stg_scms_raw;

-- ---------------------------------------------------------------- staging
CREATE TABLE stg_scms_raw (
    id                        TEXT,
    project_code              TEXT,
    pq_no                     TEXT,
    po_so_no                  TEXT,
    asn_dn_no                 TEXT,
    country                   TEXT,
    managed_by                TEXT,
    fulfill_via               TEXT,
    vendor_inco_term          TEXT,
    shipment_mode             TEXT,
    pq_first_sent_date        TEXT,
    po_sent_to_vendor_date    TEXT,
    scheduled_delivery_date   TEXT,
    delivered_to_client_date  TEXT,
    delivery_recorded_date    TEXT,
    product_group             TEXT,
    sub_classification        TEXT,
    vendor                    TEXT,
    item_description          TEXT,
    molecule_test_type        TEXT,
    brand                     TEXT,
    dosage                    TEXT,
    dosage_form               TEXT,
    unit_of_measure           TEXT,
    line_item_quantity        TEXT,
    line_item_value           TEXT,
    pack_price                TEXT,
    unit_price                TEXT,
    manufacturing_site        TEXT,
    first_line_designation    TEXT,
    weight_kg                 TEXT,
    freight_cost_usd          TEXT,
    line_item_insurance_usd   TEXT
);

-- ------------------------------------------------------------ lookups
-- Every distinct date string in the file -> ISO date (two source formats)
CREATE TABLE map_date (
    raw_text  TEXT PRIMARY KEY,
    iso_date  TEXT              -- 'YYYY-MM-DD' or NULL when not a date
);

-- --------------------------------------------------------- dimensions
CREATE TABLE dim_country (
    country_id    INTEGER PRIMARY KEY,
    country_name  TEXT NOT NULL UNIQUE,   -- as published by USAID
    map_name      TEXT NOT NULL,          -- name Tableau geocodes reliably
    region        TEXT NOT NULL
);

CREATE TABLE dim_vendor (
    vendor_id     INTEGER PRIMARY KEY,
    vendor_name   TEXT NOT NULL UNIQUE,
    vendor_type   TEXT NOT NULL CHECK (vendor_type IN ('Regional Distribution Centre', 'Direct supplier'))
);

CREATE TABLE dim_product (
    product_id          INTEGER PRIMARY KEY,
    item_description    TEXT NOT NULL UNIQUE,
    product_group       TEXT NOT NULL,     -- code: ARV, HRDT, ...
    product_group_name  TEXT NOT NULL,     -- readable label
    sub_classification  TEXT,
    molecule_test_type  TEXT,
    brand               TEXT,
    dosage              TEXT,
    dosage_form         TEXT
);

-- -------------------------------------------------------------- facts
CREATE TABLE fact_line_item (
    line_id               INTEGER PRIMARY KEY,
    asn_dn_no             TEXT    NOT NULL,
    project_code          TEXT,
    po_so_no              TEXT,
    country_id            INTEGER NOT NULL REFERENCES dim_country(country_id),
    vendor_id             INTEGER NOT NULL REFERENCES dim_vendor(vendor_id),
    product_id            INTEGER NOT NULL REFERENCES dim_product(product_id),
    fulfill_via           TEXT    NOT NULL,
    inco_term             TEXT    NOT NULL,
    shipment_mode         TEXT    NOT NULL,
    pq_sent_date          TEXT,
    po_sent_date          TEXT,
    scheduled_date        TEXT    NOT NULL,
    delivered_date        TEXT    NOT NULL,
    recorded_date         TEXT,
    quantity_packs        INTEGER,
    line_value_usd        REAL,
    pack_price_usd        REAL,
    unit_price_usd        REAL,
    first_line_regimen    INTEGER CHECK (first_line_regimen IN (0, 1)),
    weight_kg             REAL,          -- only where a number was recorded on THIS line
    weight_status         TEXT    NOT NULL,
    freight_usd           REAL,          -- only where a number was recorded on THIS line
    freight_status        TEXT    NOT NULL,
    insurance_usd         REAL,
    days_late             INTEGER GENERATED ALWAYS AS
                              (CAST(julianday(delivered_date) - julianday(scheduled_date) AS INTEGER)) STORED
);

CREATE TABLE fact_shipment (
    asn_dn_no              TEXT PRIMARY KEY,
    country_id             INTEGER NOT NULL REFERENCES dim_country(country_id),
    vendor_id              INTEGER NOT NULL REFERENCES dim_vendor(vendor_id),
    fulfill_via            TEXT    NOT NULL,
    inco_term              TEXT    NOT NULL,
    shipment_mode          TEXT    NOT NULL,
    main_product_group     TEXT    NOT NULL,     -- product group with the highest value in the shipment
    line_count             INTEGER NOT NULL,
    po_sent_date           TEXT,
    scheduled_date         TEXT    NOT NULL,
    delivered_date         TEXT    NOT NULL,
    commodity_value_usd    REAL    NOT NULL,
    weight_kg              REAL,
    freight_usd            REAL,
    insurance_usd          REAL,
    freight_status         TEXT    NOT NULL,
    days_late              INTEGER GENERATED ALWAYS AS
                               (CAST(julianday(delivered_date) - julianday(scheduled_date) AS INTEGER)) STORED,
    is_on_time             INTEGER GENERATED ALWAYS AS
                               (CASE WHEN julianday(delivered_date) <= julianday(scheduled_date) THEN 1 ELSE 0 END) STORED,
    lead_time_days         INTEGER GENERATED ALWAYS AS
                               (CAST(julianday(delivered_date) - julianday(po_sent_date) AS INTEGER)) STORED
);
