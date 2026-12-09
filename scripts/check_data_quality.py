#!/usr/bin/env python3
"""Run data-quality checks for the NYC taxi dbt/ClickHouse pipeline.

The defaults target the local Docker sandbox used in this repository. For a remote
school ClickHouse use --host clickhouse.pochop.it --scheme https and provide the
password through CLICKHOUSE_PASSWORD.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class ScalarCheck:
    name: str
    sql: str
    expected: str
    severity: str = "FAIL"


@dataclass
class TypeCheck:
    name: str
    database: str
    table: str
    column: str
    predicate: Callable[[str], bool]
    expected_description: str


def without_nullable(type_name: str) -> str:
    if type_name.startswith("Nullable(") and type_name.endswith(")"):
        return type_name[len("Nullable(") : -1]
    return type_name


def is_integer_type(type_name: str) -> bool:
    return bool(re.fullmatch(r"U?Int(8|16|32|64|128|256)", without_nullable(type_name)))


def is_string_type(type_name: str) -> bool:
    inner = without_nullable(type_name)
    if inner == "String":
        return True
    if inner.startswith("LowCardinality(") and inner.endswith(")"):
        return without_nullable(inner[len("LowCardinality(") : -1]) == "String"
    return False


def is_date_type(type_name: str) -> bool:
    return without_nullable(type_name) in {"Date", "Date32"}


def is_datetime_type(type_name: str) -> bool:
    inner = without_nullable(type_name)
    if inner == "DateTime" or re.fullmatch(r"DateTime\('[^']+'\)", inner):
        return True
    return bool(re.fullmatch(r"DateTime64\(\d+(,\s*'[^']+')?\)", inner))


def is_float_type(type_name: str) -> bool:
    inner = without_nullable(type_name)
    if inner in {"Float32", "Float64"}:
        return True
    return bool(
        re.fullmatch(r"Decimal(32|64|128|256)\(\d+\)", inner)
        or re.fullmatch(r"Decimal\(\d+,\s*\d+\)", inner)
    )


def clickhouse_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise argparse.ArgumentTypeError(
            "database prefix must be an unquoted ClickHouse identifier part "
            "containing only letters, digits, and underscores, starting with a letter or underscore"
        )
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scheme", default="http", choices=["http", "https"])
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=18123)
    parser.add_argument("--user", default="student")
    parser.add_argument("--password", default=os.environ.get("CLICKHOUSE_PASSWORD"))
    parser.add_argument("--prefix", default="student_yt", type=clickhouse_identifier, help="database prefix before _raw/_staging/_marts")
    parser.add_argument("--timeout", type=int, default=20)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if not args.password:
        build_parser().error("provide CLICKHOUSE_PASSWORD or --password")
    raw = f"{args.prefix}_raw"
    staging = f"{args.prefix}_staging"
    marts = f"{args.prefix}_marts"

    def scalar_checks() -> list[ScalarCheck]:
        return [
            ScalarCheck(
                "raw taxi_zones row count is exactly 265",
                f"SELECT count() FROM {raw}.taxi_zones",
                "265",
            ),
            ScalarCheck(
                "raw taxi_zones has no duplicate LocationID",
                f"SELECT count() - uniqExact(LocationID) FROM {raw}.taxi_zones",
                "0",
            ),
            ScalarCheck(
                "raw taxi_zones has no zero IDs or empty text fields",
                f"""
                SELECT count()
                FROM {raw}.taxi_zones
                WHERE coalesce(LocationID = 0, 1) = 1
                   OR coalesce(empty(Borough), 1) = 1
                   OR coalesce(empty(Zone), 1) = 1
                   OR coalesce(empty(service_zone), 1) = 1
                """,
                "0",
            ),
            ScalarCheck(
                "raw taxi_zones has no missing IDs in range 1..265",
                f"""
                SELECT count()
                FROM numbers(1, 265)
                WHERE number NOT IN (SELECT LocationID FROM {raw}.taxi_zones)
                """,
                "0",
            ),
            ScalarCheck(
                "raw taxi_zones keeps the two official placeholder rows",
                f"""
                SELECT count()
                FROM {raw}.taxi_zones
                WHERE Borough IN ('Unknown', 'N/A')
                   OR Zone = 'N/A'
                   OR service_zone = 'N/A'
                """,
                "2",
                severity="INFO",
            ),
            ScalarCheck(
                "raw taxi_zones duplicate zone names match official lookup",
                f"""
                SELECT count()
                FROM (
                    SELECT Zone, count() AS rows_per_name
                    FROM {raw}.taxi_zones
                    GROUP BY Zone
                    HAVING rows_per_name > 1
                )
                """,
                "2",
                severity="INFO",
            ),
            ScalarCheck(
                "staging stg_taxi_zones row count is exactly 265",
                f"SELECT count() FROM {staging}.stg_taxi_zones",
                "265",
            ),
            ScalarCheck(
                "staging yellow rows obey validity filters",
                f"""
                SELECT count()
                FROM {staging}.stg_nyc_yellow_taxi
                WHERE pickup_location_id <= 0
                   OR dropoff_location_id <= 0
                   OR coalesce(isFinite(celkem_usd), 0) = 0
                   OR celkem_usd <= 0
                   OR coalesce(isFinite(vzdalenost_mil), 0) = 0
                   OR vzdalenost_mil <= 0
                   OR coalesce(isFinite(sazba_usd), 0) = 0
                   OR sazba_usd <= 0
                   OR coalesce(isFinite(dysko_usd), 0) = 0
                   OR dysko_usd < 0
                   OR dropoff_cas <= pickup_cas
                """,
                "0",
            ),
            ScalarCheck(
                "marts dim_zones row count is exactly 265",
                f"SELECT count() FROM {marts}.dim_zones",
                "265",
            ),
            ScalarCheck(
                "marts dim_zones has no duplicate location_id",
                f"SELECT count() - uniqExact(location_id) FROM {marts}.dim_zones",
                "0",
            ),
            ScalarCheck(
                "marts dim_zones has no zero IDs or empty text fields",
                f"""
                SELECT count()
                FROM {marts}.dim_zones
                WHERE coalesce(location_id = 0, 1) = 1
                   OR coalesce(empty(borough), 1) = 1
                   OR coalesce(empty(zone_name), 1) = 1
                   OR coalesce(empty(service_zone), 1) = 1
                """,
                "0",
            ),
            ScalarCheck(
                "marts dim_zones has no missing IDs in range 1..265",
                f"""
                SELECT count()
                FROM numbers(1, 265)
                WHERE number NOT IN (SELECT location_id FROM {marts}.dim_zones)
                """,
                "0",
            ),
            ScalarCheck(
                "fact table has no null day or pickup-zone keys",
                f"""
                SELECT count()
                FROM {marts}.fct_daily_zone_metrics
                WHERE isNull(datum_jizdy)
                   OR isNull(pickup_location_id)
                """,
                "0",
            ),
            ScalarCheck(
                "fact table has no duplicate day/pickup-zone rows",
                f"""
                SELECT count()
                FROM (
                    SELECT datum_jizdy, pickup_location_id, count() AS rows_per_key
                    FROM {marts}.fct_daily_zone_metrics
                    GROUP BY datum_jizdy, pickup_location_id
                    HAVING rows_per_key > 1
                )
                """,
                "0",
            ),
            ScalarCheck(
                "fact table has no missing joined zone attributes",
                f"""
                SELECT count()
                FROM {marts}.fct_daily_zone_metrics
                WHERE coalesce(borough, '') = ''
                   OR coalesce(zone_name, '') = ''
                """,
                "0",
            ),
            ScalarCheck(
                "fact table metrics stay in valid ranges",
                f"""
                SELECT count()
                FROM {marts}.fct_daily_zone_metrics
                WHERE isNull(celkem_jizd)
                   OR celkem_jizd <= 0
                   OR coalesce(isFinite(celkove_trzby_usd), 0) = 0
                   OR celkove_trzby_usd <= 0
                   OR coalesce(isFinite(prumerna_vzdalenost_mil), 0) = 0
                   OR prumerna_vzdalenost_mil <= 0
                   OR coalesce(isFinite(prumerne_dysko_usd), 0) = 0
                   OR prumerne_dysko_usd < 0
                """,
                "0",
            ),
        ]

    def type_checks() -> list[TypeCheck]:
        return [
            TypeCheck("raw taxi_zones LocationID is integer", raw, "taxi_zones", "LocationID", is_integer_type, "integer"),
            TypeCheck("raw taxi_zones Borough is string", raw, "taxi_zones", "Borough", is_string_type, "string"),
            TypeCheck("raw taxi_zones Zone is string", raw, "taxi_zones", "Zone", is_string_type, "string"),
            TypeCheck("raw taxi_zones service_zone is string", raw, "taxi_zones", "service_zone", is_string_type, "string"),
            TypeCheck("staging pickup_location_id is integer", staging, "stg_nyc_yellow_taxi", "pickup_location_id", is_integer_type, "integer"),
            TypeCheck("staging dropoff_location_id is integer", staging, "stg_nyc_yellow_taxi", "dropoff_location_id", is_integer_type, "integer"),
            TypeCheck("staging datum_jizdy is date", staging, "stg_nyc_yellow_taxi", "datum_jizdy", is_date_type, "date"),
            TypeCheck("staging pickup_cas is datetime", staging, "stg_nyc_yellow_taxi", "pickup_cas", is_datetime_type, "datetime"),
            TypeCheck("staging dropoff_cas is datetime", staging, "stg_nyc_yellow_taxi", "dropoff_cas", is_datetime_type, "datetime"),
            TypeCheck("staging doba_jizdy_min is numeric", staging, "stg_nyc_yellow_taxi", "doba_jizdy_min", is_float_type, "numeric"),
            TypeCheck("staging vzdalenost_mil is numeric", staging, "stg_nyc_yellow_taxi", "vzdalenost_mil", is_float_type, "numeric"),
            TypeCheck("staging platebni_metoda_nazev is string", staging, "stg_nyc_yellow_taxi", "platebni_metoda_nazev", is_string_type, "string"),
            TypeCheck("staging sazba_usd is numeric", staging, "stg_nyc_yellow_taxi", "sazba_usd", is_float_type, "numeric"),
            TypeCheck("staging dysko_usd is numeric", staging, "stg_nyc_yellow_taxi", "dysko_usd", is_float_type, "numeric"),
            TypeCheck("staging dysko_procent is numeric", staging, "stg_nyc_yellow_taxi", "dysko_procent", is_float_type, "numeric"),
            TypeCheck("staging celkem_usd is numeric", staging, "stg_nyc_yellow_taxi", "celkem_usd", is_float_type, "numeric"),
            TypeCheck("marts dim_zones location_id is integer", marts, "dim_zones", "location_id", is_integer_type, "integer"),
            TypeCheck("marts dim_zones borough is string", marts, "dim_zones", "borough", is_string_type, "string"),
            TypeCheck("marts dim_zones zone_name is string", marts, "dim_zones", "zone_name", is_string_type, "string"),
            TypeCheck("marts dim_zones service_zone is string", marts, "dim_zones", "service_zone", is_string_type, "string"),
            TypeCheck("marts fact borough is string", marts, "fct_daily_zone_metrics", "borough", is_string_type, "string"),
            TypeCheck("marts fact zone_name is string", marts, "fct_daily_zone_metrics", "zone_name", is_string_type, "string"),
            TypeCheck("marts fact datum_jizdy is date", marts, "fct_daily_zone_metrics", "datum_jizdy", is_date_type, "date"),
            TypeCheck("marts fact pickup_location_id is integer", marts, "fct_daily_zone_metrics", "pickup_location_id", is_integer_type, "integer"),
            TypeCheck("marts fact celkem_jizd is integer", marts, "fct_daily_zone_metrics", "celkem_jizd", is_integer_type, "integer"),
            TypeCheck("marts fact celkove_trzby_usd is numeric", marts, "fct_daily_zone_metrics", "celkove_trzby_usd", is_float_type, "numeric"),
            TypeCheck("marts fact prumerna_vzdalenost_mil is numeric", marts, "fct_daily_zone_metrics", "prumerna_vzdalenost_mil", is_float_type, "numeric"),
            TypeCheck("marts fact prumerne_dysko_usd is numeric", marts, "fct_daily_zone_metrics", "prumerne_dysko_usd", is_float_type, "numeric"),
        ]

    def query(sql: str) -> str:
        endpoint = f"{args.scheme}://{args.host}:{args.port}/"
        request = urllib.request.Request(
            endpoint,
            data=sql.encode("utf-8"),
            headers={"X-ClickHouse-User": args.user, "X-ClickHouse-Key": args.password},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=args.timeout) as response:
                return response.read().decode("utf-8").strip()
        except Exception as exc:
            raise RuntimeError(f"ClickHouse query failed: {exc}\nSQL: {sql.strip()}") from exc

    failures = 0
    infos = 0

    print("Scalar checks")
    for check in scalar_checks():
        try:
            actual = query(check.sql)
        except RuntimeError as exc:
            actual = str(exc).splitlines()[0]
        ok = actual == check.expected
        if ok:
            status = "PASS" if check.severity == "FAIL" else "INFO-PASS"
        elif check.severity == "INFO":
            status = "INFO"
            infos += 1
        else:
            status = "FAIL"
            failures += 1
        print(f"{status:9} {check.name}: expected {check.expected}, got {actual}")

    print("\nType checks")
    for check in type_checks():
        sql = (
            "SELECT type FROM system.columns "
            f"WHERE database = {quote_string(check.database)} "
            f"AND table = {quote_string(check.table)} "
            f"AND name = {quote_string(check.column)}"
        )
        try:
            actual_type = query(sql)
        except RuntimeError as exc:
            actual_type = str(exc).splitlines()[0]
        ok = bool(actual_type) and check.predicate(actual_type)
        if not ok:
            failures += 1
        print(f"{'PASS' if ok else 'FAIL':9} {check.name}: expected {check.expected_description}, got {actual_type or '<missing>'}")

    print(f"\nSummary: failures={failures}, info deviations={infos}")
    return 1 if failures else 0


def quote_string(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


if __name__ == "__main__":
    sys.exit(main())
