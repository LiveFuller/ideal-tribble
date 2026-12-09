import argparse
import os
import unittest
from unittest.mock import patch

from scripts.check_data_quality import build_parser, clickhouse_identifier


class ClickHouseIdentifierTest(unittest.TestCase):
    def test_valid_identifier_parts(self) -> None:
        for value in ["student_yt", "abc", "_private", "a1_b2"]:
            with self.subTest(value=value):
                self.assertEqual(clickhouse_identifier(value), value)

    def test_password_is_not_hardcoded(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(build_parser().parse_args([]).password)
        with patch.dict(os.environ, {"CLICKHOUSE_PASSWORD": "runtime-only"}, clear=True):
            self.assertEqual(build_parser().parse_args([]).password, "runtime-only")

    def test_invalid_identifier_parts(self) -> None:
        for value in ["", "1abc", "a-b", "a.b", "a;DROP", "a b"]:
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                clickhouse_identifier(value)


if __name__ == "__main__":
    unittest.main()
