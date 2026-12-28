"""Ежедневный отчёт по кофейням, Apache Airflow 3.1."""

from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import dag, get_current_context, task
from cafe_revenue import read_day, save_report, summarize

PROJECT = Path(__file__).resolve().parents[1]


@dag(
    dag_id="daily_cafe_sales",
    schedule="0 0 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    params={"report_date": None},
    tags=["portfolio", "sales"],
)
def daily_cafe_sales():
    @task
    def select_orders():
        context = get_current_context()
        # На плановом запуске берём предыдущий календарный день UTC.
        day = context["params"]["report_date"]
        if not day:
            end = context["data_interval_end"]
            day = (end - timedelta(days=1)).date().isoformat()
        return {"day": day, "rows": read_day(PROJECT / "data/orders.csv", day)}

    @task
    def calculate(batch):
        return summarize(batch["rows"], batch["day"])

    @task
    def export_json(report):
        return str(save_report(report, PROJECT / "reports"))

    export_json(calculate(select_orders()))


sales_dag = daily_cafe_sales()
