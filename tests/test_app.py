import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app" / "streamlit_app.py")
AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
pytestmark = pytest.mark.skipif(not (ROOT / "data/processed/accounts.parquet").exists(), reason="run the pipeline first")


def run(upload: bytes | None = None):
    at = AppTest.from_file(APP, default_timeout=60).run()
    if upload is not None:
        at.segmented_control[0].set_value("Your orders").run()
        at.file_uploader[0].upload("o.csv", upload, "text/csv").run()
    return at


@pytest.mark.parametrize("brand", ["Cedar Ridge", "Cody Road", "Ole Smoky"])
def test_brand_numbers_match_summary(brand):
    import pandas as pd
    at = run()
    at.selectbox[0].select(brand).run()
    assert not at.exception
    b = pd.read_csv(ROOT / "data/processed/brand_summary.csv").set_index("brand").loc[brand]
    want = [f"${b.revenue_12m:,.0f}", f"{int(b.active_accounts):,}", f"{int(b.overdue_accounts):,}", f"${b.overdue_yearly:,.0f}", f"{b.top10_share:.0%}"]
    assert [m.value for m in at.metric] == want


def test_account_lookup_opens_on_the_largest_overdue_account_and_changes():
    at = run()
    box = at.selectbox[1]
    assert box.value == box.options[0]
    for name in (box.options[1], box.options[-1]):
        at.selectbox[1].select(name).run()
        assert not at.exception and at.selectbox[1].value == name


def test_every_pace_draws():
    at = run()
    for g in at.selectbox[2].options:
        at.selectbox[2].select(g).run()
        assert not at.exception


def test_good_upload():
    at = run(b"Account,Date,Amount\nA,2026-01-05,100\nA,2026-01-12,$1,\n" .replace(b"$1,", b"50") + b"A,2026-01-19,70\nA,2026-01-26,70\nB,2026-03-09,20\nB,bad,20\n")
    assert not at.exception and not at.error
    assert at.metric[2].value == "1" and "1 row skipped" in at.warning[0].value


@pytest.mark.parametrize("raw", [b"", b"x,y\n1,2\n", b"account,date,amount\nA,nope,5\n", b"\xff\xfe\x00junk", b"account,date,amount\nA,2026-01-01,-5\n"])
def test_bad_upload_gives_a_message(raw):
    at = run(raw)
    assert not at.exception and at.error
