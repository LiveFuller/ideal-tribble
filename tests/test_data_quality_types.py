import unittest

from scripts.check_data_quality import (
    is_date_type,
    is_float_type,
    is_integer_type,
    is_string_type,
)


class TypePredicateTest(unittest.TestCase):
    def test_integer_types(self) -> None:
        for type_name in ["UInt8", "UInt16", "UInt32", "UInt64", "Int8", "Int64"]:
            with self.subTest(type_name=type_name):
                self.assertTrue(is_integer_type(type_name))

    def test_integer_types_reject_decimal_and_float(self) -> None:
        for type_name in ["Decimal(10, 2)", "Decimal32(2)", "Float64", "String"]:
            with self.subTest(type_name=type_name):
                self.assertFalse(is_integer_type(type_name))

    def test_string_types(self) -> None:
        self.assertTrue(is_string_type("String"))
        self.assertTrue(is_string_type("LowCardinality(String)"))
        self.assertFalse(is_string_type("UInt32"))

    def test_date_types(self) -> None:
        self.assertTrue(is_date_type("Date"))
        self.assertTrue(is_date_type("Date32"))
        self.assertFalse(is_date_type("DateTime"))

    def test_numeric_metric_types(self) -> None:
        self.assertTrue(is_float_type("Float32"))
        self.assertTrue(is_float_type("Float64"))
        self.assertTrue(is_float_type("Decimal(10, 2)"))
        self.assertFalse(is_float_type("UInt64"))


if __name__ == "__main__":
    unittest.main()
