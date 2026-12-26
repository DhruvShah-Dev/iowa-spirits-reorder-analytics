"""Compare a recalculated workbook with the Python logic, account by account."""
import sys

import warnings

import openpyxl
import pandas as pd

import reorder as R
from build_excel import FIRST, P, SHOW

warnings.filterwarnings("ignore", module="openpyxl")
wb = openpyxl.load_workbook(sys.argv[1], data_only=True)
bad = [(n, c.coordinate, c.value) for n in wb.sheetnames for row in wb[n].iter_rows() for c in row if isinstance(c.value, str) and len(c.value) > 1 and c.value.startswith("#")]
o = pd.DataFrame([r[:3] for r in wb["Orders"].iter_rows(min_row=2, values_only=True) if r[0]], columns=["account", "date", "dollars"])
o["date"], o["dollars"], o["account"] = pd.to_datetime(o.date, errors="coerce").dt.normalize(), pd.to_numeric(o.dollars, errors="coerce"), o.account.astype(str)
o = R.clean_orders(o.dropna())
py = R.account_status(o, o.date.max(), pd.read_csv(P / "return_table.csv"), pd.read_csv(P / "warning_points.csv")).set_index("account")
rows = [r[:10] for r in wb["Accounts"].iter_rows(min_row=2, values_only=True) if r[0]]
x = pd.DataFrame([(str(r[0]), *r[1:]) for r in rows], columns=["account", "last", "orders", "pace", "group", "weeks", "yearly", "chance", "lapse", "status"]).set_index("account")
j = py.join(x.add_suffix("_x"))
res = {"error cells": len(bad), "accounts python/excel": (len(py), len(x)), "status differs": int((j.status != j.status_x).sum()), "orders differ": int((j.orders != j.orders_x).sum()),
       "pace differs": int(((j.pace_days - pd.to_numeric(j.pace_x, errors="coerce")).abs() > 1e-6).sum()), "yearly differs": int(((j.yearly - pd.to_numeric(j.yearly_x)).abs() > 0.01).sum()),
       "chance differs": int(((j.chance - pd.to_numeric(j.chance_x)).abs() > 1e-6).sum())}
print(res, bad[:3])
cl, ca = wb["Call List"], wb["Calc"]
want = py[py.status == "Overdue"].sort_values("yearly", ascending=False)
rows = [r for r in range(FIRST, FIRST + SHOW) if cl.cell(r, 3).value and len(want)]
got, sales = [str(cl.cell(r, 3).value) for r in rows], [round(cl.cell(r, 9).value, 2) for r in rows]
order_ok = sales == want.yearly.round(2).head(SHOW).tolist() and set(got) <= set(want.index)
print("overdue", ca["H3"].value, len(want), "| list matches (ties may swap):", order_ok, "| note:", cl["B2"].value)
fails = [k for k, v in res.items() if "differ" in k and v] + ["error cells"] * bool(bad) + ["call list"] * (not order_ok)
if len(sys.argv) > 2:  # brand name: compare the dashboard with the published figures
    b = pd.read_csv(P / "brand_summary.csv").set_index("brand").loc[sys.argv[2]]
    a = pd.read_parquet(P / "accounts.parquet").query("brand == @sys.argv[2] and silence_status == 'Overdue'")  # an order file cannot show that a store stopped buying all spirits
    db = wb["Dashboard"]
    for label, cell, value in [("sales", "B5", b.revenue_12m), ("active", "E5", b.active_accounts), ("overdue", "H5", len(a)), ("overdue sales", "K5", a.yearly.sum()), ("top 10%", "N5", b.top10_share)]:
        ok = abs(db[cell].value - value) < 0.01
        print(f"dashboard {label}: {db[cell].value:,.2f} vs {value:,.2f}", "ok" if ok else "DIFFERENT")
        fails += [] if ok else [label]
sys.exit(", ".join(fails) or 0)
