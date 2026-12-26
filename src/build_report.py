"""Write reports/report.html. Every number comes from data/processed."""
import html
import json
from pathlib import Path

import pandas as pd

import reorder as R
import style as T

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
INK, MUTE, GRID = "var(--ink)", "var(--mute)", "var(--grid)"
usd = lambda v: f"${v / 1e6:.1f} million" if v >= 1e6 else f"${v:,.0f}"
pct = lambda v: f"{v:.0%}"


def tag(x, y, s, anchor="start", fill=MUTE, size=13, weight=400):
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{fill}" font-size="{size}" font-weight="{weight}">{html.escape(s)}</text>'


def curve(table, cuts):
    W, H, L, T, B, RT = 720, 340, 48, 16, 44, 130
    X, Y = (lambda w: L + (W - L - RT) * w / 52), (lambda v: T + (H - T - B) * (1 - v))
    o = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Chance of return by weeks silent, for weekly, monthly and slower accounts">']
    for v in (0, .25, .5, .75, 1):
        o += [f'<line x1="{L}" x2="{W - RT}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID}"/>', tag(L - 8, Y(v) + 4, pct(v), "end")]
    o.append(f'<line x1="{L}" x2="{W - RT}" y1="{Y(.5):.1f}" y2="{Y(.5):.1f}" stroke="{MUTE}" stroke-width="1.5"/>')
    o.append(tag(W - RT + 12, Y(.5) + 4, "Even chance"))
    for w in (0, 13, 26, 39, 52):
        o.append(tag(X(w), H - 22, str(w), "middle"))
    o.append(tag((L + W - RT) / 2, H - 4, "Weeks since the last order", "middle"))
    for g, c, dy in (("Weekly", "var(--s1)", 14), ("Monthly", "var(--s2)", 2), ("Slower", "var(--s3)", 0)):
        d = table[(table.group == g) & (table.week <= 52)]
        o.append(f'<polyline fill="none" stroke="{c}" stroke-width="3" stroke-linejoin="round" points="' + " ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in zip(d.week, d.chance)) + '"/>')
        yl = Y(d.chance.iloc[-1])
        o += [f'<circle cx="{X(52):.1f}" cy="{yl:.1f}" r="4" fill="{c}"/>', tag(X(52) + 12, yl + 4 + dy, g, fill=INK)]
        for a, b in zip(d.week, d.chance):
            o.append(f'<circle cx="{X(a):.1f}" cy="{Y(b):.1f}" r="7" fill="transparent"><title>{g}: {a} weeks silent, {pct(b)} return</title></circle>')
    return "<div class=scroll>" + "".join(o) + "</svg></div>"


def bars(labels, values, fmt, notes=None, colors=None, w=720, left=190):
    top, rh = max(values), 40
    o = [f'<svg viewBox="0 0 {w} {rh * len(values)}" role="img" aria-label="{html.escape(", ".join(f"{a}: {fmt(b)}" for a, b in zip(labels, values)))}">']
    for i, (lab, v) in enumerate(zip(labels, values)):
        bw, y = (w - left - 110) * v / top, i * rh + 9
        o += [tag(left - 10, y + 16, lab, "end", INK), f'<path d="M{left},{y} h{bw - 4:.1f} a4,4 0 0 1 4,4 v14 a4,4 0 0 1 -4,4 h-{bw - 4:.1f} z" fill="{colors[i] if colors else T.BLUE}"><title>{html.escape(lab)}: {fmt(v)}{" · " + notes[i] if notes else ""}</title></path>', tag(left + bw + 8, y + 16, fmt(v), fill=INK, weight=600)]
    return "<div class=scroll>" + "".join(o) + "</svg></div>"


def tbl(head, rows, right=()):
    c = lambda i: ' class="r"' if i in right else ""
    return "<div class=scroll><table><tr>" + "".join(f"<th{c(i)}>{h}</th>" for i, h in enumerate(head)) + "</tr>" + "".join("<tr>" + "".join(f"<td{c(i)}>{html.escape(str(v))}</td>" for i, v in enumerate(r)) + "</tr>" for r in rows) + "</table></div>"


def cards(items):
    """KPI cards: label, value, note, accent, note class."""
    return "<div class=kpis>" + "".join(f'<div class=kpi style="border-top-color:{c}"><span>{a}</span><b>{v}</b><i class="{k}">{n}</i></div>' for a, v, n, c, k in items) + "</div>"


def main():
    f = json.loads((P / "facts.json").read_text())
    a = pd.read_parquet(P / "accounts.parquet")
    t, cuts = pd.read_csv(P / "return_table.csv"), pd.read_csv(P / "warning_points.csv")
    b, so, rt, gaps = (pd.read_csv(P / f"{n}.csv") for n in ("brand_summary", "second_order", "ranking_test", "supply_gaps"))
    brands, stores = pd.read_parquet(P / "brands.parquet"), pd.read_parquet(P / "stores.parquet")
    man = json.loads((ROOT / "data/source_manifest.json").read_text())
    over, st = a[a.status == "Overdue"], f["status"]
    cw = cuts.set_index("group")
    s = so.set_index("speed").lasting
    m = rt.set_index("method")
    c50 = cuts.dropna(subset=["lapse_week"])
    paced = c50[c50.group != "2-3 orders"]
    ex = over[over.brand == "Cedar Ridge"].sort_values("yearly", ascending=False).head(5)
    top10 = over[over.call_rank <= 10]
    lo, hi = b.sort_values("top10_share").iloc[[0, -1]].itertuples()
    assert not (~b.ownership_check.isin(["confirmed", "likely"])).any()
    noskip = b.sort_values("overdue_yearly", ascending=False)
    stopped = st["Store stopped buying"]
    pic = [("Overdue: call these", st["Overdue"]), ("Lapsed: probably lost", st["Lapsed"]), ("Store stopped buying", stopped), ("One-time buyer", st["One-time buyer"])]
    o = pd.read_parquet(P / "orders.parquet").merge(b[["brand"]])
    mon = pd.to_datetime(o.ordered_on).dt.to_period("M")
    now, before = (o.dollars[(mon > mon.max() - k - 12) & (mon <= mon.max() - k)].sum() for k in (0, 12))
    assert abs(now - f["revenue_12m"]) < 1
    chg = now / before - 1
    kpis = cards([
        ("Sales, last 12 months", f"${now / 1e6:.1f}M", f"{'▲' if chg > 0 else '▼'} {abs(chg):.0%} vs year before", T.BLUE, "up" if chg > 0 else "down"),
        ("Active accounts", f"{st['Active']['accounts']:,}", f"{st['Active']['accounts'] / f['accounts']:.0%} of all accounts", T.GREEN, ""),
        ("Overdue accounts", f"{st['Overdue']['accounts']:,}", f"{st['Overdue']['accounts'] / f['accounts']:.0%} of all accounts", T.AMBER, ""),
        ("Overdue yearly sales", f"${st['Overdue']['yearly'] / 1e6:.1f}M", f"${st['Overdue']['yearly'] / st['Overdue']['accounts']:,.0f} per account", T.AMBER, ""),
        ("Top 10% of accounts", pct(f["top10_median"]), "of a typical brand's sales", T.NAVY, "")])
    shades = [T.STATUS[k] for k in ("Overdue", "Lapsed", "Store stopped buying", "One-time buyer")]
    body = f"""
<header><div><h1>Which accounts to call first, and when to worry</h1>
<p>Iowa store purchases of {f['brands']} independent spirits brands, January 2023 to November 2026</p></div></header>
<main>
{kpis}

<section class=key><ol>
<li><b>Call overdue accounts, biggest first.</b> As of November 30, 2026, {st['Overdue']['accounts']:,} accounts were overdue. They bought {usd(st['Overdue']['yearly'])} in the year up to their last order.</li>
<li><b>Act before four to seven months of silence.</b> By {int(paced.lapse_week.min())} to {int(paced.lapse_week.max())} weeks, depending on how often the account orders, a return is less likely than not.</li>
<li><b>Win the second order.</b> {pct(s['Within 4 weeks'])} of new accounts that reordered within four weeks were still buying 6 to 12 months later, against {pct(s['None in 26 weeks'])} of those that hadn't reordered in 26 weeks.</li>
</ol></section>

<section class=panel><h2>A few accounts carry each brand</h2>
<p>For the typical brand, the top 10% of accounts bring in <b>{pct(f['top10_median'])}</b> of revenue. The range runs from {pct(lo.top10_share)} ({html.escape(lo.brand)}) to {pct(hi.top10_share)} ({html.escape(hi.brand)}). Know these accounts by name and check them every week.</p>

</section>
<section class=panel><h2>How long a silence is too long</h2>
<p>The chart shows how often a silent account ordered again within the next 26 weeks. Below the 50% line, a return is less likely than not.</p>
<div class=split><div>{curve(t, cuts)}</div>
{tbl(["Usual pace", "Warning point"], [(g.group, f"{int(g.lapse_week)} weeks") for g in c50.itertuples()], right=(1,))}</div>
<p>Frequent buyers reach their warning point sooner. One-time buyers have none: {pct(t[(t.group == '1 order') & (t.week == 0)].chance.iloc[0])} order again within 26 weeks, close to a coin flip from day one.</p>
<p class=note>Warning points were set on data to May 2025. The curves use all the data, so they can cross 50% a few weeks earlier.</p>

</section>
<section class=panel><h2>The second order matters more than its speed</h2>
<p>Share of new accounts still buying 6 to 12 months after their first order, by when the second order came:</p>
{bars(so.speed.str.replace('None in', 'No second order in').str.replace('No second order in 26 weeks', 'None in 26 weeks').tolist(), so.lasting.tolist(), pct, [f"{n:,} accounts" for n in so.accounts])}
<p>Within 4 weeks or within 8 makes little difference. Follow up with every new account inside two months. This is a pattern, not proof: stores that like a brand may simply reorder sooner.</p>

</section>
<section class=panel><h2>Who to contact first</h2>
<p>An account is <b>overdue</b> once it has been silent for twice its usual gap and at least four weeks, but has not reached its warning point. Yearly sales by group:</p>
{bars([k for k, _ in pic], [v['yearly'] for _, v in pic], usd, [f"{v['accounts']:,} accounts" for _, v in pic], shades)}
<p>The list is short enough to work. The top 10 overdue accounts at each brand hold <b>{pct(top10.yearly.sum() / over.yearly.sum())}</b> of all overdue sales. Example, Cedar Ridge:</p>
{tbl(["Store", "City", "Weeks silent", "Yearly sales"], [(R.tidy_name(pd.Series([r.store_name]))[0], R.tidy_city(pd.Series([r.city]))[0], r.silent_weeks, f"${r.yearly:,.0f}") for r in ex.itertuples()], right=(2, 3))}
<p>Don't chase every silence. {stopped['accounts']:,} quiet accounts are at stores that stopped buying all spirits, so the brand did not lose them to a competitor.</p>

</section>
<section class=panel><h2>What to do this week</h2>
<ol><li>Open your call list and phone the top 10 overdue accounts.</li><li>Contact every new account that has not placed a second order within eight weeks.</li><li>Leave accounts past their warning point until last, unless they were large.</li></ol>

</section>
<section class=panel><h2>How sure we are</h2>
<ul>
<li><b>The warning points held up.</b> They were set on data to May 2025 and checked on the following year. Predicted and actual return rates differed by {f['calibration_gap'] * 100:.0f} percentage points on average. At the warning point, {pct(c50.chance_later.min())} to {pct(c50.chance_later.max())} of accounts returned. The weekly group was the least steady, with only {int(cw.n_later['Weekly'])} cases.</li>
<li><b>Ranking by sales is enough.</b> Weighting by chance of return captured only {m.yearly_returned['Revenue x chance'] / m.yearly_returned['Revenue only'] - 1:.1%} more returning sales in past months, so the list uses sales alone.</li>
<li><b>We can't show that calling works.</b> In past months, {pct(m.returned['Revenue only'])} of the top-ranked overdue accounts ordered again within 26 weeks, and the data does not record who was called. To find out, call half the list and compare.</li>
</ul>

</section>
<section class=panel><h2>Limits</h2>
<ul>
<li><b>Revenue</b> is what stores paid the state, not what the brand earned. The data does not show why a store stopped.</li>
<li>Iowa is a state-run wholesale market. Other states may behave differently.</li>
<li><b>Brands covered:</b> $100,000 to $5 million of Iowa sales in 2025, not owned by a large global group. A source names an independent owner for {int((b.ownership_check == 'confirmed').sum())} brands. The other {int((b.ownership_check == 'likely').sum())} appear independent, but we could not confirm who owns or controls them.</li>
<li>Products listed with the prefixes HA, SOOH, BP, CM or SO are left out. They appear to be allocated or special-order items, which don't follow a normal reorder cycle.</li>
<li>Sales from November 2025 to January 2026 were published in whole dollars, with little effect on totals.</li>
</ul>
</section>

<details><summary>Method</summary>
<ul>
<li>Source: Iowa liquor sales, {sum(x['rows'] for x in man):,} rows, <a href="https://data.iowa.gov/catalog/dataset/1263">data.iowa.gov</a>. {f['accounts']:,} accounts at {f['stores']:,} stores.</li>
<li>An account is one store buying one brand. Brands are followed by product name, so a change of supplier is not counted as a loss. Stores that changed number at the same address are joined.</li>
<li>Usual pace is the median of the last six gaps between orders, and needs four orders.</li>
<li>Return rates count only silences with a full 26 weeks of follow-up. Accounts still silent are treated as unknown, not lost.</li>
<li>New accounts are those first seen after the first 12 months of data ({f['second_order_accounts']:,} accounts). Fast second orders did better than slow ones in {f['within_brand_fast_wins']['wins']} of {f['within_brand_fast_wins']['brands']} brands with enough data.</li>
<li>A store counts as stopped after 13 weeks without buying any spirits; after that, under half return.</li>
<li>Brand-wide supply gaps of three weeks or more ({len(gaps)} found) are left out of the return rates.</li>
</ul></details>
<details><summary>All {len(b)} brands</summary>
{tbl(["Brand", "Sales, last 12 months", "Top 10% share", "Overdue accounts", "Overdue yearly sales"], [(r.brand, f"${r.revenue_12m:,.0f}", pct(r.top10_share), r.overdue_accounts, f"${r.overdue_yearly:,.0f}") for r in noskip.itertuples()], right=(1, 2, 3, 4))}
</details>
</main>"""
    css = f""":root{{--ink:{T.INK};--mute:{T.MUTED};--grid:{T.HAIR};--s1:{T.BLUE};--s2:#F47230;--s3:#00B894;color-scheme:light}}
*{{box-sizing:border-box}}body{{font:16px/1.6 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:{T.PAGE};margin:0}}
header{{background:{T.NAVY};color:#fff}}header div,main{{max-width:940px;margin:0 auto;padding:0 24px}}header div{{padding-top:30px;padding-bottom:30px}}
h1{{font-size:30px;font-weight:600;line-height:1.25;margin:0 0 6px}}header p{{color:#DCE9FA;margin:0;font-size:17px}}main{{padding-top:20px;padding-bottom:64px}}
.kpis{{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;margin-bottom:14px}}.kpi{{background:#fff;border-top:4px solid;padding:12px 16px 14px}}
.kpi span,.kpi i{{display:block;color:var(--mute);font-size:13.5px;font-style:normal;line-height:1.4}}.kpi b{{display:block;font-size:27px;font-weight:600;line-height:1.35}}.kpi .up{{color:#006C10;font-weight:600}}.kpi .down{{color:#A32021;font-weight:600}}
.key,.panel,details{{background:#fff;padding:22px 28px;margin:0 0 14px}}.key{{border-left:4px solid {T.BLUE}}}.key ol{{margin:0;padding-left:22px}}.key li{{margin:8px 0;padding-left:4px}}.key li::marker{{color:{T.BLUE};font-weight:700}}
h2{{font-size:20px;font-weight:600;line-height:1.3;margin:0 0 8px}}p{{margin:8px 0}}.note{{color:var(--mute);font-size:13.5px}}ul,ol{{padding-left:22px;margin:8px 0}}li{{margin:6px 0}}
svg{{display:block;width:100%;max-width:760px;height:auto;margin:14px 0;font-family:inherit}}.split{{display:grid;grid-template-columns:1.9fr 1fr;gap:24px;align-items:center}}.split td,.split th{{white-space:nowrap}}
table{{border-collapse:collapse;width:100%;font-size:14.5px;margin:12px 0}}th{{background:{T.NAVY};color:#fff;font-weight:600;text-align:left;padding:8px 12px}}td{{padding:7px 12px;border-bottom:1px solid var(--grid)}}th.r,td.r{{text-align:right;font-variant-numeric:tabular-nums}}
.scroll{{overflow-x:auto}}summary{{cursor:pointer;font-weight:600;font-size:17px}}a{{color:#1B64BE}}
@media(max-width:820px){{.kpis{{grid-template-columns:1fr 1fr}}.kpi:last-child{{grid-column:span 2}}svg{{min-width:560px}}.split>*{{min-width:0}}.split{{grid-template-columns:1fr;gap:0}}.key,.panel,details{{padding:18px 16px}}h1{{font-size:25px}}header div,main{{padding-left:14px;padding-right:14px}}}}
@media print{{*{{print-color-adjust:exact;-webkit-print-color-adjust:exact}}body{{font-size:12px;background:#fff}}.kpi b{{font-size:20px}}.kpi span,.kpi i{{font-size:10.5px}}.kpi,.panel{{border:1px solid var(--grid)}}.kpi{{border-top:4px solid}}.panel,.key,.kpi,tr{{break-inside:avoid}}h2{{break-after:avoid;font-size:16px}}table{{font-size:11.5px}}}}"""
    out = ROOT / "reports" / "report.html"
    page = f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Which accounts to call first</title><style>{css}</style></head><body>{body}</body></html>'
    site = ROOT / "docs" / "index.html"  # the same page, served by GitHub Pages
    for f in (out, site):
        f.write_text(page, encoding="utf-8")
        print("wrote", f)


if __name__ == "__main__":
    main()
