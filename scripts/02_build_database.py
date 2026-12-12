"""Build the SQLite database: load the raw CSV into staging, then run the SQL
that creates and fills the star schema.

Usage:  python3 scripts/02_build_database.py
Output: lifeline_logistics.db
"""
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "SCMS_Delivery_History_Dataset.csv"
DB = ROOT / "lifeline_logistics.db"
SQL = ROOT / "sql"


def run_sql_file(con, name):
    print(f"  running sql/{name}")
    con.executescript((SQL / name).read_text(encoding="utf-8"))


def main():
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    print(f"SQLite {sqlite3.sqlite_version} -> {DB.name}")

    run_sql_file(con, "01_schema.sql")

    with RAW.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # header; staging column order matches the file
        rows = [[None if v == "" else v.strip() for v in row] for row in reader]
    placeholders = ",".join("?" * len(rows[0]))
    con.executemany(f"INSERT INTO stg_scms_raw VALUES ({placeholders})", rows)
    con.commit()
    print(f"  loaded {len(rows):,} rows into stg_scms_raw")

    run_sql_file(con, "02_clean_transform.sql")

    # ---- data-quality gates: stop the pipeline if the cleaning is wrong
    checks = {
        "staging rows == line-item rows":
            "SELECT (SELECT COUNT(*) FROM stg_scms_raw) = (SELECT COUNT(*) FROM fact_line_item)",
        "every scheduled & delivered date parsed":
            "SELECT COUNT(*) = 0 FROM fact_line_item WHERE scheduled_date IS NULL OR delivered_date IS NULL",
        "dates fall inside 2006-2015":
            "SELECT MIN(delivered_date) >= '2006-01-01' AND MAX(delivered_date) < '2016-01-01' FROM fact_line_item",
        "no unmapped regions":
            "SELECT COUNT(*) = 0 FROM dim_country WHERE region = 'Unmapped'",
        "every 'See ASN' freight reference resolves inside its own shipment":
            "SELECT COUNT(*) = 0 FROM qa_freight_refs q JOIN fact_line_item t ON t.line_id = q.ref_line_id "
            "WHERE q.ref_asn_dn_no IS NULL OR q.ref_asn_dn_no <> q.asn_dn_no "
            "OR t.freight_status NOT IN ('Recorded', 'Invoiced separately')",
        "shipment value == line value (no double counting)":
            "SELECT ABS((SELECT SUM(commodity_value_usd) FROM fact_shipment) - "
            "(SELECT SUM(line_value_usd) FROM fact_line_item)) < 1",
        "freight never double counted":
            "SELECT ABS((SELECT SUM(freight_usd) FROM fact_shipment) - "
            "(SELECT SUM(freight_usd) FROM fact_line_item)) < 1",
    }
    print("  data-quality checks:")
    for label, sql in checks.items():
        ok = con.execute(sql).fetchone()[0]
        print(f"    [{'PASS' if ok else 'FAIL'}] {label}")
        if not ok:
            raise SystemExit("Data-quality check failed - fix the SQL before continuing.")

    for t in ("dim_country", "dim_vendor", "dim_product", "fact_line_item", "fact_shipment"):
        print(f"  {t:<16} {con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>7,} rows")
    con.commit()
    con.close()


if __name__ == "__main__":
    main()
