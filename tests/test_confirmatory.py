from datetime import date
import unittest

from scripts import confirmatory


class ConfirmatoryTests(unittest.TestCase):
    def test_future_holdout_does_not_run(self):
        plan = confirmatory.research_suite.load(confirmatory.REGISTRATION)
        result = confirmatory.ready(plan, date(2026, 12, 9))
        self.assertEqual(result["state"], "awaiting_official_holdout")

    def test_stressed_benchmark_can_disqualify_a_positive_result(self):
        plan = confirmatory.research_suite.load(confirmatory.REGISTRATION)

        def scores(net_return):
            return {
                "EmaTrend": {"net_return": net_return, "max_drawdown": 0.02, "trades": 22},
                "cash": {"net_return": 0},
                "buy_hold": {"net_return": 0.03},
            }

        comparisons = {
            "cash": {"p_holm": 0.01, "mean_daily_excess": 0.001},
            "buy_hold": {"p_holm": 0.01, "mean_daily_excess": 0.0007},
        }
        passed = confirmatory.decision(plan, {"5": scores(0.06), "20": scores(0.045)}, comparisons)
        self.assertTrue(all(passed.values()))
        failed = confirmatory.decision(plan, {"5": scores(0.06), "20": scores(0.029)}, comparisons)
        self.assertFalse(failed["beats_benchmarks_across_cost_scenarios"])
