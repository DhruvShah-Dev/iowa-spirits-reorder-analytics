"""Download Iowa liquor sales by year, check them, and store them as Parquet.

Usage: python src/download.py [year ...]
"""
import json
import sys
import tempfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATASETS = {2023: 1260, 2024: 1261, 2025: 1262, 2026: 1263}
URL = "https://idh-be.iowa.gov/api/v1/datasets/{}/rows.csv"
COLUMNS = [
    "invoice_id", "ordered_on", "store_no", "store_name", "store_address", "store_city",
    "store_zip_code", "county_fips_code", "county_name", "category_code", "category_name",
    "vendor_number", "vendor_name", "item_no", "im_desc", "pack", "bottle_volume_ml",
    "state_bottle_cost", "state_bottle_retail", "sales_bottles", "sales_dollars",
    "sales_liters", "sales_gallons",
]


def fetch(year: int) -> dict:
    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / f"sales_{year}.parquet"
    with tempfile.TemporaryDirectory(dir=RAW) as tmp:
        tmp = Path(tmp)
        archive = tmp / "rows.zip"
        req = urllib.request.Request(URL.format(DATASETS[year]), headers={"User-Agent": "python-urllib"})
        with urllib.request.urlopen(req, timeout=120) as r, open(archive, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        with zipfile.ZipFile(archive) as z:
            bad = z.testzip()
            if bad:
                raise ValueError(f"{year}: corrupt part {bad}")
            parts = []
            for i, info in enumerate(n for n in z.infolist() if n.filename.endswith(".csv")):
                part = tmp / f"part{i}.csv"  # own name, never the archive's path
                with z.open(info) as src, open(part, "wb") as dst:
                    while chunk := src.read(1 << 20):
                        dst.write(chunk)
                with open(part, encoding="utf-8-sig") as f:
                    header = f.readline().strip().split(",")
                if header != COLUMNS:
                    raise ValueError(f"{year}: unexpected columns {header}")
                parts.append(part.as_posix())
        numeric = {"pack", "bottle_volume_ml", "state_bottle_cost", "state_bottle_retail",
                   "sales_bottles", "sales_dollars", "sales_liters", "sales_gallons"}
        types = {c: "DOUBLE" if c in numeric else "DATE" if c == "ordered_on" else "VARCHAR" for c in COLUMNS}
        con = duckdb.connect()
        con.execute("SET threads=2")
        con.read_csv(parts, header=True, columns=types, quotechar='"', escapechar='"').create_view("v")
        con.execute(f"COPY (SELECT * FROM v) TO '{out.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
        rows, lo, hi, dollars, nulls, off = con.execute(
            f"""SELECT count(*), min(ordered_on), max(ordered_on), sum(sales_dollars),
                count(*) FILTER (ordered_on IS NULL OR store_no IS NULL OR item_no IS NULL OR sales_dollars IS NULL),
                count(*) FILTER (year(ordered_on) <> {year}) FROM '{out.as_posix()}'""").fetchone()
        con.close()
    if off or nulls:
        print(f"WARNING {year}: {off} rows outside the year, {nulls} rows with missing keys")
    return {"year": year, "dataset": DATASETS[year], "rows": rows, "first": str(lo), "last": str(hi),
            "dollars": round(dollars, 2), "missing_keys": nulls, "outside_year": off}


if __name__ == "__main__":
    years = [int(a) for a in sys.argv[1:]] or list(DATASETS)
    with ThreadPoolExecutor(2) as ex:
        info = list(ex.map(fetch, years))
    path = ROOT / "data" / "source_manifest.json"
    old = {m["year"]: m for m in json.loads(path.read_text())} if path.exists() else {}
    old.update({m["year"]: m for m in info})
    path.write_text(json.dumps([old[y] for y in sorted(old)], indent=2))
    for m in info:
        print(m)
