import unittest

from jarvis.capabilities.unit_convert import execute_unit_convert


class UnitConvertTests(unittest.TestCase):
    def test_length_conversion(self):
        self.assertAlmostEqual(
            execute_unit_convert({"value": 1, "from": "km", "to": "m"}), 1000
        )

    def test_mass_conversion(self):
        self.assertAlmostEqual(
            execute_unit_convert({"value": 1, "from": "kg", "to": "g"}), 1000
        )

    def test_temperature_conversion(self):
        self.assertAlmostEqual(
            execute_unit_convert({"value": 32, "from": "f", "to": "c"}), 0
        )

    def test_rejects_incompatible_units(self):
        with self.assertRaises(ValueError):
            execute_unit_convert({"value": 1, "from": "m", "to": "kg"})


if __name__ == "__main__":
    unittest.main()
