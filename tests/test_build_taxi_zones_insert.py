import unittest

from scripts.build_taxi_zones_insert import (
    EXPECTED_ROWS,
    REQUIRED_COLUMNS,
    validate_rows,
)


def valid_rows() -> list[dict[str, str]]:
    return [
        {
            "LocationID": str(location_id),
            "Borough": "Borough",
            "Zone": "Zone",
            "service_zone": "Service",
        }
        for location_id in range(1, EXPECTED_ROWS + 1)
    ]


class ValidateRowsTest(unittest.TestCase):
    def test_valid_rows_pass(self) -> None:
        validate_rows(valid_rows())

    def test_rejects_wrong_row_count(self) -> None:
        with self.assertRaisesRegex(ValueError, "expected 265 rows"):
            validate_rows(valid_rows()[:-1])

    def test_rejects_duplicate_location_id(self) -> None:
        rows = valid_rows()
        rows[-1]["LocationID"] = rows[0]["LocationID"]
        with self.assertRaisesRegex(ValueError, "duplicate LocationID"):
            validate_rows(rows)

    def test_rejects_missing_location_id(self) -> None:
        rows = valid_rows()
        rows[0]["LocationID"] = "266"
        with self.assertRaisesRegex(ValueError, "expected LocationID range"):
            validate_rows(rows)

    def test_rejects_noninteger_location_id(self) -> None:
        rows = valid_rows()
        rows[0]["LocationID"] = "abc"
        with self.assertRaisesRegex(ValueError, "non-integer LocationID"):
            validate_rows(rows)

    def test_rejects_empty_required_column(self) -> None:
        rows = valid_rows()
        rows[0]["Zone"] = "  "
        with self.assertRaisesRegex(ValueError, "empty Zone"):
            validate_rows(rows)

    def test_required_columns_are_complete(self) -> None:
        self.assertEqual(REQUIRED_COLUMNS, ["LocationID", "Borough", "Zone", "service_zone"])


if __name__ == "__main__":
    unittest.main()
