"""Локальный запуск той же обработки, которую вызывает DAG."""

import argparse
from pathlib import Path

from dags.cafe_revenue import read_day, save_report, summarize

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Выручка кофеен по данным CSV")
    parser.add_argument("--date", default="2026-12-24", help="День в формате ГГГГ-ММ-ДД")
    parser.add_argument("--input", type=Path, default=HERE / "data/orders.csv")
    parser.add_argument("--output-dir", type=Path, default=HERE / "reports")
    args = parser.parse_args()
    try:
        data = read_day(args.input, args.date)
        report = summarize(data, args.date)
        path = save_report(report, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{report['day']} | Оплачено: {report['paid_orders']} из {report['input_rows']}")
    print(f"Выручка: {report['revenue_rub']} руб.")
    print("Лидер по выручке:", ", ".join(report["leaders"]) or "нет продаж")
    pct = report["cancelled_pct"]
    print("Доля отмен:", f"{pct}%" if pct is not None else "нет данных")
    for cafe, totals in report["by_cafe"].items():
        print(
            f"  {cafe} | заказов: {totals['orders']} | выручка: {totals['revenue_rub']} руб."
            f" | средний чек: {totals['average_rub']} руб."
        )
    print(f"Отчёт: {path}")


if __name__ == "__main__":
    main()
