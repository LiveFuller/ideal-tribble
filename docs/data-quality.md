# Data-quality checks for the taxi pipeline

`../scripts/check_data_quality.py` runs reproducible quality checks against the raw, staging, and marts layers over the ClickHouse HTTP API. It uses only the Python standard library.

```bash
python3 scripts/check_data_quality.py
```

Defaults target the local sandbox (`localhost:18123`, user `student`, prefix `student_yt`). The password is read from `CLICKHOUSE_PASSWORD`; the sandbox pipeline generates an ephemeral password for each disposable container (optionally overridden by `IDEAL_TRIBBLE_SANDBOX_PASSWORD`) and passes it only to child processes through the environment. For another ClickHouse instance pass `--scheme`, `--host`, `--port`, `--user`, `--prefix` and set `CLICKHOUSE_PASSWORD` in the environment instead of typing the password into shell history.

## What is checked

### Row counts and keys

- `raw.taxi_zones` contains exactly 265 rows.
- `LocationID` values are unique and cover the complete range 1–265 with no gaps.
- `staging.stg_taxi_zones` and `marts.dim_zones` both keep exactly 265 rows.
- `marts.fct_daily_zone_metrics` has no duplicate `(datum_jizdy, pickup_location_id)` rows.
- The sandbox verifies exact byte-level apostrophe escaping by comparing `hex(Zone)` for the official `Eltingville/Annadale/Prince's Bay` lookup row.

### Nulls and empty values

- Raw zones and `dim_zones` reject null or zero IDs and null or empty `Borough`/`Zone`/`service_zone` values.
- Fact rows must have non-null `(datum_jizdy, pickup_location_id)` keys and joined `borough`/`zone_name` values. ClickHouse `LEFT JOIN` represents missing non-nullable string matches as empty strings by default, so the join check rejects both nulls and empty strings.

### Types

- Zone IDs are integer types in raw and marts.
- Zone text attributes are strings.
- Staging zone IDs are integers, `datum_jizdy` is a `Date`, pickup/dropoff times are datetimes, payment labels are strings, and derived duration/amount fields are numeric.
- Fact `datum_jizdy` is a `Date`; fact metrics are integer or floating-point numeric types.

### Staging validity filters

- `stg_nyc_yellow_taxi` must not contain rows with non-positive pickup/dropoff zone IDs, non-finite or non-positive fare/distance/total amounts, non-finite or negative tips, or dropoff times at/before pickup times.

### Metric ranges

- `celkem_jizd` must be positive.
- Revenue and average distance must be finite (not null, NaN, or infinite) and positive because the staging model requires positive totals/distances.
- Tip averages must be finite and must not be negative; zero tips are valid.

## Documented source-data characteristics

These are intentional properties of the official NYC taxi-zone lookup, not pipeline failures:

| Characteristic | Rows | Why accepted |
| :--- | :--- | :--- |
| Duplicate zone name `Corona` | LocationIDs 56 and 57 | The official lookup contains two distinct zone IDs with the same display name. Uniqueness is required on `LocationID`, not on `Zone`. |
| Duplicate zone name `Governor's Island/Ellis Island/Liberty Island` | LocationIDs 103, 104 and 105 | Same official-source pattern: distinct IDs can share a display name. |
| Placeholder/unknown zones | LocationIDs 264 (`Unknown`/`N/A`) and 265 (`N/A`/`Outside of NYC`) | These are valid lookup members used for trips outside normal NYC zones. They are retained because removing them would break joins. |

## Negative control

`run_sandbox_pipeline.py` temporarily inserts synthetic bad fact rows, confirms that the quality suite reports exactly the expected missing-zone, non-finite-metric, and zero-revenue failures, removes those rows, and reruns the positive quality suite. This verifies that the checks are not silently passing when a joined zone is absent or a metric is invalid.

## Latest sandbox result

Run after loading `scripts/taxi_zones_insert.sql` into a clean local ClickHouse container and executing `dbt run`:

```text
Summary: failures=0, info deviations=0
```

The sandbox also produced these stage counts:

| Check | Count |
| :--- | ---: |
| `raw.taxi_zones` | 265 |
| distinct raw `LocationID` | 265 |
| `staging.stg_taxi_zones` | 265 |
| `marts.dim_zones` | 265 |
| sandbox `raw.nyc_yellow_taxi` fixture rows | 16 |
| `staging.stg_nyc_yellow_taxi` rows after quality filters | 7 |
| `marts.fct_daily_zone_metrics` rows | 5 |
