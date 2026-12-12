#!/usr/bin/env python3
"""Build a packaged Tableau workbook (.twbx) with a ready-made dashboard.

Usage:
    # 1. propose a dashboard from the schema (writes spec.json you can edit)
    python3 build_tableau.py plan  <clean dir>
    # 2. build the workbook from cleaned.csv + spec.json
    python3 build_tableau.py build <clean dir> [--out Dashboard.twbx]

<clean dir> is the output folder of clean_data.py (cleaned.csv, schema.json).

spec.json format:
{
  "title": "Sales Overview",
  "sheets": [
    {"type": "kpi",     "name": "Total Sales", "measure": "Sales", "agg": "sum"},
    {"type": "line",    "name": "Sales by Month", "date": "Order Date", "measure": "Sales", "agg": "sum", "grain": "month"},
    {"type": "bar",     "name": "Sales by Region", "dimension": "Region", "measure": "Sales", "agg": "sum"},
    {"type": "bar",     "name": "Total Profit by Category", "dimension": "Category", "measure": "Profit", "agg": "sum"}
  ]
}
measure "__records__" means "number of rows". agg: sum | avg | min | max | count | countd.
grain: year | quarter | month | week | day. Optional "color": <dimension> on line and bar.
"""
import argparse
import json
import random
import re
import string
import sys
import zipfile
from datetime import datetime
from pathlib import Path
import xml.etree.ElementTree as ET

RECORDS = "__records__"
RECORDS_FIELD = "Calculation_0000000000000001"
AGG = {"sum": ("sum", "Sum"), "avg": ("avg", "Avg"), "min": ("min", "Min"), "max": ("max", "Max"),
       "count": ("cnt", "Count"), "countd": ("ctd", "CountD")}
GRAIN = {"year": ("tyr", "Year-Trunc"), "quarter": ("tqr", "Quarter-Trunc"), "month": ("tmn", "Month-Trunc"),
         "week": ("twk", "Week-Trunc"), "day": ("tdy", "Day-Trunc")}
REMOTE_TYPE = {"string": "129", "integer": "20", "real": "5", "date": "133", "datetime": "135", "boolean": "11"}
PRIORITY = ["revenue", "sales", "amount", "profit", "income", "total", "spend", "cost", "value",
            "quantity", "qty", "units", "orders", "count", "price"]


def priority(name):
    n = name.lower()
    return next((i for i, k in enumerate(PRIORITY) if k in n), len(PRIORITY))
AGG_LABEL = {"sum": "Total", "avg": "Average", "min": "Min", "max": "Max", "count": "Count of", "countd": "Distinct"}


def rid(n=28):
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(n))


# ======================================================================= plan
def plan(schema: dict) -> dict:
    cols = schema["columns"]
    measures = [c for c in cols if c["role"] == "measure"]
    measures.sort(key=lambda c: (priority(c["name"]), cols.index(c)))
    dates = [c for c in cols if c["kind"] == "date" and c["nunique"] > 1]
    dates.sort(key=lambda c: (not re.search(r"date|time|day|created|order", c["name"], re.I), cols.index(c)))
    cats = [c for c in cols if c["kind"] in ("category", "geo") and 2 <= c["nunique"] <= 30]
    cats.sort(key=lambda c: (c["nunique"] > 12, c["nunique"] <= 2, c["nunique"]))
    many = [c for c in cols if c["kind"] in ("category", "id", "geo") and 10 <= c["nunique"] <= 2000]
    many.sort(key=lambda c: c["nunique"])

    m1 = measures[0] if measures else None
    m2 = measures[1] if len(measures) > 1 else None
    def mname(m): return m["name"] if m else RECORDS
    def magg(m): return m.get("agg", "sum") if m else "sum"
    def label(m): return f"{AGG_LABEL[magg(m)]} {m['name']}" if m else "Number of Records"

    sheets = []
    for m in [m1, m2][: 2 if m2 else 1]:
        sheets.append({"type": "kpi", "name": label(m), "measure": mname(m), "agg": magg(m)})
    if m1:
        sheets.append({"type": "kpi", "name": "Number of Records", "measure": RECORDS, "agg": "sum"})

    if dates:
        d = dates[0]
        grain = "month"
        if d.get("min") and d.get("max"):
            from datetime import date
            span = (date.fromisoformat(d["max"]) - date.fromisoformat(d["min"])).days
            grain = "day" if span <= 62 else "week" if span <= 180 else "month" if span <= 365 * 6 else "year"
        sheets.append({"type": "line", "name": f"{label(m1) if m1 else 'Records'} by {grain.title()}",
                       "date": d["name"], "measure": mname(m1), "agg": magg(m1), "grain": grain})
    for c in cats[:2]:
        sheets.append({"type": "bar", "name": f"{mname(m1) if m1 else 'Records'} by {c['name']}",
                       "dimension": c["name"], "measure": mname(m1), "agg": magg(m1)})
    if m1 and m2 and cats:
        c = cats[0]
        sheets.append({"type": "bar", "name": f"{label(m2)} by {c['name']}",
                       "dimension": c["name"], "measure": m2["name"], "agg": magg(m2)})
    elif len(cats) > 2:
        c = cats[2]
        sheets.append({"type": "bar", "name": f"{mname(m1) if m1 else 'Records'} by {c['name']}",
                       "dimension": c["name"], "measure": mname(m1), "agg": magg(m1)})

    title = Path(schema["source"]).stem.replace("_", " ").replace("-", " ").strip().title() + " Dashboard"
    return {"title": title, "sheets": sheets}


# ======================================================================= build
class Workbook:
    def __init__(self, schema, spec, csv_name):
        self.schema, self.spec, self.csv_name = schema, spec, csv_name
        self.cols = {c["name"]: c for c in schema["columns"]}
        self.ds = "federated." + rid()
        self.conn = "textscan." + rid()
        self.caption = Path(csv_name).stem
        self.zone_id = 0

    # ---- field helpers
    def col_def(self, name, parent):
        if name == RECORDS:
            el = ET.SubElement(parent, "column", caption="Number of Records", datatype="integer",
                               name=f"[{RECORDS_FIELD}]", role="measure", type="quantitative")
            ET.SubElement(el, "calculation", **{"class": "tableau", "formula": "1"})
            return el
        c = self.cols[name]
        dtype = c["dtype"]
        if c["role"] == "measure":
            role, typ = "measure", "quantitative"
        elif dtype in ("date", "datetime"):
            role, typ = "dimension", "ordinal"
        else:
            role, typ = "dimension", "nominal"
        attrs = {"datatype": dtype, "name": f"[{name}]", "role": role, "type": typ}
        sem = {"country": "[Country].[Name]", "state": "[State].[Name]", "province": "[State].[Name]",
               "city": "[City].[Name]"}.get(name.lower())
        if sem:
            attrs["semantic-role"] = sem
        return ET.SubElement(parent, "column", **attrs)

    @staticmethod
    def esc(name):
        return name.replace("]", "]]")

    def field(self, name):
        return RECORDS_FIELD if name == RECORDS else self.esc(name)

    def inst_measure(self, name, agg):
        pre, deriv = AGG[agg]
        return f"[{pre}:{self.field(name)}:qk]", f"[{self.field(name)}]", deriv, "quantitative"

    def inst_dim(self, name):
        return f"[none:{self.field(name)}:nk]", f"[{self.field(name)}]", "None", "nominal"

    def inst_date(self, name, grain):
        pre, deriv = GRAIN[grain]
        return f"[{pre}:{self.field(name)}:qk]", f"[{self.field(name)}]", deriv, "quantitative"

    def q(self, inst):
        return f"[{self.ds}].{inst[0]}"

    # ---- document
    def build(self) -> ET.Element:
        wb = ET.Element("workbook", {
            "original-version": "18.1", "source-build": "2024.2.0 (20242.24.0613.0835)",
            "source-platform": "mac", "version": "18.1",
            "xmlns:user": "http://www.tableausoftware.com/xml/user"})
        ET.SubElement(wb, "preferences")
        dss = ET.SubElement(wb, "datasources")
        self.datasource(dss)
        wss = ET.SubElement(wb, "worksheets")
        for sh in self.spec["sheets"]:
            self.worksheet(wss, sh)
        dbs = ET.SubElement(wb, "dashboards")
        self.dashboard(dbs)
        self.windows(wb)
        return wb

    def datasource(self, parent):
        ds = ET.SubElement(parent, "datasource", caption=self.caption, inline="true", name=self.ds, version="18.1")
        conn = ET.SubElement(ds, "connection", {"class": "federated"})
        ncs = ET.SubElement(conn, "named-connections")
        nc = ET.SubElement(ncs, "named-connection", caption=self.caption, name=self.conn)
        ET.SubElement(nc, "connection", {"class": "textscan", "directory": "Data/Datasources",
                                         "filename": self.csv_name, "password": "", "server": ""})
        table = "[" + self.csv_name.replace(".", "#") + "]"
        rel = ET.SubElement(conn, "relation", connection=self.conn, name=self.csv_name, table=table, type="table")
        cs = ET.SubElement(rel, "columns", {"character-set": "UTF-8", "header": "yes", "locale": "en_US",
                                            "separator": ","})
        for i, c in enumerate(self.schema["columns"]):
            ET.SubElement(cs, "column", datatype=c["dtype"], name=c["name"], ordinal=str(i))
        mrs = ET.SubElement(conn, "metadata-records")
        for i, c in enumerate(self.schema["columns"]):
            mr = ET.SubElement(mrs, "metadata-record", {"class": "column"})
            agg = "Sum" if c["dtype"] in ("integer", "real") else "Year" if c["dtype"] in ("date", "datetime") else "Count"
            for tag, val in [("remote-name", c["name"]), ("remote-type", REMOTE_TYPE[c["dtype"]]),
                             ("local-name", f"[{self.esc(c['name'])}]"), ("parent-name", f"[{self.csv_name}]"),
                             ("remote-alias", c["name"]), ("ordinal", str(i)), ("local-type", c["dtype"]),
                             ("aggregation", agg), ("contains-null", "true")]:
                ET.SubElement(mr, tag).text = val
        ET.SubElement(ds, "aliases", enabled="yes")
        self.col_def(RECORDS, ds)
        for c in self.schema["columns"]:
            self.col_def(c["name"], ds)
        # Tableau Public only opens/saves workbooks whose data is an extract (.hyper)
        ext = ET.SubElement(ds, "extract", {"count": "-1", "enabled": "true", "units": "records"})
        econn = ET.SubElement(ext, "connection", {
            "access_mode": "readonly", "author-locale": "en_US", "class": "hyper",
            "dbname": f"Data/Extracts/{self.hyper_name}", "default-settings": "yes", "schema": "Extract",
            "sslmode": "", "tablename": "Extract",
            "update-time": datetime.now().strftime("%m/%d/%Y %I:%M:%S %p"), "username": "tableau_internal_user"})
        ET.SubElement(econn, "relation", name="Extract", table="[Extract].[Extract]", type="table")
        ET.SubElement(econn, "refresh", {"increment-key": "", "incremental-updates": "false"})
        emrs = ET.SubElement(econn, "metadata-records")
        for i, c in enumerate(self.schema["columns"]):
            mr = ET.SubElement(emrs, "metadata-record", {"class": "column"})
            agg = "Sum" if c["dtype"] in ("integer", "real") else "Year" if c["dtype"] in ("date", "datetime") else "Count"
            for tag, val in [("remote-name", c["name"]), ("remote-type", REMOTE_TYPE[c["dtype"]]),
                             ("local-name", f"[{self.esc(c['name'])}]"), ("parent-name", "[Extract]"),
                             ("remote-alias", c["name"]), ("ordinal", str(i)), ("local-type", c["dtype"]),
                             ("aggregation", agg), ("contains-null", "true")]:
                ET.SubElement(mr, tag).text = val
        ET.SubElement(ds, "layout", {"dim-ordering": "alphabetic", "dim-percentage": "0.5",
                                     "measure-ordering": "alphabetic", "measure-percentage": "0.4",
                                     "show-structure": "true"})

    def worksheet(self, parent, sh):
        ws = ET.SubElement(parent, "worksheet", name=sh["name"])
        table = ET.SubElement(ws, "table")
        view = ET.SubElement(table, "view")
        dsl = ET.SubElement(view, "datasources")
        ET.SubElement(dsl, "datasource", caption=self.caption, name=self.ds)
        deps = ET.SubElement(view, "datasource-dependencies", datasource=self.ds)

        t = sh["type"]
        rows = cols = None
        mark = "Automatic"
        enc = []          # (encoding tag, instance)
        insts = []
        sort = None
        if t == "kpi":
            m = self.inst_measure(sh["measure"], sh.get("agg", "sum"))
            insts, mark, enc = [m], "Text", [("text", m)]
            fields = [sh["measure"]]
        elif t == "line":
            d = self.inst_date(sh["date"], sh.get("grain", "month"))
            m = self.inst_measure(sh["measure"], sh.get("agg", "sum"))
            insts, cols, rows, mark = [d, m], d, m, "Line"
            fields = [sh["date"], sh["measure"]]
        elif t == "bar":
            d = self.inst_dim(sh["dimension"])
            m = self.inst_measure(sh["measure"], sh.get("agg", "sum"))
            insts, rows, cols, mark = [d, m], d, m, "Bar"
            fields = [sh["dimension"], sh["measure"]]
            sort = (d, m)
        elif t == "scatter":
            x = self.inst_measure(sh["x"], sh.get("agg", "sum"))
            y = self.inst_measure(sh["y"], sh.get("agg_y", sh.get("agg", "sum")))
            det = self.inst_dim(sh["detail"])
            insts, cols, rows, mark, enc = [x, y, det], x, y, "Circle", [("lod", det)]
            fields = [sh["x"], sh["y"], sh["detail"]]
        else:
            sys.exit(f"Unknown sheet type: {t}")
        if sh.get("color") and t in ("line", "bar"):
            cdim = self.inst_dim(sh["color"])
            insts.append(cdim)
            enc.append(("color", cdim))
            fields.append(sh["color"])

        for f in dict.fromkeys(fields):
            self.col_def(f, deps)
        for inst in dict.fromkeys(insts):
            ET.SubElement(deps, "column-instance", column=inst[1], derivation=inst[2], name=inst[0],
                          pivot="key", type=inst[3])
        if sort:
            ET.SubElement(view, "sort", {"class": "computed", "column": self.q(sort[0]), "direction": "DESC",
                                        "using": self.q(sort[1])})
        ET.SubElement(view, "aggregation", value="true")

        ET.SubElement(table, "style")
        panes = ET.SubElement(table, "panes")
        pane = ET.SubElement(panes, "pane", {"selection-relaxation-option": "selection-relaxation-allow"})
        pv = ET.SubElement(pane, "view")
        ET.SubElement(pv, "breakdown", value="auto")
        ET.SubElement(pane, "mark", {"class": mark})
        if enc:
            e = ET.SubElement(pane, "encodings")
            for tag, inst in enc:
                ET.SubElement(e, tag, column=self.q(inst))
        if t == "kpi":
            cl = ET.SubElement(pane, "customized-label")
            ft = ET.SubElement(cl, "formatted-text")
            ET.SubElement(ft, "run", {"fontsize": "26", "bold": "true"}).text = f"<{self.q(insts[0])}>"
            st = ET.SubElement(pane, "style")
            sr = ET.SubElement(st, "style-rule", element="mark")
            ET.SubElement(sr, "format", attr="mark-labels-show", value="true")
        ET.SubElement(table, "rows").text = self.q(rows) if rows else None
        ET.SubElement(table, "cols").text = self.q(cols) if cols else None

    def zone(self, parent, x, y, w, h, **attrs):
        self.zone_id += 1
        return ET.SubElement(parent, "zone", h=str(h), id=str(self.zone_id), w=str(w), x=str(x), y=str(y), **attrs)

    def dashboard(self, parent):
        db = ET.SubElement(parent, "dashboard", name=self.spec["title"])
        ET.SubElement(db, "style")
        ET.SubElement(db, "size", maxheight="1000", maxwidth="1400", minheight="1000", minwidth="1400")
        zones = ET.SubElement(db, "zones")
        F = 100000
        # empty tiled root; every object is floating at an exact position (Tableau's
        # auto-arranging containers squeezed the KPI row and charts unpredictably)
        self.zone(zones, 0, 0, F, F, **{"type-v2": "layout-basic"})
        M, G = 1000, 1200                      # outer margin, gap between objects
        self.zone(zones, M, 500, F - 2 * M, 4500, **{"type-v2": "title"})
        kpis = [s for s in self.spec["sheets"] if s["type"] == "kpi"]
        charts = [s for s in self.spec["sheets"] if s["type"] != "kpi"]
        y = 5500
        if kpis:
            kh = 12000
            w = (F - 2 * M - G * (len(kpis) - 1)) // len(kpis)
            for i, s in enumerate(kpis):
                self.zone(zones, M + i * (w + G), y, w, kh, name=s["name"])
            y += kh + G
        if charts:
            pairs = [charts[i:i + 2] for i in range(0, len(charts), 2)]
            rh = (F - y - M - G * (len(pairs) - 1)) // len(pairs)
            for r, pair in enumerate(pairs):
                w = (F - 2 * M - G * (len(pair) - 1)) // len(pair)
                for i, s in enumerate(pair):
                    self.zone(zones, M + i * (w + G), y + r * (rh + G), w, rh, name=s["name"])

    def windows(self, wb):
        wins = ET.SubElement(wb, "windows")
        for s in self.spec["sheets"]:
            w = ET.SubElement(wins, "window", {"class": "worksheet", "name": s["name"]})
            cards = ET.SubElement(w, "cards")
            left = ET.SubElement(cards, "edge", name="left")
            strip = ET.SubElement(left, "strip", size="160")
            for c in ("pages", "filters", "marks"):
                ET.SubElement(strip, "card", type=c)
            top = ET.SubElement(cards, "edge", name="top")
            for size, c in (("2147483647", "columns"), ("2147483647", "rows"), ("31", "title")):
                ET.SubElement(ET.SubElement(top, "strip", size=size), "card", type=c)
        w = ET.SubElement(wins, "window", {"class": "dashboard", "maximized": "true", "name": self.spec["title"]})
        vps = ET.SubElement(w, "viewpoints")
        for s in self.spec["sheets"]:
            ET.SubElement(vps, "viewpoint", name=s["name"])
        ET.SubElement(w, "active", id="-1")


def validate(schema, spec):
    names = {c["name"] for c in schema["columns"]} | {RECORDS}
    seen = set()
    errs = []
    for s in spec["sheets"]:
        if s["name"] in seen:
            errs.append(f"duplicate sheet name '{s['name']}'")
        seen.add(s["name"])
        if s["name"] == spec["title"]:
            errs.append(f"sheet '{s['name']}' has the same name as the dashboard")
        for k in ("measure", "date", "dimension", "x", "y", "detail", "color"):
            if k in s and s[k] not in names:
                errs.append(f"sheet '{s['name']}': unknown column '{s[k]}' ({k})")
        for k in ("agg", "agg_y"):
            if k in s and s[k] not in AGG:
                errs.append(f"sheet '{s['name']}': bad {k} '{s[k]}'")
        if s.get("grain") and s["grain"] not in GRAIN:
            errs.append(f"sheet '{s['name']}': bad grain '{s['grain']}'")
    if errs:
        sys.exit("spec.json problems:\n  " + "\n  ".join(errs))


def check_xml(xml: str):
    """Every field a sheet uses must be declared, every dashboard zone must be a real sheet."""
    root = ET.fromstring(xml)
    errs = []
    sheets = {w.get("name") for w in root.iter("worksheet")}
    for ws in root.iter("worksheet"):
        dep = ws.find(".//datasource-dependencies")
        ds = dep.get("datasource")
        declared = {f"[{ds}].{ci.get('name')}" for ci in dep.iter("column-instance")}
        cols = {c.get("name") for c in dep.iter("column")}
        for ci in dep.iter("column-instance"):
            if ci.get("column") not in cols:
                errs.append(f"{ws.get('name')}: instance {ci.get('name')} has no column")
        refs = [ws.find(".//rows").text, ws.find(".//cols").text]
        refs += [e.get("column") for e in ws.iter() if e.tag in ("text", "lod", "color")]
        refs += [e.get(k) for e in ws.iter("sort") for k in ("column", "using")]
        refs += re.findall(r"<(\[[^>]+)>", " ".join(r.text or "" for r in ws.iter("run")))
        for r in filter(None, refs):
            if r not in declared:
                errs.append(f"{ws.get('name')}: reference {r} not declared")
    for z in root.iter("zone"):
        if z.get("name") and z.get("name") not in sheets:
            errs.append(f"dashboard zone '{z.get('name')}' is not a sheet")
    ids = [z.get("id") for z in root.iter("zone")]
    if len(ids) != len(set(ids)):
        errs.append("duplicate zone ids")
    if errs:
        sys.exit("Workbook self-check failed:\n  " + "\n  ".join(errs))


def make_hyper(csv_path: Path, schema: dict, hyper_path: Path):
    """Write cleaned.csv into a Tableau extract: schema "Extract", table "Extract"."""
    try:
        from tableauhyperapi import (HyperProcess, Telemetry, Connection, CreateMode, TableDefinition,
                                     TableName, SqlType, NULLABLE, escape_string_literal)
    except ImportError:
        sys.exit("Missing Tableau Hyper API. Install it with:  python3 -m pip install --user tableauhyperapi")
    types = {"string": SqlType.text(), "integer": SqlType.big_int(), "real": SqlType.double(),
             "date": SqlType.date(), "datetime": SqlType.timestamp(), "boolean": SqlType.bool()}
    table = TableDefinition(TableName("Extract", "Extract"),
                            [TableDefinition.Column(c["name"], types[c["dtype"]], NULLABLE) for c in schema["columns"]])
    log_dir = hyper_path.parent / ".hyper_logs"
    log_dir.mkdir(exist_ok=True)
    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_dir": str(log_dir)}) as hp:
        with Connection(hp.endpoint, str(hyper_path), CreateMode.CREATE_AND_REPLACE) as conn:
            conn.catalog.create_schema("Extract")
            conn.catalog.create_table(table)
            n = conn.execute_command(
                f"COPY {table.table_name} FROM {escape_string_literal(str(csv_path))} "
                f"WITH (format csv, NULL '', delimiter ',', header)")
    if n != schema["rows"]:
        sys.exit(f"Extract row count {n} != cleaned rows {schema['rows']}")


def build(clean_dir: Path, out: Path):
    schema = json.loads((clean_dir / "schema.json").read_text())
    spec = json.loads((clean_dir / "spec.json").read_text())
    validate(schema, spec)
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(schema["source"]).stem) + "_clean"
    csv_name = base + ".csv"
    workbook = Workbook(schema, spec, csv_name)
    workbook.hyper_name = base + ".hyper"
    wb = workbook.build()
    ET.indent(wb)
    xml = "<?xml version='1.0' encoding='utf-8' ?>\n\n" + ET.tostring(wb, encoding="unicode")
    check_xml(xml)
    hyper_path = clean_dir / workbook.hyper_name
    make_hyper(clean_dir / "cleaned.csv", schema, hyper_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(out.stem + ".twb", xml)
        z.write(clean_dir / "cleaned.csv", f"Data/Datasources/{csv_name}")
        z.write(hyper_path, f"Data/Extracts/{workbook.hyper_name}")
    print(f"Wrote {out} ({len(spec['sheets'])} sheets + dashboard '{spec['title']}')")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "build"])
    ap.add_argument("clean_dir")
    ap.add_argument("--out")
    a = ap.parse_args()
    d = Path(a.clean_dir)
    if a.cmd == "plan":
        spec = plan(json.loads((d / "schema.json").read_text()))
        (d / "spec.json").write_text(json.dumps(spec, indent=2))
        print(json.dumps(spec, indent=2))
    else:
        title = json.loads((d / "spec.json").read_text())["title"]
        out = Path(a.out) if a.out else d / (re.sub(r"[^A-Za-z0-9 _-]+", "", title).strip() + ".twbx")
        build(d, out)


if __name__ == "__main__":
    main()
