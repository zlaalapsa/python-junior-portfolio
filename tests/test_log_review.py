import json

import pytest

from log_review.analyze import DEMO, analyze, main


def sample():
    return DEMO.read_text(encoding="utf-8").splitlines()


def test_summary():
    report = analyze(iter(sample()))
    assert report["lines"] == 12
    assert report["errors"] == 5
    assert report["first_invalid_lines"] == [7, 10]
    assert report["by_code"] == {"DB_TIMEOUT": 3, "DATA_MISSING": 1, "CSV_HEADER": 1}
    assert report == json.loads(DEMO.with_name("summary.json").read_text("utf-8"))


def test_filter():
    report = analyze(sample(), "payments")
    assert report["selected"] == 4
    assert report["by_service"] == {"payments": 3}
    assert report["invalid"] == 2


def test_missing_service():
    assert analyze(sample(), "unknown")["selected"] == 0


def test_empty_file():
    assert analyze([])["errors"] == 0


def test_invalid_input_is_bounded():
    report = analyze(["{", "null", "[]", "42", "", "{}", '{"service": "orders"}'])
    assert report["invalid"] == 7
    assert report["first_invalid_lines"] == [1, 2, 3, 4, 5]


def test_time_and_level():
    first = sample()[0]
    assert analyze([first.replace("INFO", "NOTICE"), first.replace("2026", "oops")])["invalid"] == 2


def test_warning_excluded():
    assert analyze([sample()[2]])["errors"] == 0


def test_ties_use_name():
    summary = analyze(reversed(sample()))
    assert list(summary["by_service"]) == ["payments", "orders", "report"]


def test_threshold_inclusive(capsys):
    assert main(["--json", "--service", "payments", "--fail-at", "3"]) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["errors"] == 3
    assert main(["--fail-at", "6"]) == 0


def test_invalid_threshold():
    with pytest.raises(SystemExit) as error:
        main(["--fail-at", "0"])
    assert error.value.code == 2


def test_first_by_time_even_when_reversed():
    assert analyze(reversed(sample()))["first_error_utc"] == {
        "orders": "2026-12-24T10:00:15Z",
        "report": "2026-12-24T10:00:10Z",
        "payments": "2026-12-24T10:00:05Z",
    }


def test_critical_counted_only_once():
    report = analyze(sample(), code="DB_TIMEOUT")
    assert report["critical"] == 1
    assert report["errors"] == 3
    assert report["selected"] == 3


def test_combine_filters():
    result = analyze(sample(), service="orders", code="DB_TIMEOUT")
    assert result["errors"] == 0
    assert result["critical"] == 0
    assert result["first_error_utc"] == {}


def test_code_cli(capsys):
    assert main(["--code", "CSV_HEADER", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["by_service"] == {"report": 1}
