"""Answer the four questions and write the tables every deliverable reads."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import reorder as R

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"
SPLIT = pd.Timestamp("2025-05-31")  # warning points use only what was known by this date
WITHIN: dict = {}
STORE_QUIET_DAYS = 91  # after 13 weeks without any spirits order, under half of stores return


def load():
    o = pd.read_parquet(OUT / "orders.parquet").rename(columns={"ordered_on": "date"})
    o["date"] = pd.to_datetime(o["date"])
    o["account"] = o["brand"] + "|" + o["store_id"]
    s = pd.read_parquet(OUT / "stores.parquet")
    s["last_any"] = pd.to_datetime(s["last_any"])
    return o, s, pd.read_parquet(OUT / "brands.parquet")


def supply_gaps(orders: pd.DataFrame, asof: pd.Timestamp) -> pd.DataFrame:
    """Runs of 3+ weeks where a brand sells to under 25% of its usual number of stores."""
    wk = orders[orders.dollars > 0].assign(week=lambda d: (asof - d.date).dt.days // 7)
    n = wk.groupby(["brand", "week"])["store_id"].nunique().unstack(fill_value=0)
    n = n.reindex(columns=range(int(wk.week.max()), -1, -1), fill_value=0)
    out = []
    for b, row in n.iterrows():
        v = row.to_numpy(float)
        start = int(np.argmax(v > 0))
        base = pd.Series(v).shift(1).rolling(26, min_periods=8).median().to_numpy()
        i = start + 8
        while i < len(v):
            if base[i] >= 5 and v[i] < 0.25 * base[i]:
                level, j = base[i], i
                while j < len(v) and v[j] < 0.25 * level:
                    j += 1
                if j - i >= 3:
                    first = asof - pd.Timedelta(days=int(7 * (len(v) - 1 - i) + 6))
                    last = asof - pd.Timedelta(days=int(7 * (len(v) - j)))
                    out.append((b, first, last, j - i, level, v[i:j].mean(), j == len(v)))
                i = j
            else:
                i += 1
    return pd.DataFrame(out, columns=["brand", "start", "end", "weeks", "usual_stores", "stores_during", "ongoing"])


def drop_gap_overlap(ep: pd.DataFrame, gaps: pd.DataFrame, asof) -> pd.DataFrame:
    """Leave out silences that overlap a brand-wide supply gap."""
    end = ep["date"] + pd.to_timedelta(ep["gap"].fillna((asof - ep["date"]).dt.days), unit="D")
    bad = np.zeros(len(ep), bool)
    for g in gaps.itertuples():
        bad |= ((ep["brand"] == g.brand) & (ep["date"] <= g.end) & (end >= g.start)).to_numpy()
    return ep[~bad]


def drop_unknown_history(ep: pd.DataFrame, first_data) -> pd.DataFrame:
    """Accounts seen in the first 12 months may be older than the data, so their early orders are not a true 1st to 3rd."""
    start = ep.groupby("account")["date"].transform("min")
    return ep[(ep["n"] >= R.MIN_ORDERS) | (start >= first_data + pd.Timedelta(days=365))]


def concentration(o: pd.DataFrame, asof) -> pd.DataFrame:
    d = o[o.date > asof - pd.Timedelta(days=365)].groupby(["brand", "store_id"])["dollars"].sum()
    d = d[d > 0].reset_index().sort_values(["brand", "dollars"], ascending=[True, False])
    rows = []
    for b, x in d.groupby("brand"):
        k = int(np.ceil(len(x) * 0.1))
        rows.append((b, len(x), k, x.dollars.sum(), x.dollars.head(k).sum() / x.dollars.sum()))
    return pd.DataFrame(rows, columns=["brand", "accounts", "top_accounts", "revenue_12m", "top10_share"])


def second_order(p: pd.DataFrame, asof, first_data) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Accounts first seen after 12 months of data. Speed is measured in days 1-182, the outcome in days 183-365."""
    f = p.groupby("account")["date"].min().rename("first")
    d = p.join(f, on="account")
    d = d[(d["first"] >= first_data + pd.Timedelta(days=365)) & (d["first"] <= asof - pd.Timedelta(days=365))]
    d["day"] = (d["date"] - d["first"]).dt.days
    a = d.groupby("account").agg(brand=("brand", "first"), first_dollars=("dollars", "first"))
    sec = d[d.day > 0].groupby("account")["day"].min()
    a["second_day"] = sec.where(sec <= 182)
    a["lasting"] = a.index.isin(d.loc[d.day.between(183, 365), "account"])
    a["speed"] = pd.cut(a.second_day, [0, 28, 56, 182], labels=["Within 4 weeks", "5-8 weeks", "9-26 weeks"]).astype(object).fillna("None in 26 weeks")
    order = ["Within 4 weeks", "5-8 weeks", "9-26 weeks", "None in 26 weeks"]
    t = a.groupby("speed")["lasting"].agg(accounts="size", lasting="mean").reindex(order).reset_index()
    a["size_band"] = pd.qcut(a.first_dollars, 3, labels=["small first order", "medium", "large"])
    chk = a.pivot_table(index="size_band", columns="speed", values="lasting", observed=True)[order]
    b = a[a.speed.isin(order[:3:2])].pivot_table(index="brand", columns="speed", values="lasting", aggfunc=["mean", "size"])
    b = b[(b["size"] >= 20).all(axis=1)]["mean"]
    WITHIN.update(wins=int((b[order[0]] > b[order[2]]).sum()), brands=int(len(b)))
    return t, chk


def backtest(p: pd.DataFrame, full, table, cuts, asof, k=20) -> pd.DataFrame:
    """At month ends after the split, pick each brand's top k overdue accounts and see which ordered in 26 weeks."""
    out = []
    rng = np.random.default_rng(0)
    for t in pd.date_range(SPLIT, asof - pd.Timedelta(days=R.HORIZON), freq="ME"):
        s = R.account_status(p, t, table, cuts, full)
        s = s[s.status == "Overdue"].copy()
        s["priority"] = s.yearly * s.chance
        nxt = p[(p.date > t) & (p.date <= t + pd.Timedelta(days=R.HORIZON))].groupby("account")["dollars"].sum()
        s["after"] = s.account.map(nxt).fillna(0)
        s["brand"] = s.account.str.split("|").str[0]
        s["rand"] = rng.random(len(s))
        for m, col in [("Revenue x chance", "priority"), ("Revenue only", "yearly"), ("Chance only", "chance"), ("Longest silent", "silent_days"), ("Random", "rand")]:
            x = s.sort_values(col, ascending=False).groupby("brand").head(k)
            out.append((t, m, len(x), (x.after > 0).mean(), x.yearly.sum(), x.loc[x.after > 0, "yearly"].sum(), x.after.sum()))
    d = pd.DataFrame(out, columns=["date", "method", "picked", "returned", "yearly", "yearly_returned", "dollars_after"])
    return d.groupby("method", sort=False).agg(months=("date", "size"), picked=("picked", "sum"), returned=("returned", "mean"), yearly=("yearly", "sum"),
                                               yearly_returned=("yearly_returned", "sum"), dollars_after=("dollars_after", "sum")).reset_index()


def write_model(o, s, stores, brands):
    """Star schema for Power BI: monthly sales and account status, keyed to brand, store and month."""
    d = OUT / "model"
    d.mkdir(exist_ok=True)
    f = o.assign(month=o.date.dt.to_period("M").dt.to_timestamp().dt.date)
    f.groupby(["brand", "store_id", "month"], as_index=False).agg(dollars=("dollars", "sum"), orders=("date", "size")).round(2).to_parquet(d / "FactSales.parquet", index=False)
    a = s[["brand", "store_id", "status", "group", "orders", "yearly", "silent_weeks", "pace_days", "lapse_week", "chance", "call_rank"]].copy()
    a["last_order"] = s.last_order.dt.date
    for c in ("silent_weeks", "orders"):
        a[c] = a[c].astype("int64")
    a.round({"yearly": 2, "chance": 4, "pace_days": 1}).to_parquet(d / "FactAccounts.parquet", index=False)
    stores[stores.store_id.isin(o.store_id)][["store_id", "store_name", "city", "county"]].to_parquet(d / "DimStore.parquet", index=False)
    brands[brands.in_scope][["brand", "owner", "ownership_check"]].to_parquet(d / "DimBrand.parquet", index=False)
    m = pd.date_range(o.date.min().to_period("M").to_timestamp(), o.date.max(), freq="MS")
    pd.DataFrame({"month": m.date, "year": m.year.astype("int64")}).to_parquet(d / "DimMonth.parquet", index=False)


def main():
    o, stores, brands = load()
    asof, first = o.date.max(), o.date.min()
    p = R.clean_orders(o[["account", "date", "dollars"]])
    p["brand"], p["store_id"] = p.account.str.split("|").str[0], p.account.str.split("|").str[1]
    gaps = supply_gaps(p, asof)

    # Q2: set the warning points on early data, check them on later data
    early = drop_unknown_history(drop_gap_overlap(R.episodes(p, SPLIT), gaps, SPLIT), first)
    full = R.episodes(p, asof)
    ep = drop_unknown_history(drop_gap_overlap(full, gaps, asof), first)
    t_early, t_late, t_all = R.return_table(early), R.return_table(ep, start=SPLIT), R.return_table(ep)
    cuts = R.cutoffs(t_early)
    cuts = cuts.merge(R.cutoffs(t_late).rename(columns={"lapse_week": "later_data_week"})).merge(R.cutoffs(t_all).rename(columns={"lapse_week": "all_data_week"}))
    key = cuts.rename(columns={"lapse_week": "week"})[["group", "week"]]
    cuts["chance_early"] = key.merge(t_early, how="left").chance
    cuts["chance_later"] = key.merge(t_late, how="left").chance
    cuts["n_later"] = key.merge(t_late, how="left").n
    m = t_early.merge(t_late, on=["group", "week"], suffixes=("_early", "_late"))
    m = m[m.week.between(1, 52)]
    calib = (np.abs(m.chance_early - m.chance_late) * m.n_late).sum() / m.n_late.sum()

    # Q4: today's list, using every silence observed so far
    s = R.account_status(p, asof, t_all, cuts, full)
    s["brand"], s["store_id"] = s.account.str.split("|").str[0], s.account.str.split("|").str[1]
    s = s.merge(stores[["store_id", "store_name", "city", "county", "last_any"]], on="store_id")
    quiet = (asof - s.last_any).dt.days > STORE_QUIET_DAYS
    in_gap = s.brand.isin(gaps.loc[gaps.ongoing, "brand"])
    s["silence_status"] = s["status"]
    s.loc[(s.status != "Active") & in_gap, "status"] = "Supply gap"
    s.loc[(s.status != "Active") & quiet, "status"] = "Store stopped buying"
    s["call_rank"] = s[s.status == "Overdue"].groupby("brand")["yearly"].rank(ascending=False, method="first")

    conc = concentration(o, asof)
    t3, chk3 = second_order(p, asof, first)
    bt = backtest(p, full, t_early, cuts, asof)
    by = s.pivot_table(index="brand", columns="status", values="yearly", aggfunc=["size", "sum"], fill_value=0)
    b = conc.merge(brands[["brand", "owner", "ownership_check"]], on="brand")
    for st in ["Active", "Overdue", "Lapsed", "One-time buyer", "Store stopped buying", "Supply gap"]:
        k = st.lower().replace(" ", "_").replace("-", "_")
        b[f"{k}_accounts"] = b.brand.map(by["size"][st]) if st in by["size"] else 0
        b[f"{k}_yearly"] = b.brand.map(by["sum"][st]) if st in by["sum"] else 0.0

    s.drop(columns="account").round({"yearly": 2, "chance": 4}).to_parquet(OUT / "accounts.parquet", index=False)
    t_all.round(4).to_csv(OUT / "return_table.csv", index=False)
    cuts.round(4).to_csv(OUT / "warning_points.csv", index=False)
    b.round(4).to_csv(OUT / "brand_summary.csv", index=False)
    t3.round(4).to_csv(OUT / "second_order.csv", index=False)
    chk3.round(4).to_csv(OUT / "second_order_by_size.csv")
    bt.round(4).to_csv(OUT / "ranking_test.csv", index=False)
    gaps.to_csv(OUT / "supply_gaps.csv", index=False)
    write_model(o, s, stores, brands)
    fin = s.groupby("status").agg(accounts=("brand", "size"), yearly=("yearly", "sum"))
    facts = {"as_of": str(asof.date()), "brands": int(len(b)), "accounts": int(len(s)), "stores": int(s.store_id.nunique()),
             "orders": int(len(p)), "revenue_12m": float(conc.revenue_12m.sum()), "top10_median": float(conc.top10_share.median()),
             "top10_min": float(conc.top10_share.min()), "top10_max": float(conc.top10_share.max()),
             "status": {k: {"accounts": int(v.accounts), "yearly": float(v.yearly)} for k, v in fin.iterrows()},
             "calibration_gap": float(calib),
             "within_brand_fast_wins": WITHIN,
             "second_order_accounts": int(t3.accounts.sum())}
    (OUT / "facts.json").write_text(json.dumps(facts, indent=2))
    pd.set_option("display.width", 230, "display.max_columns", 40, "display.max_rows", 100)
    for n, x in [("cutoffs", cuts), ("second", t3), ("by size", chk3), ("backtest", bt), ("gaps", gaps), ("brands", b.drop(columns=["owner"]).round(2))]:
        print("\n==", n); print(x.to_string())
    print(json.dumps(facts, indent=1))


if __name__ == "__main__":
    main()
