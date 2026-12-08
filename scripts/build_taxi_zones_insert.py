#!/usr/bin/env python3
"""Build the one-paste ClickHouse INSERT for the official NYC taxi-zone lookup."""

from __future__ import annotations

import argparse
import csv
import io
import re
import urllib.request
from pathlib import Path

CSV_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
DEFAULT_DATABASE = "zaigla_oliver_yt_raw"
REQUIRED_COLUMNS = ["LocationID", "Borough", "Zone", "service_zone"]
EXPECTED_ROWS = 265


def sql_text(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def load_rows(csv_url: str) -> list[dict[str, str]]:
    with urllib.request.urlopen(csv_url, timeout=30) as response:
        text = response.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    missing = [column for column in REQUIRED_COLUMNS if column not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"CSV is missing required columns: {missing}")
    return rows


def validate_rows(rows: list[dict[str, str]]) -> None:
    if len(rows) != EXPECTED_ROWS:
        raise ValueError(f"expected {EXPECTED_ROWS} rows, got {len(rows)}")

    ids: list[int] = []
    for index, row in enumerate(rows, start=2):
        for column in REQUIRED_COLUMNS:
            if not row.get(column, "").strip():
                raise ValueError(f"empty {column} on CSV line {index}")
        try:
            location_id = int(row["LocationID"])
        except ValueError as exc:
            raise ValueError(f"non-integer LocationID on CSV line {index}: {row['LocationID']!r}") from exc
        ids.append(location_id)

    if len(set(ids)) != len(ids):
        raise ValueError("duplicate LocationID values in source CSV")
    if min(ids) != 1 or max(ids) != EXPECTED_ROWS:
        raise ValueError(f"expected LocationID range 1..{EXPECTED_ROWS}, got {min(ids)}..{max(ids)}")
    missing_ids = sorted(set(range(1, EXPECTED_ROWS + 1)) - set(ids))
    if missing_ids:
        raise ValueError(f"missing LocationID values: {missing_ids}")


def clickhouse_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise argparse.ArgumentTypeError(
            "database must be an unquoted ClickHouse identifier containing only letters, digits, and underscores"
        )
    return value


def build_insert(rows: list[dict[str, str]], database: str = DEFAULT_DATABASE) -> str:
    values = [
        f"({int(row['LocationID'])}, {sql_text(row['Borough'])}, {sql_text(row['Zone'])}, {sql_text(row['service_zone'])})"
        for row in rows
    ]
    return (
        f"INSERT INTO {database}.taxi_zones\n"
        "    (LocationID, Borough, Zone, service_zone)\n"
        "VALUES\n"
        + ",\n".join(values)
        + ";\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv-url", default=CSV_URL)
    parser.add_argument("--database", default=DEFAULT_DATABASE, type=clickhouse_identifier)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("taxi_zones_insert.sql"))
    args = parser.parse_args()

    rows = load_rows(args.csv_url)
    validate_rows(rows)
    sql = build_insert(rows, args.database)
    args.output.write_text(sql, encoding="utf-8")
    print(f"wrote {args.output} with {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
