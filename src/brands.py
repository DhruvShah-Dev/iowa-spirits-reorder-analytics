"""Brand rules: one regex per brand, applied to product descriptions under any vendor number."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
# Listing prefixes used for items that are not part of a normal reorder cycle.
SPECIAL = r"^(HA|SOOH|BP|CM|SO)\s"
PREFIX = r"^(?:(?:HA|SOOH|BP|CM|SO)\s+)?"


def load_rules() -> pd.DataFrame:
    return pd.read_csv(ROOT / "config" / "brands.csv", dtype=str, keep_default_na=False)


def brand_sql(col: str = "im_desc") -> str:
    """CASE expression giving the first matching brand, or NULL."""
    whens = " ".join(
        f"WHEN regexp_matches({col}, '{PREFIX}(?:{r.pattern})') THEN '{r.brand.replace(chr(39), chr(39) * 2)}'"
        for r in load_rules().itertuples()
    )
    return f"CASE {whens} END"
