import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import analyze as A
import reorder as R

T0 = pd.Timestamp("2024-01-01")


def orders(account, days, dollars=100.0):
    return pd.DataFrame({"account": account, "date": [T0 + pd.Timedelta(days=d) for d in days], "dollars": dollars})


@pytest.fixture
def table():
    return pd.DataFrame([(g, w, max(0.0, 0.95 - 0.03 * w)) for g in R.GROUPS for w in range(R.MAX_WEEK + 1)], columns=["group", "week", "chance"])


def status(o, day, table):
    c = R.clean_orders(o)
    return R.account_status(c, T0 + pd.Timedelta(days=day), table, R.cutoffs(table)).set_index("account")


def test_same_day_rows_merge_and_returns_are_not_orders():
    o = pd.concat([orders("a", [0, 0, 7]), orders("a", [14], -50.0)])
    c = R.clean_orders(o)
    assert len(c) == 2 and c.dollars.tolist() == [200.0, 100.0]


def test_gap_and_pace_use_only_earlier_orders():
    e = R.episodes(R.clean_orders(orders("a", [0, 7, 14, 21, 100])), T0 + pd.Timedelta(days=120))
    assert e.gap.tolist()[:4] == [7, 7, 7, 79] and np.isnan(e.gap.iloc[4])
    assert e.pace.iloc[3] == 7 and e.pace.iloc[:3].isna().all()
    assert e.group.tolist()[:4] == ["1 order", "2-3 orders", "2-3 orders", "Weekly"]


def test_one_accounts_history_does_not_leak_into_another():
    e = R.episodes(R.clean_orders(pd.concat([orders("a", [0, 7, 14, 21]), orders("b", [30])])), T0 + pd.Timedelta(days=60))
    b = e[e.account == "b"].iloc[0]
    assert b.n == 1 and np.isnan(b.pace) and np.isnan(b.gap) and b.group == "1 order"


def test_return_table_ignores_unfinished_follow_up():
    c = R.clean_orders(pd.concat([orders("back", [0, 30]), orders("gone", [0]), orders("recent", [300])]))
    t = R.return_table(R.episodes(c, T0 + pd.Timedelta(days=365)))
    r = t[(t.group == "1 order") & (t.week == 0)].iloc[0]
    assert r.n == 2 and r.chance == 0.5


def test_chance_never_rises_with_silence():
    rng = np.random.default_rng(1)
    c = R.clean_orders(pd.concat([orders(str(i), np.cumsum(rng.integers(3, 90, 12))) for i in range(60)]))
    t = R.return_table(R.episodes(c, c.date.max()))
    assert (t.groupby("group").chance.diff().dropna() <= 1e-12).all()


def test_statuses(table):
    weekly = orders("w", [0, 7, 14, 21, 28])
    assert status(weekly, 56, table).status["w"] == "Active"      # 28 days, not past the four-week floor
    assert status(weekly, 57, table).status["w"] == "Overdue"     # 29 days
    assert status(weekly, 28 + 7 * 20, table).status["w"] == "Lapsed"
    one = orders("o", [0])
    assert status(one, 20, table).status["o"] == "Active"
    assert status(one, 400, table).status["o"] == "One-time buyer"


def test_yearly_revenue_counts_the_year_before_the_last_order(table):
    assert status(orders("a", [0, 300, 400, 500]), 900, table).yearly["a"] == 300


def brand_frame(silent_from, silent_to, n=40):
    rows = [("B", f"s{i}", T0 + pd.Timedelta(weeks=w)) for w in range(60) for i in range(n) if not silent_from <= w < silent_to]
    d = pd.DataFrame(rows, columns=["brand", "store_id", "date"]).assign(dollars=10.0)
    return d


def test_supply_gap_found_and_marked_finished():
    g = A.supply_gaps(brand_frame(30, 36), T0 + pd.Timedelta(weeks=59))
    assert len(g) == 1 and g.weeks[0] == 6 and not g.ongoing[0]


def test_supply_gap_still_running():
    g = A.supply_gaps(brand_frame(55, 60), T0 + pd.Timedelta(weeks=59))
    assert len(g) == 1 and g.ongoing[0]


def test_two_quiet_weeks_are_not_a_supply_gap():
    assert A.supply_gaps(brand_frame(30, 32), T0 + pd.Timedelta(weeks=59)).empty


# Checks on the real build
P = A.OUT


@pytest.mark.skipif(not (P / "accounts.parquet").exists(), reason="run build.py and analyze.py first")
def test_real_tables_agree():
    s, o = pd.read_parquet(P / "accounts.parquet"), pd.read_parquet(P / "orders.parquet")
    f = pd.read_parquet(P / "model" / "FactSales.parquet")
    assert abs(f.dollars.sum() - o.dollars.sum()) < 1
    assert not s.duplicated(["brand", "store_id"]).any()
    b = pd.read_csv(P / "brand_summary.csv")
    cols = [c for c in b if c.endswith("_accounts") and c != "top_accounts"]
    assert b[cols].to_numpy().sum() == len(s)
    top = s[s.status == "Overdue"].sort_values("yearly", ascending=False).groupby("brand").head(1)
    assert (top.call_rank == 1).all()
