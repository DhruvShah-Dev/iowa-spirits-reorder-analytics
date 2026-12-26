"""Build the client workbook, filled with one Iowa brand as the example.

xlsxwriter writes the sheets, formulas and charts; Excel itself then adds the PivotTables and
slicers and calculates everything, so Excel must be installed to run this script.
"""
import re
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pandas as pd
import xlsxwriter

import reorder as R
import style as T

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
EXAMPLE = "Cody Road"
ROWS, ACCTS, SHOW, FIRST = 20000, 2000, 100, 5  # FIRST = first row of the call list
# commas are written out so amounts look the same on every computer, whatever its regional settings
MONEY = '[>=1000000]"$"#\\,###\\,##0;[>=1000]"$"#\\,##0;"$"0'
CENTS = '[>=1000]"$"#\\,##0.00;"$"0.00'
TMONEY = "[>=1000000]\\$#\\,###\\,##0;[>=1000]\\$#\\,##0;\\$0"  # the same, for use inside TEXT()
STATUSES = ["Active", "Overdue", "Lapsed", "One-time buyer"]


def example_orders(brand: str) -> pd.DataFrame:
    o = pd.read_parquet(P / "orders.parquet").query("brand == @brand")
    s = pd.read_parquet(P / "stores.parquet")
    s["city"] = R.tidy_city(s.city)
    o = o.merge(s[["store_id", "store_name", "city"]], on="store_id")
    o["account"] = R.tidy_name(o.store_name) + " (" + o.store_id + ")"
    return o.sort_values(["ordered_on", "account"])[["account", "ordered_on", "dollars", "city"]]


def write_book(path: Path, orders: pd.DataFrame, name: str) -> None:
    table = pd.read_csv(P / "return_table.csv")
    cuts = pd.read_csv(P / "warning_points.csv").set_index("group")["lapse_week"]
    wb = xlsxwriter.Workbook(path, {"use_future_functions": True})
    wb.set_properties({"title": f"{name}: account health"})
    wb.set_calc_mode("auto")
    cache = {}

    def f(**k):
        key = tuple(sorted(k.items()))
        if key not in cache:
            cache[key] = wb.add_format({"font_name": T.FONT, "font_size": 10, "font_color": T.INK, "valign": "vcenter", **k})
        return cache[key]

    names = ["Dashboard", "Call List", "Account Lookup", "Explore", "Orders", "Accounts", "Warning Points", "Order Days", "Calc"]
    db, cl, lk, ex, od, ac, wp, dy, ca = (wb.add_worksheet(n) for n in names)
    for w, c in zip((db, cl, lk, ex, od, ac, wp), [T.NAVY, T.AMBER, T.BLUE, T.BLUE, T.GREY, T.GREY, T.GREY]):
        w.set_tab_color(c)
    for w in (db, cl, lk, ex, od, ac, wp, dy, ca):
        w.hide_gridlines(2)
        w.set_default_row(18)
    dy.hide(); ca.hide()
    DATE = "mmm d, yyyy"
    head = f(bold=True, font_color=T.WHITE, bg_color=T.NAVY, text_wrap=True, indent=1)
    headr = f(bold=True, font_color=T.WHITE, bg_color=T.NAVY, text_wrap=True, align="right", indent=1)

    def band(w, last_col, title, sub, formula=False):
        """Navy title band across the top of a sheet."""
        for r, h in enumerate((34, 22)):
            w.set_row(r, h, f(bg_color=T.NAVY))
        w.write_string(0, 1, title, f(bold=True, font_size=18, font_color=T.WHITE, bg_color=T.NAVY, valign="bottom"))
        (w.write_formula if formula else w.write_string)(1, 1, sub, f(font_size=11, font_color="#DCE9FA", bg_color=T.NAVY, valign="top"))
        w.set_row(2, 12)

    # ---------- Orders: the only sheet to paste into ----------
    tb = "tblOrders"
    A, D, V, C = (f"{tb}[{c}]" for c in ("Account", "Date", "Amount", "City"))
    n = len(orders)
    od.set_column("A:A", 54, f(indent=1)); od.set_column("B:B", 15, f(num_format=DATE, align="right")); od.set_column("C:C", 13, f(num_format=CENTS, align="right"))
    od.set_column("D:D", 20, f(indent=1)); od.set_column("E:F", 9, f(font_color=T.MUTED, align="center")); od.set_column("G:G", 17, f(font_color=T.MUTED, indent=1)); od.set_column("H:H", 3); od.set_column("I:I", 52)
    for i, r in enumerate(orders.itertuples(index=False), 1):
        od.write_string(i, 0, r[0], f(indent=1)); od.write_datetime(i, 1, pd.Timestamp(r[1]).to_pydatetime(), f(num_format=DATE, align="right"))
        od.write_number(i, 2, round(float(r[2]), 2), f(num_format=CENTS, align="right")); od.write_string(i, 3, r[3], f(indent=1))
    grey = f(font_color=T.MUTED, bg_color=T.PAGE, align="center")
    ghead = f(bold=True, font_color=T.WHITE, bg_color=T.MUTED, align="center")
    od.add_table(0, 0, n, 6, {"name": tb, "style": "Table Style Light 1", "banded_rows": False, "autofilter": False, "columns": [
        {"header": "Account", "header_format": head}, {"header": "Date", "header_format": headr}, {"header": "Amount", "header_format": headr}, {"header": "City", "header_format": head},
        {"header": "Year", "header_format": ghead, "format": grey, "formula": '=IF(ISNUMBER([@Date]),YEAR([@Date]),"")'},
        {"header": "Month", "header_format": ghead, "format": grey, "formula": '=IF(ISNUMBER([@Date]),TEXT([@Date],"mmm"),"")'},
        {"header": "Status", "header_format": ghead, "format": grey, "formula": f'=XLOOKUP([@Account],Accounts!$A$2:$A${ACCTS + 1},Accounts!$J$2:$J${ACCTS + 1},"")'}]})
    od.set_row(0, 24); od.freeze_panes(1, 1)
    tip = f(text_wrap=True, valign="top", bg_color="#FFF8E1", border=1, border_color="#F0D48A", indent=1)
    od.merge_range("I2:I8", "", tip)
    od.write_rich_string("I2", f(bold=True), "Use your own orders\n", f(), "1. Paste your orders over columns A to D.\n2. Delete any example rows left below.\n3. Data > Refresh All updates the Explore sheet.\nThe grey columns fill in by themselves. Limit: 20,000 rows.", tip)

    # ---------- Order Days: one row per account and day, sorted ----------
    dy.write_row(0, 0, ["Account", "Date", "Days since previous"], head)
    dy.set_column("A:A", 52); dy.set_column("B:C", 14, f(num_format=DATE))
    ok = f"({A}<>\"\")*ISNUMBER({D})*IF(ISNUMBER({V}),{V}>0,FALSE)"
    dy.write_dynamic_array_formula("A2", f'=IFERROR(SORT(UNIQUE(FILTER(CHOOSE({{1,2}},{A},IF(ISNUMBER({D}),INT({D}),0)),{ok})),{{1,2}}),"")', f())
    for i in range(2, ROWS + 2):
        dy.write_formula(i - 1, 2, f'=IF(A{i}="","",IF(A{i}=A{i - 1},B{i}-B{i - 1},""))', f(num_format="0"))

    # ---------- Accounts: one row per account ----------
    cols = ["Account", "Last order", "Orders", "Days between orders", "Usual pace", "Weeks silent", "Yearly sales", "Chance of return", "Warning point (weeks)", "Status", "Last row", "City", "Weeks left", "Sales, last 12 months"]
    text_cols = {0, 4, 9, 11}
    for c, x in enumerate(cols):
        ac.write(0, c, x, f(bold=True, font_color=T.WHITE, bg_color=T.NAVY, text_wrap=True, indent=1, valign="top", align="left" if c in text_cols else "right"))
    ac.set_row(0, 52)  # room for the filter buttons below the text; ac.freeze_panes(1, 1); ac.autofilter(0, 0, ACCTS, len(cols) - 1)
    ac.set_column("A:A", 54); ac.set_column("B:D", 13); ac.set_column("E:E", 18); ac.set_column("F:I", 13); ac.set_column("J:J", 17); ac.set_column("K:K", 9, None, {"hidden": True}); ac.set_column("L:L", 20); ac.set_column("M:N", 14)
    DA, DG = f"'Order Days'!$A$2:$A${ROWS + 1}", f"'Order Days'!$C$2:$C${ROWS + 1}"
    ac.write_dynamic_array_formula("A2", f'=IFERROR(UNIQUE(FILTER({DA},{DA}<>"")),"")', f(indent=1))
    PG, PW, CH, CW = "'Warning Points'!$B$6:$B$12", "'Warning Points'!$C$6:$C$12", "'Warning Points'!$P$5:$V$5", f"'Warning Points'!$P$6:$V${6 + R.MAX_WEEK}"
    r_ = lambda nf: f(num_format=nf, align="right", indent=1)
    t_ = f(indent=1)
    for i in range(2, ACCTS + 2):
        e = lambda x: f'=IF($A{i}="","",{x})'
        w = lambda c, x, fm: ac.write_formula(i - 1, c, e(x), fm)
        if i > 2:
            ac.write_blank(i - 1, 0, None, t_)
        w(10, f"XMATCH($A{i},{DA},0,-1)", r_("0"))
        w(1, f"INDEX('Order Days'!$B$2:$B${ROWS + 1},$K{i})", r_(DATE))
        w(2, f"$K{i}-MATCH($A{i},{DA},0)+1", r_("0"))
        w(3, f'IF($C{i}<{R.MIN_ORDERS},"",MEDIAN(INDEX({DG},$K{i}-MIN({R.GAPS_USED - 1},$C{i}-2)):INDEX({DG},$K{i})))', r_("0"))
        w(4, f'IF($C{i}=1,"1 order",IF($C{i}<{R.MIN_ORDERS},"2-3 orders",IF($D{i}<=10,"Weekly",IF($D{i}<=18,"Every 2 weeks",IF($D{i}<=32,"Monthly",IF($D{i}<=60,"Every 1-2 months","Slower"))))))', t_)
        w(5, f"INT((AsOf-$B{i})/7)", r_("0"))
        w(6, f'SUMIFS({V},{A},$A{i},{D},">="&($B{i}-364),{V},">0")', r_(MONEY))
        w(7, f"INDEX({CW},MIN($F{i},{R.MAX_WEEK})+1,MATCH($E{i},{CH},0))", r_("0%"))
        w(8, f'IF($C{i}=1,"",XLOOKUP($E{i},{PG},{PW}))', r_("0"))
        lim = f"IF($C{i}<{R.MIN_ORDERS},{R.MIN_SILENT_DAYS},MAX({R.MIN_SILENT_DAYS},{R.OVERDUE_MULTIPLE}*$D{i}))"
        sil = f"(AsOf-$B{i})"
        w(9, f'IF($C{i}=1,IF({sil}>{R.MIN_SILENT_DAYS},"One-time buyer","Active"),IF($F{i}>=$I{i},"Lapsed",IF({sil}>MIN({lim},$I{i}*7),"Overdue","Active")))', t_)
        w(11, f'XLOOKUP($A{i},{A},{C},"")&""', t_)
        w(12, f'IF($C{i}=1,"",MAX(0,$I{i}-$F{i}))', r_("0"))
        w(13, f'SUMIFS({V},{A},$A{i},{D},">="&EOMONTH(AsOf,-12)+1,{D},"<"&EOMONTH(AsOf,0)+1)', r_(MONEY))
    aset = {c: f"Accounts!${c}$2:${c}${ACCTS + 1}" for c in "ABCDEFGHIJLMN"}

    def pills(w, rng, first):
        for s, (bg, fg) in T.PILL.items():
            w.conditional_format(rng, {"type": "formula", "criteria": f'={first}="{s}"', "format": wb.add_format({"bg_color": bg, "font_color": fg, "bold": True})})
    ac.conditional_format(1, 0, ACCTS, 13, {"type": "formula", "criteria": '=$A2<>""', "format": wb.add_format({"bottom": 1, "bottom_color": T.HAIR})})
    pills(ac, f"J2:J{ACCTS + 1}", "$J2")

    # ---------- Warning Points: values learned from the Iowa data ----------
    band(wp, 21, "When silence becomes a warning", "Learned from 52 spirits brands in Iowa, 2023 to 2026. Type over the yellow cells to use your own.")
    wp.set_column("A:A", 2); wp.set_column("B:B", 20); wp.set_column("C:C", 15); wp.set_column("D:D", 3); wp.set_column("E:M", 10); wp.set_column("N:N", 3); wp.set_column("O:V", 11)
    wp.set_row(4, 36)
    wp.write("B5", "Usual pace", head); wp.write("C5", "Warning point (weeks)", headr)
    line = dict(bottom=1, bottom_color=T.HAIR)
    for i, g in enumerate(R.GROUPS):
        wp.write(5 + i, 1, g, f(indent=1, **line))
        wp.write(5 + i, 2, "none" if pd.isna(cuts[g]) else int(cuts[g]), f(bg_color="#FFF8E1", align="right", indent=1, bold=True, **line))
        wp.set_row(5 + i, 22)
    wp.write("O5", "Weeks silent", headr)
    for c, g in enumerate(R.GROUPS):
        wp.write(4, 15 + c, g, headr)
    t = table.pivot(index="week", columns="group", values="chance")[R.GROUPS].ffill()
    for k, row in t.iterrows():
        wp.write(5 + k, 14, k, r_("0"))
        for c, v in enumerate(row):
            wp.write(5 + k, 15 + c, v, r_("0%"))
    wp.write("O4", "Chance of an order in the next 26 weeks", f(bold=True, font_size=12))
    wp.write("B4", "Warning points", f(bold=True, font_size=12)); wp.set_row(3, 24)
    wp.write("B18", "What each status means", f(bold=True, font_size=12)); wp.set_row(17, 24)
    guide = {"Active": "Ordering at its usual pace.", "Overdue": "Silent for more than twice its usual pace and at least four weeks. Call now.",
             "Lapsed": "Silent past its warning point. A return within 26 weeks is less likely than not.", "One-time buyer": "Ordered once, more than four weeks ago."}
    for i, (s, x) in enumerate(guide.items()):
        bg, fg = T.PILL[s]
        wp.set_row(18 + i, 22); wp.write(18 + i, 1, s, f(bold=True, bg_color=bg, font_color=fg, indent=1)); wp.write(18 + i, 2, x, f(indent=1))

    # ---------- chart helpers ----------
    ax = lambda **k: {"num_font": {"name": T.FONT, "size": 9, "color": T.MUTED}, "line": {"color": T.HAIR}, "major_tick_mark": "none", "minor_tick_mark": "none", **k}
    grid = {"visible": True, "line": {"color": T.HAIR, "width": 0.75}}

    def finish(ch, title, w, h, legend=False):
        ch.set_title({"name": title, "name_font": {"name": T.FONT, "size": 12, "bold": True, "color": T.INK}, "overlay": False, "layout": {"x": 0.018, "y": 0.035}})
        ch.set_legend({"position": "top", "font": {"name": T.FONT, "size": 9, "color": T.MUTED}} if legend else {"none": True})
        ch.set_chartarea({"border": {"none": True}, "fill": {"color": T.WHITE}}); ch.set_plotarea({"fill": {"none": True}})
        ch.set_size({"width": w, "height": h})

    # ---------- Calc: numbers behind the charts ----------
    ca.set_column("A:P", 16)
    ca.write_row(0, 0, ["Month start", "Label", "Last 12 months", "Year before"])
    for i in range(12):
        r = i + 2
        ca.write_formula(i + 1, 0, f"=EOMONTH(AsOf,{i - 12})+1", f(num_format=DATE))
        ca.write_formula(i + 1, 1, f'=TEXT(A{r},"mmm")')
        ca.write_formula(i + 1, 2, f'=SUMIFS({V},{D},">="&A{r},{D},"<"&EOMONTH(A{r},0)+1)')
        ca.write_formula(i + 1, 3, f'=SUMIFS({V},{D},">="&EDATE(A{r},-12),{D},"<"&EOMONTH(A{r},-12)+1)')
    ca.write_row(0, 5, ["Status", "Yearly sales", "Accounts"])
    for i, s in enumerate(STATUSES):
        ca.write(i + 1, 5, s); ca.write_formula(i + 1, 6, f"=SUMIFS({aset['G']},{aset['J']},F{i + 2})"); ca.write_formula(i + 1, 7, f"=COUNTIF({aset['J']},F{i + 2})")
    ca.write_row(0, 9, ["City", "Sales", "All cities", "Sales"])
    LC = "$L$2:$L$1001"
    ca.write_dynamic_array_formula("L2", f'=IFERROR(UNIQUE(FILTER({C},{C}<>"")),"Not given")')
    for r in range(2, 1002):
        ca.write_formula(r - 1, 12, f'=IF(L{r}="","",SUMIFS({V},{C},L{r},{D},">="&EOMONTH(AsOf,-12)+1,{D},"<"&EOMONTH(AsOf,0)+1))')
    for i in range(8):
        ca.write_dynamic_array_formula(i + 1, 9, i + 1, 9, f'=IFERROR(INDEX(SORTBY({LC},IF(ISNUMBER($M$2:$M$1001),$M$2:$M$1001,-1E9),-1),{i + 1})&"","")')
        ca.write_formula(i + 1, 10, f'=IF(J{i + 2}="","",XLOOKUP(J{i + 2},{LC},$M$2:$M$1001,0))')
    ca.write_row(0, 14, ["Month", "Account sales"])
    for i in range(24):
        ca.write_formula(i + 1, 14, f"=EOMONTH(AsOf,{i - 24})+1", f(num_format="mmm yy"))
        ca.write_formula(i + 1, 15, f"=SUMIFS({V},{A},Pick,{D},\">=\"&O{i + 2},{D},\"<\"&EOMONTH(O{i + 2},0)+1)")

    # ---------- shared page grid: five cards ----------
    CARDS = [(1, 2), (4, 5), (7, 8), (10, 11), (13, 14)]

    def grid_page(w, rows):
        w.set_column(0, 0, 2.5, f(bg_color=T.PAGE)); w.set_column(15, 15, 2.5, f(bg_color=T.PAGE)); w.set_column(16, 40, 9, f(bg_color=T.PAGE))
        for a, b in CARDS:
            w.set_column(a, b, 14.5, f(bg_color=T.PAGE))
        for c in (3, 6, 9, 12):
            w.set_column(c, c, 1.7, f(bg_color=T.PAGE))
        w.set_row(2, 12)
        w.hide_row_col_headers(); w.set_landscape(); w.set_paper(1); w.fit_to_pages(1, 1); w.print_area(0, 0, rows, 15); w.center_horizontally(); w.set_margins(.3, .3, .3, .3)

    def card(w, k, label, value, nf, sub, accent, subnf="General", link=None, size=22):
        a, b = CARDS[k]
        w.merge_range(3, a, 3, b, label, f(bg_color=T.WHITE, font_color=T.MUTED, top=5, top_color=accent, indent=1, valign="bottom"))
        w.merge_range(4, a, 4, b, "", f(bg_color=T.WHITE, bold=True, font_size=size, num_format=nf, align="left", indent=1))
        w.write_formula(4, a, value, f(bg_color=T.WHITE, bold=True, font_size=size, num_format=nf, align="left", indent=1))
        sf = f(bg_color=T.WHITE, font_color=T.MUTED, num_format=subnf, align="left", indent=1, valign="top")
        w.merge_range(5, a, 5, b, "", sf)
        w.write_formula(5, a, sub, sf)

    def card_rows(w):
        w.set_row(3, 26); w.set_row(4, 36); w.set_row(5, 26); w.set_row(6, 12)

    # ---------- Dashboard ----------
    grid_page(db, 34)
    band(db, 15, f"{name}: account health", '=IF(Calc!$H$3=0,"No accounts are overdue.",TEXT(Calc!$H$3,"#,##0")&IF(Calc!$H$3=1," account is"," accounts are")&" overdue. Together they bought "&TEXT(Calc!$G$3,"'+TMONEY+'")&" in the year up to their last order.")', True)
    db.write("N1", "As of", f(font_color="#DCE9FA", bg_color=T.NAVY, align="right", indent=1))
    db.write_formula("O1", f"=INT(MAX({D}))", f(num_format=DATE, bold=True, bg_color="#FFF8E1", align="center"))
    db.write_comment("O1", "Type a date to see the accounts as of that day.", {"font_name": T.FONT, "font_size": 9, "x_scale": 1.3, "y_scale": .5})
    wb.define_name("AsOf", "=Dashboard!$O$1")
    card_rows(db)
    N12 = aset["N"]
    pos = f"FILTER({N12},ISNUMBER({N12})*IF(ISNUMBER({N12}),{N12}>0,FALSE),0)"
    top_n = f"ROUNDUP(COUNTIF({N12},\">0\")*0.1,0)"
    card(db, 0, "Sales, last 12 months", "=SUM(Calc!$C$2:$C$13)", MONEY, f'=IF(MIN({D})>=EDATE(Calc!$A$2,-11),"No full year before",IFERROR(ROUND(SUM(Calc!$C$2:$C$13)/SUM(Calc!$D$2:$D$13)-1,2),""))', T.BLUE, '▲ 0% "vs year before";▼ 0% "vs year before";"Same as year before"')
    card(db, 1, "Active accounts", "=Calc!$H$2", "#,##0", '=TEXT(IFERROR(Calc!$H$2/SUM(Calc!$H$2:$H$5),0),"0%")&" of all accounts"', T.GREEN)
    card(db, 2, "Overdue accounts", "=Calc!$H$3", "#,##0", '=TEXT(IFERROR(Calc!$H$3/SUM(Calc!$H$2:$H$5),0),"0%")&" of all accounts"', T.AMBER)
    card(db, 3, "Overdue yearly sales", "=Calc!$G$3", MONEY, '=TEXT(IFERROR(Calc!$G$3/Calc!$H$3,0),"'+TMONEY+'")&" per account"', T.AMBER)
    card(db, 4, "Sales from top 10% of accounts", "=0", "0%", f'="Top "&{top_n}&" accounts"', T.NAVY)
    db.write_dynamic_array_formula(4, 13, 4, 13, f"=IFERROR(SUM(LARGE({pos},SEQUENCE({top_n})))/SUM({pos}),0)", f(bg_color=T.WHITE, bold=True, font_size=22, num_format="0%", align="left", indent=1))
    db.conditional_format("B6", {"type": "formula", "criteria": "=AND(ISNUMBER($B$6),$B$6>0)", "format": wb.add_format({"font_color": "#006C10", "bold": True})})
    db.conditional_format("B6", {"type": "formula", "criteria": "=AND(ISNUMBER($B$6),$B$6<0)", "format": wb.add_format({"font_color": "#A32021", "bold": True})})
    WL, WR, HC = 676, 445, 288  # exact cell sizes, so charts end on the grid
    ch = wb.add_chart({"type": "line"})
    ch.add_series({"name": "Year before", "categories": "=Calc!$B$2:$B$13", "values": "=Calc!$D$2:$D$13", "line": {"color": T.GREY, "width": 1.75}})
    ch.add_series({"name": "Last 12 months", "categories": "=Calc!$B$2:$B$13", "values": "=Calc!$C$2:$C$13", "line": {"color": T.BLUE, "width": 2.75}, "marker": {"type": "circle", "size": 6, "fill": {"color": T.BLUE}, "border": {"color": T.WHITE}}})
    ch.set_x_axis(ax()); ch.set_y_axis(ax(num_format=MONEY, major_gridlines=grid, min=0) | {"line": {"none": True}})
    finish(ch, "Monthly sales", WL, HC, True)
    db.insert_chart("B8", ch, {"object_position": 1, "description": "Monthly sales for the last 12 months against the year before"})
    ch = wb.add_chart({"type": "bar"})
    lab = {"value": True, "num_format": MONEY, "font": {"name": T.FONT, "size": 10, "bold": True, "color": T.INK}}
    ch.add_series({"categories": "=Calc!$F$2:$F$5", "values": "=Calc!$G$2:$G$5", "gap": 60, "points": [{"fill": {"color": T.STATUS[s]}} for s in STATUSES], "data_labels": lab})
    catx = ax(reverse=True) | {"line": {"none": True}, "num_font": {"name": T.FONT, "size": 10, "color": T.INK}}
    ch.set_y_axis(catx); ch.set_x_axis({"visible": False, "major_gridlines": {"visible": False}, "min": 0})
    finish(ch, "Yearly sales by account status", WR, HC)
    ch.set_plotarea({"layout": {"x": .25, "y": .17, "width": .57, "height": .76}})
    db.insert_chart("K8", ch, {"object_position": 1, "description": "Yearly sales by account status"})
    for r in range(7, 23):
        db.set_row(r, 13.5)
    db.set_row(23, 12)
    # call-first table
    white = dict(bg_color=T.WHITE)
    db.set_row(24, 28); db.set_row(25, 24)
    for c in range(1, 9):
        db.write_blank(24, c, None, f(**white)); db.write_blank(25, c, None, f(bg_color=T.WHITE, bottom=1, bottom_color=T.GREY))
    db.write("B25", "Call these first", f(bold=True, font_size=12, indent=1, **white))
    db.write_url("I25", "internal:'Call List'!A1", f(font_color=T.BLUE, underline=1, align="right", indent=1, **white), "Full list")
    hh = dict(bg_color=T.WHITE, font_color=T.MUTED, bottom=1, bottom_color=T.GREY, indent=1)
    db.write("B26", "Account", f(**hh))
    for c, x in ((5, "Weeks silent"), (7, "Yearly sales"), (8, "Chance of return")):
        db.write(25, c, x, f(align="right", font_size=9, **hh))
    for i in range(8):
        r = 26 + i
        db.set_row(r, 24)
        k = dict(bg_color=T.WHITE, bottom=1, bottom_color=T.HAIR, indent=1)
        g = lambda col: f"=IF('Call List'!$C${FIRST + i}=\"\",\"\",'Call List'!${col}${FIRST + i})"
        db.merge_range(r, 1, r, 4, "", f(bold=(i < 3), **k)); db.write_formula(r, 1, g("C"), f(bold=(i < 3), **k))
        db.write_formula(r, 5, g("G"), f(align="right", num_format="0", **k)); db.write_blank(r, 6, None, f(**k))
        db.write_formula(r, 7, g("I"), f(align="right", num_format=MONEY, bold=True, **k)); db.write_formula(r, 8, g("J"), f(align="right", num_format="0%", **k))
    ch = wb.add_chart({"type": "bar"})
    ch.add_series({"categories": "=Calc!$J$2:$J$9", "values": "=Calc!$K$2:$K$9", "gap": 45, "fill": {"color": T.BLUE}, "data_labels": lab})
    ch.set_y_axis(catx); ch.set_x_axis({"visible": False, "major_gridlines": {"visible": False}, "min": 0})
    finish(ch, "Top cities, last 12 months", WR, 325)
    ch.set_plotarea({"layout": {"x": .25, "y": .15, "width": .57, "height": .8}})
    db.insert_chart("K25", ch, {"object_position": 1, "description": "Top cities by sales in the last 12 months"})

    # ---------- Call List ----------
    band(cl, 9, "Who to call first", f'=IF(COUNTA(Orders!$A:$A)-1>ROWS({A}),"Some pasted rows are outside the Orders table and are ignored.",IF(ROWS({A})>{ROWS},"Too many rows: the limit is 20,000.",IF(COUNTA({A})>SUMPRODUCT(ISNUMBER({D})*ISNUMBER({V})*({A}<>"")),"Some rows lack a valid date or amount and are ignored.","Overdue accounts as of "&TEXT(AsOf,"mmmm d, yyyy")&", largest first"&IF(Calc!$H$3>{SHOW}," (top {SHOW} of "&Calc!$H$3&")",""))))', True)
    for c, wd in enumerate((2.5, 6, 54, 20, 15, 18, 11, 13, 15, 13, 2.5)):
        cl.set_column(c, c, wd)
    cl.set_row(3, 36)
    for c, (x, right) in enumerate([("#", 1), ("Account", 0), ("City", 0), ("Last order", 1), ("Usual pace", 0), ("Weeks silent", 1), ("Weeks until lapsed", 1), ("Yearly sales", 1), ("Chance of return", 1)], 1):
        cl.write(3, c, x, headr if right else head)
    fm = [r_("0"), f(indent=1, bold=True), t_, r_(DATE), t_, r_("0"), r_("0"), r_(MONEY), r_("0%")]
    src = f"Accounts!$A$2:$N${ACCTS + 1}"
    for r in range(FIRST - 1, FIRST - 1 + SHOW):
        cl.set_row(r, 22)
        cl.write_formula(r, 1, f'=IF(OR(Calc!$H$3=0,$C{r + 1}=""),"",{r - FIRST + 2})', f(num_format="0", align="right", indent=1, font_color=T.MUTED))
        for c in range(2, 10):
            cl.write_blank(r, c, None, fm[c - 1])
    cl.write_dynamic_array_formula(FIRST - 1, 2, FIRST - 1, 2, f'=IF(Calc!$H$3=0,"No overdue accounts",INDEX(SORT(FILTER({src},{aset["J"]}="Overdue"),7,-1),SEQUENCE(MIN({SHOW},Calc!$H$3)),{{1,12,2,5,6,13,7,8}}))', fm[1])
    a, b = FIRST, FIRST + SHOW - 1
    cl.conditional_format(f"B{a}:J{b}", {"type": "formula", "criteria": f'=$C{a}<>""', "format": wb.add_format({"bottom": 1, "bottom_color": T.HAIR})})
    cl.conditional_format(f"I{a}:I{b}", {"type": "data_bar", "bar_color": T.PALEBLUE, "bar_solid": True, "bar_border_color": T.PALEBLUE, "min_type": "num", "min_value": 0})
    cl.conditional_format(f"H{a}:H{b}", {"type": "formula", "criteria": f"=AND(ISNUMBER($H{a}),$H{a}<=4)", "format": wb.add_format({"bg_color": T.PILL["Lapsed"][0], "font_color": T.PILL["Lapsed"][1], "bold": True})})
    cl.conditional_format(f"H{a}:H{b}", {"type": "formula", "criteria": f"=AND(ISNUMBER($H{a}),$H{a}<=8)", "format": wb.add_format({"bg_color": T.PILL["Overdue"][0], "font_color": T.PILL["Overdue"][1], "bold": True})})
    cl.freeze_panes(FIRST - 1, 3); cl.set_landscape(); cl.fit_to_pages(1, 0); cl.repeat_rows(3); cl.hide_row_col_headers()

    # ---------- Account Lookup ----------
    grid_page(lk, 26)
    band(lk, 15, "Account lookup", "Pick an account in the yellow cell.")
    wb.define_name("AccountList", f"=Accounts!$A$2:INDEX({aset['A']},MAX(1,COUNTIF({aset['A']},\"?*\")))")
    pf = f(bold=True, font_size=12, bg_color="#FFF8E1", indent=1)
    lk.merge_range("H1:O1", "", pf); lk.write_formula("H1", f"='Call List'!$C${FIRST}", pf)
    wb.define_name("Pick", "='Account Lookup'!$H$1")
    lk.data_validation("H1", {"validate": "list", "source": "=AccountList", "error_message": "Pick an account from the list."})
    X = lambda c, miss='""': f"XLOOKUP(Pick,{aset['A']},{aset[c]},{miss})"
    card_rows(lk)
    card(lk, 0, "Status", "=" + X("J", '"Not found"'), "General", "=" + X("L"), T.NAVY, size=18)
    card(lk, 1, "Yearly sales", "=" + X("G"), MONEY, f'=IFERROR("Rank "&XMATCH({X("G")},SORT(FILTER({aset["G"]},ISNUMBER({aset["G"]})),,-1),0)&" of "&COUNT({aset["G"]}),"")', T.BLUE)
    card(lk, 2, "Weeks silent", "=" + X("F"), "0", f'=IF(ISNUMBER({X("I")}),"Warning point: "&{X("I")}&" weeks","No warning point")', T.AMBER)
    card(lk, 3, "Chance of return", "=" + X("H"), "0%", '="In the next 26 weeks"', T.GREEN)
    card(lk, 4, "Next order expected", f'=IF(ISNUMBER({X("D")}),{X("B")}+{X("D")},"No pace yet")', DATE, f'=IF(ISNUMBER($N$5),IF($N$5<AsOf,ROUND(AsOf-$N$5,0)&" days late","In "&ROUND($N$5-AsOf,0)&" days"),"Needs {R.MIN_ORDERS} orders")', T.NAVY, size=18)
    lk.write_dynamic_array_formula(5, 4, 5, 4, f'=IFERROR("Rank "&XMATCH({X("G")},SORT(FILTER({aset["G"]},ISNUMBER({aset["G"]})),,-1),0)&" of "&COUNT({aset["G"]}),"")', f(bg_color=T.WHITE, font_color=T.MUTED, align="left", indent=1, valign="top"))
    pills(lk, "B5:C5", "$B$5")

    def panel(r, title):
        lk.set_row(r, 28)
        for c in range(1, 6):
            lk.write_blank(r, c, None, f(bg_color=T.WHITE, bottom=1, bottom_color=T.GREY))
        lk.write(r, 1, title, f(bold=True, font_size=12, bg_color=T.WHITE, bottom=1, bottom_color=T.GREY, indent=1))

    def row(r, label, formula, nf, label_formula=False):
        k = dict(bg_color=T.WHITE, bottom=1, bottom_color=T.HAIR, indent=1)
        lk.set_row(r, 22)
        lk.merge_range(r, 1, r, 2, "", f(font_color=T.MUTED, **k)); lk.write_blank(r, 3, None, f(**k))
        lk.merge_range(r, 4, r, 5, "", f(align="right", bold=True, num_format=nf, **k))
        fl = f(font_color=T.MUTED, num_format=DATE, align="left", **k)
        lk.write_formula(r, 1, label, fl) if label_formula else lk.write_string(r, 1, label, fl)
        lk.write_formula(r, 4, formula, f(align="right", bold=True, num_format=nf, **k))
    panel(7, "Profile")
    for i, (l, x, nf) in enumerate([("Last order", X("B"), DATE), ("Orders placed", X("C"), "0"), ("Usual pace", X("E"), "General"), ("Days between orders", f'IF({X("D")}="","-",{X("D")})', "0"),
                                    ("Sales, last 12 months", X("N"), MONEY), ("Sales, all time", f"SUMIFS({V},{A},Pick)", MONEY)]):
        row(8 + i, l, "=" + x, nf)
    lk.set_row(14, 12)
    panel(15, "Latest orders")
    for i in range(10):
        q = f"INDEX(SORT(FILTER('Order Days'!$A$2:$B${ROWS + 1},{DA}=Pick),2,-1),{i + 1},2)"
        row(16 + i, f'=IFERROR({q},"")', f'=IF($B{17 + i}="","",SUMIFS({V},{A},Pick,{D},">="&$B{17 + i},{D},"<"&$B{17 + i}+1))', CENTS, True)
        lk.write_dynamic_array_formula(16 + i, 1, 16 + i, 1, f'=IFERROR({q},"")', f(font_color=T.MUTED, num_format=DATE, align="left", bg_color=T.WHITE, bottom=1, bottom_color=T.HAIR, indent=1))
    ch = wb.add_chart({"type": "column"})
    ch.add_series({"categories": "=Calc!$O$2:$O$25", "values": "=Calc!$P$2:$P$25", "fill": {"color": T.BLUE}, "gap": 40})
    ch.set_x_axis(ax(num_format="mmm yy", text_axis=True, interval_unit=3)); ch.set_y_axis(ax(num_format=MONEY, major_gridlines=grid, min=0) | {"line": {"none": True}})
    finish(ch, "Monthly sales, last 24 months", WL, 554)
    ch.set_plotarea({"layout": {"x": .085, "y": .12, "width": .88, "height": .78}})
    lk.insert_chart("H8", ch, {"object_position": 1, "description": "Monthly sales of the chosen account"})

    # ---------- Warning Points chart ----------
    ch = wb.add_chart({"type": "line"})
    for g, c in (("Weekly", T.BLUE), ("Monthly", "#F47230"), ("Slower", "#00B894")):
        k = 15 + R.GROUPS.index(g)
        ch.add_series({"name": g, "categories": ["Warning Points", 5, 14, 45, 14], "values": ["Warning Points", 5, k, 45, k], "line": {"color": c, "width": 2.5}})
    ca.write(0, 17, "Even chance")
    for i in range(41):
        ca.write(i + 1, 17, .5)
    ch.add_series({"name": "Even chance", "categories": ["Warning Points", 5, 14, 45, 14], "values": ["Calc", 1, 17, 41, 17], "line": {"color": T.MUTED, "width": 1.25}})
    ch.set_x_axis(ax(interval_unit=5, name="Weeks silent", name_font={"name": T.FONT, "size": 9, "bold": False, "color": T.MUTED})); ch.set_y_axis(ax(num_format="0%", major_gridlines=grid, min=0, max=1) | {"line": {"none": True}})
    finish(ch, "Chance of an order in the next 26 weeks", 665, 400, True)
    wp.insert_chart("E4", ch, {"object_position": 1, "description": "Chance of return falls with each week of silence"})
    wp.write("B24", "The warning points were set on data to May 2025. The curves use all the data, so they can cross 50% a few weeks earlier.", f(font_color=T.MUTED, font_size=9, indent=1))
    wp.freeze_panes(2, 0); wp.set_landscape(); wp.fit_to_pages(1, 0); wp.print_area("A1:N24")

    # ---------- Explore: filled in by Excel ----------
    band(ex, 20, "Explore sales", "Click a year, status or city to filter every table and chart.")
    for c, wd in {0: 2.5, 1: 30, **{k: 13 for k in range(2, 7)}, 7: 3, 8: 54, 9: 14, 10: 12, 11: 14, 12: 2.5}.items():
        ex.set_column(c, c, wd)
    for k in range(3, 12):
        ex.set_row(k, 13)
    ex.hide_row_col_headers(); ex.set_landscape(); ex.fit_to_pages(1, 1)
    db.activate()
    wb.close()


def rgb(h):
    return int(h[5:7] + h[3:5] + h[1:3], 16)


def patient(fn, tries=60):
    """Excel refuses calls while it is busy; wait and try again."""
    import pywintypes
    for _ in range(tries):
        try:
            return fn()
        except (pywintypes.com_error, AttributeError) as e:  # a busy Excel also hides its methods
            if getattr(e, "hresult", -2147418111) not in (-2147418111, -2147417846):
                raise
            time.sleep(1)
    raise RuntimeError("Excel stayed busy")


def add_pivots(src: Path, out: Path) -> None:
    import win32com.client
    x = win32com.client.DispatchEx("Excel.Application")
    try:
        patient(lambda: setattr(x, "DisplayAlerts", False))
        wb = patient(lambda: x.Workbooks.Open(str(src)))
        patient(lambda: x.CalculateFull())
        while patient(lambda: x.CalculationState) != 0:
            time.sleep(.3)
        for i, h in {5: T.BLUE, 6: "#F47230", 7: "#00B894", 8: "#F2A600", 9: "#6A4CE2", 10: T.NAVY}.items():
            wb.Theme.ThemeColorScheme.Colors(i).RGB = rgb(h)
        ws = wb.Worksheets("Explore")
        pc = wb.PivotCaches().Create(1, "tblOrders")
        pc.RefreshOnFileOpen = True

        def pivot(cell, name, row, values, col=None, top=None):
            p = pc.CreatePivotTable(ws.Range(cell), name)
            p.ManualUpdate = True
            p.HasAutoFormat = False
            p.RowAxisLayout(1)
            p.PivotFields(row).Orientation = 1
            if col:
                p.PivotFields(col).Orientation = 2
            for fld, cap, fn, nf in values:
                d = p.AddDataField(p.PivotFields(fld), cap, fn)
                d.NumberFormat = nf
            if top:
                p.PivotFields(row).AutoSort(2, values[0][1])
                p.PivotFields(row).PivotFilters.Add2(1, p.DataFields(1), top)
            p.TableStyle2 = "PivotStyleLight16"
            p.GrandTotalName = "Top 10 total" if top else "Total"
            p.DisplayNullString, p.NullString = True, ""
            p.ShowDrillIndicators = False
            p.DisplayFieldCaptions = True
            p.ManualUpdate = False
            p.TableRange1.Font.Name = T.FONT
            p.TableRange1.Font.Size = 10
            p.TableRange1.RowHeight = 20
            return p
        SUM, COUNT, AVG, M = -4157, -4112, -4106, MONEY
        p1 = pivot("B14", "SalesByMonth", "Month", [("Amount", "Sales ", SUM, M)], col="Year")
        p1.CompactLayoutColumnHeader = "Year"
        ws.Range("G15").HorizontalAlignment = -4152
        p2 = pivot("B34", "TopCities", "City", [("Amount", "Sales", SUM, M), ("Date", "Orders", COUNT, "#,##0"), ("Amount", "Average order", AVG, M)], top=10)
        p3 = pivot("I34", "TopAccounts", "Account", [("Amount", "Sales", SUM, M), ("Date", "Orders", COUNT, "#,##0"), ("Amount", "Average order", AVG, M)], top=10)
        for cell, t in (("B13", "Sales by month and year"), ("B33", "Top 10 cities"), ("I33", "Top 10 accounts")):
            r = ws.Range(cell)
            r.Value, r.Font.Name, r.Font.Size, r.Font.Bold = t, T.FONT, 12, True
            r.RowHeight = 26
        for p in (p2, p3):
            for c in range(2, 5):
                p.TableRange1.Cells(1, c).HorizontalAlignment = -4152
        # slicers: one per field, wired to all three tables
        top = ws.Range("B4").Top
        left = ws.Range("B4").Left
        right = ws.Range("L4").Left + ws.Range("L4").Width
        gap = 12
        plan = [("Year", 2, 1.0, 30), ("Status", 2, 1.5, 30), ("City", 6, 3.0, 23)]
        unit = (right - left - 2 * gap) / sum(q[2] for q in plan)
        for fld, ncol, share, tall in plan:
            sc = wb.SlicerCaches.Add2(p1, fld)
            s = sc.Slicers.Add(ws)
            s.Name, s.Caption, s.NumberOfColumns = f"sl{fld}", fld, ncol
            s.Top, s.Left, s.Width, s.Height = top, left, unit * share, 104
            s.Style = "SlicerStyleLight1"
            s.RowHeight = tall
            sc.PivotTables.AddPivotTable(p2)
            sc.PivotTables.AddPivotTable(p3)
            left += unit * share + gap
        # chart on the first table
        a, b = ws.Range("I13"), ws.Range("L30")
        sh = ws.Shapes.AddChart2(-1, 51, a.Left, a.Top, b.Left + b.Width - a.Left, b.Top + b.Height - a.Top)
        sh.Name = "Sales by month chart"
        sh.AlternativeText = "Sales by month, one column per year"
        c = sh.Chart
        c.SetSourceData(p1.TableRange1)
        c.ChartType = 51
        c.ShowAllFieldButtons = False
        c.HasTitle = True
        c.ChartTitle.Text = "Each month, year over year"
        c.ChartArea.Font.Name = T.FONT
        c.ChartTitle.Font.Size, c.ChartTitle.Font.Bold, c.ChartTitle.Font.Color = 12, True, rgb(T.INK)
        c.ChartTitle.Left = 0
        c.ChartArea.Format.Line.Visible = False
        c.HasLegend = True
        c.Legend.Position = -4160
        c.ChartGroups(1).GapWidth, c.ChartGroups(1).Overlap = 60, -5
        for i, h in enumerate(["#B6D5F8", "#6AABF1", T.BLUE, T.NAVY][-c.SeriesCollection().Count:], 1):  # light = older
            c.SeriesCollection(i).Format.Fill.ForeColor.RGB = rgb(h)
        v = c.Axes(2)
        v.MajorGridlines.Format.Line.ForeColor.RGB = rgb(T.HAIR)
        v.TickLabels.NumberFormat = M.replace('"$"', "[$$-409]")
        v.Format.Line.Visible = False
        for w in wb.Worksheets:
            if w.Visible == -1:
                w.Activate()
                x.ActiveWindow.ScrollRow = x.ActiveWindow.ScrollColumn = 1
                w.Range("A1").Select()
        wb.Worksheets("Dashboard").Activate()
        patient(lambda: wb.SaveAs(str(out), 51))
        wb.Close(False)
    finally:
        patient(lambda: x.Quit())


def copy_without_path(src: Path, out: Path) -> None:
    """Copy the workbook without the folder path that Excel stores inside it."""
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as b:
        for i in a.infolist():
            data = a.read(i)
            if i.filename == "xl/workbook.xml":
                data = re.sub(rb"<mc:AlternateContent(?:(?!</mc:AlternateContent>).)*absPath.*?</mc:AlternateContent>", b"", data, flags=re.S)
            b.writestr(i, data)


def build(path: Path, orders: pd.DataFrame, name: str) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        a, b = Path(d) / "plain.xlsx", Path(d) / "final.xlsx"
        write_book(a, orders, name)
        add_pivots(a, b)
        copy_without_path(b, path)


if __name__ == "__main__":
    brand = sys.argv[1] if len(sys.argv) > 1 else EXAMPLE
    out = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "excel" / "reorder_call_list.xlsx"
    o = example_orders(brand)
    assert len(o) <= ROWS and o.account.nunique() <= ACCTS, "example too large"
    build(out, o, brand)
    print(brand, len(o), "orders,", o.account.nunique(), "accounts ->", out)
