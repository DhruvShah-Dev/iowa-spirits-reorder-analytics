"""Reorder logic shared by the analysis, the app and the tests.

Input orders: columns account, date, dollars (one or more rows per account and date).
"""
import numpy as np
import pandas as pd

HORIZON = 182          # "returns" means another order within the next 26 weeks
GAPS_USED = 6          # usual pace = median of the last six gaps
MIN_ORDERS = 4         # fewer orders than this: no reliable pace
OVERDUE_MULTIPLE = 2   # overdue once silence passes twice the usual pace ...
MIN_SILENT_DAYS = 28   # ... and at least four weeks; before that nearly all regular accounts return
MAX_WEEK = 78
GROUPS = ["1 order", "2-3 orders", "Weekly", "Every 2 weeks", "Monthly", "Every 1-2 months", "Slower"]
PACE_EDGES = [0, 10, 18, 32, 60, np.inf]


def pace_group(n_orders: pd.Series, pace: pd.Series) -> pd.Series:
    g = pd.cut(pace, PACE_EDGES, labels=GROUPS[2:]).astype(object)
    g = g.where(n_orders >= MIN_ORDERS, "2-3 orders").where(n_orders > 1, "1 order")
    return g.astype(str)


def clean_orders(df: pd.DataFrame) -> pd.DataFrame:
    """One row per account and day; days that net to zero or less (returns) are not orders."""
    d = df.groupby(["account", "date"], as_index=False, observed=True)["dollars"].sum()
    return d[d.dollars > 0].sort_values(["account", "date"], ignore_index=True)


def episodes(orders: pd.DataFrame, asof: pd.Timestamp) -> pd.DataFrame:
    """One row per order: the pace known at that moment and days until the next order (NaN if none yet)."""
    p = orders[orders.date <= asof].copy()
    g = p.groupby("account", observed=True)
    p["n"] = g.cumcount() + 1
    p["gap"] = (g["date"].shift(-1) - p["date"]).dt.days
    p["prev_gap"] = (p["date"] - g["date"].shift(1)).dt.days
    roll = p.groupby("account", observed=True)["prev_gap"].rolling(GAPS_USED, min_periods=MIN_ORDERS - 1).median()
    p["pace"] = roll.reset_index(level=0, drop=True)
    p["group"] = pace_group(p["n"], p["pace"])
    p["observed"] = (asof - p["date"]).dt.days
    return p


def return_table(ep: pd.DataFrame, start=None, end=None) -> pd.DataFrame:
    """Chance of an order in the next 26 weeks, given silence of w weeks, by pace group.

    Only silences whose full 26-week follow-up is visible are counted, so accounts that are
    still silent are left out as unknown instead of being called lost.
    start/end limit the date at which the silence reached w weeks.
    """
    out = []
    gap = ep["gap"].fillna(np.inf).to_numpy()
    obs, grp = ep["observed"].to_numpy(), ep["group"].to_numpy()
    dates = ep["date"].to_numpy()
    for w in range(MAX_WEEK + 1):
        t = w * 7
        ok = (gap > t) & (obs >= t + HORIZON)
        reached = dates + np.timedelta64(t, "D")
        if start is not None:
            ok &= reached >= np.datetime64(start)
        if end is not None:
            ok &= reached <= np.datetime64(end)
        d = pd.DataFrame({"group": grp[ok], "back": gap[ok] <= t + HORIZON})
        a = d.groupby("group")["back"].agg(["size", "sum"])
        out.append(a.assign(week=w))
    r = pd.concat(out).reset_index().rename(columns={"size": "n", "sum": "returned"})
    r["chance"] = r["returned"] / r["n"]
    r["group"] = pd.Categorical(r["group"], GROUPS)
    r = r.sort_values(["group", "week"], ignore_index=True)
    # A longer silence never raises the chance: removes small wiggles where data is thin.
    r["chance"] = r.groupby("group", observed=True)["chance"].cummin()
    r["group"] = r["group"].astype(str)
    return r


def cutoffs(table: pd.DataFrame, level: float = 0.5) -> pd.DataFrame:
    """First week of silence at which a return is less likely than not."""
    r = table[table.chance < level].groupby("group")["week"].min()
    r = r.drop("1 order", errors="ignore")  # near a coin flip from day one, so no warning point applies
    return r.reindex(GROUPS).rename("lapse_week").rename_axis("group").reset_index()


def account_status(orders: pd.DataFrame, asof: pd.Timestamp, table: pd.DataFrame, cuts: pd.DataFrame,
                   ep: pd.DataFrame | None = None) -> pd.DataFrame:
    """Current state of every account as of one date.

    ep may be passed to avoid recomputing: order count and pace depend only on earlier orders.
    """
    ep = episodes(orders, asof) if ep is None else ep[ep["date"] <= asof]
    a = ep.groupby("account", observed=True).tail(1).set_index("account")
    last = ep["account"].map(a["date"])
    year = ep[ep["date"] > last - pd.Timedelta(days=365)].groupby("account", observed=True)["dollars"].sum()
    s = pd.DataFrame({"first_order": ep.groupby("account", observed=True)["date"].min(), "last_order": a["date"],
                      "orders": a["n"], "pace_days": a["pace"], "group": a["group"], "yearly": year})
    s["silent_days"] = (asof - s["last_order"]).dt.days
    s["silent_weeks"] = s["silent_days"] // 7
    s["lapse_week"] = s["group"].map(cuts.set_index("group")["lapse_week"])
    limit = (s["pace_days"] * OVERDUE_MULTIPLE).clip(lower=MIN_SILENT_DAYS).fillna(MIN_SILENT_DAYS)
    s["overdue_after_days"] = np.fmin(limit, s["lapse_week"] * 7)
    late = s.silent_days > s.overdue_after_days
    s["status"] = np.select([(s.orders == 1) & late, s.silent_weeks >= s.lapse_week, late],
                            ["One-time buyer", "Lapsed", "Overdue"], "Active")
    key = pd.MultiIndex.from_arrays([s["group"], s["silent_weeks"].clip(upper=MAX_WEEK)])
    s["chance"] = table.set_index(["group", "week"])["chance"].reindex(key).to_numpy()
    return s.reset_index()


def tidy_name(s: pd.Series) -> pd.Series:
    """Title case without turning RANDY'S into Randy'S."""
    return s.fillna("").str.title().str.replace(r"(?<=[A-Za-z])'S\b", "'s", regex=True)


def tidy_city(s: pd.Series) -> pd.Series:
    """Title case, with spacing variants (LECLAIRE, LE CLAIRE) merged into the most common spelling."""
    s = s.fillna("").str.strip()
    key = s.str.replace(r"[^A-Za-z0-9]", "", regex=True)
    best = s.groupby(key).agg(lambda x: x.value_counts().index[0])
    return tidy_name(key.map(best))
