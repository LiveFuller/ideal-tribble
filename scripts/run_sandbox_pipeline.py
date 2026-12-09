#!/usr/bin/env python3
"""Run the taxi pipeline end to end in a clean local ClickHouse Docker sandbox.

The script is intentionally self-contained apart from Docker and dbt-clickhouse.
It recreates the container, creates raw fixtures, loads the 265-row zone lookup,
runs dbt, checks row counts at every layer, and executes the data-quality suite.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTAINER = "ideal-tribble-clickhouse-sandbox"
IMAGE = "clickhouse/clickhouse-server:24.8.14.39"
USER = "student"
PASSWORD = os.environ.get("IDEAL_TRIBBLE_SANDBOX_PASSWORD") or secrets.token_urlsafe(24)
PREFIX = "student_yt"
RAW = f"{PREFIX}_raw"
STAGING = f"{PREFIX}_staging"
MARTS = f"{PREFIX}_marts"
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def redact_secrets(value: str) -> str:
    return value.replace(PASSWORD, "<redacted>")


def run_process(command: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, check=False, cwd=cwd, env=env, text=True, capture_output=True)
    if check and result.returncode != 0:
        safe_command = " ".join(redact_secrets(part) for part in command)
        raise RuntimeError(
            "command failed with exit code "
            f"{result.returncode}: {safe_command}\nSTDOUT:\n{redact_secrets(result.stdout)}\nSTDERR:\n{redact_secrets(result.stderr)}"
        )
    return result


class ClickHouse:
    def __init__(self, host: str, port: int, timeout: int) -> None:
        self.endpoint = f"http://{host}:{port}/"
        self.timeout = timeout

    def query(self, sql: str) -> str:
        request = urllib.request.Request(
            self.endpoint,
            data=sql.encode("utf-8"),
            headers={"X-ClickHouse-User": USER, "X-ClickHouse-Key": PASSWORD},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return response.read().decode("utf-8").strip()

    def scalar(self, sql: str) -> str:
        return self.query(sql).splitlines()[0].strip()

    def wait_ready(self, attempts: int = 60) -> None:
        last_error: OSError | http.client.HTTPException | None = None
        for _ in range(attempts):
            try:
                if self.scalar("SELECT 1") == "1":
                    return
            except (OSError, http.client.HTTPException) as exc:
                last_error = exc
            time.sleep(1)
        detail = f": {last_error}" if last_error else ""
        raise RuntimeError("ClickHouse sandbox did not become ready in time" + detail)


def recreate_container(host_port: int) -> None:
    if not shutil.which("docker"):
        raise RuntimeError("docker is required for the clean-state sandbox")
    subprocess.run(["docker", "rm", "-f", CONTAINER], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run_process(
        [
            "docker",
            "run",
            "-d",
            "--name",
            CONTAINER,
            "-p",
            f"{host_port}:8123",
            "-e",
            f"CLICKHOUSE_USER={USER}",
            "-e",
            f"CLICKHOUSE_PASSWORD={PASSWORD}",
            "-e",
            "CLICKHOUSE_DEFAULT_ACCESS_MANAGEMENT=1",
            IMAGE,
        ]
    )


def create_schema(ch: ClickHouse) -> None:
    for database in (RAW, STAGING, MARTS):
        ch.query(f"CREATE DATABASE IF NOT EXISTS {database}")

    ch.query(f"DROP TABLE IF EXISTS {RAW}.taxi_zones")
    ch.query(
        f"""
        CREATE TABLE {RAW}.taxi_zones (
            LocationID UInt32,
            Borough String,
            Zone String,
            service_zone String
        ) ENGINE = MergeTree ORDER BY LocationID
        """
    )

    ch.query(f"DROP TABLE IF EXISTS {RAW}.nyc_yellow_taxi")
    ch.query(
        f"""
        CREATE TABLE {RAW}.nyc_yellow_taxi (
            VendorID UInt8,
            tpep_pickup_datetime DateTime,
            tpep_dropoff_datetime DateTime,
            PULocationID UInt32,
            DOLocationID UInt32,
            passenger_count Nullable(UInt8),
            trip_distance Float64,
            payment_type UInt8,
            fare_amount Float64,
            tip_amount Float64,
            total_amount Float64
        ) ENGINE = MergeTree ORDER BY (tpep_pickup_datetime, PULocationID)
        """
    )

    ch.query(f"DROP TABLE IF EXISTS {RAW}.nyc_green_taxi")
    ch.query(
        f"""
        CREATE TABLE {RAW}.nyc_green_taxi (
            VendorID UInt8,
            lpep_pickup_datetime DateTime,
            lpep_dropoff_datetime DateTime,
            PULocationID UInt32,
            DOLocationID UInt32,
            passenger_count Nullable(UInt8),
            trip_distance Float64,
            payment_type UInt8,
            fare_amount Float64,
            tip_amount Float64,
            total_amount Float64
        ) ENGINE = MergeTree ORDER BY (lpep_pickup_datetime, PULocationID)
        """
    )


def load_fixtures(ch: ClickHouse) -> None:
    insert_sql = (ROOT / "scripts" / "taxi_zones_insert.sql").read_text(encoding="utf-8")
    ch.query(insert_sql)

    ch.query(
        f"""
        INSERT INTO {RAW}.nyc_yellow_taxi VALUES
        (1, '2024-01-01 08:00:50', '2024-01-01 08:20:10', 1, 4, 1, 3.2, 1, 15.0, 3.0, 20.5),
        (1, '2024-01-01 09:00:00', '2024-01-01 09:30:00', 1, 5, NULL, 4.0, 1, 18.0, 2.0, 23.0),
        (2, '2024-01-01 10:00:00', '2024-01-01 10:15:00', 2, 7, 2, 2.1, 2, 12.0, 0.0, 14.0),
        (1, '2024-01-02 11:00:00', '2024-01-02 11:45:00', 3, 8, 1, 7.5, 5, 25.0, 5.0, 34.0),
        (1, '2024-01-02 12:00:00', '2024-01-02 12:10:00', 4, 9, 3, 1.4, 6, 8.0, 1.0, 10.0),
        (2, '2024-01-02 13:00:00', '2024-01-02 13:25:00', 4, 10, 1, 2.7, 2, 10.0, 1.5, 13.5),
        (1, '2024-01-03 14:00:00', '2024-01-03 14:05:00', 5, 11, 1, 0.8, 1, 6.0, 0.5, 7.5),
        (1, '2024-01-03 15:00:00', '2024-01-03 15:00:00', 6, 12, 1, 2.0, 1, 9.0, 1.0, 11.0),
        (1, '2024-01-03 16:00:00', '2024-01-03 16:20:00', 0, 13, 1, 2.0, 1, 9.0, 1.0, 11.0),
        (1, '2024-01-03 17:00:00', '2024-01-03 17:20:00', 7, 0, 1, 2.0, 1, 9.0, 1.0, 11.0),
        (1, '2024-01-03 18:00:00', '2024-01-03 18:20:00', 8, 14, 1, 0.0, 1, 9.0, 1.0, 11.0),
        (1, '2024-01-03 19:00:00', '2024-01-03 19:20:00', 9, 15, 1, 2.0, 1, 9.0, 1.0, 0.0),
        (1, '2024-01-03 20:00:00', '2024-01-03 20:20:00', 10, 16, 1, 2.0, 1, 0.0, 1.0, 11.0),
        (1, '2024-01-04 08:00:00', '2024-01-04 08:20:00', 1, 4, 1, 2.0, 1, 9.0, nan, 11.0),
        (1, '2024-01-04 09:00:00', '2024-01-04 09:20:00', 2, 5, 1, inf, 1, inf, 1.0, inf),
        (1, '2024-01-04 10:00:00', '2024-01-04 10:20:00', 3, 6, 1, 2.0, 1, 9.0, -1.0, 11.0)
        """
    )


def write_profile(profile_dir: Path, port: int) -> None:
    profile_dir.mkdir(parents=True, exist_ok=True)
    (profile_dir / "profiles.yml").write_text(
        f"""dbs_project:
  target: dev
  outputs:
    dev:
      type: clickhouse
      driver: http
      host: localhost
      port: {port}
      user: {USER}
      password: "{PASSWORD}"
      schema: {STAGING}
      secure: false
      verify: false
      connect_timeout: 15
      send_receive_timeout: 300
""",
        encoding="utf-8",
    )


def run_dbt(dbt_bin: str, profile_dir: Path) -> None:
    env = os.environ.copy()
    env["DBT_PROFILES_DIR"] = str(profile_dir)

    run_result = run_process([dbt_bin, "run"], cwd=ROOT, env=env)
    run_output = ANSI.sub("", run_result.stdout + run_result.stderr)
    print(run_output)
    if not re.search(r"PASS=4\s+WARN=0\s+ERROR=0", run_output):
        raise RuntimeError("dbt run did not report PASS=4 WARN=0 ERROR=0")

    test_result = run_process([dbt_bin, "test"], cwd=ROOT, env=env)
    test_output = ANSI.sub("", test_result.stdout + test_result.stderr)
    print(test_output)
    if not re.search(r"PASS=4\s+WARN=0\s+ERROR=0", test_output):
        raise RuntimeError("dbt test did not report PASS=4 WARN=0 ERROR=0")

    build_result = run_process([dbt_bin, "build"], cwd=ROOT, env=env)
    build_output = ANSI.sub("", build_result.stdout + build_result.stderr)
    print(build_output)
    if not re.search(r"PASS=8\s+WARN=0\s+ERROR=0", build_output):
        raise RuntimeError("dbt build did not report PASS=8 WARN=0 ERROR=0")


def run_relationship_negative_control(ch: ClickHouse, dbt_bin: str, profile_dir: Path) -> None:
    print("Negative control: invalid zone IDs must fail dbt relationship tests...")
    marker = "2024-01-05 08:00:00"
    ch.query(
        f"""
        INSERT INTO {RAW}.nyc_yellow_taxi VALUES
        (1, '{marker}', '2024-01-05 08:20:00', 999, 998, 1, 2.0, 1, 9.0, 1.0, 11.0)
        """
    )

    env = os.environ.copy()
    env["DBT_PROFILES_DIR"] = str(profile_dir)
    detected = False
    try:
        result = run_process([dbt_bin, "test"], cwd=ROOT, env=env, check=False)
        output = ANSI.sub("", result.stdout + result.stderr)
        for line in output.splitlines():
            if "relationships_stg_nyc_yellow_taxi" in line or "Done." in line:
                print(line)
        detected = (
            result.returncode != 0
            and bool(re.search(r"PASS=2\s+WARN=0\s+ERROR=2", output))
            and "FAIL 1 relationships_stg_nyc_yellow_taxi_dropoff_location_id" in output
            and "FAIL 1 relationships_stg_nyc_yellow_taxi_pickup_location_id" in output
        )
    finally:
        ch.query(f"ALTER TABLE {RAW}.nyc_yellow_taxi DELETE WHERE tpep_pickup_datetime = toDateTime('{marker}')")
        for _ in range(50):
            remaining = ch.scalar(
                f"SELECT count() FROM {RAW}.nyc_yellow_taxi WHERE tpep_pickup_datetime = toDateTime('{marker}')"
            )
            if remaining == "0":
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("relationship negative-control row was not removed")

    if not detected:
        raise RuntimeError("invalid zone IDs did not produce exactly the expected two relationship-test failures")

    positive = run_process([dbt_bin, "test"], cwd=ROOT, env=env, check=False)
    positive_output = ANSI.sub("", positive.stdout + positive.stderr)
    if positive.returncode != 0 or not re.search(r"PASS=4\s+WARN=0\s+ERROR=0", positive_output):
        raise RuntimeError("dbt relationship tests did not pass again after negative-control cleanup")
    print("Negative control 'invalid zone IDs' passed and cleanup restored PASS=4.")


def verify_project_name_override(dbt_bin: str, profile_dir: Path) -> None:
    env = os.environ.copy()
    env["DBT_PROFILES_DIR"] = str(profile_dir)
    target_path = ROOT / "target" / "project-name-override-check"
    shutil.rmtree(target_path, ignore_errors=True)
    run_process(
        [
            dbt_bin,
            "compile",
            "--target-path",
            str(target_path),
            "--vars",
            '{"project_name":"zz"}',
        ],
        cwd=ROOT,
        env=env,
    )

    manifest = json.loads((target_path / "manifest.json").read_text(encoding="utf-8"))
    node = next(
        node
        for node in manifest["nodes"].values()
        if node.get("resource_type") == "model" and node.get("name") == "stg_taxi_zones"
    )
    compiled = Path(node["compiled_path"]).read_text(encoding="utf-8")
    expected_schema = f"{USER}_zz_staging"
    expected_raw = f"`{USER}_zz_raw`.`taxi_zones`"
    if node["schema"] != expected_schema or expected_raw not in compiled:
        raise RuntimeError(
            "project_name override is inconsistent: "
            f"schema={node['schema']}, expected_raw_present={expected_raw in compiled}"
        )
    print("PASS  project_name override keeps raw and generated schemas aligned")


def verify_counts(ch: ClickHouse) -> None:
    apostrophe_zone_hex = b"Eltingville/Annadale/Prince's Bay".hex().upper()
    checks = [
        ("raw.taxi_zones rows", f"SELECT count() FROM {RAW}.taxi_zones", "265"),
        ("raw.taxi_zones distinct LocationID", f"SELECT uniqExact(LocationID) FROM {RAW}.taxi_zones", "265"),
        ("raw.taxi_zones apostrophe escaping", f"SELECT hex(Zone) FROM {RAW}.taxi_zones WHERE LocationID = 84", apostrophe_zone_hex),
        ("staging.stg_taxi_zones rows", f"SELECT count() FROM {STAGING}.stg_taxi_zones", "265"),
        ("marts.dim_zones rows", f"SELECT count() FROM {MARTS}.dim_zones", "265"),
        ("raw.nyc_yellow_taxi fixture rows", f"SELECT count() FROM {RAW}.nyc_yellow_taxi", "16"),
        ("staging.stg_nyc_yellow_taxi rows", f"SELECT count() FROM {STAGING}.stg_nyc_yellow_taxi", "7"),
        ("staging excludes fixture negative tips", f"SELECT count() FROM {STAGING}.stg_nyc_yellow_taxi WHERE dysko_usd < 0", "0"),
        ("staging duration uses elapsed minutes", f"SELECT concat(toString(doba_jizdy_min), '|', toTypeName(doba_jizdy_min)) FROM {STAGING}.stg_nyc_yellow_taxi WHERE pickup_cas = toDateTime('2024-01-01 08:00:50')", "19.33|Float64"),
        ("staging labels payment code 5", f"SELECT platebni_metoda_nazev FROM {STAGING}.stg_nyc_yellow_taxi WHERE platebni_metoda_kod = 5", "Neznámé"),
        ("staging labels payment code 6", f"SELECT platebni_metoda_nazev FROM {STAGING}.stg_nyc_yellow_taxi WHERE platebni_metoda_kod = 6", "Zrušeno"),
        ("marts.fct_daily_zone_metrics rows", f"SELECT count() FROM {MARTS}.fct_daily_zone_metrics", "5"),
    ]
    failures = []
    print("Row-count and SQL escaping verification")
    for label, sql, expected in checks:
        actual = ch.scalar(sql)
        ok = actual == expected
        print(f"{'PASS' if ok else 'FAIL':5} {label}: expected {expected}, got {actual}")
        if not ok:
            failures.append(label)
    if failures:
        raise RuntimeError("row-count verification failed: " + ", ".join(failures))


def verify_custom_insert_database(ch: ClickHouse) -> None:
    database = "student_gt_raw"
    output = ROOT / "target" / "custom-database-taxi-zones-insert.sql"
    print("Custom database INSERT verification")
    run_process(
        [
            sys.executable,
            str(ROOT / "scripts" / "build_taxi_zones_insert.py"),
            "--database",
            database,
            "--output",
            str(output),
        ],
        cwd=ROOT,
    )

    try:
        ch.query(f"DROP DATABASE IF EXISTS {database}")
        ch.query(f"CREATE DATABASE {database}")
        ch.query(
            f"""
            CREATE TABLE {database}.taxi_zones (
                LocationID UInt32,
                Borough String,
                Zone String,
                service_zone String
            ) ENGINE = MergeTree ORDER BY LocationID
            """
        )
        ch.query(output.read_text(encoding="utf-8"))
        checks = [
            ("custom database rows", f"SELECT count() FROM {database}.taxi_zones", "265"),
            ("custom database distinct LocationID", f"SELECT uniqExact(LocationID) FROM {database}.taxi_zones", "265"),
        ]
        failures = []
        for label, sql, expected in checks:
            actual = ch.scalar(sql)
            ok = actual == expected
            print(f"{'PASS' if ok else 'FAIL':5} {label}: expected {expected}, got {actual}")
            if not ok:
                failures.append(label)
        if failures:
            raise RuntimeError("custom database INSERT verification failed: " + ", ".join(failures))
    finally:
        ch.query(f"DROP DATABASE IF EXISTS {database}")


def quality_env() -> dict[str, str]:
    env = os.environ.copy()
    env["CLICKHOUSE_PASSWORD"] = PASSWORD
    return env


def run_quality_suite(port: int) -> None:
    result = run_process(
        [
            sys.executable,
            str(ROOT / "scripts" / "check_data_quality.py"),
            "--port",
            str(port),
            "--user",
            USER,
            "--prefix",
            PREFIX,
        ],
        cwd=ROOT,
        env=quality_env(),
    )
    output = result.stdout + result.stderr
    print(output)
    if "failures=0" not in output:
        raise RuntimeError("data-quality suite did not report failures=0")


def run_quality_negative_control(
    ch: ClickHouse,
    port: int,
    *,
    label: str,
    marker_date: str,
    pickup_location_id: int,
    borough: str,
    zone_name: str,
    revenue: str,
    distance: str,
    tip: str,
    expected_check: str,
) -> None:
    print(f"Negative control: {label} must be detected...")
    borough_sql = "'" + borough.replace("\\", "\\\\").replace("'", "\\'") + "'"
    zone_sql = "'" + zone_name.replace("\\", "\\\\").replace("'", "\\'") + "'"
    ch.query(
        f"""
        INSERT INTO {MARTS}.fct_daily_zone_metrics
        (datum_jizdy, pickup_location_id, borough, zone_name, celkem_jizd, celkove_trzby_usd, prumerna_vzdalenost_mil, prumerne_dysko_usd)
        VALUES (toDate('{marker_date}'), {pickup_location_id}, {borough_sql}, {zone_sql}, 1, {revenue}, {distance}, {tip})
        """
    )

    result = run_process(
        [
            sys.executable,
            str(ROOT / "scripts" / "check_data_quality.py"),
            "--port",
            str(port),
            "--user",
            USER,
            "--prefix",
            PREFIX,
        ],
        cwd=ROOT,
        env=quality_env(),
        check=False,
    )
    output = result.stdout + result.stderr
    failure_line = next((line for line in output.splitlines() if expected_check in line), "")
    summary_line = next((line for line in output.splitlines() if line.startswith("Summary:")), "")
    print(f"Expected failure line: {failure_line}")
    print(f"Expected failure summary: {summary_line}")
    if result.returncode == 0 or "FAIL" not in failure_line or "failures=1" not in summary_line:
        raise RuntimeError(f"negative control did not produce exactly the expected failure: {expected_check}")

    ch.query(f"ALTER TABLE {MARTS}.fct_daily_zone_metrics DELETE WHERE datum_jizdy = toDate('{marker_date}')")
    for _ in range(50):
        remaining = ch.scalar(f"SELECT count() FROM {MARTS}.fct_daily_zone_metrics WHERE datum_jizdy = toDate('{marker_date}')")
        if remaining == "0":
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("negative-control row was not removed from the fact table")

    total = ch.scalar(f"SELECT count() FROM {MARTS}.fct_daily_zone_metrics")
    if total != "5":
        raise RuntimeError(f"negative-control cleanup left unexpected fact row count: {total}")
    print(f"Negative control '{label}' passed and cleanup restored 5 fact rows.")


def run_missing_zone_negative_control(ch: ClickHouse, port: int) -> None:
    run_quality_negative_control(
        ch,
        port,
        label="missing zone attributes",
        marker_date="2099-01-01",
        pickup_location_id=999,
        borough="",
        zone_name="",
        revenue="1.0",
        distance="1.0",
        tip="1.0",
        expected_check="missing joined zone attributes",
    )


def run_invalid_metric_negative_control(ch: ClickHouse, port: int) -> None:
    run_quality_negative_control(
        ch,
        port,
        label="non-finite metric",
        marker_date="2099-01-02",
        pickup_location_id=998,
        borough="EWR",
        zone_name="Newark Airport",
        revenue="nan",
        distance="1.0",
        tip="1.0",
        expected_check="metrics stay in valid ranges",
    )


def run_zero_revenue_negative_control(ch: ClickHouse, port: int) -> None:
    run_quality_negative_control(
        ch,
        port,
        label="zero revenue",
        marker_date="2099-01-03",
        pickup_location_id=997,
        borough="EWR",
        zone_name="Newark Airport",
        revenue="0.0",
        distance="1.0",
        tip="1.0",
        expected_check="metrics stay in valid ranges",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18123)
    parser.add_argument("--dbt", default=shutil.which("dbt") or "dbt")
    parser.add_argument("--timeout", type=int, default=20)
    args = parser.parse_args()

    print(f"Recreating clean ClickHouse sandbox container {CONTAINER}...")
    recreate_container(args.port)
    ch = ClickHouse("localhost", args.port, args.timeout)
    ch.wait_ready()

    print("Creating raw/staging/marts schemas and fixtures...")
    create_schema(ch)
    load_fixtures(ch)

    profile_dir = ROOT / "target" / "sandbox-profile"
    write_profile(profile_dir, args.port)

    print("Running dbt run and dbt test...")
    run_dbt(args.dbt, profile_dir)
    run_relationship_negative_control(ch, args.dbt, profile_dir)
    verify_project_name_override(args.dbt, profile_dir)

    verify_counts(ch)
    verify_custom_insert_database(ch)
    run_quality_suite(args.port)
    run_missing_zone_negative_control(ch, args.port)
    run_invalid_metric_negative_control(ch, args.port)
    run_zero_revenue_negative_control(ch, args.port)
    run_quality_suite(args.port)
    print("Sandbox pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
