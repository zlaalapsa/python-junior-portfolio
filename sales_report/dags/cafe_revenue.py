"""Расчёт выручки за день. Не требует установленного Airflow."""

import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

COLUMNS = {"order_id", "day", "cafe", "amount", "status"}


def read_day(source: Path, day: str) -> list[dict]:
    """Без корректной даты нельзя решить, к какому дню относится строка."""
    target = date.fromisoformat(day)
    orders = []
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if (
            not reader.fieldnames
            or set(reader.fieldnames) != COLUMNS
            or len(reader.fieldnames) != 5
        ):
            raise ValueError("Проверьте заголовок CSV: " + ", ".join(sorted(COLUMNS)))
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Строка {reader.line_num}: неверное число полей")
            try:
                order_day = date.fromisoformat(row["day"].strip())
            except ValueError as exc:
                raise ValueError(f"Строка {reader.line_num}: неверная дата") from exc
            if order_day == target:
                orders.append({k: v.strip() for k, v in row.items()})
    return orders


def kopecks(value: str) -> int:
    """Сумма всегда положительна. Плавающая точка для денег не нужна."""
    if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", value):
        raise ValueError("Некорректная сумма")
    rubles, _, fraction = value.partition(".")
    amount = int(rubles) * 100 + int(fraction.ljust(2, "0"))
    if amount == 0:
        raise ValueError("Сумма равна нулю")
    return amount


def two_decimals(value: int) -> str:
    return f"{value // 100}.{value % 100:02d}"


def rounded_ratio(numerator: int, denominator: int) -> int:
    """Округление до целого вверх при равенстве половине."""
    whole, remainder = divmod(numerator, denominator)
    return whole + int(2 * remainder >= denominator)


def summarize(orders: list[dict], day: str) -> dict:
    """Один заказ — один итоговый статус. Конфликт требует проверки источника."""
    seen = {}
    counts, amounts, skipped = Counter(), Counter(), Counter()
    for row in orders:
        key, cafe, status = row["order_id"], row["cafe"], row["status"]
        if not key or not cafe or status not in {"paid", "cancelled", "refunded"}:
            skipped["invalid_order"] += 1
            continue
        if key in seen:
            if seen[key] != row:
                raise ValueError(f"Противоречивые записи для заказа {key}")
            skipped["duplicate"] += 1
            continue
        seen[key] = row
        try:
            amount = kopecks(row["amount"])
        except ValueError:
            skipped["invalid_amount"] += 1
            continue
        if status != "paid":
            skipped[status] += 1
            continue
        counts[cafe] += 1
        amounts[cafe] += amount
    paid = sum(counts.values())
    valid = paid + skipped["cancelled"] + skipped["refunded"]
    # 100 процентов равны 10 000 сотым долям процента.
    cancellation = rounded_ratio(skipped["cancelled"] * 10_000, valid) if valid else None
    best = max(amounts.values(), default=0)
    return {
        "day": date.fromisoformat(day).isoformat(),
        "input_rows": len(orders),
        "valid_orders": valid,
        "paid_orders": paid,
        "cancelled_pct": two_decimals(cancellation) if cancellation is not None else None,
        "leaders": sorted(name for name, value in amounts.items() if value == best),
        "revenue_rub": two_decimals(sum(amounts.values())),
        "by_cafe": {
            name: {
                "orders": counts[name],
                "revenue_rub": two_decimals(amounts[name]),
                "average_rub": two_decimals(rounded_ratio(amounts[name], counts[name])),
            }
            for name in sorted(counts)
        },
        "skipped": dict(sorted(skipped.items())),
    }


def save_report(report: dict, folder: Path) -> Path:
    day = date.fromisoformat(report["day"]).isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"sales-{day}.json"
    # Новый файл заменит старый только после полного сохранения.
    with NamedTemporaryFile("w", dir=folder, encoding="utf-8", delete=False) as temp:
        path = Path(temp.name)
        json.dump(report, temp, ensure_ascii=False, indent=2)
        temp.write("\n")
    path.replace(target)
    return target
