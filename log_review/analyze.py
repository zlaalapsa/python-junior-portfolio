"""Построчная проверка журнала сервисов и поиск частых ошибок."""

import argparse
import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DEMO = Path(__file__).resolve().parent / "examples/events.jsonl"
LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


@dataclass(frozen=True)
class Event:
    service: str
    level: str
    code: str
    time: datetime

    @classmethod
    def parse(cls, line: str):
        data = json.loads(line)
        fields = ("time", "service", "level", "code")
        if not isinstance(data, dict) or not all(isinstance(data.get(k), str) for k in fields):
            raise ValueError("Неполная запись")
        timestamp = datetime.strptime(data["time"], "%Y-%m-%dT%H:%M:%SZ")
        if data["level"] not in LEVELS:
            raise ValueError("Неизвестный уровень")
        for key in ("service", "code"):
            if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", data[key]):
                raise ValueError("Неверное имя сервиса или код события")
        return cls(data["service"], data["level"], data["code"], timestamp)


def ranked(counts: Counter) -> dict:
    # При равных частотах порядок не зависит от расположения строк в файле.
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def analyze(lines: Iterable[str], service: str | None = None, code: str | None = None) -> dict:
    selected = invalid = total = critical = 0
    first_errors = {}
    bad_lines = []
    by_code, by_service = Counter(), Counter()
    for number, line in enumerate(lines, start=1):
        total += 1
        try:
            event = Event.parse(line)
        except ValueError:
            invalid += 1
            if len(bad_lines) < 5:
                bad_lines.append(number)
            continue
        if service is not None and service != event.service:
            continue
        if code is not None and code != event.code:
            continue
        selected += 1
        if event.level in {"ERROR", "CRITICAL"}:
            if event.level == "CRITICAL":
                critical += 1
            first = first_errors.get(event.service)
            if first is None or event.time < first:
                first_errors[event.service] = event.time
            by_code[event.code] += 1
            by_service[event.service] += 1
    return {
        "lines": total,
        "invalid": invalid,
        "first_invalid_lines": bad_lines,
        "service": service,
        "code": code,
        "selected": selected,
        "critical": critical,
        "first_error_utc": {
            name: time.isoformat() + "Z" for name, time in sorted(first_errors.items())
        },
        "errors": sum(by_code.values()),
        "by_service": ranked(by_service),
        "by_code": ranked(by_code),
    }


def print_summary(report: dict):
    print(f"Строк в файле: {report['lines']}. Некорректных: {report['invalid']}.")
    if report["invalid"]:
        print("Примеры номеров строк:", ", ".join(map(str, report["first_invalid_lines"])))
    print(f"Сервис: {report['service'] or 'все'}. Событий после отбора: {report['selected']}.")
    if report["code"]:
        print("Фильтр по коду:", report["code"])
    print(f"Ошибок: {report['errors']}. Из них критических: {report['critical']}.")
    if report["errors"]:
        for key, label in [("by_service", "По сервисам"), ("by_code", "По кодам")]:
            print(label)
            for name, count in report[key].items():
                print(f"  {name}: {count}")
        print("Первая ошибка по каждому сервису (UTC)")
        for name, timestamp in report["first_error_utc"].items():
            print(f"  {name}: {timestamp}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Сводка ошибок из файла JSON Lines")
    parser.add_argument("file", nargs="?", type=Path, default=DEMO)
    parser.add_argument("--service", help="Выбрать сервис по имени")
    parser.add_argument("--code", help="Выбрать события по коду")
    parser.add_argument("--json", action="store_true", help="Вывести JSON")
    parser.add_argument("--fail-at", type=int, help="Вернуть код 1 при таком числе ошибок и выше")
    args = parser.parse_args(argv)
    if args.fail_at is not None and args.fail_at < 1:
        parser.error("Порог должен быть положительным")
    try:
        with args.file.open(encoding="utf-8-sig") as stream:
            report = analyze(stream, args.service, args.code)
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_summary(report)
    if args.fail_at is not None and report["errors"] >= args.fail_at:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
