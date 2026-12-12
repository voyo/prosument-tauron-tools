"""Testy parsera CSV (bez sieci). Uruchom: python3 -m unittest -v"""
import datetime as dt
import unittest

import tauron_sync as t

UTC = dt.timezone.utc


class ParseTest(unittest.TestCase):
    def test_winter_hour_is_end_labelled(self):
        rows = t.parse_csv("Data;Rodzaj; Wartość \n2026-01-10 1:00;pobór [kWh];0,5\n")
        self.assertEqual(rows, {dt.datetime(2026, 1, 9, 23, 0, tzinfo=UTC): {"consumed": 0.5}})

    def test_dst_repeated_hour(self):
        csv_ = ("Data;Rodzaj; Wartość \n2026-10-25 3:00;pobór [kWh];0,7\n"
                "2026-10-25 3:00;pobór [kWh];0,9\n2026-10-25 3:00;oddanie [kWh];1,25\n")
        rows = t.parse_csv(csv_)
        self.assertEqual(rows[dt.datetime(2026, 10, 25, 0, 0, tzinfo=UTC)], {"consumed": 0.7, "produced": 1.25})
        self.assertEqual(rows[dt.datetime(2026, 10, 25, 1, 0, tzinfo=UTC)], {"consumed": 0.9})

    def test_unknown_type_ignored(self):
        self.assertEqual(t.parse_csv("Data;Rodzaj; Wartość \n2026-01-10 1:00;coś [kWh];1\n"), {})


if __name__ == "__main__":
    unittest.main()
