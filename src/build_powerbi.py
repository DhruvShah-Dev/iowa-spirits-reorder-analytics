"""Generate the Power BI project (model, measures, theme and five report pages)."""
import json
import shutil
import uuid
from pathlib import Path

import style as T

ROOT = Path(__file__).resolve().parents[1]
N = "Reorder_Call_List"
PB = ROOT / "powerbi"
REP, SEM = PB / f"{N}.Report", PB / f"{N}.SemanticModel"
MODEL = ROOT / "data" / "processed" / "model"
S = "https://developer.microsoft.com/json-schemas/fabric/"
uid = lambda k: str(uuid.uuid5(uuid.NAMESPACE_URL, f"iowa-reorder/{k}"))

TABLES = {  # column: (type, format)
    "DimBrand": {"brand": "string", "owner": "string", "ownership_check": "string"},
    "DimStore": {"store_id": "string", "store_name": "string", "city": "string", "county": "string"},
    "DimMonth": {"month": "dateTime", "year": "int64", "last12": "string"},
    "FactSales": {"brand": "string", "store_id": "string", "month": "dateTime", "dollars": "double", "orders": "int64"},
    "FactAccounts": {"brand": "string", "store_id": "string", "status": "string", "group": "string", "orders": "int64", "yearly": "double", "silent_weeks": "int64",
                     "pace_days": "double", "lapse_week": "double", "chance": "double", "call_rank": "double", "last_order": "dateTime", "weeks_left": "int64"},
    "ReturnCurve": {"group": "string", "week": "int64", "chance": "double", "n": "int64"},
    "WarningPoints": {"group": "string", "sort": "int64", "warning_week": "int64"},
}
RENAME = {"group": "Usual pace", "yearly": "Yearly sales", "silent_weeks": "Weeks silent", "chance": "Chance of return", "store_name": "Store", "city": "City", "brand": "Brand",
          "status": "Status", "last_order": "Last order", "month": "Month", "week": "Week", "warning_week": "Warning point (weeks)", "call_rank": "Call rank", "weeks_left": "Weeks until lapsed", "last12": "Last 12 months", "ownership_check": "Ownership"}
HIDE = {"FactSales": ["brand", "store_id", "month", "dollars", "orders"], "FactAccounts": ["brand", "store_id"], "DimStore": ["store_id"], "WarningPoints": ["sort"], "ReturnCurve": ["n"]}
FORMAT = {"yearly": "$#,0", "chance": "0%", "dateTime": "yyyy-mm-dd", "pace_days": "0", "last_order": "mmm d, yyyy", "month": "mmm yy", "yearly": "\\$#,0", "weeks_left": "0"}
LAST = "MAXX(ALL(DimMonth), DimMonth[Month])"
n_acc = lambda st: f'CALCULATE(COUNTROWS(FactAccounts), KEEPFILTERS(FactAccounts[Status] = "{st}")) + 0'
share_of = lambda m: f'FORMAT(DIVIDE([{m}], [Accounts], 0), "0%") & " of all accounts"'
AXIS = "\\$#,0"  # plain format for charts, whose axes shorten it to $2M
USD = "usd"
# commas written out, so amounts look the same whatever the reader's regional settings
USD_FORMAT = 'VAR v = ABS(SELECTEDMEASURE()) RETURN SWITCH(TRUE(), v >= 999999.5, "\\$#\\,###\\,##0", v >= 999.5, "\\$#\\,##0", "\\$0")'
MEASURES = [  # name, DAX, format, description, folder
    ("Sales", "SUM(FactSales[dollars])", AXIS, "What stores paid the state.", "Sales"),
    ("Sales 12M", f"CALCULATE([Sales], DATESINPERIOD(DimMonth[Month], {LAST}, -12, MONTH))", USD, "Last 12 months of data.", "Sales"),
    ("Sales prior 12M", f"CALCULATE([Sales], DATESINPERIOD(DimMonth[Month], EDATE({LAST}, -12), -12, MONTH))", USD, "The 12 months before that.", "Sales"),
    ("Vs year before", "IF([Sales prior 12M] > 0, ROUND(DIVIDE([Sales 12M], [Sales prior 12M]) - 1, 2))", '"▲ 0%;▼ 0%;0%"', "Change in 12-month sales.", "Sales"),
    ("Year before", "VAR m = EDATE(MAX(DimMonth[Month]), -12) RETURN CALCULATE([Sales], FILTER(ALL(DimMonth), DimMonth[Month] = m))", AXIS, "Sales in the same month a year earlier.", "Sales"),
    ("Top 10% share", "VAR t = FILTER(ADDCOLUMNS(SUMMARIZE(FactSales, FactSales[brand], FactSales[store_id]), \"@s\", [Sales 12M]), [@s] > 0) VAR k = ROUNDUP(COUNTROWS(t) * 0.1, 0) RETURN DIVIDE(SUMX(TOPN(k, t, [@s], DESC, FactSales[store_id], ASC, FactSales[brand], ASC), [@s]), SUMX(t, [@s]))", "0%", "Share of 12-month sales from the largest 10% of accounts.", "Sales"),
    ("Accounts", "COUNTROWS(FactAccounts) + 0", "#,0", "One store buying one brand.", "Accounts"),
    ("Active accounts", n_acc("Active"), "#,0", "", "Accounts"),
    ("Overdue accounts", n_acc("Overdue"), "#,0", "", "Accounts"),
    ("Lapsed accounts", n_acc("Lapsed"), "#,0", "", "Accounts"),
    ("Lapsing soon", "CALCULATE([Overdue accounts], KEEPFILTERS(FactAccounts[Weeks until lapsed] <= 4)) + 0", "#,0", "Overdue accounts within four weeks of their warning point.", "Accounts"),
    ("Yearly sales total", "SUM(FactAccounts[Yearly sales])", USD, "Sales in the year up to each account's last order.", "Accounts"),
    ("Overdue yearly sales", 'CALCULATE([Yearly sales total], KEEPFILTERS(FactAccounts[Status] = "Overdue")) + 0', USD, "Sales in the year up to each overdue account's last order.", "Accounts"),
    ("Brands bought", 'CALCULATE(DISTINCTCOUNT(FactSales[brand]), FILTER(ALL(DimMonth), DimMonth[Month] > EDATE(' + LAST + ', -12))) + 0', "#,0", "Brands with an order in the last 12 months.", "Accounts"),
    ("Return chance", "AVERAGE(ReturnCurve[Chance of return])", "0%", "Chance of an order in the next 26 weeks.", "Warning points"),
    ("Warning week", "MAX(WarningPoints[Warning point (weeks)])", "0", "Weeks of silence after which a return is less likely than not.", "Warning points"),
    ("Headline", 'VAR n = [Overdue accounts] RETURN IF(n = 0, "No accounts are overdue.", FORMAT(n, "#,0") & IF(n = 1, " account is", " accounts are") & " overdue. Together they bought " & FORMAT([Overdue yearly sales], "\\$#,0") & " in the year up to their last order.")', "", "", "Text"),
    ("Note sales", 'VAR c = [Vs year before] RETURN IF(ISBLANK(c), "No full year before", FORMAT(c, "▲ 0%;▼ 0%;0%") & " vs year before")', "", "", "Text"),
    ("Note active", share_of("Active accounts"), "", "", "Text"),
    ("Note overdue", share_of("Overdue accounts"), "", "", "Text"),
    ("Note overdue sales", 'FORMAT(DIVIDE([Overdue yearly sales], [Overdue accounts], 0), "\\$#,0") & " per account"', "", "", "Text"),
    ("Note top", '"of 12-month sales"', "", "", "Text"),
    ("Note lapsing", '"4 weeks or less to go"', "", "", "Text"),
    ("Note brands", '"in the last 12 months"', "", "", "Text"),
    ("Change color", f'SWITCH(SIGN([Vs year before]), -1, "#A32021", 1, "#006C10", "{T.MUTED}")', "", "", "Text"),
    ("Weeks fill", f'VAR w = MIN(FactAccounts[Weeks until lapsed]) RETURN SWITCH(TRUE(), ISBLANK(w), "{T.WHITE}", w <= 4, "{T.PILL["Lapsed"][0]}", w <= 8, "{T.PILL["Overdue"][0]}", "{T.WHITE}")', "", "", "Text"),
    ("Weeks ink", f'VAR w = MIN(FactAccounts[Weeks until lapsed]) RETURN SWITCH(TRUE(), ISBLANK(w), "{T.INK}", w <= 4, "{T.PILL["Lapsed"][1]}", w <= 8, "{T.PILL["Overdue"][1]}", "{T.INK}")', "", "", "Text"),
    ("Status fill", 'SWITCH(SELECTEDVALUE(FactAccounts[Status]), ' + ", ".join(f'"{k}", "{v[0]}"' for k, v in T.PILL.items()) + ', "#EAEDF1")', "", "", "Text"),
    ("Status ink", 'SWITCH(SELECTEDVALUE(FactAccounts[Status]), ' + ", ".join(f'"{k}", "{v[1]}"' for k, v in T.PILL.items()) + ', "#475467")', "", "", "Text"),
]
M_TYPE = {"string": "type text", "int64": "Int64.Type", "double": "type number", "dateTime": "type date"}


def name(t, c):
    return c if c in HIDE.get(t, []) else RENAME.get(c, c.replace("_", " ").capitalize())


def q(x):
    return x if x.replace("_", "a").isalnum() else f"'{x}'"


def table_tmdl(t, cols):
    out = [f"table {t}", f"\tlineageTag: {uid(t)}", ""]
    if t == "DimMonth":
        out.insert(2, "\tdataCategory: Time")
    if t == "FactAccounts":
        for m, dax, fmt, desc, folder in MEASURES:
            if desc:
                out.append(f"\t/// {desc}")
            out += [f"\tmeasure {q(m)} = {dax}", *([f"\t\tformatString: {fmt.strip(chr(34))}"] if fmt and fmt != USD else []), f"\t\tdisplayFolder: {folder}", *(["\t\tisHidden"] if folder == "Text" else []), f"\t\tlineageTag: {uid('m' + m)}", "", *([f"\t\tformatStringDefinition = {USD_FORMAT}", ""] if fmt == USD else [])]
    for c, ty in cols.items():
        n = name(t, c)
        out += [f"\tcolumn {q(n)}", f"\t\tdataType: {ty}"]
        if c in HIDE.get(t, []):
            out.append("\t\tisHidden")
        if t == "DimMonth" and c == "month":
            out.append("\t\tisKey")
        fmt = FORMAT.get(c) or FORMAT.get(ty)
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out += [f"\t\tlineageTag: {uid(t + c)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {n}"]
        if t == "WarningPoints" and c == "group":
            out.append("\t\tsortByColumn: sort")
        out.append("")
    types = ", ".join(f'{{"{c}", {M_TYPE[ty]}}}' for c, ty in cols.items())
    ren = ", ".join(f'{{"{c}", "{name(t, c)}"}}' for c in cols if name(t, c) != c)
    out += [f"\tpartition {t} = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
            f'\t\t\t\t  Source = Parquet.Document(File.Contents(DataFolder & "\\{t}.parquet")),',
            f"\t\t\t\t  Typed = Table.TransformColumnTypes(Source, {{{types}}}),",
            f"\t\t\t\t  Renamed = Table.RenameColumns(Typed, {{{ren}}})", "\t\t\t\tin", "\t\t\t\t  Renamed", ""]
    return "\n".join(out) + "\n"


def col(t, c, measure=False, label=None):
    return {**({"displayName": label} if label else {}), "field": {"Measure" if measure else "Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}, "queryRef": f"{t}.{c}", "nativeQueryRef": c}


m_ = lambda x, label=None: col("FactAccounts", x, True, label)
lit = lambda v: {"expr": {"Literal": {"Value": v}}}
color = lambda h: {"solid": {"color": lit(f"'{h}'")}}


num = lambda v: lit(f"{v}D")
yes, no = lit("true"), lit("false")
props = lambda sel=None, **k: {"properties": k, **({"selector": sel} if sel else {})}
DEF = {"id": "default"}
SEMI, REG = lit("'''Segoe UI Semibold'', wf_segoe-ui_semibold, helvetica, arial, sans-serif'"), lit("'''Segoe UI'', wf_segoe-ui_normal, helvetica, arial, sans-serif'")
by_measure = lambda m: {"solid": {"color": {"expr": m_(m)["field"]}}}


def visual(vid, kind, box, roles=None, title=None, sort=None, objects=None, filters=None, container=None, alt=None):
    x, y, w, h = box
    v = {"visualType": kind, "drillFilterOtherVisuals": True}
    if roles:
        v["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
        if sort:
            v["query"]["sortDefinition"] = {"sort": [{"field": sort[0]["field"], "direction": sort[1]}]}
    if objects:
        v["objects"] = objects
    c = dict(container or {})
    if title is not None:
        c["title"] = [props(show=yes, text=lit(f"'{title}'"))] if title else [props(show=no)]
    if alt or title:
        c["general"] = [props(altText=lit(f"'{alt or title}'"))]
    if c:
        v["visualContainerObjects"] = c
    d = {"$schema": S + "item/report/definition/visualContainer/2.11.0/schema.json", "name": vid,
         "position": {"x": x, "y": y, "z": 1000, "height": h, "width": w, "tabOrder": 1000}, "visual": v}
    if filters:
        d["filterConfig"] = {"filters": filters}
    return d


BARE = {"background": [props(show=no)], "border": [props(show=no)], "padding": [props(top=num(0), bottom=num(0), left=num(0), right=num(0))]}


def text(vid, box, s, size=20, ink=T.INK, bold=True, fill=None):
    run = {"value": s, "textStyle": {"fontFamily": "Segoe UI Semibold" if bold else "Segoe UI", "fontSize": f"{size}pt", "color": ink}}
    c = {**BARE, **({"background": [props(show=yes, color=color(fill), transparency=num(0))]} if fill else {})}
    return visual(vid, "textbox", box, objects={"general": [{"properties": {"paragraphs": [{"textRuns": [run]}]}}]}, container=c)


def block(vid, box, fill):
    return visual(vid, "shape", box, objects={"shape": [props(tileShape=lit("'rectangle'"))], "fill": [props(show=yes), props(DEF, fillColor=color(fill), transparency=num(0))], "outline": [props(show=no)]}, container=BARE)


def number(vid, box, m, size, ink=None, bold=True, align="left", fill=T.WHITE):
    """A single value or line of text, without a frame."""
    ink = ink or color(T.INK)
    return visual(vid, "cardVisual", box, {"Data": [m_(m)]}, title="", alt=m, container=BARE, objects={
        "layout": [props(DEF, cellPadding=num(0), paddingUniform=num(0), backgroundShow=no)], "padding": [props(DEF, paddingUniform=num(0))],
        "value": [props(DEF, fontSize=num(size), fontColor=ink, bold=no, fontFamily=SEMI if bold else REG, horizontalAlignment=lit(f"'{align}'"), labelDisplayUnits=lit("1D"))],
        "label": [props(DEF, show=no)], "outline": [props(DEF, show=no)], "fillCustom": [props(DEF, show=yes, fillColor=color(fill), transparency=num(0))]})


def kpi(i, k, n, label, m, note, accent, ink=None):
    """White card: accent line, label, value, one line of context."""
    w = (1232 - 12 * (n - 1)) / n
    x, y = 24 + (w + 12) * k, 84
    key = f"p{i}k{k}"
    return [block(key + "bg", (x, y, w, 100), T.WHITE), block(key + "accent", (x, y, w, 4), accent), text(key + "label", (x + 16, y + 13, w - 24, 22), label, 10, T.MUTED, False),
            number(key + "value", (x + 16, y + 35, w - 24, 36), m, 22), number(key + "note", (x + 16, y + 72, w - 24, 20), note, 10, ink or color(T.MUTED), bool(ink))]


def band(i, title, sub):
    yield block(f"band{i}", (0, 0, 1280, 72), T.NAVY)
    yield text(f"title{i}", (24, 6, 640, 36), title, 18, T.WHITE)
    if sub == "Headline":
        yield number(f"sub{i}", (24, 42, 780, 22), "Headline", 11, color("#DCE9FA"), False, fill=T.NAVY)
    else:
        yield text(f"sub{i}", (24, 38, 800, 28), sub, 11, "#DCE9FA", False)


def only(table, column, values, fid):
    """Basic categorical filter: column is one of the values."""
    src = {"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": column}}
    return {"name": fid, "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}, "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "f", "Entity": table, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [src], "Values": [[{"Literal": {"Value": f"'{v}'"}}] for v in values]}}}]}}


def top_n(table, column, measure, n, fid):
    ref = lambda src: {"SourceRef": {"Source": src}}
    c = {"Column": {"Expression": ref("d"), "Property": column}}
    sub = {"Version": 2, "From": [{"Name": "d", "Entity": table, "Type": 0}, {"Name": "m", "Entity": "FactAccounts", "Type": 0}],
           "Select": [{**c, "Name": "field"}], "OrderBy": [{"Direction": 2, "Expression": {"Measure": {"Expression": ref("m"), "Property": measure}}}], "Top": n}
    return {"name": fid, "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}, "type": "TopN",
            "filter": {"Version": 2, "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": sub}}, "Type": 2}, {"Name": "d", "Entity": table, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [c], "Table": ref("subquery")}}}]}}


def slicer(vid, box, field, sync=None, default=None):
    objects = {"data": [props(mode=lit("'Dropdown'"))], "header": [props(show=yes, fontColor=color("#DCE9FA"), textSize=num(9), text=lit(f"'{field['nativeQueryRef']}'"))],
               "items": [props(fontColor=color(T.INK), background=color(T.WHITE), textSize=num(10))]}
    if default:
        objects["general"] = [{"properties": {"filter": {"filter": only(*default, "x")["filter"]}}}]
        objects["selection"] = [props(singleSelect=yes)]
    d = visual(vid, "slicer", box, {"Values": [field]}, title="", objects=objects, container=BARE, alt=f"Choose {field['nativeQueryRef'].lower()}")
    if sync:
        d["visual"]["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
    return d


value_is = lambda t, c, v: {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": col(t, c)["field"], "Right": {"Literal": {"Value": f"'{v}'"}}}}}]}
CELL = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
AXIS_OFF = {"valueAxis": [props(show=no, gridlineShow=no, showAxisTitle=no)]}
CAT = lambda pct=38: {"categoryAxis": [props(showAxisTitle=no, maxMarginFactor=lit(f"{pct}L"), fontSize=num(10), labelColor=color(T.INK), innerPadding=lit("35L"))]}
LABELS = {"labels": [props(show=yes, fontSize=num(10), color=color(T.INK), fontFamily=SEMI, labelDisplayUnits=lit("1D"))]}


def table(vid, box, fields, title, sort, filters=None, bars=None, cells=(), right=(), widths=None):
    """Quiet table: hairlines, bold first column, optional data bars and measure-driven cell colors."""
    fmt = [props({"metadata": f}, dataBars={"positiveColor": color(T.PALEBLUE), "negativeColor": color("#FBE1E1"), "axisColor": color(T.HAIR), "reverseDirection": no, "hideText": no}) for f in (bars or [])]
    fmt += [props({"metadata": f}, alignment=lit("'Right'")) for f in right]
    values = [props(fontSize=num(10), fontColorPrimary=color(T.INK), fontColorSecondary=color(T.INK), backColorPrimary=color(T.WHITE), backColorSecondary=color(T.WHITE))]
    for f, fill, ink in cells:
        sel = {**CELL, "metadata": f}
        values.append(props(sel, **({"backColor": by_measure(fill)} if fill else {}), fontColor=by_measure(ink)))
    o = {"values": values, "columnHeaders": [props(fontSize=num(10), fontColor=color(T.WHITE), backColor=color(T.NAVY), fontFamily=SEMI, wordWrap=yes, columnAdjustment=lit("'growToFit'"))],
         "grid": [props(gridVertical=no, gridHorizontal=yes, gridHorizontalColor=color(T.HAIR), gridHorizontalWeight=num(1), rowPadding=num(5), outlineColor=color(T.HAIR), outlineWeight=num(1))],
         "total": [props(totals=no)]}
    if fmt:
        o["columnFormatting"] = fmt
    if widths:
        o["columnWidth"] = [props({"metadata": f}, value=num(w)) for f, w in widths.items()]
    return visual(vid, "tableEx", box, {"Values": fields}, title, sort, objects=o, filters=filters)


def pages():
    A, BR, ST = (lambda c: col("FactAccounts", c)), col("DimBrand", "Brand"), col("DimStore", "Store")
    CITY, MON, G = col("DimStore", "City"), col("DimMonth", "Month"), "Usual pace"
    brand = lambda i: slicer(f"brandslicer{i}", (1040, 8, 216, 56), BR, "Brand")
    overdue = lambda k: only("FactAccounts", "Status", ["Overdue"], k)
    fa, YS = "FactAccounts.", m_("Yearly sales total", "Yearly sales")
    sales_bar = {**CAT(), **AXIS_OFF, **LABELS, "dataPoint": [props(fill=color(T.BLUE))]}
    line_axes = {"categoryAxis": [props(showAxisTitle=no, axisType=lit("'Categorical'"), gridlineShow=no, labelColor=color(T.MUTED), fontSize=num(9))],
                 "valueAxis": [props(showAxisTitle=no, start=num(0), gridlineShow=yes, gridlineColor=color(T.HAIR), gridlineStyle=lit("'solid'"), labelColor=color(T.MUTED), fontSize=num(9))],
                 "legend": [props(show=yes, position=lit("'Top'"), showTitle=no, fontSize=num(9), labelColor=color(T.MUTED))]}
    M = lambda k: {"metadata": fa + k}
    yield "overview", "Overview", [
        *band(1, "Account health", "Headline"), brand(1),
        *kpi(1, 0, 5, "Sales, last 12 months", "Sales 12M", "Note sales", T.BLUE, by_measure("Change color")),
        *kpi(1, 1, 5, "Active accounts", "Active accounts", "Note active", T.GREEN),
        *kpi(1, 2, 5, "Overdue accounts", "Overdue accounts", "Note overdue", T.AMBER),
        *kpi(1, 3, 5, "Overdue yearly sales", "Overdue yearly sales", "Note overdue sales", T.AMBER),
        *kpi(1, 4, 5, "Top 10% of accounts bring in", "Top 10% share", "Note top", T.NAVY),
        visual("trend", "lineChart", (24, 196, 740, 246), {"Category": [MON], "Y": [m_("Year before"), m_("Sales", "Last 12 months")]}, "Monthly sales, last 12 months", (MON, "Ascending"),
               objects={**line_axes, "dataPoint": [props(M("Sales"), fill=color(T.BLUE)), props(M("Year before"), fill=color(T.GREY))],
                        "lineStyles": [props(M("Sales"), strokeWidth=num(3), showMarker=yes, markerSize=num(5)), props(M("Year before"), strokeWidth=num(2), showMarker=no)]},
               filters=[only("DimMonth", "Last 12 months", ["Yes"], "last12")]),
        visual("status", "barChart", (776, 196, 480, 246), {"Category": [A("Status")], "Y": [m_("Yearly sales total")]}, "Yearly sales by account status", (m_("Yearly sales total"), "Descending"),
               objects={**CAT(), **AXIS_OFF, **LABELS, "dataPoint": [props(value_is("FactAccounts", "Status", k), fill=color(v)) for k, v in T.STATUS.items()]}),
        table("first", (24, 454, 740, 250), [ST, BR, A("Weeks silent"), YS, A("Chance of return")], "Call these first", (YS, "Descending"),
              filters=[overdue("overduefirst")], bars=[fa + "Yearly sales total"], widths={"DimStore.Store": 300, "DimBrand.Brand": 130, fa + "Weeks silent": 85, fa + "Yearly sales total": 95, fa + "Chance of return": 85}),
        visual("cities", "barChart", (776, 454, 480, 250), {"Category": [CITY], "Y": [m_("Sales 12M")]}, "Top cities, last 12 months", (m_("Sales 12M"), "Descending"),
               objects=sales_bar, filters=[top_n("DimStore", "City", "Sales 12M", 7, "topcities")]),
    ]
    yield "calllist", "Call list", [
        *band(2, "Who to call first", "Overdue accounts, largest first"), slicer("cityslicer", (580, 8, 216, 56), CITY), slicer("paceslicer", (810, 8, 216, 56), A(G)), brand(2),
        *kpi(2, 0, 3, "Overdue accounts", "Overdue accounts", "Note overdue", T.AMBER),
        *kpi(2, 1, 3, "Overdue yearly sales", "Overdue yearly sales", "Note overdue sales", T.AMBER),
        *kpi(2, 2, 3, "About to lapse", "Lapsing soon", "Note lapsing", T.RED),
        table("calls", (24, 196, 1232, 508), [ST, CITY, BR, A("Last order"), A(G), A("Weeks silent"), A("Weeks until lapsed"), YS, A("Chance of return")], "", (YS, "Descending"),
              filters=[overdue("overdueonly")], bars=[fa + "Yearly sales total"], cells=[(fa + "Weeks until lapsed", "Weeks fill", "Weeks ink")],
              widths={"DimStore.Store": 320, "DimStore.City": 125, "DimBrand.Brand": 140, fa + "Last order": 95, fa + G: 120, fa + "Weeks silent": 80, fa + "Weeks until lapsed": 95, fa + "Yearly sales total": 105, fa + "Chance of return": 80}),
    ]
    yield "store", "Store lookup", [
        *band(3, "Store lookup", "Pick a store to see every brand it buys."), slicer("storeslicer", (896, 8, 360, 56), ST, default=("DimStore", "Store", [DEFAULT_STORE])),
        *kpi(3, 0, 4, "Sales, last 12 months", "Sales 12M", "Note sales", T.BLUE, by_measure("Change color")),
        *kpi(3, 1, 4, "Brands bought", "Brands bought", "Note brands", T.GREEN),
        *kpi(3, 2, 4, "Overdue brands", "Overdue accounts", "Note overdue sales", T.AMBER),
        *kpi(3, 3, 4, "About to lapse", "Lapsing soon", "Note lapsing", T.RED),
        table("storebrands", (24, 196, 740, 508), [BR, A("Status"), A("Last order"), A(G), A("Weeks silent"), YS], "Brands", (YS, "Descending"), bars=[fa + "Yearly sales total"],
              cells=[(fa + "Status", "Status fill", "Status ink")], widths={"DimBrand.Brand": 160, fa + "Status": 145, fa + "Last order": 105, fa + G: 120, fa + "Weeks silent": 75, fa + "Yearly sales total": 95}),
        visual("storetrend", "columnChart", (776, 196, 480, 508), {"Category": [MON], "Y": [m_("Sales")]}, "Monthly sales, last 12 months", (MON, "Ascending"),
               objects={**line_axes, "legend": [props(show=no)], "dataPoint": [props(fill=color(T.BLUE))]}, filters=[only("DimMonth", "Last 12 months", ["Yes"], "last12store")]),
    ]
    yield "brands", "Compare brands", [
        *band(4, "How brands compare", "Independent brands with $100,000 to $5 million of Iowa sales in 2025"),
        table("brandtable", (24, 84, 784, 620), [BR, m_("Sales 12M", "Sales, last 12 months"), m_("Vs year before", "Vs year before"), m_("Active accounts"), m_("Overdue accounts"), m_("Overdue yearly sales"), m_("Top 10% share", "From top 10% of accounts")], "", (m_("Sales 12M"), "Descending"),
              bars=[fa + "Sales 12M", fa + "Overdue yearly sales"], cells=[(fa + "Vs year before", None, "Change color")],
              widths={"DimBrand.Brand": 160, fa + "Sales 12M": 115, fa + "Vs year before": 90, fa + "Active accounts": 85, fa + "Overdue accounts": 90, fa + "Overdue yearly sales": 115, fa + "Top 10% share": 85}),
        visual("brandrisk", "barChart", (820, 84, 436, 620), {"Category": [BR], "Y": [m_("Overdue yearly sales")]}, "Most overdue sales", (m_("Overdue yearly sales"), "Descending"),
               objects={**sales_bar, "dataPoint": [props(fill=color(T.AMBER))]}, filters=[top_n("DimBrand", "Brand", "Overdue yearly sales", 12, "topbrands")]),
    ]
    yield "warning", "When to worry", [
        *band(5, "How long a silence is too long?", "The more often an account orders, the sooner its silence is a warning."),
        visual("curve", "lineChart", (24, 84, 784, 584), {"Category": [col("ReturnCurve", "Week")], "Y": [m_("Return chance")], "Series": [col("ReturnCurve", G)]}, "Chance of an order in the next 26 weeks, by weeks silent", (col("ReturnCurve", "Week"), "Ascending"),
               objects={**line_axes, "categoryAxis": [props(showAxisTitle=yes, titleText=lit("'Weeks silent'"), axisTitle=lit("'Weeks silent'"), gridlineShow=no, labelColor=color(T.MUTED), titleColor=color(T.MUTED), fontSize=num(9), titleFontSize=num(9))],
                        "dataPoint": [props(value_is("ReturnCurve", G, k), fill=color(c)) for k, c in (("Weekly", T.BLUE), ("Monthly", "#F47230"), ("Slower", "#00B894"))],
                        "lineStyles": [props(strokeWidth=num(3), showMarker=no)],
                        "y1AxisReferenceLine": [props({"id": "1"}, show=yes, displayName=lit("'Even chance'"), value=num(0.5), lineColor=color(T.MUTED), transparency=num(0), style=lit("'solid'"), width=num(1), dataLabelShow=yes, dataLabelText=lit("'Name'"), dataLabelColor=color(T.MUTED), dataLabelHorizontalPosition=lit("'Right'"))]},
               filters=[only("ReturnCurve", G, ["Weekly", "Monthly", "Slower"], "threepaces")]),
        visual("points", "barChart", (820, 84, 436, 584), {"Category": [col("WarningPoints", G)], "Y": [m_("Warning week")]}, "Weeks until a return is less likely than not", (col("WarningPoints", G), "Ascending"),
               objects={**sales_bar, "dataPoint": [props(fill=color(T.AMBER))]}),
        text("note", (24, 676, 1232, 28), "Warning points were set on data to May 2025. The curves use all the data, so they can cross 50% a few weeks earlier.", 9, T.MUTED, False),
    ]


DEFAULT_STORE = "Benz Distributing"


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=2), encoding="utf-8")


def main():
    import numpy as np
    import pandas as pd
    import reorder as R
    P = ROOT / "data" / "processed"
    r = pd.read_csv(P / "return_table.csv")
    r.loc[r.week <= 52, ["group", "week", "chance", "n"]].to_parquet(MODEL / "ReturnCurve.parquet", index=False)
    w = pd.read_csv(P / "warning_points.csv").dropna(subset=["lapse_week"])
    pd.DataFrame({"group": w.group, "sort": w.group.map(R.GROUPS.index).astype("int64"), "warning_week": w.lapse_week.astype("int64")}).to_parquet(MODEL / "WarningPoints.parquet", index=False)

    f = pd.read_parquet(MODEL / "FactAccounts.parquet")
    f["weeks_left"] = (f.lapse_week - f.silent_weeks).clip(lower=0).astype("Int64")
    f.to_parquet(MODEL / "FactAccounts.parquet", index=False)
    m = pd.read_parquet(MODEL / "DimMonth.parquet")
    m["last12"] = np.where(pd.to_datetime(m.month) > pd.to_datetime(m.month).max() - pd.DateOffset(months=12), "Yes", "No")
    m.to_parquet(MODEL / "DimMonth.parquet", index=False)
    d = pd.read_parquet(MODEL / "DimStore.parquet")
    d["store_name"], d["city"], d["county"] = R.tidy_name(d.store_name), R.tidy_city(d.city), R.tidy_name(d.county)
    d.to_parquet(MODEL / "DimStore.parquet", index=False)
    same = d.store_name.duplicated(keep=False)  # stores that share a name get their number added
    d.loc[same, "store_name"] += " (" + d.store_id[same] + ")"
    d.to_parquet(MODEL / "DimStore.parquet", index=False)
    assert d.store_name.is_unique
    assert DEFAULT_STORE in set(d.store_name)

    for d in (REP, SEM):  # generated folders only
        if d.exists():
            shutil.rmtree(d)
    dump(PB / f"{N}.pbip", {"$schema": S + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0", "artifacts": [{"report": {"path": f"{N}.Report"}}], "settings": {"enableAutoRecovery": True}})
    for d, k in ((REP, "Report"), (SEM, "SemanticModel")):
        dump(d / ".platform", {"$schema": S + "gitIntegration/platformProperties/2.0.0/schema.json", "metadata": {"type": k, "displayName": N}, "config": {"version": "2.0", "logicalId": uid(k)}})
    dump(SEM / "definition.pbism", {"$schema": S + "item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {}})
    D = SEM / "definition"
    dump(D / "database.tmdl", "database\n\tcompatibilityLevel: 1606\n")
    dump(D / "model.tmdl", "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
         "annotation __PBI_TimeIntelligenceEnabled = 0\n\n" + "\n".join(f"ref table {t}" for t in TABLES) + "\n")
    dump(D / "expressions.tmdl", f'expression DataFolder = "{MODEL}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {uid("DataFolder")}\n\n\tannotation PBI_ResultType = Text\n')
    for t, c in TABLES.items():
        dump(D / "tables" / f"{t}.tmdl", table_tmdl(t, c))
    rel = [("FactSales", "brand", "DimBrand", "Brand"), ("FactSales", "store_id", "DimStore", "store_id"), ("FactSales", "month", "DimMonth", "Month"),
           ("FactAccounts", "brand", "DimBrand", "Brand"), ("FactAccounts", "store_id", "DimStore", "store_id")]
    dump(D / "relationships.tmdl", "\n".join(f"relationship {uid(a + b)}\n\tfromColumn: {a}.{b}\n\ttoColumn: {c}.{d}\n" for a, b, c, d in rel))

    base = {"visual": "2.11.0", "report": "3.4.0", "page": "2.3.1"}
    solid = lambda h: {"solid": {"color": h}}
    theme = {"name": "Reorder", "dataColors": [T.BLUE, "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647"], "background": T.WHITE, "foreground": T.INK, "tableAccent": T.BLUE,
             "good": T.GREEN, "neutral": T.AMBER, "bad": T.RED,
             "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": T.INK}, "label": {"fontFace": "Segoe UI", "fontSize": 10, "color": T.MUTED}, "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 22, "color": T.INK}},
             "visualStyles": {"*": {"*": {"background": [{"show": True, "color": solid(T.WHITE), "transparency": 0}], "border": [{"show": False}], "dropShadow": [{"show": False}],
                                          "padding": [{"top": 10, "bottom": 10, "left": 14, "right": 14}],
                                          "title": [{"fontFamily": "Segoe UI Semibold", "fontSize": 12, "fontColor": solid(T.INK), "alignment": "left", "titleWrap": True}]}},
                              "page": {"*": {"background": [{"color": solid(T.PAGE), "transparency": 0}], "outspace": [{"color": solid(T.PAGE), "transparency": 0}]}}}}
    dump(REP / "StaticResources/RegisteredResources/Reorder.json", theme)
    dump(REP / "definition.pbir", {"$schema": S + "item/report/definitionProperties/2.0.0/schema.json", "version": "4.0", "datasetReference": {"byPath": {"path": f"../{N}.SemanticModel"}}})
    dump(REP / "definition/version.json", {"$schema": S + "item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    dump(REP / "definition/report.json", {"$schema": S + "item/report/definition/report/3.3.0/schema.json",
         "themeCollection": {"baseTheme": {"name": "CY26SU07", "reportVersionAtImport": base, "type": "SharedResources"}, "customTheme": {"name": "Reorder.json", "reportVersionAtImport": base, "type": "RegisteredResources"}},
         "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [{"name": "CY26SU07", "path": "BaseThemes/CY26SU07.json", "type": "BaseTheme"}]},
                              {"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "Reorder.json", "path": "Reorder.json", "type": "CustomTheme"}]}],
         "objects": {"outspacePane": [{"properties": {"expanded": lit("false")}}]},
         "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True, "useEnhancedTooltips": True}})
    src = ROOT.parent / "olist-crm-erp-analytics/lenses/sales-dashboard/powerbi/Sales_Performance_Dashboard.Report/StaticResources/SharedResources/BaseThemes/CY26SU07.json"
    keep = PB / "CY26SU07.json"  # Microsoft's standard base theme, kept so the build does not depend on another project
    if not keep.exists():
        shutil.copy(src, keep)
    dump(REP / "StaticResources/SharedResources/BaseThemes/CY26SU07.json", keep.read_text(encoding="utf-8"))
    ids = []
    for pid, label, vis in pages():
        ids.append(pid)
        dump(REP / f"definition/pages/{pid}/page.json", {"$schema": S + "item/report/definition/page/2.1.0/schema.json", "name": pid, "displayName": label, "displayOption": "FitToPage", "height": 720, "width": 1280})
        for i, v in enumerate(vis):
            v["position"]["z"] = v["position"]["tabOrder"] = i * 1000  # listed back to front, in reading order
            dump(REP / f"definition/pages/{pid}/visuals/{v['name']}/visual.json", v)
    dump(REP / "definition/pages/pages.json", {"$schema": S + "item/report/definition/pagesMetadata/1.1.0/schema.json", "pageOrder": ids, "activePageName": ids[0]})
    print("wrote", PB / f"{N}.pbip")


if __name__ == "__main__":
    main()
