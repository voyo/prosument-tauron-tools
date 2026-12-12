import datetime as dt
import unittest

import zones as z


class ZoneTest(unittest.TestCase):
    def t(self, *a):
        return z.zone_at(dt.datetime(*a))

    def test_summer_weekday(self):
        self.assertEqual(self.t(2026, 7, 1, 8), "I")        # środa, szczyt przedpołudniowy
        self.assertEqual(self.t(2026, 7, 1, 20), "II")      # szczyt popołudniowy letni 19-22
        self.assertEqual(self.t(2026, 7, 1, 16), "III")

    def test_winter_weekday(self):
        self.assertEqual(self.t(2026, 12, 2, 17), "II")     # zimowy szczyt 16-21
        self.assertEqual(self.t(2026, 12, 2, 21), "III")

    def test_weekend_and_holiday(self):
        self.assertEqual(self.t(2026, 12, 12, 8), "III")    # sobota
        self.assertEqual(self.t(2026, 11, 11, 8), "III")    # święto (środa)
        self.assertEqual(self.t(2026, 4, 6, 8), "III")      # Poniedziałek Wielkanocny 2026

    def test_easter(self):
        self.assertEqual(z.easter(2026), dt.date(2026, 4, 5))


class CustomZonesTest(unittest.TestCase):
    # G12 (przykład): noc 22-6 i 13-15 tania strefa "N" codziennie, także w weekendy i święta
    G12 = {"default": "D", "summer_months": [4, 5, 6, 7, 8, 9],
           "windows": [{"season": "all", "days": "all", "from": 22, "to": 6, "zone": "N"},
                       {"season": "all", "days": "all", "from": 13, "to": 15, "zone": "N"}]}

    def test_wrap_over_midnight_and_weekend(self):
        self.assertEqual(z.zone_at(dt.datetime(2026, 12, 12, 23), self.G12), "N")   # sobota 23:00
        self.assertEqual(z.zone_at(dt.datetime(2026, 12, 14, 5), self.G12), "N")
        self.assertEqual(z.zone_at(dt.datetime(2026, 12, 14, 6), self.G12), "D")
        self.assertEqual(z.zone_at(dt.datetime(2026, 12, 14, 13), self.G12), "N")
        self.assertEqual(z.zone_at(dt.datetime(2026, 12, 14, 15), self.G12), "D")

    def test_validate_rejects_bad_config(self):
        bad = {"default": "X", "summer_months": [], "windows": [{"from": 5, "to": 5, "zone": "A"}]}
        with self.assertRaises(ValueError):
            z.validate(bad)


if __name__ == "__main__":
    unittest.main()
