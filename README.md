# 🚚 Lifeline Logistics: Where USAID's $1.6 B HIV Medicine Supply Chain Lost Money and Time

**An end-to-end SQL + Tableau supply chain analytics project.** It takes the real delivery history of the USAID Supply Chain Management System (SCMS): 10,324 order lines and 7,030 shipments of HIV/AIDS and malaria medicines and test kits sent to 43 countries between 2006 and 2015. It cleans that messy file into a star schema and answers one question:

> *Which transport modes, routes, channels and suppliers drive freight cost and late deliveries, and what should procurement change?*

![SQL](https://img.shields.io/badge/SQL-SQLite-003B57?logo=sqlite&logoColor=white)
![Tableau](https://img.shields.io/badge/Tableau-Public-E97627?logo=tableau&logoColor=white)
![Python](https://img.shields.io/badge/Python-stdlib%20pipeline-3776AB?logo=python&logoColor=white)
![Rows](https://img.shields.io/badge/records-10%2C324-informational)

🔗 **Live dashboard:** _[add your Tableau Public link here after publishing]_

![Dashboard preview](images/dashboard_preview.png)

---

## 📌 Key findings

| # | Insight | Evidence (query) |
|---|---|---|
| 1 | USAID's SCMS moved **$1.63 bn** of commodities in **7,030 shipments** to **43 countries**. **88.6 %** arrived on or before the scheduled date. Freight cost an average **$3.24 per kg**, or **4.5 %** of commodity value. | `q01` |
| 2 | **Air freight costs 2.8× ocean per kg** ($5.26 vs $1.85), yet air carries **65 %** of shipments. The cheap modes have a reliability price: **truck (79 %) and ocean (82 %)** arrive late about 1 time in 5, against 91.5 % on time for air. | `q04` |
| 3 | **Size matters more than mode.** Shipments under 100 kg cost **$48.34/kg**; loads over 10 t cost **$1.34/kg**, **36× cheaper**. Freight eats **23 %** of the value of the smallest shipments. | `q16` |
| 4 | Moving just **25 % of air tonnage to ocean** on the 9 country lanes that already use both modes would have saved about **$3.2 M** over the period. The trade-off is lead time: ocean has a median **174 days** from purchase order to delivery, against **95** for air. | `q05`, `q11` |
| 5 | **Regional Distribution Centres cut freight cost per kg by 44 %** ($2.53 vs $4.55) but deliver on time less often (**83.8 %** vs **93.2 %** direct). Hub shipments cause **70 %** of all late deliveries, mostly on **truck lanes into Mozambique, Zambia and Zimbabwe**. | `q09`, `q15` |
| 6 | Reliability **fell from 98 % (2008) to 78.5 % (2011) while annual spend doubled** ($114 M → $229 M), then recovered to 87 %. | `q03` |
| 7 | **Supplier spend is concentrated.** 7 of 72 direct suppliers take 80 % of spend, and the two largest, **Orgenics and Aurobindo (44 % of supplier spend)**, rank in the bottom reliability quartile with **180 late shipments** between them. | `q07`, `q08` |
| 8 | **Generic competition worked.** The volume-weighted price of Efavirenz 600 mg fell **74 %** between 2008 and 2015, and every top-5 ARV fell by 30–40 % or more. | `q13` |
| 9 | Incoterms matter: **EXW** (buyer arranges freight) averages **$5.88/kg**, while **DDP** (vendor delivers) averages **$1.45/kg**. Half of DDP freight is bundled into the product price, though, so the true cost is hidden. | `q10` |

Full result tables: [`outputs/ANALYSIS_RESULTS.md`](outputs/ANALYSIS_RESULTS.md)

### 💡 Recommendations (the "so what")
1. **Consolidate.** Pool sub-500 kg air orders into regional-hub loads. This is the single biggest cost lever (`q16`).
2. **Re-mode.** Shift 25 % of air tonnage to ocean on Haiti, Rwanda, Uganda and Tanzania lanes, with purchase orders raised about 80 days earlier (≈ $3.2 M, `q05`, `q11`).
3. **Fix the hubs' last mile and two suppliers.** Put SLAs on RDC truck lanes into Southern Africa, and put Orgenics and Aurobindo on supplier improvement plans (`q07`, `q15`).

---

## 🗂️ Data source

| Source | What | Rows |
|---|---|---|
| [USAID SCMS Delivery History Dataset](https://web.archive.org/web/20250129185137/https://data.usaid.gov/api/views/a3rc-nmf6/rows.csv?accessType=DOWNLOAD) ("Supply Chain Shipment Pricing Data") | Every SCMS order line: country, vendor, product, shipment mode, Incoterm, PO / scheduled / delivered dates, value, weight, freight, insurance | 10,324 lines · 33 columns |

USAID's open-data portal (`data.usaid.gov`) went offline in 2025. `scripts/01_download_data.py` tries the official URL first, then falls back to the Internet Archive's unmodified copy of the same file. Public-domain U.S. government data.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    A[USAID SCMS CSV<br/>via Internet Archive] -->|01_download_data.py| R[(data/raw)]
    R -->|02_build_database.py| S[stg_scms_raw<br/>all TEXT]
    S -->|02_clean_transform.sql| M[Star schema<br/>dim_country · dim_vendor · dim_product<br/>fact_line_item · fact_shipment]
    M --> V[v_shipment_enriched]
    V -->|03_analysis.sql| O[outputs/*.csv<br/>17 business questions]
    V -->|04_tableau_views.sql| T[tableau/data/shipments.csv]
    T -->|04_build_tableau_dashboard.py| D[Tableau dashboard .twbx]
```

### Data model (star schema)

```
                 dim_country (43)          dim_product (184)
                 country · region ·        item · product group ·
                 map name                  molecule · brand · form
                        \                     /
 dim_vendor (73) ── fact_line_item (10,324) ──┘     grain: one order line
                        │  rolled up by ASN / DN
                        ▼
                 fact_shipment (7,030)              grain: one shipment
                 value · weight · freight · insurance ·
                 days_late · is_on_time · lead_time_days  (generated columns)
```

---

## 🧹 The data-cleaning problem (and how the SQL solves it)

The raw file looks tidy but has six traps, all handled in [`sql/02_clean_transform.sql`](sql/02_clean_transform.sql):

| Problem in the raw data | SQL solution |
|---|---|
| **Two date formats** (`2-Jun-06` and `9/11/2014`) plus text like `Pre-PQ Process`, `Date Not Captured` | A `map_date` lookup: each distinct date string from all five date columns is collected with `UNION` and parsed **once** using `GLOB` pattern tests, `substr`/`instr` and a month-name trick: `instr('JanFeb…Dec', mon)`. |
| **Freight column mixes numbers and text**: `Freight Included in Commodity Cost`, `Invoiced Separately`, `See ASN-93 (ID#:1281)` | A `CASE` with `GLOB '[0-9]*' AND NOT GLOB '*[^0-9.]*'` keeps true numbers and turns each text value into a `freight_status`. |
| **2,445 cross-references** ("see line 1281") | Validated with a **self-join** on the parsed `ID#`. Every reference points to a line in the *same* shipment, so rolling up to shipment level counts freight **exactly once**. |
| Weight column has the same issues | Same pattern → `weight_status` |
| 360 lines without a shipment mode | `COALESCE(NULLIF(trim(mode), ''), 'Not recorded')` |
| Country names that maps don't recognise (`Congo, DRC`, `Swaziland`) | A `map_name` column in `dim_country` |

`02_build_database.py` then runs **7 automated data-quality gates**: row counts, parsed dates, unmapped regions, cross-reference integrity, no double counting of value or freight. The build stops if any of them fails.

---

## 🧠 SQL techniques demonstrated

| Technique | Where |
|---|---|
| Star-schema design, PK/FK, `CHECK` constraints, indexes | `01_schema.sql` |
| **Generated (computed) columns**: `days_late`, `is_on_time`, `lead_time_days` | `01_schema.sql` |
| Multi-step **CTEs** | most queries; `q05` has 3 chained CTEs |
| **Window functions**: `ROW_NUMBER`, `RANK`, `DENSE_RANK`, `NTILE`, `LAG`, `FIRST_VALUE`, running `SUM() OVER` | `q03`, `q04`, `q06`, `q07`, `q08`, `q12`, `q13` |
| **True median and percentiles** without a `MEDIAN()` function (`ROW_NUMBER` + `COUNT() OVER`) | `q04`, `q11` |
| **Pareto / ABC analysis** with cumulative share | `q08` |
| **Pivot** with conditional aggregation | `q14` |
| Weighted ratios (`SUM(x)/SUM(y)`, not `AVG(x/y)`) | all cost metrics |
| Self-join for referential QA | `02_clean_transform.sql` |
| Scenario modelling (what-if savings) | `q05` |
| `HAVING` volume thresholds so small samples don't distort rankings | `q06`, `q07`, `q10`, `q15` |
| Reporting **views** that serve as a BI semantic layer | `v_shipment_enriched`, `v_tableau_shipments` |

---

## 📊 Tableau dashboard

A formal, one-screen consulting layout: a navy title bar, 5 KPI tiles and 6 charts, edge to edge on one white canvas. Each chart has a one-line **action title** that states its insight, and every title uses the same font and size. The canvas is range-sized, so it fills any screen from 1000 × 620 to 1920 × 1200 without empty margins.

| Tile / chart | Shows |
|---|---|
| KPIs | Commodity value · Shipments · On-time % · Freight $/kg · Freight % of value |
| Map | On-time % by country (diverging orange → blue) |
| Mode trade-off | Freight $/kg vs on-time % by mode; bubble size = value |
| Fulfilment channel | Freight $/kg: regional hub vs direct from vendor |
| Trend | On-time % by year |
| Economies of scale | Freight $/kg by shipment weight band |
| Suppliers | On-time % of the top-10 suppliers by spend, coloured against the 90 % target |

All metrics are Tableau calculated fields built on the SQL view, for example `SUM([Freight USD (cost sample)]) / SUM([Weight KG (cost sample)])`. How to open and publish it: [`docs/TABLEAU_GUIDE.md`](docs/TABLEAU_GUIDE.md).

---

## ▶️ Reproduce it

```bash
python3 scripts/01_download_data.py          # fetch the raw CSV (skips if present)
python3 scripts/02_build_database.py         # build lifeline_logistics.db + run QA gates
python3 scripts/03_run_analysis.py           # 17 queries -> outputs/, Tableau CSV
python3 -m pip install --user tableauhyperapi
python3 scripts/04_build_tableau_dashboard.py  # -> tableau/Lifeline_Logistics_Dashboard.twbx
```

Steps 1–3 use only the Python standard library and SQLite. You can also open `lifeline_logistics.db` in **DB Browser for SQLite** and run any query from `sql/03_analysis.sql` by hand.

## 📁 Repository layout

```
├── data/raw/                     original USAID CSV (unmodified)
├── sql/
│   ├── 01_schema.sql             staging + star schema DDL
│   ├── 02_clean_transform.sql    cleaning, dimensions, facts, QA, view
│   ├── 03_analysis.sql           17 business questions
│   └── 04_tableau_views.sql      Tableau-ready view
├── scripts/                      pipeline (download → build → analyse → dashboard)
├── outputs/                      one CSV per question + ANALYSIS_RESULTS.md
├── tableau/                      .twbx dashboard + its data extract CSV
├── docs/                         Tableau guide, data dictionary
├── images/                       dashboard preview
└── lifeline_logistics.db         ready-to-query SQLite database
```

## ⚠️ Caveats

- **On-time is measured against the *scheduled* date in the data.** 63 % of shipments arrived exactly on their scheduled day, which suggests schedules were sometimes updated after the fact. Treat on-time % as an upper bound.
- Cost metrics use the **87.8 % of shipments** (6,174) that have both a freight bill and a weight. Freight that was bundled into the commodity price or invoiced separately can't be costed.
- The savings scenario uses each country's *historical* ocean rate. It ignores lead time, cold-chain and emergency-order constraints.
- The data stops in September 2015, when SCMS was replaced by the GHSC-PSM project.

## 📄 License

Code: MIT (see `LICENSE`). Data: U.S. government work, public domain.
