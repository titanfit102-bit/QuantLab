import unittest

from scripts import scientific_validation as validation


class ValidationTests(unittest.TestCase):
    def test_walk_forward_tests_do_not_overlap(self):
        plan = {
            "first_training_date_utc": "2026-07-04", "train_days": 28,
            "validation_days": 14, "test_days": 14, "folds": 3,
        }
        registration = {"start_date_utc": "2026-07-04", "end_date_exclusive_utc": "2026-10-01"}
        folds = validation.windows(plan, registration)
        self.assertEqual(folds[0], [
            ("2026-07-04", "2026-08-01"), ("2026-08-01", "2026-08-15"), ("2026-08-15", "2026-08-29"),
        ])
        self.assertEqual(folds[0][2], folds[1][1])
        self.assertEqual(folds[0][2][1], folds[1][2][0])
        with self.assertRaises(ValueError):
            validation.windows({**plan, "folds": 4}, registration)

    def test_backtest_last_candle_precedes_exclusive_end(self):
        registration = {"start_date_utc": "2026-07-04", "end_date_exclusive_utc": "2026-08-01"}
        start, last = validation.research_suite.window_bounds(registration)
        self.assertEqual(start.isoformat(), "2026-07-04T00:00:00+00:00")
        self.assertEqual(last.isoformat(), "2026-07-31T23:00:00+00:00")

    def test_cash_returns_zero_with_undefined_ratios(self):
        result, daily = validation.metrics([1000] * 48, 1000)
        self.assertEqual(result["net_return"], 0)
        self.assertEqual(result["max_drawdown"], 0)
        self.assertIsNone(result["sharpe_daily_annualized"])
        self.assertIsNone(result["sortino_daily_annualized"])
        self.assertEqual(daily, [0, 0])

    def test_higher_costs_reduce_pnl_and_benchmark(self):
        rows = [[0, 100, 100, 100, 100, 1], [validation.MS_PER_HOUR, 110, 110, 110, 110, 1]]
        trade = {"open_timestamp": 0, "close_timestamp": validation.MS_PER_HOUR, "open_rate": 100,
                 "close_rate": 110, "amount": 1, "profit_abs": 9.16}
        base, _ = validation.strategy_equity(rows, [trade], 1000, 0.004, 0)
        stressed, pnl = validation.strategy_equity(rows, [trade], 1000, 0.004, 0.002)
        self.assertAlmostEqual(base[-1], 1009.16)
        self.assertAlmostEqual(stressed[-1], 1000 + pnl[0])
        self.assertLess(stressed[-1], base[-1])
        self.assertLess(validation.buy_and_hold(rows, 1000, 100, 0.004, 0.002)[-1],
                        validation.buy_and_hold(rows, 1000, 100, 0.004, 0)[-1])

    def test_buy_and_hold_exit_uses_final_open(self):
        rows = [[0, 100, 100, 100, 100, 1], [validation.MS_PER_HOUR, 110, 150, 100, 145, 1]]
        equity = validation.buy_and_hold(rows, 1000, 100, 0, 0)
        self.assertEqual(equity[-1], 1010)

    def test_holm_and_bootstrap(self):
        comparisons = {name: {"p_one_sided": p} for name, p in zip("abc", (0.01, 0.04, 0.05))}
        validation.holm(comparisons)
        self.assertEqual([comparisons[name]["p_holm"] for name in "abc"], [0.03, 0.08, 0.08])
        flat = validation.bootstrap([0.0] * 42, 7, 1000, 521)
        self.assertEqual(flat["p_one_sided"], 1)
        self.assertEqual(flat["ci_95_unadjusted"], [0, 0])
