"""Build order, store and brand tables from the raw Parquet files."""
from pathlib import Path

import duckdb

from brands import SPECIAL, brand_sql, load_rules

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / "data" / "raw" / "sales_*.parquet").as_posix()
OUT = ROOT / "data" / "processed"
LOW, HIGH = 100_000, 5_000_000


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"""CREATE TABLE items AS
        SELECT im_desc, {brand_sql()} AS brand, regexp_matches(im_desc, '{SPECIAL}') AS special
        FROM (SELECT DISTINCT im_desc FROM '{RAW}')""")
    # A store that gets a new number at the same address within 180 days is treated as the same store.
    con.execute(f"""CREATE TABLE store_span AS
        SELECT store_no, arg_max(store_name, ordered_on) store_name, arg_max(store_city, ordered_on) city,
               arg_max(county_name, ordered_on) county, arg_max(upper(trim(store_address)), ordered_on) addr,
               arg_max(store_zip_code, ordered_on) zip, min(ordered_on) first_any, max(ordered_on) last_any
        FROM '{RAW}' GROUP BY 1""")
    links = dict(con.execute("""SELECT a.store_no, min_by(b.store_no, b.first_any) FROM store_span a JOIN store_span b
        ON a.addr = b.addr AND a.zip = b.zip AND a.store_no <> b.store_no AND a.addr IS NOT NULL AND length(a.addr) > 5
        AND b.first_any BETWEEN a.last_any - 14 AND a.last_any + 180 AND b.last_any > a.last_any GROUP BY 1""").fetchall())

    def final(s):
        seen = set()
        while s in links and s not in seen:
            seen.add(s)
            s = links[s]
        return s

    con.execute("CREATE TABLE store_map (store_no VARCHAR, store_id VARCHAR)")
    con.executemany("INSERT INTO store_map VALUES (?, ?)", [(s, final(s)) for s in links] or [("", "")])
    con.execute("""CREATE TABLE stores AS SELECT coalesce(m.store_id, s.store_no) store_id,
        arg_max(store_name, last_any) store_name, arg_max(city, last_any) city, arg_max(county, last_any) county,
        min(first_any) first_any, max(last_any) last_any, count(*) numbers_used
        FROM store_span s LEFT JOIN store_map m USING (store_no) GROUP BY 1""")
    con.execute(f"""CREATE TABLE lines AS SELECT i.brand, coalesce(m.store_id, r.store_no) store_id, r.ordered_on,
        r.sales_dollars, r.sales_bottles FROM '{RAW}' r JOIN items i USING (im_desc)
        LEFT JOIN store_map m USING (store_no) WHERE i.brand IS NOT NULL AND NOT i.special""")
    con.execute(f"""CREATE TABLE brand_size AS SELECT brand,
        sum(sales_dollars) FILTER (year(ordered_on) = 2025) sales_2025 FROM lines GROUP BY 1""")
    con.register("rules", load_rules())
    con.execute(f"""CREATE TABLE brands AS SELECT r.brand, r.owner, r.ownership_check, r.note, round(b.sales_2025, 2) sales_2025,
        coalesce(b.sales_2025 BETWEEN {LOW} AND {HIGH}, false) AND r.ownership_check <> 'excluded' in_scope FROM rules r LEFT JOIN brand_size b USING (brand)""")
    con.execute("""CREATE TABLE orders AS SELECT brand, store_id, ordered_on, round(sum(sales_dollars), 2) dollars,
        sum(sales_bottles) bottles FROM lines JOIN brands USING (brand) WHERE in_scope GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""")
    for t in ("orders", "stores", "brands"):
        con.execute(f"COPY {t} TO '{(OUT / f'{t}.parquet').as_posix()}' (FORMAT parquet, COMPRESSION zstd)")

    n_match = con.execute("SELECT count(*) FROM (SELECT im_desc FROM items WHERE brand IS NOT NULL GROUP BY 1 HAVING count(DISTINCT brand) > 1)").fetchone()[0]
    a, b = con.execute("SELECT sum(sales_dollars) FROM lines JOIN brands USING (brand) WHERE in_scope").fetchone()[0], con.execute("SELECT sum(dollars) FROM orders").fetchone()[0]
    assert n_match == 0 and abs(a - b) < 50, (n_match, a, b)
    print("renumbered stores merged:", len(links), "| in-scope sales reconcile:", round(a), round(b))
    print("special-listing sales left out:", con.execute(f"SELECT round(sum(sales_dollars)) FROM '{RAW}' r JOIN items i USING (im_desc) JOIN brands b USING (brand) WHERE i.special AND in_scope").fetchone()[0])


if __name__ == "__main__":
    main()
