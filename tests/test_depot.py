import datetime as dt
import unittest

import tauron_depot as d


def run(months, **over):
    d.D.update({"coefficient": 0.8, "expiry_months": 12, "initial_kwh": 0.0, **over})
    sums = {k: [c, p, 720] for k, (c, p) in months.items()}
    return dict(d.simulate(sums, dt.date(2030, 1, 15)))


class DepotTest(unittest.TestCase):
    def test_surplus_then_draw_then_shortfall(self):
        r = run({(2026, 5): (100, 500), (2026, 6): (700, 0), (2026, 7): (100, 0)})
        self.assertAlmostEqual(r[(2026, 5)]["depot_end"], 300)       # 0,8*500-100
        self.assertAlmostEqual(r[(2026, 6)]["drawn"], 300)
        self.assertAlmostEqual(r[(2026, 6)]["shortfall"], 400)       # 700-300
        self.assertAlmostEqual(r[(2026, 7)]["shortfall"], 100)

    def test_expiry_after_12_months(self):
        months = {(2025, 5): (0, 500)}
        months.update({(2026, m): (0, 0) for m in range(1, 8)})
        r = run(months)
        self.assertAlmostEqual(r[(2026, 5)]["depot_end"], 400)       # 05.2025 jeszcze ważne w 05.2026
        self.assertAlmostEqual(r[(2026, 6)]["expired"], 400)         # w 06.2026 wygasa
        self.assertAlmostEqual(r[(2026, 6)]["depot_end"], 0)

    def test_fifo(self):
        r = run({(2026, 1): (0, 250), (2026, 2): (0, 125), (2026, 3): (150, 0)})
        self.assertAlmostEqual(r[(2026, 3)]["depot_end"], 150)       # 200+100-150, najpierw styczeń

    def test_current_month_skipped(self):
        d.D.update({"coefficient": 0.8, "expiry_months": 12, "initial_kwh": 0.0})
        res = d.simulate({(2030, 1): [1, 1, 1]}, dt.date(2030, 1, 15))
        self.assertEqual(res, [])


if __name__ == "__main__":
    unittest.main()
