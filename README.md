<div align="center">

# 🚚 Lifeline Logistics

### Freight Cost & Delivery Performance of the USAID HIV/AIDS Supply Chain (2006–2015)

**SQL analysis + Tableau dashboard of 10,324 real medicine shipments sent to 43 countries**

![SQLite](https://img.shields.io/badge/SQL-SQLite-003B57?logo=sqlite&logoColor=white)
![Tableau](https://img.shields.io/badge/Dashboard-Tableau-E97627?logo=tableau&logoColor=white)
![Python](https://img.shields.io/badge/Pipeline-Python-3776AB?logo=python&logoColor=white)
![Domain](https://img.shields.io/badge/Domain-Supply%20Chain-2F5D8A)

</div>

![Lifeline Logistics dashboard](images/dashboard_preview.png)

---

## 📋 Project at a glance

- **❓ Business question:** Which transport modes, delivery channels and suppliers drive up freight cost and cause late deliveries, and what should procurement change?
- **📦 Data:** USAID's public shipment history: every order of HIV/AIDS and malaria medicines and test kits, 2006–2015 (10,324 order lines, 33 columns).
- **🛠️ What I did:** Cleaned a messy CSV into a SQL database, answered 17 business questions with SQL, and built a one-page consulting-style dashboard in Tableau.
- **💡 Headline result:** Moving 25 % of air freight to ocean on 9 routes would have saved **≈ $3.2 M**, and small shipments cost **36× more per kg** than large ones.

---

## 📊 Key numbers

<table align="center">
  <tr>
    <td align="center" width="200"><h3>$1.63 B</h3>💰 Value shipped</td>
    <td align="center" width="200"><h3>7,030</h3>📦 Shipments</td>
    <td align="center" width="200"><h3>43</h3>🌍 Countries</td>
  </tr>
  <tr>
    <td align="center"><h3>88.6 %</h3>⏱️ Delivered on time</td>
    <td align="center"><h3>$3.24 / kg</h3>🚛 Freight cost</td>
    <td align="center"><h3>4.5 %</h3>📈 Freight share of value</td>
  </tr>
</table>

---

## 🔍 What the data shows

**1. Air is fast but expensive.**
Air freight costs **2.8× more per kg than ocean** ($5.26 vs $1.85) but is the most reliable (91.5 % on time). Truck and ocean are cheaper, but about **1 in 5 of those shipments arrives late**.

**2. Shipment size matters more than transport mode.**
Shipments under 100 kg cost **$48.34 per kg** to move; loads over 10 tonnes cost **$1.34 per kg**, which is **36× cheaper**.

**3. Regional hubs save money but add delays.**
Shipping through Regional Distribution Centres cuts freight cost per kg by **44 %**, but on-time delivery drops from **93.2 % to 83.8 %**. Hub shipments cause **70 % of all late deliveries**, mostly on truck routes into Mozambique, Zambia and Zimbabwe.

**4. Reliability fell as the programme grew.**
On-time delivery dropped from **98 % in 2008 to 78.5 % in 2011**, the same period in which annual spend doubled. It then recovered to 87 %.

**5. A few suppliers dominate, and two of the biggest are often late.**
Just 7 of 72 suppliers account for 80 % of spend. The two largest, **Orgenics and Aurobindo**, are among the least reliable and caused 180 late shipments between them.

**6. Generic competition cut medicine prices.**
The price of Efavirenz 600 mg, a common HIV medicine, fell **74 %** between 2008 and 2015.

<details>
<summary><b>See the evidence behind each finding</b></summary>

| Finding | SQL query | Result file |
|---|---|---|
| Air vs ocean vs truck | `q04` | [`q04_shipment_mode_economics.csv`](outputs/q04_shipment_mode_economics.csv) |
| Cost by shipment size | `q16` | [`q16_economies_of_scale.csv`](outputs/q16_economies_of_scale.csv) |
| $3.2 M savings scenario | `q05` | [`q05_air_to_ocean_savings_scenario.csv`](outputs/q05_air_to_ocean_savings_scenario.csv) |
| Regional hubs vs direct | `q09`, `q15` | [`q09_fulfilment_channel.csv`](outputs/q09_fulfilment_channel.csv) |
| Reliability by year | `q03` | [`q03_year_over_year_trend.csv`](outputs/q03_year_over_year_trend.csv) |
| Supplier concentration | `q07`, `q08` | [`q08_supplier_spend_pareto.csv`](outputs/q08_supplier_spend_pareto.csv) |
| Medicine price trend | `q13` | [`q13_generic_price_erosion.csv`](outputs/q13_generic_price_erosion.csv) |

All 17 results in one place: [`outputs/ANALYSIS_RESULTS.md`](outputs/ANALYSIS_RESULTS.md)

</details>

---

## ✅ Recommendations

| # | Action | Expected impact |
|:---:|---|---|
| 1 | **Combine small air orders** into larger loads shipped through regional hubs | Biggest single cost saving: small shipments cost up to 36× more per kg |
| 2 | **Move 25 % of air freight to ocean** on the Haiti, Rwanda, Uganda and Tanzania routes, ordering about 80 days earlier | ≈ $3.2 M saved over the period |
| 3 | **Set delivery targets for hub truck routes** in Southern Africa and put Orgenics and Aurobindo on improvement plans | Fixes the main sources of late deliveries |

---

## ⚙️ How the project works

```mermaid
flowchart LR
    A["📥 Raw USAID data<br/>(CSV, 10,324 rows)"] --> B["🧹 Clean & model<br/>(SQL star schema)"]
    B --> C["🔎 Analyse<br/>(17 SQL queries)"]
    C --> D["📊 Visualise<br/>(Tableau dashboard)"]
```

1. **Collect:** download the public USAID shipment dataset.
   <br>`data/raw/` · `scripts/01_download_data.py`
2. **Clean & model:** fix dates, freight and weight values, organise the data into fact and dimension tables, and run 7 quality checks.
   <br>`sql/01_schema.sql` · `sql/02_clean_transform.sql`
3. **Analyse:** answer 17 business questions and save each result as a CSV.
   <br>`sql/03_analysis.sql` · `outputs/`
4. **Visualise:** prepare a clean table for Tableau and build the dashboard.
   <br>`sql/04_tableau_views.sql` · `tableau/`

---|---|---|
| **1. Collect** | Download the public USAID shipment dataset | `data/raw/`, `scripts/01_download_data.py` |
| **2. Clean & model** | Fix dates, freight and weight values; organise the data into fact and dimension tables; run 7 quality checks | `sql/01_schema.sql`, `sql/02_clean_transform.sql` |
| **3. Analyse** | Answer 17 business questions and save each result as a CSV | `sql/03_analysis.sql`, `outputs/` |
| **4. Visualise** | Prepare a clean table for Tableau and build the dashboard | `sql/04_tableau_views.sql`, `tableau/` |

---

## 🧠 SQL skills demonstrated

- **Database design:** star schema with fact and dimension tables, primary and foreign keys, constraints and indexes
- **Data cleaning:** parsing two different date formats, separating numbers from text, validating cross-references with a self-join
- **CTEs:** multi-step queries that are easy to read
- **Window functions:** `RANK`, `DENSE_RANK`, `ROW_NUMBER`, `NTILE`, `LAG`, `FIRST_VALUE`, running totals
- **Statistics in SQL:** medians and percentiles without a built-in `MEDIAN()` function
- **Business analysis:** Pareto (80/20) analysis, pivot tables, what-if savings scenarios
- **Views:** reusable reporting layer that feeds the dashboard

<details>
<summary><b>How the messy data was cleaned</b></summary>

| Problem in the raw data | How SQL fixed it |
|---|---|
| Dates in two formats (`2-Jun-06` and `9/11/2014`) plus text like `Date Not Captured` | Every date string is parsed once into a lookup table using pattern matching |
| Freight column mixes numbers with text such as `Freight Included in Commodity Cost` or `See ASN-93` | Real numbers are kept; each text value is turned into a clear status label |
| 2,445 rows say "see another line" for their freight cost | Checked with a self-join so that freight is counted exactly once per shipment |
| 360 rows with no transport mode | Labelled `Not recorded` instead of left blank |
| Country names that maps don't recognise (`Congo, DRC`, `Swaziland`) | Mapped to standard names so they appear on the map |

</details>

<details>
<summary><b>Database design (star schema)</b></summary>

```
   dim_country (43)        dim_product (184)
            \                  /
 dim_vendor (73) ── fact_line_item (10,324 order lines)
                          │  grouped by shipment
                          ▼
                 fact_shipment (7,030 shipments)
```

Column-by-column details: [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md)

</details>

---

## 📁 Project structure

```
├── data/raw/          original USAID dataset
├── sql/               4 SQL scripts: schema → cleaning → analysis → Tableau view
├── outputs/           results of all 17 business questions (CSV + summary report)
├── tableau/           the Tableau dashboard (.twbx) and its data
├── scripts/           Python scripts that run the whole pipeline end to end
├── docs/              data dictionary and Tableau guide
├── images/            dashboard screenshot
└── lifeline_logistics.db   ready-to-use SQLite database
```

---

## ▶️ How to run it

**Option 1: explore the finished work.** Open `lifeline_logistics.db` in [DB Browser for SQLite](https://sqlitebrowser.org/) and run any query from `sql/03_analysis.sql`, or open `tableau/Lifeline_Logistics_Dashboard.twbx` in [Tableau Public](https://public.tableau.com/app/discover).

**Option 2: rebuild everything from scratch.**

```bash
python3 scripts/01_download_data.py            # download the data
python3 scripts/02_build_database.py           # build and check the database
python3 scripts/03_run_analysis.py             # run the 17 queries
pip install tableauhyperapi
python3 scripts/04_build_tableau_dashboard.py  # build the dashboard
```

---

## ⚠️ Limitations

- "On time" is measured against the scheduled date recorded in the data. 63 % of shipments arrived exactly on that date, so schedules may have been updated afterwards. On-time rates are likely a best case.
- Freight costs are based on the 87.8 % of shipments that have both a freight bill and a weight.
- The savings estimate uses past ocean rates and does not account for urgent or cold-chain orders.

---

## 📄 Data source & license

**Data:** [USAID Supply Chain Shipment Pricing Data](https://web.archive.org/web/20250129185137/https://data.usaid.gov/api/views/a3rc-nmf6/rows.csv?accessType=DOWNLOAD) (SCMS Delivery History Dataset), a U.S. government public-domain dataset. The original USAID portal went offline in 2025, so the archived copy is used.

**Code:** MIT License (see [`LICENSE`](LICENSE)).
