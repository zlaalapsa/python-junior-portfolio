import json
from pathlib import Path

import pytest

from sales_report.dags.cafe_revenue import kopecks, read_day, save_report, summarize

ROOT = Path(__file__).resolve().parents[1] / "sales_report"
SOURCE = ROOT / "data/orders.csv"
DAY = "2026-12-24"


def test_sales_example():
    report = summarize(read_day(SOURCE, DAY), DAY)
    assert report["input_rows"] == 14
    assert report["paid_orders"] == 9
    assert report["revenue_rub"] == "2245.00"
    assert report["by_cafe"]["Парк"] == {
        "orders": 3,
        "revenue_rub": "855.00",
        "average_rub": "285.00",
    }
    assert report["skipped"] == {"duplicate": 1, "invalid_amount": 2, "cancelled": 1, "refunded": 1}
    assert report == json.loads((ROOT / "examples/sales-2026-12-24.json").read_text("utf-8"))


def test_different_date():
    day = "2026-12-25"
    assert summarize(read_day(SOURCE, day), day)["revenue_rub"] == "315.00"


def test_no_orders():
    report = summarize([], DAY)
    assert report["paid_orders"] == 0
    assert report["revenue_rub"] == "0.00"


def test_precise_amounts():
    assert kopecks("0.1") + kopecks("0.20") == 30
    assert kopecks("17") == 1700


@pytest.mark.parametrize("amount", ["-1", "0", "2.001", "NaN", ""])
def test_reject_invalid_amounts(amount):
    with pytest.raises(ValueError):
        kopecks(amount)


def test_conflicting_duplicate():
    order = read_day(SOURCE, DAY)[0]
    with pytest.raises(ValueError, match="A102"):
        summarize([order, {**order, "status": "refunded"}], DAY)


def test_bad_csv(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("order_id,day\nx,2026-12-24\n", encoding="utf-8")
    with pytest.raises(ValueError, match="заголовок"):
        read_day(path, DAY)


def test_broken_date(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("order_id,day,cafe,amount,status\nx,2026-02-31,A,15,paid\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Строка 2"):
        read_day(path, DAY)


def test_repeat_run(tmp_path):
    report = summarize(read_day(SOURCE, DAY), DAY)
    path = save_report(report, tmp_path)
    result = path.read_bytes()
    assert save_report(report, tmp_path).read_bytes() == result
    assert list(tmp_path.iterdir()) == [path]


def test_cancellation_denominator():
    report = summarize(read_day(SOURCE, DAY), DAY)
    assert report["valid_orders"] == 11
    assert report["cancelled_pct"] == "9.09"
    assert report["leaders"] == ["Парк"]


def test_round_half_kopeck_up():
    order = read_day(SOURCE, DAY)[0]
    another = {**order, "order_id": "x", "amount": "210.51"}
    assert summarize([order, another], DAY)["by_cafe"]["Парк"]["average_rub"] == "210.51"


def test_leaders_tied():
    order = read_day(SOURCE, DAY)[0]
    another = {**order, "order_id": "y", "cafe": "Вокзал"}
    assert summarize([order, another], DAY)["leaders"] == ["Вокзал", "Парк"]


def test_no_leader_or_cancellation_ratio_without_orders():
    report = summarize([], DAY)
    assert report["cancelled_pct"] is None
    assert report["leaders"] == []


def test_all_cancelled():
    row = {**read_day(SOURCE, DAY)[0], "status": "cancelled"}
    report = summarize([row], DAY)
    assert report["cancelled_pct"] == "100.00"
    assert report["leaders"] == []
