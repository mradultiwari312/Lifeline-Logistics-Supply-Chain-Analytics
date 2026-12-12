"""Build the consulting-style Tableau dashboard (.twbx) from tableau/data/shipments.csv.

Usage:  python3 scripts/04_build_tableau_dashboard.py
Output: tableau/Lifeline_Logistics_Dashboard.twbx   (opens in Tableau Public / Desktop)

Needs:  python3 -m pip install --user tableauhyperapi   (writes the .hyper extract
        that Tableau Public requires)

The workbook XML is generated in code: a shared datasource + calculated fields,
5 KPI tiles and 6 charts with one-line action titles, laid out edge to edge on a
range-sized canvas that fills the screen. tableau_xml_base.py supplies the datasource / extract
plumbing.
"""
import csv
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tableau_xml_base as bt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "tableau" / "data" / "shipments.csv"
OUT = ROOT / "tableau" / "Lifeline_Logistics_Dashboard.twbx"
BUILD = ROOT / "tableau" / "build"

# ------------------------------------------------------------------ palette
NAVY, INK, GREY, LIGHT = "#0B2545", "#1F2937", "#6B7280", "#EEF1F5"
WHITE, BORDER = "#FFFFFF", "#DDE2E8"
FONT, FONT_BOLD = "Tableau Book", "Tableau Semibold"
BLUE, ORANGE, GREEN = "#2F5D8A", "#E07A5F", "#3D8B6E"

TITLE = "Lifeline Logistics"

# ------------------------------------------------------------------ columns
STRING_DIMS = ["Shipment ID", "Country", "Country (as reported)", "Region", "Vendor", "Vendor (short)",
               "Vendor Type", "Top-10 Supplier", "Fulfilment Channel", "Incoterm", "Shipment Mode",
               "Product Group", "Delivery Year", "Freight Status", "Delay Bucket", "Weight Band"]
DATE_DIMS = ["Scheduled Date", "Delivered Date"]
INT_MEASURES = ["Line Items", "On Time Flag", "Late Flag", "Days Late", "Delay Bucket Order",
                "PO to Delivery Days", "Weight Band Order"]

# calculated fields: id -> (caption, datatype, formula, default format)
CALCS = {
    "Calculation_1100000000000001": ("On-Time Delivery %", "real",
                                     "SUM([On Time Flag]) / COUNT([Shipment ID])", "p0.0%"),
    "Calculation_1100000000000002": ("Freight Cost per kg", "real",
                                     "SUM([Freight USD (cost sample)]) / SUM([Weight KG (cost sample)])",
                                     'c"$"#,##0.00'),
    "Calculation_1100000000000003": ("Freight as % of Value", "real",
                                     "SUM([Freight USD (cost sample)]) / SUM([Value USD (cost sample)])",
                                     "p0.0%"),
    "Calculation_1100000000000004": ("Commodity Value (USD bn)", "real",
                                     "SUM([Commodity Value USD]) / 1000000000", 'c"$"#,##0.00"B"'),
    "Calculation_1100000000000005": ("Shipments", "integer", "COUNTD([Shipment ID])", "n#,##0"),
    "Calculation_1100000000000006": ("Commodity Value (USD m)", "real",
                                     "SUM([Commodity Value USD]) / 1000000", 'c"$"#,##0"M"'),
    "Calculation_1100000000000007": ("Target Status", "string",
                                     'IF SUM([On Time Flag]) / COUNT([Shipment ID]) >= 0.9 '
                                     'THEN "Meets 90% target" ELSE "Misses 90% target" END', None),
}
C = {cap: cid for cid, (cap, *_rest) in CALCS.items()}          # caption -> id
CALC_INPUTS = {                                                  # base fields each calc reads
    "Calculation_1100000000000001": ["On Time Flag", "Shipment ID"],
    "Calculation_1100000000000002": ["Freight USD (cost sample)", "Weight KG (cost sample)"],
    "Calculation_1100000000000003": ["Freight USD (cost sample)", "Value USD (cost sample)"],
    "Calculation_1100000000000004": ["Commodity Value USD"],
    "Calculation_1100000000000005": ["Shipment ID"],
    "Calculation_1100000000000006": ["Commodity Value USD"],
    "Calculation_1100000000000007": ["On Time Flag", "Shipment ID"],
}


def make_schema():
    with CSV.open(encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = sum(1 for _ in reader)
    cols = []
    for name in header:
        if name in STRING_DIMS:
            cols.append({"name": name, "dtype": "string", "role": "dimension"})
        elif name in DATE_DIMS:
            cols.append({"name": name, "dtype": "date", "role": "dimension"})
        elif name in INT_MEASURES:
            cols.append({"name": name, "dtype": "integer", "role": "measure"})
        else:
            cols.append({"name": name, "dtype": "real", "role": "measure"})
    return {"source": str(CSV), "rows": rows, "columns": cols}


# ======================================================================= workbook
class Dashboard(bt.Workbook):
    # ------------------------------------------------------------- datasource
    def datasource(self, parent):
        super().datasource(parent)
        ds = parent.find("datasource")
        last_col = max(i for i, el in enumerate(ds) if el.tag == "column")
        for k, cid in enumerate(CALCS):
            ds.insert(last_col + 1 + k, self.calc_col(cid))

    def calc_col(self, cid, parent=None):
        cap, dtype, formula, fmt = CALCS[cid]
        attrs = {"caption": cap, "datatype": dtype, "name": f"[{cid}]",
                 "role": "dimension" if dtype == "string" else "measure",
                 "type": "nominal" if dtype == "string" else "quantitative"}
        if fmt:
            attrs["default-format"] = fmt
        el = ET.Element("column", attrs) if parent is None else ET.SubElement(parent, "column", attrs)
        ET.SubElement(el, "calculation", {"class": "tableau", "formula": formula})
        return el

    # ------------------------------------------------------------- instances
    # each "field" token -> (instance name, column, derivation, type)
    def inst(self, tok):
        kind = tok[0]
        if kind == "dim":
            return self.inst_dim(tok[1])
        if kind == "calc":
            cid = C[tok[1]]
            nominal = CALCS[cid][1] == "string"
            return (f"[usr:{cid}:{'nk' if nominal else 'qk'}]", f"[{cid}]", "User",
                    "nominal" if nominal else "quantitative")
        if kind == "agg":
            return self.inst_measure(tok[2], tok[1])
        raise ValueError(tok)

    def base_fields(self, tok):
        if tok[0] == "calc":
            return CALC_INPUTS[C[tok[1]]]
        return [tok[-1]]

    # ------------------------------------------------------------- worksheet
    def sheet(self, parent, name, *, mark, rows=None, cols=None, enc=(), title=None, subtitle=None,
              filters=(), sort=None, color=None, label=False, kpi=False, geo=False, palette=None,
              extra=(), discrete_colors=None, label_mode=None, axis_range=None):
        ws = ET.SubElement(parent, "worksheet", name=name)
        if title is not None and not kpi:   # every chart title: same font, size and colour
            lo = ET.SubElement(ws, "layout-options")
            ft = ET.SubElement(ET.SubElement(lo, "title"), "formatted-text")
            ET.SubElement(ft, "run", {"fontcolor": NAVY, "fontname": FONT_BOLD, "fontsize": "11"}).text = title
        table = ET.SubElement(ws, "table")
        view = ET.SubElement(table, "view")
        ET.SubElement(ET.SubElement(view, "datasources"), "datasource", caption=self.caption, name=self.ds)
        if geo:
            ET.SubElement(ET.SubElement(view, "mapsources"), "mapsource", name="Tableau")
        deps = ET.SubElement(view, "datasource-dependencies", datasource=self.ds)

        toks = [t for t in [rows, cols] if t and t[0] != "geo"] + [t for _, t in enc] + list(extra)
        toks += [f[0] for f in filters]
        if sort:
            toks += [sort[0], sort[1]]
        base, calcs = [], []
        for t in toks:
            if t[0] == "calc":
                calcs.append(C[t[1]])
            base += self.base_fields(t)
        for f in dict.fromkeys(base):
            self.col_def(f, deps)
        for cid in dict.fromkeys(calcs):
            self.calc_col(cid, deps)
        insts = list(dict.fromkeys(self.inst(t) for t in toks))
        for i in insts:
            ET.SubElement(deps, "column-instance", column=i[1], derivation=i[2], name=i[0],
                          pivot="key", type=i[3])

        slices = []
        for tok, mode, value in filters:
            i = self.inst(tok)
            f = ET.SubElement(view, "filter", {"class": "categorical", "column": self.q(i)})
            if mode == "include":
                ET.SubElement(f, "groupfilter", {"function": "member", "level": i[0], "member": f'"{value}"',
                                                 "user:ui-domain": "database", "user:ui-enumeration": "inclusive",
                                                 "user:ui-marker": "enumerate"})
            else:  # exclude one member ("exclude", value) or nulls ("exclude_null", None)
                g = ET.SubElement(f, "groupfilter", {"function": "except", "user:ui-domain": "database",
                                                     "user:ui-enumeration": "exclusive",
                                                     "user:ui-marker": "enumerate"})
                ET.SubElement(g, "groupfilter", {"function": "level-members", "level": i[0]})
                ET.SubElement(g, "groupfilter", {"function": "member", "level": i[0],
                                                 "member": "%null%" if mode == "exclude_null" else f'"{value}"'})
            slices.append(self.q(i))
        if sort:
            ET.SubElement(view, "sort", {"class": "computed", "column": self.q(self.inst(sort[0])),
                                        "direction": sort[2], "using": self.q(self.inst(sort[1]))})
        if slices:
            sl = ET.SubElement(view, "slices")
            for s in slices:
                ET.SubElement(sl, "column").text = s
        ET.SubElement(view, "aggregation", value="true")

        st = ET.SubElement(table, "style")
        sr = ET.SubElement(st, "style-rule", element="worksheet")
        ET.SubElement(sr, "format", attr="font-family", value=FONT)
        ET.SubElement(sr, "format", attr="font-size", value="9")
        ET.SubElement(sr, "format", attr="color", value=INK)
        if not kpi and not geo:              # hide 'Vendor (short)', 'Delivery Year' ... header labels
            ET.SubElement(sr, "format", attr="display-field-labels", scope="cols", value="false")
            ET.SubElement(sr, "format", attr="display-field-labels", scope="rows", value="false")
        if kpi:
            sr = ET.SubElement(st, "style-rule", element="cell")
            ET.SubElement(sr, "format", attr="text-align", value="center")
            ET.SubElement(sr, "format", attr="vertical-align", value="center")
        if palette:  # continuous diverging colour on a measure
            sr = ET.SubElement(st, "style-rule", element="mark")
            ET.SubElement(sr, "encoding", {"attr": "color", "field": self.q(self.inst(palette[0])),
                                           "palette": palette[1], "type": "interpolated"})
        if discrete_colors:  # fixed colour per category value
            sr = ET.SubElement(st, "style-rule", element="mark")
            enc_el = ET.SubElement(sr, "encoding", {"attr": "color", "field": self.q(self.inst(discrete_colors[0])),
                                                    "type": "palette"})
            for value, col in discrete_colors[1].items():
                ET.SubElement(ET.SubElement(enc_el, "map", to=col), "bucket").text = f'"{value}"'
        if axis_range:  # fixed axis range so points are not squashed against a zero baseline
            tok, lo, hi, scope = axis_range
            sr = ET.SubElement(st, "style-rule", element="axis")
            ET.SubElement(sr, "encoding", {"attr": "space", "class": "0", "field": self.q(self.inst(tok)),
                                           "field-type": "quantitative", "max": str(hi), "min": str(lo),
                                           "range-type": "fixed", "scope": scope, "type": "space"})
        panes = ET.SubElement(table, "panes")
        pane = ET.SubElement(panes, "pane", {"selection-relaxation-option": "selection-relaxation-allow"})
        ET.SubElement(ET.SubElement(pane, "view"), "breakdown", value="auto")
        ET.SubElement(pane, "mark", {"class": mark})
        if enc:
            e = ET.SubElement(pane, "encodings")
            for tag, t in enc:
                ET.SubElement(e, tag, column=self.q(self.inst(t)))
        if kpi:
            cl = ET.SubElement(pane, "customized-label")
            ft = ET.SubElement(cl, "formatted-text")
            text_inst = self.q(self.inst(dict(enc)["text"]))
            ET.SubElement(ft, "run", {"fontcolor": GREY, "fontname": FONT_BOLD, "fontsize": "9"}).text = title
            ET.SubElement(ft, "run", {"fontcolor": NAVY, "fontname": FONT_BOLD, "fontsize": "24"}).text = f"\n<{text_inst}>"
        pst = ET.SubElement(pane, "style")
        sr = ET.SubElement(pst, "style-rule", element="mark")
        if color:
            ET.SubElement(sr, "format", attr="mark-color", value=color)
        if label or kpi:
            ET.SubElement(sr, "format", attr="mark-labels-show", value="true")
        if kpi:
            ET.SubElement(sr, "format", attr="text-align", value="center")
        if label_mode:
            ET.SubElement(sr, "format", attr="mark-labels-mode", value=label_mode)
        if mark == "Multipolygon":
            ET.SubElement(sr, "format", attr="mark-transparency", value="235")
        ET.SubElement(table, "rows").text = ("[" + self.ds + "].[Latitude (generated)]" if geo
                                             else self.q(self.inst(rows)) if rows else None)
        ET.SubElement(table, "cols").text = ("[" + self.ds + "].[Longitude (generated)]" if geo
                                             else self.q(self.inst(cols)) if cols else None)
        return ws

    def target_palette(self, ws_parent_ds):
        """Discrete colours for the Target Status calc (orange = below target)."""
        ds = ws_parent_ds
        style = ds.find("style") if ds.find("style") is not None else ET.SubElement(ds, "style")
        rule = ET.SubElement(style, "style-rule", element="mark")
        enc = ET.SubElement(rule, "encoding", attr="color", field=f"[usr:{C['Target Status']}:nk]", type="palette")
        for value, col in (("Meets 90% target", BLUE), ("Misses 90% target", ORANGE)):
            ET.SubElement(ET.SubElement(enc, "map", to=col), "bucket").text = f'"{value}"'

    # ------------------------------------------------------------- all sheets
    SHEETS = []

    def build_sheets(self, wss):
        S = self.SHEETS
        # ---- KPI tiles (caption is drawn inside the tile, above the value)
        kpis = [("KPI Value", "Commodity Value (USD bn)", "COMMODITY VALUE SHIPPED"),
                ("KPI Shipments", "Shipments", "SHIPMENTS TO 43 COUNTRIES"),
                ("KPI On-Time", "On-Time Delivery %", "ON-TIME DELIVERY RATE"),
                ("KPI Freight kg", "Freight Cost per kg", "FREIGHT COST PER KG"),
                ("KPI Freight pct", "Freight as % of Value", "FREIGHT AS % OF VALUE")]
        for name, cap, title in kpis:
            self.sheet(wss, name, mark="Text", enc=[("text", ("calc", cap))], title=title, kpi=True)
            S.append(name)

        self.sheet(wss, "Map", mark="Multipolygon", geo=True,
                   title="On-time delivery is weakest in Southern and Central Africa",
                   enc=[("color", ("calc", "On-Time Delivery %")), ("lod", ("dim", "Country")),
                        ("tooltip", ("calc", "Commodity Value (USD m)")), ("tooltip", ("calc", "Shipments"))],
                   palette=(("calc", "On-Time Delivery %"), "orange_blue_diverging_10_0"))
        S.append("Map")

        self.sheet(wss, "Mode Trade-off", mark="Circle",
                   cols=("calc", "Freight Cost per kg"), rows=("calc", "On-Time Delivery %"),
                   title="Air costs 2.8x ocean per kg but is more reliable",
                   enc=[("size", ("calc", "Commodity Value (USD m)")), ("lod", ("dim", "Shipment Mode")),
                        ("text", ("dim", "Shipment Mode"))],
                   filters=[(("dim", "Shipment Mode"), "exclude", "Not recorded")],
                   axis_range=(("calc", "On-Time Delivery %"), 0.75, 0.95, "rows"),
                   color=BLUE, label=True)
        S.append("Mode Trade-off")

        self.sheet(wss, "Suppliers", mark="Bar",
                   rows=("dim", "Vendor (short)"), cols=("calc", "On-Time Delivery %"),
                   title="2 of the 3 largest suppliers miss the 90% target",
                   enc=[("color", ("calc", "Target Status")), ("tooltip", ("calc", "Commodity Value (USD m)"))],
                   filters=[(("dim", "Top-10 Supplier"), "include", "Yes")],
                   discrete_colors=(("calc", "Target Status"),
                                    {"Meets 90% target": BLUE, "Misses 90% target": ORANGE}),
                   sort=(("dim", "Vendor (short)"), ("calc", "On-Time Delivery %"), "DESC"),
                   label=True)
        S.append("Suppliers")

        self.sheet(wss, "Trend", mark="Line",
                   cols=("dim", "Delivery Year"), rows=("calc", "On-Time Delivery %"),
                   title="On-time delivery fell to 78.5% as spend doubled (2011)",
                   enc=[("tooltip", ("calc", "Commodity Value (USD m)"))],
                   filters=[(("dim", "Delivery Year"), "exclude", "2006")],
                   axis_range=(("calc", "On-Time Delivery %"), 0.7, 1.0, "rows"),
                   color=NAVY, label=True, label_mode="range")
        S.append("Trend")

        self.sheet(wss, "Scale", mark="Bar",
                   rows=("dim", "Weight Band"), cols=("calc", "Freight Cost per kg"),
                   title="Shipments under 100 kg cost 36x more per kg than 10 t+ loads",
                   filters=[(("dim", "Weight Band"), "exclude_null", None)],
                   sort=(("dim", "Weight Band"), ("agg", "min", "Weight Band Order"), "ASC"),
                   color=ORANGE, label=True)
        S.append("Scale")

        self.sheet(wss, "Channel", mark="Bar",
                   rows=("dim", "Fulfilment Channel"), cols=("calc", "Freight Cost per kg"),
                   title="Regional hubs cut freight cost per kg by 44%",
                   sort=(("dim", "Fulfilment Channel"), ("calc", "Freight Cost per kg"), "DESC"),
                   axis_range=(("calc", "Freight Cost per kg"), 0, 5.5, "cols"),   # bars must start at $0
                   color=BLUE, label=True)
        S.append("Channel")

    def build(self):
        wb = ET.Element("workbook", {
            "original-version": "18.1", "source-build": "2024.2.0 (20242.24.0613.0835)",
            "source-platform": "mac", "version": "18.1",
            "xmlns:user": "http://www.tableausoftware.com/xml/user"})
        ET.SubElement(wb, "preferences")
        dss = ET.SubElement(wb, "datasources")
        self.datasource(dss)
        wss = ET.SubElement(wb, "worksheets")
        self.build_sheets(wss)
        self.spec = {"title": TITLE, "sheets": [{"name": n} for n in self.SHEETS]}
        self.dashboard(ET.SubElement(wb, "dashboards"))
        self.windows(wb)
        return wb

    # ------------------------------------------------------------- dashboard
    def styled_zone(self, zones, x, y, w, h, bg=WHITE, border=True, **attrs):
        z = self.zone(zones, x, y, w, h, **attrs)
        zs = ET.SubElement(z, "zone-style")
        ET.SubElement(zs, "format", attr="border-color", value=BORDER)
        ET.SubElement(zs, "format", attr="border-style", value="solid" if border else "none")
        ET.SubElement(zs, "format", attr="border-width", value="1" if border else "0")
        ET.SubElement(zs, "format", attr="margin", value="0")
        ET.SubElement(zs, "format", attr="padding", value="6")
        ET.SubElement(zs, "format", attr="background-color", value=bg)
        return z

    def text_zone(self, zones, x, y, w, h, bg, runs):
        z = self.zone(zones, x, y, w, h, **{"type-v2": "text"})
        ft = ET.SubElement(z, "formatted-text")
        for text, attrs in runs:
            ET.SubElement(ft, "run", attrs).text = text
        zs = ET.SubElement(z, "zone-style")
        ET.SubElement(zs, "format", attr="margin", value="0")
        ET.SubElement(zs, "format", attr="padding", value="14")
        ET.SubElement(zs, "format", attr="background-color", value=bg)
        return z

    def dashboard(self, parent):
        """Range-sized canvas (1000x620 to 1920x1200, fills the screen): title bar, KPI row, two rows of three charts.
        All objects white with a 1-px border on a white canvas; no free-standing text panels."""
        db = ET.SubElement(parent, "dashboard", name=TITLE)
        st = ET.SubElement(db, "style")
        sr = ET.SubElement(st, "style-rule", element="table")
        ET.SubElement(sr, "format", attr="background-color", value=WHITE)
        ET.SubElement(db, "size", maxheight="1200", maxwidth="1920", minheight="620", minwidth="1000")
        zones = ET.SubElement(db, "zones")
        F, M, G = 100000, 600, 600
        W = F - 2 * M
        self.zone(zones, 0, 0, F, F, **{"type-v2": "layout-basic"})

        # title bar
        hh = 7000
        self.text_zone(zones, 0, 0, F, hh, NAVY, [
            ("LIFELINE LOGISTICS", {"fontcolor": WHITE, "fontname": FONT_BOLD, "fontsize": "20"}),
            ("     Freight Cost and Delivery Performance of the USAID HIV/AIDS Supply Chain, 2006-2015",
             {"fontcolor": "#C9D6E8", "fontname": FONT, "fontsize": "14"}),
        ])
        y = hh + G

        # KPI row
        kpis = [n for n in self.SHEETS if n.startswith("KPI")]
        kh = 9900
        kw = (W - G * (len(kpis) - 1)) // len(kpis)
        for i, n in enumerate(kpis):
            self.styled_zone(zones, M + i * (kw + G), y, kw, kh, name=n, **{"show-title": "false"})
        y += kh + G

        # two chart rows share the remaining height exactly
        rh = (F - y - G - M) // 2
        rows = [(["Map", "Mode Trade-off", "Suppliers"], [0.40, 0.30, 0.30]),
                (["Trend", "Scale", "Channel"], [0.37, 0.37, 0.26])]
        for names, shares in rows:
            usable = W - G * (len(names) - 1)
            x = M
            for k, (n, share) in enumerate(zip(names, shares)):
                w = usable - (x - M - G * k) if k == len(names) - 1 else int(usable * share)
                self.styled_zone(zones, x, y, w, rh, name=n)
                x += w + G
            y += rh + G

    def windows(self, wb):
        wins = ET.SubElement(wb, "windows")
        for n in self.SHEETS:
            w = ET.SubElement(wins, "window", {"class": "worksheet", "name": n})
            cards = ET.SubElement(w, "cards")
            strip = ET.SubElement(ET.SubElement(cards, "edge", name="left"), "strip", size="160")
            for c in ("pages", "filters", "marks"):
                ET.SubElement(strip, "card", type=c)
            top = ET.SubElement(cards, "edge", name="top")
            for size, c in (("2147483647", "columns"), ("2147483647", "rows"), ("31", "title")):
                ET.SubElement(ET.SubElement(top, "strip", size=size), "card", type=c)
        w = ET.SubElement(wins, "window", {"class": "dashboard", "maximized": "true", "name": TITLE})
        vps = ET.SubElement(w, "viewpoints")
        for n in self.SHEETS:
            vp = ET.SubElement(vps, "viewpoint", name=n)
            ET.SubElement(vp, "zoom", type="entire-view")
        ET.SubElement(w, "active", id="-1")


def check(root):
    sheets = {w.get("name") for w in root.iter("worksheet")}
    errs = [f"zone '{z.get('name')}' is not a sheet" for z in root.iter("zone")
            if z.get("name") and z.get("name") not in sheets]
    for ws in root.iter("worksheet"):
        dep = ws.find(".//datasource-dependencies")
        declared = {f"[{dep.get('datasource')}].{ci.get('name')}" for ci in dep.iter("column-instance")}
        refs = [e.get("column") for e in ws.iter() if e.tag in ("text", "lod", "color", "size", "tooltip")]
        refs += [e.get(k) for e in ws.iter("sort") for k in ("column", "using")]
        refs += [ws.find(".//rows").text, ws.find(".//cols").text]
        for r in filter(None, refs):
            if r not in declared and "(generated)" not in r:
                errs.append(f"{ws.get('name')}: {r} not declared")
    if errs:
        sys.exit("Workbook check failed:\n  " + "\n  ".join(errs))


def main():
    schema = make_schema()
    BUILD.mkdir(parents=True, exist_ok=True)
    csv_name = "shipments.csv"
    wb = Dashboard(schema, {"title": TITLE, "sheets": []}, csv_name)
    wb.hyper_name = "shipments.hyper"
    root = wb.build()
    check(root)
    ET.indent(root)
    xml = "<?xml version='1.0' encoding='utf-8' ?>\n\n" + ET.tostring(root, encoding="unicode")
    hyper = BUILD / wb.hyper_name
    bt.make_hyper(CSV, schema, hyper)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(OUT.stem + ".twb", xml)
        z.write(CSV, f"Data/Datasources/{csv_name}")
        z.write(hyper, f"Data/Extracts/{wb.hyper_name}")
    print(f"Wrote {OUT.relative_to(ROOT)}  ({len(wb.SHEETS)} sheets + dashboard '{TITLE}')")


if __name__ == "__main__":
    main()
