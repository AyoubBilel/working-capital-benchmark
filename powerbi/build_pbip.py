"""Generate the working-capital Power BI project (PBIP: TMDL semantic model + PBIR report) from code.

    python powerbi/build_pbip.py <output_dir> [data_folder]

Open <output_dir>/WC_Benchmark.pbip in Power BI Desktop and click Refresh.
`data_folder` defaults to this repo's powerbi/data folder (it becomes the DataFolder parameter).
"""
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pandas as pd



def long_path(p: Path) -> Path:
    """Windows extended-length path, so deep folders don't hit the 260-character limit."""
    p = Path(p).resolve()
    prefix = "\\\\?\\"
    return Path(prefix + str(p)) if os.name == "nt" and not str(p).startswith(prefix) else p


HERE = long_path(Path(__file__).parent)
NAME = "WC_Benchmark"
BASE_THEME = "Fluent2-CY26SU11"
RV = {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"}
VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"

BLUE, ORANGE, AQUA, RED, GREY, INK = "#257de0", "#f47230", "#00b894", "#dc3c3d", "#666666", "#191919"

TABLES = ["fact_company_year", "dim_company", "dim_year", "sector_benchmark", "ccc_components", "data_lineage"]
DATETIME_COLS = set()
DATE_COLS = set()


# --- measures: table -> [(name, DAX, format)] ---------------------------------
# Year-level measures show the year picked in the slicer, or the benchmark year (FY2024, the last
# year with all ten annual reports) when nothing is picked. "Trend" measures follow the axis.
F = "fact_company_year"
Y = "VAR y = SELECTEDVALUE(dim_year[fiscal_year], 2024) RETURN "


def yr(expr, table=F):
    return Y + f"CALCULATE({expr}, {table}[fiscal_year] = y)"


MEASURES = {
    F: [
        ("Year Shown", Y + '"FY" & y', ""),
        ("Company Count", yr(f"DISTINCTCOUNT({F}[company])"), "0"),
        ("Revenue (EUR bn)", yr(f"SUM({F}[revenue])") + " / 1000", "#,0.0"),
        ("DSO (days)", yr(f"AVERAGE({F}[dso])"), "0"),
        ("DIO (days)", yr(f"AVERAGE({F}[dio])"), "0"),
        ("DPO (days)", yr(f"AVERAGE({F}[dpo])"), "0"),
        ("CCC (days)", yr(f"AVERAGE({F}[ccc])"), "0"),
        ("CCC Change vs Prior Year", yr(f"AVERAGE({F}[ccc_change])"), "+0;-0;0"),
        ("Sector Median CCC", yr(f"AVERAGE({F}[ccc_sector_median])"), "0"),
        ("Median CCC", yr(f"MEDIAN({F}[ccc])"), "0"),
        ("Gross Margin", yr(f"AVERAGE({F}[gross_margin])"), "0.0%"),
        ("Operating Margin", yr(f"AVERAGE({F}[operating_margin])"), "0.0%"),
        ("Net Margin", yr(f"AVERAGE({F}[net_margin])"), "0.0%"),
        ("Median Operating Margin", yr(f"MEDIAN({F}[operating_margin])"), "0.0%"),
        ("Trade WC % Revenue", yr(f"AVERAGE({F}[twc_pct_revenue])"), "0.0%"),
        ("Trade Working Capital (EUR m)", yr(f"SUM({F}[trade_working_capital])"), "#,0"),
        ("One Day of Sales (EUR m)", yr(f"SUM({F}[one_day_sales])"), "#,0"),
        ("One Day of Costs (EUR m)", yr(f"SUM({F}[one_day_costs])"), "#,0"),
        ("Cash Opportunity (EUR m)", yr(f"SUM({F}[cash_opportunity])"), "#,0"),
        ("Cash Opportunity (EUR bn)", "[Cash Opportunity (EUR m)] / 1000", "#,0.0"),
        ("Collect Faster (DSO)", yr(f"SUM({F}[cash_opportunity_dso])"), "#,0"),
        ("Hold Less Stock (DIO)", yr(f"SUM({F}[cash_opportunity_dio])"), "#,0"),
        ("Pay Suppliers Later (DPO)", yr(f"SUM({F}[cash_opportunity_dpo])"), "#,0"),
        ("CCC Trend", f"AVERAGE({F}[ccc])", "0"),
        ("DSO Trend", f"AVERAGE({F}[dso])", "0"),
        ("DIO Trend", f"AVERAGE({F}[dio])", "0"),
        ("DPO Trend", f"AVERAGE({F}[dpo])", "0"),
        ("Operating Margin Trend", f"AVERAGE({F}[operating_margin])", "0.0%"),
        ("Trade WC % Revenue Trend", f"AVERAGE({F}[twc_pct_revenue])", "0.0%"),
    ],
    "ccc_components": [
        ("Cycle Days", yr("SUM(ccc_components[days])", "ccc_components"), "0"),
    ],
    "data_lineage": [
        ("XBRL Facts", "COUNTROWS(data_lineage)", "#,0"),
        ("Reported Value (EUR m)", "SUM(data_lineage[value_meur])", "#,0.0"),
    ],
}

RELATIONSHIPS = [
    (f"{F}.company", "dim_company.company"), (f"{F}.fiscal_year", "dim_year.fiscal_year"),
    ("ccc_components.company", "dim_company.company"), ("ccc_components.fiscal_year", "dim_year.fiscal_year"),
    ("data_lineage.company", "dim_company.company"), ("data_lineage.fiscal_year", "dim_year.fiscal_year"),
    ("sector_benchmark.fiscal_year", "dim_year.fiscal_year"),
]


def tag():
    return str(uuid.uuid4())


def q(name):  # TMDL object name quoting
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


# --- semantic model -----------------------------------------------------------
def column_types(df):
    out = {}
    for c in df.columns:
        if c in DATETIME_COLS:
            out[c] = ("dateTime", "type datetime", "General Date")
        elif c in DATE_COLS:
            out[c] = ("dateTime", "type date", "Short Date")
        elif pd.api.types.is_bool_dtype(df[c]):
            out[c] = ("boolean", "type logical", None)
        elif pd.api.types.is_integer_dtype(df[c]):
            out[c] = ("int64", "Int64.Type", "0")
        elif pd.api.types.is_float_dtype(df[c]):
            out[c] = ("double", "type number", None)
        else:
            out[c] = ("string", "type text", None)
    return out


def table_tmdl(name, df):
    types = column_types(df)
    L = [f"table {name}", f"\tlineageTag: {tag()}", ""]
    for m, dax, fmt in MEASURES.get(name, []):
        L.append(f"\tmeasure {q(m)} = {dax}")
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L += [f"\t\tlineageTag: {tag()}", ""]
    for c, (dt, _, fmt) in types.items():
        L += [f"\tcolumn {q(c)}", f"\t\tdataType: {dt}"]
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L += [f"\t\tlineageTag: {tag()}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}",
              "", "\t\tannotation SummarizationSetBy = User", ""]
    typed = ", ".join(f'{{"{c}", {mt}}}' for c, (_, mt, _) in types.items())
    L += [f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource =",
          "\t\t\t\tlet",
          f'\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "{name}.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
          "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
          f'\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{typed}}}, "en-US")',
          "\t\t\t\tin",
          "\t\t\t\t    Typed", "", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(L)


def check_names(frames):
    cols = {c.lower() for df in frames.values() for c in df.columns}
    names = [m.lower() for ms in MEASURES.values() for m, _, _ in ms]
    clash = sorted(set(names) & cols) + sorted({n for n in names if names.count(n) > 1})
    assert not clash, f"measure names clash with columns or each other: {clash}"


def build_model(out, tpl_model, data_folder):
    sm = out / f"{NAME}.SemanticModel"
    d = sm / "definition"
    (d / "tables").mkdir(parents=True, exist_ok=True)
    shutil.copy(tpl_model / "definition.pbism", sm / "definition.pbism")
    shutil.copytree(tpl_model / "definition" / "cultures", d / "cultures", dirs_exist_ok=True)
    shutil.copy(tpl_model / "definition" / "database.tmdl", d / "database.tmdl")
    culture = next((d / "cultures").glob("*.tmdl")).stem
    (d / "model.tmdl").write_text("\n".join([
        "model Model", f"\tculture: {culture}", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        f"\tsourceQueryCulture: {culture}", "\tvalueFilterBehavior: independent", "\tdataAccessOptions",
        "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        'annotation PBI_QueryOrder = ["DataFolder",' + ",".join(f'"{t}"' for t in TABLES) + "]", "",
        'annotation PBI_ProTooling = ["DevMode"]', "",
        *[f"ref table {t}" for t in TABLES], "", f"ref cultureInfo {culture}", ""]), encoding="utf-8")
    folder = str(Path(data_folder).resolve()).replace("\\\\?\\", "").rstrip("\\/") + "\\"
    (d / "expressions.tmdl").write_text(
        f'expression DataFolder = "{folder}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f"\tlineageTag: {tag()}\n\n\tannotation PBI_ResultType = Text\n", encoding="utf-8")
    frames = {t: pd.read_csv(long_path(data_folder) / f"{t}.csv", nrows=2000) for t in TABLES}
    check_names(frames)
    for t, df in frames.items():
        (d / "tables" / f"{t}.tmdl").write_text(table_tmdl(t, df), encoding="utf-8")
    (d / "relationships.tmdl").write_text("\n".join(
        f"relationship {tag()}\n\tfromColumn: {a}\n\ttoColumn: {b}\n" for a, b in RELATIONSHIPS), encoding="utf-8")
    shutil.copy(tpl_model / ".platform", sm / ".platform") if (tpl_model / ".platform").exists() else None


# --- report visuals -----------------------------------------------------------
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def s(text):
    return lit("'" + text.replace("'", "''") + "'")


def color(hex_):
    return {"solid": {"color": lit(f"'{hex_}'")}}


def C(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def M(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field):
    k = "Column" if "Column" in field else "Measure"
    e, p = field[k]["Expression"]["SourceRef"]["Entity"], field[k]["Property"]
    return {"field": field, "queryRef": f"{e}.{p}", "nativeQueryRef": p}


def qref(field):
    return proj(field)["queryRef"]


class Page:
    def __init__(self, name, display):
        self.name, self.display, self.visuals = name, display, []

    def add(self, vtype, x, y, w, h, roles=None, title=None, objects=None, sort=None, extra=None):
        v = {"visualType": vtype}
        if vtype == "tableEx":
            objects = {**(objects or {}), "total": [{"properties": {"totals": lit("false")}}]}
        if roles is not None:
            v["query"] = {"queryState": {r: {"projections": [proj(f) for f in fs]} for r, fs in roles.items()}}
            if sort:
                field, direction = sort
                v["query"]["sortDefinition"] = {"sort": [{"field": field, "direction": direction}],
                                                "isDefaultSort": False}
        if objects:
            v["objects"] = objects
        vco = {"title": [{"properties": {"show": lit("true" if title else "false"),
                                         **({"text": s(title)} if title else {})}}],
               "subTitle": [{"properties": {"show": lit("false")}}]}
        if extra:
            vco.update(extra)
        v["visualContainerObjects"] = vco
        v["drillFilterOtherVisuals"] = True
        self.visuals.append({"$schema": VC_SCHEMA, "name": f"{self.name}v{len(self.visuals):02d}",
                             "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "height": h,
                                          "width": w, "tabOrder": len(self.visuals) * 1000},
                             "visual": v})

    def text(self, x, y, w, h, title, subtitle=None):
        paras = [{"textRuns": [{"value": title, "textStyle": {"fontWeight": "bold", "fontSize": "20pt",
                                                              "color": INK}}]}]
        if subtitle:
            paras.append({"textRuns": [{"value": subtitle, "textStyle": {"fontSize": "11pt", "color": GREY}}]})
        self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]})

    def card(self, x, y, w, h, measure, label):
        self.add("card", x, y, w, h, {"Values": [measure]}, title=None, objects={
            "labels": [{"properties": {"fontSize": lit("20D"), "color": color(INK), "labelDisplayUnits": lit("1D")}}],
            "categoryLabels": [{"properties": {"show": lit("false")}}]},
            extra={"title": [{"properties": {"show": lit("true"), "text": s(label), "fontSize": lit("10D")}}]})


def series_styles(styles):
    """styles: list of (field, color, line_style, width, show_marker)."""
    dp, ls = [], []
    for f, col, style, width, marker in styles:
        sel = {"metadata": qref(f)}
        dp.append({"properties": {"fill": color(col)}, "selector": sel})
        ls.append({"properties": {"lineStyle": s(style), "strokeWidth": lit(f"{width}L"),
                                  "showMarker": lit("true" if marker else "false"),
                                  **({"markerSize": lit("5D")} if marker else {})}, "selector": sel})
    return {"dataPoint": dp, "lineStyles": ls}


def slicer(p, x, y, w, h, field, title, single=False):
    p.add("slicer", x, y, w, h, {"Values": [field]}, title=title,
          objects={"data": [{"properties": {"mode": s("Dropdown")}}],
                   "selection": [{"properties": {"singleSelect": lit("true" if single else "false")}}],
                   "header": [{"properties": {"show": lit("false")}}]})


def build_pages():
    f, dc, dy, cc, dl = F, "dim_company", "dim_year", "ccc_components", "data_lineage"
    legend_top = {"legend": [{"properties": {"show": lit("true"), "position": s("Top")}}]}
    pages = []

    p = Page("p1", "Benchmark")
    p.text(24, 12, 860, 70, "Working-capital benchmark: 10 French listed groups",
           "DSO, DIO, DPO and cash conversion cycle from the companies' ESEF annual reports · year-end balances")
    slicer(p, 900, 16, 170, 66, C(dy, "year_label"), "Fiscal year", single=True)
    slicer(p, 1082, 16, 174, 66, C(dc, "sector"), "Sector")
    for i, (m, lab) in enumerate([("Year Shown", "Fiscal year"), ("Company Count", "Companies"),
                                  ("Revenue (EUR bn)", "Revenue covered (EUR bn)"),
                                  ("Median CCC", "Median cash cycle (days)"),
                                  ("Median Operating Margin", "Median operating margin"),
                                  ("Cash Opportunity (EUR bn)", "Cash to release (EUR bn)")]):
        p.card(24 + i * 207, 96, 195, 90, M(f, m), lab)
    p.add("barChart", 24, 198, 700, 500,
          {"Category": [C(dc, "company")], "Series": [C(cc, "component")], "Y": [M(cc, "Cycle Days")]},
          title="DSO + DIO - DPO = cash conversion cycle (days)",
          objects={**legend_top, "labels": [{"properties": {"show": lit("true")}}]})
    p.add("scatterChart", 736, 198, 520, 260,
          {"Category": [C(dc, "company")], "Series": [C(dc, "sector")], "X": [M(f, "CCC (days)")],
           "Y": [M(f, "Operating Margin")], "Size": [M(f, "Revenue (EUR bn)")]},
          title="Operating margin vs cash cycle (bubble = revenue)",
          objects={**legend_top, "categoryLabels": [{"properties": {"show": lit("true")}}]})
    p.add("tableEx", 736, 470, 520, 228,
          {"Values": [C(dc, "company"), M(f, "DSO (days)"), M(f, "DIO (days)"), M(f, "DPO (days)"),
                      M(f, "CCC (days)"), M(f, "Operating Margin")]},
          title="Working-capital days and margin", sort=(M(f, "CCC (days)"), "Ascending"))
    pages.append(p)

    p = Page("p2", "Trends")
    p.text(24, 12, 860, 70, "How working capital and margins moved, FY2020 - FY2025",
           "Pick companies to compare; with several selected, the DSO / DIO / DPO chart shows their average")
    slicer(p, 900, 16, 170, 66, C(dc, "company"), "Company")
    slicer(p, 1082, 16, 174, 66, C(dc, "sector"), "Sector")
    p.add("lineChart", 24, 96, 616, 300,
          {"Category": [C(dy, "year_label")], "Series": [C(dc, "company")], "Y": [M(f, "CCC Trend")]},
          title="Cash conversion cycle (days)", objects=legend_top, sort=(C(dy, "year_label"), "Ascending"))
    p.add("lineChart", 652, 96, 604, 300,
          {"Category": [C(dy, "year_label")], "Series": [C(dc, "company")], "Y": [M(f, "Operating Margin Trend")]},
          title="Operating margin", objects=legend_top, sort=(C(dy, "year_label"), "Ascending"))
    p.add("lineChart", 24, 408, 616, 290,
          {"Category": [C(dy, "year_label")], "Series": [C(dc, "company")], "Y": [M(f, "Trade WC % Revenue Trend")]},
          title="Trade working capital as % of revenue (receivables + inventory - payables)",
          objects=legend_top, sort=(C(dy, "year_label"), "Ascending"))
    p.add("clusteredColumnChart", 652, 408, 604, 290,
          {"Category": [C(dy, "year_label")], "Y": [M(f, "DSO Trend"), M(f, "DIO Trend"), M(f, "DPO Trend")]},
          title="DSO, DIO and DPO (days)", objects=legend_top, sort=(C(dy, "year_label"), "Ascending"))
    pages.append(p)

    p = Page("p3", "Cash Opportunity")
    p.text(24, 12, 860, 70, "Cash that better working capital would release",
           "Each lever moved to its sector median, only where the company is worse · indicative, peers differ in business model")
    slicer(p, 900, 16, 170, 66, C(dy, "year_label"), "Fiscal year", single=True)
    slicer(p, 1082, 16, 174, 66, C(dc, "sector"), "Sector")
    for i, (m, lab) in enumerate([("Cash Opportunity (EUR m)", "Total (EUR m)"),
                                  ("Collect Faster (DSO)", "Collect faster: DSO (EUR m)"),
                                  ("Hold Less Stock (DIO)", "Hold less stock: DIO (EUR m)"),
                                  ("Pay Suppliers Later (DPO)", "Pay suppliers later: DPO (EUR m)")]):
        p.card(24 + i * 310, 96, 298, 90, M(f, m), lab)
    p.add("barChart", 24, 198, 680, 500,
          {"Category": [C(dc, "company")],
           "Y": [M(f, "Collect Faster (DSO)"), M(f, "Hold Less Stock (DIO)"), M(f, "Pay Suppliers Later (DPO)")]},
          title="Cash release by lever (EUR m)", objects=legend_top)
    p.add("tableEx", 716, 198, 540, 500,
          {"Values": [C(dc, "company"), M(f, "CCC (days)"), M(f, "Sector Median CCC"),
                      M(f, "One Day of Sales (EUR m)"), M(f, "One Day of Costs (EUR m)"),
                      M(f, "Cash Opportunity (EUR m)")]},
          title="What one day is worth (EUR m) and the total opportunity",
          sort=(M(f, "Cash Opportunity (EUR m)"), "Descending"))
    pages.append(p)

    p = Page("p4", "Data Lineage")
    p.text(24, 12, 1232, 70, "Where every number comes from",
           "Each value is an XBRL fact from the company's ESEF annual report (filings.xbrl.org); the IFRS tag used is shown")
    slicer(p, 24, 96, 300, 66, C(dc, "company"), "Company")
    slicer(p, 336, 96, 200, 66, C(dy, "year_label"), "Fiscal year")
    slicer(p, 548, 96, 300, 66, C(dl, "field"), "Field")
    p.card(1056, 82, 200, 90, M(dl, "XBRL Facts"), "XBRL facts used")
    p.add("tableEx", 24, 184, 1232, 514,
          {"Values": [C(dl, "company"), C(dl, "fiscal_year"), C(dl, "field"), M(dl, "Reported Value (EUR m)"),
                      C(dl, "xbrl_concept"), C(dl, "annual_report")]},
          title="Extracted values and their XBRL tags", sort=(C(dl, "company"), "Ascending"))
    pages.append(p)
    return pages


def build_report(out, tpl_report):
    rp = out / f"{NAME}.Report"
    d = rp / "definition"
    d.mkdir(parents=True, exist_ok=True)
    (rp / "definition.pbir").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2), encoding="utf-8")
    shutil.copy(tpl_report / "definition" / "version.json", d / "version.json")
    shutil.copytree(tpl_report / "StaticResources" / "SharedResources",
                    rp / "StaticResources" / "SharedResources", dirs_exist_ok=True)
    reg = rp / "StaticResources" / "RegisteredResources"
    reg.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "wc_theme.json", reg / "wc_theme.json")
    report = json.loads((tpl_report / "definition" / "report.json").read_text(encoding="utf-8"))
    report["themeCollection"]["customTheme"] = {"name": "wc_theme.json", "reportVersionAtImport": RV,
                                                "type": "RegisteredResources"}
    report["resourcePackages"].append({"name": "RegisteredResources", "type": "RegisteredResources",
                                       "items": [{"name": "wc_theme.json", "path": "wc_theme.json",
                                                  "type": "CustomTheme"}]})
    (d / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    pages = build_pages()
    pd_ = d / "pages"
    pd_.mkdir(exist_ok=True)
    (pd_ / "pages.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name}, indent=2), encoding="utf-8")
    for p in pages:
        pdir = pd_ / p.name
        (pdir / "visuals").mkdir(parents=True, exist_ok=True)
        (pdir / "page.json").write_text(json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
            "name": p.name, "displayName": p.display, "displayOption": "FitToPage",
            "height": 720, "width": 1280}, indent=2), encoding="utf-8")
        for v in p.visuals:
            vd = pdir / "visuals" / v["name"]
            vd.mkdir(exist_ok=True)
            (vd / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
    if (tpl_report / ".platform").exists():
        shutil.copy(tpl_report / ".platform", rp / ".platform")


def main():
    out = long_path(Path(sys.argv[1]))
    data_folder = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent / "data"
    tpl = HERE / "pbip_template"
    for sub in (f"{NAME}.Report", f"{NAME}.SemanticModel"):
        shutil.rmtree(out / sub, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    build_model(out, tpl / "tpl.SemanticModel", data_folder)
    build_report(out, tpl / "tpl.Report")
    (out / f"{NAME}.pbip").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    print("Wrote", out / f"{NAME}.pbip")


if __name__ == "__main__":
    main()
