import unittest

from scripts.check_data_quality import (
    is_date_type,
    is_datetime_type,
    is_float_type,
    is_integer_type,
    is_string_type,
)


class TypePredicateTest(unittest.TestCase):
    def test_integer_types(self) -> None:
        for type_name in ["UInt8", "UInt16", "UInt32", "UInt64", "Int8", "Int64", "Nullable(UInt32)"]:
            with self.subTest(type_name=type_name):
                self.assertTrue(is_integer_type(type_name))

    def test_integer_types_reject_decimal_and_float(self) -> None:
        for type_name in ["Decimal(10, 2)", "Decimal32(2)", "Float64", "String"]:
            with self.subTest(type_name=type_name):
                self.assertFalse(is_integer_type(type_name))

    def test_string_types(self) -> None:
        for type_name in ["String", "Nullable(String)", "LowCardinality(String)", "LowCardinality(Nullable(String))"]:
            with self.subTest(type_name=type_name):
                self.assertTrue(is_string_type(type_name))

    def test_string_types_reject_other_or_malformed_types(self) -> None:
        for type_name in ["UInt32", "LowCardinality(String", "Nullable(String"]:
            with self.subTest(type_name=type_name):
                self.assertFalse(is_string_type(type_name))

    def test_date_types(self) -> None:
        self.assertTrue(is_date_type("Date"))
        self.assertTrue(is_date_type("Date32"))
        self.assertTrue(is_date_type("Nullable(Date)"))
        self.assertFalse(is_date_type("DateTime"))

    def test_datetime_types(self) -> None:
        for type_name in ["DateTime", "DateTime('UTC')", "DateTime('America/New_York')", "DateTime64(3)", "DateTime64(3, 'UTC')", "Nullable(DateTime)"]:
            with self.subTest(type_name=type_name):
                self.assertTrue(is_datetime_type(type_name))

    def test_datetime_types_reject_other_or_malformed_types(self) -> None:
        for type_name in ["Date", "String", "DateTime(", "DateTime64", "DateTime64(x)"]:
            with self.subTest(type_name=type_name):
                self.assertFalse(is_datetime_type(type_name))

    def test_numeric_metric_types(self) -> None:
        for type_name in ["Float32", "Float64", "Decimal(10, 2)", "Decimal32(2)", "Decimal64(4)", "Decimal128(6)", "Decimal256(8)", "Nullable(Float64)"]:
            with self.subTest(type_name=type_name):
                self.assertTrue(is_float_type(type_name))

    def test_numeric_metric_types_reject_other_or_malformed_types(self) -> None:
        for type_name in ["UInt64", "Decimal", "DecimalFoo", "Decimal32", "Decimal32(x)", "Decimal(10)", "Decimal(10, x)"]:
            with self.subTest(type_name=type_name):
                self.assertFalse(is_float_type(type_name))


if __name__ == "__main__":
    unittest.main()
