"""Pick an Iowa brand, or upload your own orders, and see who to call first."""
import io
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import reorder as R  # noqa: E402
import style as T  # noqa: E402

P = ROOT / "data" / "processed"
st.set_page_config(page_title="Reorder call list", page_icon="📞", layout="wide")


@st.cache_data
def load():
    a = pd.read_parquet(P / "accounts.parquet")
    name, city = R.tidy_name(a.store_name), R.tidy_name(a.city)
    a["account"] = [n if not c or c.lower() in n.lower() else f"{n}, {c}" for n, c in zip(name, city)]
    same = a.duplicated(["brand", "account"], keep=False)  # stores that share a name get their number added
    a.loc[same, "account"] += " (" + a.store_id[same].astype(str) + ")"
    a["city"] = R.tidy_city(a.city)
    return a, pd.read_csv(P / "return_table.csv"), pd.read_csv(P / "warning_points.csv"), pd.read_csv(P / "brand_summary.csv")


@st.cache_data
def load_orders(brand: str):
    o = pd.read_parquet(P / "orders.parquet", filters=[("brand", "==", brand)])
    return o.rename(columns={"ordered_on": "date"}).assign(date=lambda d: pd.to_datetime(d.date))[["store_id", "date", "dollars"]]


def read_upload(raw: bytes) -> tuple[pd.DataFrame, int]:
    """Return clean rows and the number skipped. Raises ValueError with a message for the user."""
    try:
        d = pd.read_csv(io.BytesIO(raw), dtype=str, encoding="utf-8-sig")
    except Exception:
        raise ValueError("That file could not be read as a CSV.")
    d.columns = [str(c).strip().lower() for c in d.columns]
    d = d.rename(columns={"amount": "dollars", "sales": "dollars", "customer": "account", "store": "account", "order date": "date"})
    missing = [n for n, c in [("account", "account"), ("date", "date"), ("amount", "dollars")] if c not in d or isinstance(d[c], pd.DataFrame)]
    if missing:
        raise ValueError(f"Need one column each for: {', '.join(missing)}.")
    out = pd.DataFrame({"account": d.account.str.strip(), "date": pd.to_datetime(d.date, format="mixed", errors="coerce").dt.normalize(),
                        "dollars": pd.to_numeric(d.dollars.str.replace(r"[$,\s]", "", regex=True), errors="coerce")})
    good = out.dropna()
    good = good[good.account != ""]
    if R.clean_orders(good).empty:
        raise ValueError("No usable rows. Dates should look like 2026-11-30 and amounts like 120.50.")
    return good, len(out) - len(good)



CSS = f"""<style>
.stApp {{background: {T.PAGE};}}
.stMainBlockContainer {{padding: 0 2rem 3rem; max-width: 1400px;}}
header[data-testid="stHeader"] {{display: none;}}
.st-key-band {{background: {T.NAVY}; padding: 1.1rem 1.5rem 1.2rem; margin: 0; border-radius: 0 0 6px 6px;}}
.st-key-band h1 {{color: #fff; font-size: 1.75rem; font-weight: 600; padding: 0; margin: 0;}}
.st-key-band p.sub {{color: #DCE9FA; font-size: 1rem; margin: .15rem 0 0;}}
.st-key-band button[aria-checked="true"], .st-key-band button[data-testid$="Active"] {{background: {T.BLUE}; border-color: {T.BLUE};}}
.st-key-band button[aria-checked="true"] p, .st-key-band button[data-testid$="Active"] p {{color: #fff; font-weight: 600;}}
[data-testid="stMetric"] {{background: #fff; border-top: 4px solid {T.BLUE}; padding: .8rem 1rem .9rem; min-height: 8rem;}}
[data-testid="stMetricLabel"] p {{color: {T.MUTED}; font-size: .9rem;}}
[data-testid="stMetricValue"] {{font-weight: 600; font-size: 1.85rem;}}
[class*="st-key-amber"] [data-testid="stMetric"] {{border-top-color: {T.AMBER};}}
[class*="st-key-green"] [data-testid="stMetric"] {{border-top-color: {T.GREEN};}}
[class*="st-key-navy"] [data-testid="stMetric"] {{border-top-color: {T.NAVY};}}
[class*="st-key-card"] {{background: #fff; padding: 1rem 1.1rem; border-radius: 2px;}}
[class*="st-key-card"] h3 {{font-size: 1.05rem; font-weight: 600; padding: 0;}}
button[data-baseweb="tab"] p, [data-testid="stTab"] p {{font-size: 1rem; font-weight: 600;}}
.pill {{display: inline-block; padding: .2rem .8rem; border-radius: 3px; font-weight: 600; font-size: 1.25rem;}}
table.facts {{width: 100%; border-collapse: collapse;}}
table.facts td {{border: 0; border-bottom: 1px solid {T.HAIR}; padding: .5rem .2rem; color: {T.MUTED};}}
table.facts td:last-child {{text-align: right; color: {T.INK}; font-weight: 600;}}
</style>"""
PILL = {**T.PILL, "Store stopped buying": ("#E3E8EF", "#344054")}
usd = lambda v: "" if pd.isna(v) else f"${v:,.0f}"
day = lambda d: "" if pd.isna(d) else f"{d:%b} {d.day}, {d.year}"
whole = lambda v: "" if pd.isna(v) else f"{v:,.0f}"


def kpi(col, key, label, value, note, change=None):
    """One card. change: a signed share that colors the note green or red."""
    with col.container(key=key):
        if change:
            st.metric(label, value, f"{change:+.0%} vs year before")
        else:
            st.metric(label, value, note, delta_color="off", delta_arrow="off")


def draw(fig, height, key, **layout):
    fig.update_layout(**{**dict(height=height, margin=dict(l=8, r=8, t=8, b=8), plot_bgcolor="#fff", paper_bgcolor="#fff", font=dict(family="Segoe UI, system-ui, sans-serif", size=13, color=T.MUTED),
                                hoverlabel=dict(bgcolor="#fff", font_color=T.INK), legend=dict(orientation="h", y=1.12, x=0), separators=".,"), **layout})
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    st.plotly_chart(fig, width="stretch", key=key, theme=None, config={"displayModeBar": False})


def bars(labels, values, colors, height, key):
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker_color=colors, text=[f"<b>{usd(v)}</b>" for v in values], textposition="outside", cliponaxis=False,
                           textfont=dict(color=T.INK), hovertemplate="%{y}: %{text}<extra></extra>"))
    draw(fig, height, key, bargap=.4, xaxis=dict(visible=False, range=[0, max([*values, 1]) * 1.3]), yaxis=dict(autorange="reversed", tickfont=dict(color=T.INK), ticksuffix="  "))


def month_axis(**k):
    return dict(tickformat="%b %y", showgrid=False, linecolor=T.HAIR, fixedrange=True, **k)


MONEY_AXIS = dict(tickprefix="$", tickformat="~s", gridcolor=T.HAIR, rangemode="tozero", zeroline=False, fixedrange=True)
COLS = {"account": "Account", "status": "Status", "last_order": "Last order", "group": "Usual pace", "silent_weeks": "Weeks silent", "weeks_left": "Weeks until lapsed", "yearly": "Yearly sales", "chance": "Chance of return"}


def listing(d, cols, key, height):
    """Table with status colors and amounts written the same way on every computer."""
    x = d[cols].rename(columns=COLS)
    pill = lambda v: "background-color: {}; color: {}; font-weight: 600".format(*PILL.get(v, ("", "")))
    soon = lambda v: "" if pd.isna(v) or v > 8 else pill("Lapsed" if v <= 4 else "Overdue")
    look = x.style.format({"Last order": day, "Yearly sales": usd, "Weeks silent": whole, "Weeks until lapsed": whole})
    if "Status" in x:
        look = look.map(pill, subset=["Status"])
    if "Weeks until lapsed" in x and "Status" not in x:
        look = look.map(soon, subset=["Weeks until lapsed"])
    st.dataframe(look, hide_index=True, width="stretch", height=height, key=key, column_config={
        "Account": st.column_config.TextColumn(width="large"), "Status": st.column_config.TextColumn(width=175), "Chance of return": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1, color=T.BLUE)})


accounts, table, cuts, summary = load()
st.html(CSS)
with st.container(key="band"):
    left, right = st.columns([5, 2], vertical_alignment="center", gap="large")
    mode = right.segmented_control("Data", ["Iowa brand", "Your orders"], default="Iowa brand", label_visibility="collapsed") or "Iowa brand"
    if mode == "Iowa brand":
        names = sorted(summary.brand)
        brand = right.selectbox("Brand", names, index=names.index("Cedar Ridge"), label_visibility="collapsed")
    heading = left.empty()
heading.html("<h1>Account health</h1><p class='sub'>Upload your orders to see who to call first.</p>")

if mode == "Iowa brand":
    s, asof, name = accounts[accounts.brand == brand].copy(), pd.Timestamp("2026-11-30"), brand
    orders = load_orders(brand).merge(s[["store_id", "account", "city"]], on="store_id")
else:
    with st.container(key="card_upload"):
        up = st.file_uploader("CSV with account, date, amount", type="csv")
        st.download_button("Sample file", "account,date,amount\nMain St Liquor,2026-08-03,240\nMain St Liquor,2026-08-31,180\nMain St Liquor,2026-09-28,260\nMain St Liquor,2026-10-05,120\nCorner Market,2026-11-30,95\n", "sample_orders.csv", "text/csv")
    if up is None:
        st.stop()
    try:
        rows, skipped = read_upload(up.getvalue())
    except ValueError as err:
        st.error(str(err))
        st.stop()
    clean = R.clean_orders(rows)
    if skipped:
        st.warning(f"{skipped:,} row{'' if skipped == 1 else 's'} skipped: missing or unreadable values.")
    asof, name, orders = clean.date.max(), "Your orders", rows
    s = R.account_status(clean, asof, table, cuts)

s["weeks_left"] = (s.lapse_week - s.silent_weeks).clip(lower=0)
s["chance"] = s.chance.round(2)
over = s[s.status == "Overdue"].sort_values("yearly", ascending=False)
n, at_risk = len(over), over.yearly.sum()
heading.html(f"<h1>{name}: account health</h1><p class='sub'>" + ("No accounts are overdue" if not n else f"{n:,} {'account is' if n == 1 else 'accounts are'} overdue. Together they bought {usd(at_risk)} in the year up to their last order")
             + f". Data to {day(asof)}.</p>")

# calendar months, as in the workbook and the Power BI report
month = orders.date.dt.to_period("M")
last = asof.to_period("M")
now = orders[(month > last - 12) & (month <= last)]
span = pd.period_range(last - 23, last, freq="M")
by_month = orders.groupby(month).dollars.sum().reindex(span, fill_value=0)
sales, before = by_month.iloc[12:].sum(), by_month.iloc[:12].sum()
full_year_before = month.min() <= last - 23 and before > 0
per = now.groupby("account").dollars.sum().pipe(lambda x: x[x > 0]).sort_values(ascending=False)
k = -(-len(per) // 10)
active = int((s.status == "Active").sum())

c = st.columns(5)
change = round(sales / before - 1, 2) if full_year_before else None
kpi(c[0], "blue_sales", "Sales, last 12 months", usd(sales), "Same as year before" if change == 0 else "No full year before", change)
kpi(c[1], "green_active", "Active accounts", f"{active:,}", f"{active / len(s):.0%} of all accounts")
kpi(c[2], "amber_overdue", "Overdue accounts", f"{n:,}", f"{n / len(s):.0%} of all accounts")
kpi(c[3], "amber_sales", "Overdue yearly sales", usd(at_risk), f"{usd(at_risk / n if n else 0)} per account")
kpi(c[4], "navy_top", "Sales from top 10% of accounts", f"{per.head(k).sum() / per.sum():.0%}" if k else "0%", f"Top {k:,} account{'' if k == 1 else 's'}")

t1, t2, t3, t4, t5 = st.tabs(["Overview", "Call list", "Account lookup", "When to worry", "All accounts"])
CALL = ["account", "last_order", "group", "silent_weeks", "weeks_left", "yearly", "chance"]
with t1:
    a, b = st.columns([3, 2])
    with a.container(key="card_trend"):
        st.subheader("Monthly sales", anchor=False)
        x = span[12:].to_timestamp()
        fig = go.Figure()
        if full_year_before:
            fig.add_scatter(x=x, y=by_month.iloc[:12], name="Year before", mode="lines", line=dict(color=T.GREY, width=2), hovertemplate="$%{y:,.0f}")
        fig.add_scatter(x=x, y=by_month.iloc[12:], name="Last 12 months", mode="lines+markers", line=dict(color=T.BLUE, width=3), marker=dict(size=8, line=dict(color="#fff", width=1.5)), hovertemplate="$%{y:,.0f}")
        draw(fig, 300, "trend", hovermode="x unified", xaxis=month_axis(dtick="M1"), yaxis=MONEY_AXIS)
    with b.container(key="card_status"):
        st.subheader("Yearly sales by account status", anchor=False)
        y = s.groupby("status").yearly.sum().reindex([q for q in T.STATUS if q in set(s.status) or q != "Store stopped buying"], fill_value=0)
        bars(list(y.index), list(y), [T.STATUS[q] for q in y.index], 300, "status")
    a, b = st.columns([3, 2]) if "city" in now else (st.container(), None)
    with a.container(key="card_first"):
        st.subheader("Call these first", anchor=False)
        if n:
            listing(over.head(8), ["account", "silent_weeks", "yearly", "chance"], "first", "content")
        else:
            st.success("No overdue accounts.")
    if b:
        with b.container(key="card_city"):
            st.subheader("Top cities, last 12 months", anchor=False)
            y = now.groupby("city").dollars.sum().nlargest(8)
            bars(list(y.index), list(y), T.BLUE, 316, "cities")
with t2, st.container(key="card_calls"):
    if not n:
        st.success("No overdue accounts.")
    else:
        listing(over, CALL, "calls", 600 if n > 15 else "content")
        a, b = st.columns([4, 1], vertical_alignment="center")
        a.caption("Biggest accounts first. Chance of return assumes no call.")
        b.download_button("Download list", over[CALL].rename(columns=COLS).to_csv(index=False).encode("utf-8-sig"), "call_list.csv", "text/csv", width="stretch")
with t3:
    options = [*over.account, *s[s.status != "Overdue"].sort_values("yearly", ascending=False).account]
    pick = st.selectbox("Account", options)
    r = s[s.account == pick].iloc[0]
    mine = orders[orders.account == pick]
    a, b = st.columns([2, 3])
    with a.container(key="card_profile"):
        due = r.last_order + pd.Timedelta(days=r.pace_days) if pd.notna(r.pace_days) else None
        facts = {"Yearly sales": usd(r.yearly), "Rank by yearly sales": f"{int((s.yearly > r.yearly).sum()) + 1:,} of {len(s):,}", "Last order": day(r.last_order), "Weeks silent": whole(r.silent_weeks),
                 "Warning point": "None" if pd.isna(r.lapse_week) else f"{r.lapse_week:.0f} weeks", "Chance of return": f"{r.chance:.0%}", "Usual pace": r.group, "Next order expected": day(due) if due is not None else "No pace yet", "Orders placed": whole(r.orders)}
        st.html("<span class='pill' style='background:{};color:{}'>{}</span>".format(*PILL[r.status], r.status) + "<table class='facts'>" + "".join(f"<tr><td>{q}</td><td>{v}</td></tr>" for q, v in facts.items()) + "</table>")
    with b.container(key="card_account"):
        st.subheader("Monthly sales, last 24 months", anchor=False)
        y = mine.groupby(mine.date.dt.to_period("M")).dollars.sum().reindex(span, fill_value=0)
        draw(go.Figure(go.Bar(x=span.to_timestamp(), y=y, marker_color=T.BLUE, hovertemplate="%{x|%b %Y}: $%{y:,.0f}<extra></extra>")), 390, "account", bargap=.3, xaxis=month_axis(dtick="M3"), yaxis=MONEY_AXIS)
with t4, st.container(key="card_worry"):
    pace = st.selectbox("How often does the account usually order?", R.GROUPS[2:] + R.GROUPS[:2], index=2)
    t = table[(table.group == pace) & (table.week <= 52)]
    wk = cuts.set_index("group").lapse_week[pace]
    st.subheader("Chance of an order in the next 26 weeks", anchor=False)
    fig = go.Figure(go.Scatter(x=t.week, y=t.chance, mode="lines", line=dict(color=T.BLUE, width=3), hovertemplate="%{x} weeks silent<br>%{y:.0%} return<extra></extra>"))
    if pd.notna(wk):
        fig.add_vline(x=wk, line=dict(color=T.AMBER, width=2.5), annotation_text=f"<b>Warning point: {wk:.0f} weeks</b>", annotation_position="top right", annotation_xshift=6, annotation_font_color=T.INK)
    draw(fig, 400, "worry", hovermode="x", margin=dict(l=8, r=8, t=24, b=8), xaxis=dict(title="Weeks silent", showgrid=False, linecolor=T.HAIR, fixedrange=True), yaxis=dict(tickformat=".0%", range=[0, 1.02], gridcolor=T.HAIR, fixedrange=True))
    st.caption("One-time buyers are close to a coin flip from the start, so there is no warning point." if pd.isna(wk) else "Past the warning point, a return is less likely than not. It was set on data to May 2025; the curve uses all the data.")
with t5, st.container(key="card_all"):
    want = st.pills("Status", [q for q in T.STATUS if q in set(s.status)], selection_mode="multi", label_visibility="collapsed")
    x = s[s.status.isin(want)] if want else s
    listing(x.sort_values("yearly", ascending=False), ["account", "status", "last_order", "group", "silent_weeks", "yearly", "chance"], "all", 600 if len(x) > 15 else "content")
