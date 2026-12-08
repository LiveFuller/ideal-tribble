import argparse
import unittest

from scripts.check_data_quality import clickhouse_identifier


class ClickHouseIdentifierTest(unittest.TestCase):
    def test_valid_identifier_parts(self) -> None:
        for value in ["zaigla_oliver_yt", "abc", "_private", "a1_b2"]:
            with self.subTest(value=value):
                self.assertEqual(clickhouse_identifier(value), value)

    def test_invalid_identifier_parts(self) -> None:
        for value in ["", "1abc", "a-b", "a.b", "a;DROP", "a b"]:
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                clickhouse_identifier(value)


if __name__ == "__main__":
    unittest.main()
