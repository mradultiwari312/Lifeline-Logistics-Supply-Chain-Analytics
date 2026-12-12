# Data dictionary

## Source columns (USAID SCMS Delivery History, 33 columns)

| Raw column | Meaning | Cleaned into |
|---|---|---|
| id | Line identifier | `fact_line_item.line_id` |
| project code | SCMS project (country + task order) | `project_code` |
| pq # / po / so # | Price-quote and purchase / sales order numbers | `po_so_no` |
| asn/dn # | Advance shipping notice (direct) or delivery note (from a regional hub). **Identifies a shipment.** | `asn_dn_no` → grain of `fact_shipment` |
| country | Destination country | `dim_country` |
| managed by | Managing office (99 % PMO-US) | not used |
| fulfill via | `Direct Drop` from the vendor, or `From RDC` (Regional Distribution Centre) | `fulfill_via` |
| vendor inco term | Delivery terms: EXW, FCA, CIP, DDP, DDU, DAP, CIF | `inco_term` |
| shipment mode | Air, Air Charter, Truck, Ocean (360 blank) | `shipment_mode` |
| pq first sent to client date | Quote sent (m/d/yyyy) | `pq_sent_date` |
| po sent to vendor date | Purchase order sent (m/d/yyyy; N/A for RDC) | `po_sent_date` |
| scheduled delivery date | Promised date (d-Mon-yy) | `scheduled_date` |
| delivered to client date | Actual delivery (d-Mon-yy) | `delivered_date` |
| delivery recorded date | Date the delivery was entered | `recorded_date` |
| product group | ARV, HRDT, ACT, ANTM, MRDT | `dim_product` |
| sub classification, molecule/test type, brand, dosage, dosage form, item description | Product attributes | `dim_product` |
| unit of measure (per pack) | Units in a pack | not used |
| line item quantity | Packs ordered | `quantity_packs` |
| line item value | Commodity value, USD | `line_value_usd` |
| pack price / unit price | USD | `pack_price_usd`, `unit_price_usd` |
| manufacturing site | Factory | not used |
| first line designation | First-line treatment regimen | `first_line_regimen` |
| weight (kilograms) | Number, or text (see below) | `weight_kg` + `weight_status` |
| freight cost (usd) | Number, or text (see below) | `freight_usd` + `freight_status` |
| line item insurance (usd) | USD (287 blank) | `insurance_usd` |

### Text values found in the numeric columns

| Column | Text | Lines | Status assigned |
|---|---|---|---|
| freight cost | `See ASN-xxx (ID#:nnn)` | 2,445 | Recorded on another line of shipment |
| freight cost | `Freight Included in Commodity Cost` | 1,442 | Included in commodity cost |
| freight cost | `Invoiced Separately` | 239 | Invoiced separately |
| weight | `See ASN-xxx (ID#:nnn)` | 2,445 | Recorded on another line of shipment |
| weight | `Weight Captured Separately` | 1,507 | Captured separately |

## Derived metrics

| Metric | Definition |
|---|---|
| `days_late` | `delivered_date - scheduled_date` in days (negative = early) |
| `is_on_time` | 1 if delivered on or before the scheduled date |
| `lead_time_days` | `delivered_date - po_sent_date` (direct shipments only) |
| `has_cost_data` | Shipment has freight > 0 **and** weight > 0 |
| Freight $/kg | `SUM(freight) / SUM(kg)` over shipments with cost data (weighted) |
| Freight % of value | `SUM(freight) / SUM(commodity value)` over the same shipments |
| `delay_bucket` | Early · On the day · 1-7 · 8-30 · 31-90 · 90+ days late |
| Regions | West, East, Southern, Central Africa · North Africa & Middle East · Asia · Latin America & Caribbean (assigned in SQL) |

## Product group codes
| Code | Meaning |
|---|---|
| ARV | Antiretroviral drugs (HIV treatment) |
| HRDT | HIV rapid diagnostic test kits |
| ACT | Artemisinin-based combination therapy (malaria) |
| ANTM | Antimalarial drugs |
| MRDT | Malaria rapid diagnostic test kits |
