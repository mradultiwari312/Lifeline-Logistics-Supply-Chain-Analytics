# Tableau guide

## Open the dashboard
1. Install the free **Tableau Public** app: https://public.tableau.com/app/discover (Tableau Desktop also works).
2. Double-click `tableau/Lifeline_Logistics_Dashboard.twbx`. The data is packaged inside, so no database connection is needed.
3. The workbook opens on the **Lifeline Logistics** dashboard tab. Each chart is also its own worksheet tab.

## Publish it (for your resume / LinkedIn)
1. In Tableau Public: **File → Save to Tableau Public As…** and sign in.
2. Once it's published, copy the URL and paste it into the `Live dashboard` line at the top of `README.md`.
3. On the Tableau Public page, use **Download → Image** to refresh `images/dashboard_preview.png` if you change the design.

> Tableau Public saves to the public web. This dataset is public U.S. government data, so that's fine here.

## What's inside

**Data source:** `tableau/data/shipments.csv`, exported from the SQL view `v_tableau_shipments` (one row per shipment, 7,030 rows, 31 columns). It's packaged as a `.hyper` extract.

**Calculated fields**

| Field | Formula | Format |
|---|---|---|
| On-Time Delivery % | `SUM([On Time Flag]) / COUNT([Shipment ID])` | 0.0 % |
| Freight Cost per kg | `SUM([Freight USD (cost sample)]) / SUM([Weight KG (cost sample)])` | $0.00 |
| Freight as % of Value | `SUM([Freight USD (cost sample)]) / SUM([Value USD (cost sample)])` | 0.0 % |
| Commodity Value (USD bn) | `SUM([Commodity Value USD]) / 1e9` | $0.00B |
| Commodity Value (USD m) | `SUM([Commodity Value USD]) / 1e6` | $0M |
| Shipments | `COUNTD([Shipment ID])` | #,##0 |
| Target Status | `IF [On-Time %] >= 0.9 THEN "Meets 90% target" ELSE "Misses 90% target" END` | colour |

The "(cost sample)" columns are only filled for shipments that have **both** a freight bill and a weight. That keeps the per-kg ratio correctly weighted. The SQL view handles this, so Tableau doesn't need any `IF` logic.

**Worksheets**

| Sheet | Chart | Notes |
|---|---|---|
| KPI Value / Shipments / On-Time / Freight kg / Freight pct | Text tiles | |
| Map | Filled map | Colour = On-Time %, diverging palette; tooltip = value, shipments |
| Mode Trade-off | Scatter | x = $/kg, y = on-time %, size = value, label = mode |
| Channel | Bar | Regional hub vs direct, $/kg |
| Trend | Line | On-time % by delivery year |
| Scale | Bar | $/kg by weight band, sorted by the band-order column, nulls filtered out |
| Suppliers | Bar | Filtered to `Top-10 Supplier = Yes` (ranked in SQL with `DENSE_RANK`), coloured by Target Status |

## Ideas to extend it (good interview talking points)
- Add a **Region** or **Delivery Year** filter and apply it to all sheets (right-click a filter → *Apply to Worksheets → All Using This Data Source*).
- Add a dashboard **filter action** so that clicking a country on the map filters the other charts.
- Add a parameter for the on-time **target** (90 %) and use it in `Target Status`.

## Rebuild the file from code
```bash
python3 scripts/04_build_tableau_dashboard.py
```
The script writes the workbook XML directly: datasource, calculated fields, sheets, fonts, borders, and a range-sized layout (1000 × 620 to 1920 × 1200) where every chart is set to fill its box. It packages the XML with the CSV and a `.hyper` extract (made with Tableau's Hyper API) into the `.twbx`.
