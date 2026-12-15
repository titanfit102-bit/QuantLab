from copy import deepcopy
from datetime import date
import json
import unittest
from unittest.mock import patch

from scripts import kraken_history as history, quant_research as engine


class ResearchMethodologyTests(unittest.TestCase):
    def setUp(self):
        self.train = ("2024-02-01", "2024-03-01")
        self.validation = ("2024-03-01", "2024-04-01")
        self.test = ("2024-04-01", "2024-06-01")
        self.enterContext(patch.multiple(engine, TRAIN=self.train, VALIDATION=self.validation))
        first = history.timestamp("2024-01-01")
        hours = (date(2024, 6, 1) - date(2024, 1, 1)).days * 24
        self.rows = [
            [first + i * history.HOUR_MS, price, price + 1, price - 1, price, 1]
            for i in range(hours) for price in [100 + i / 500 + (24 - abs(i % 48 - 24)) / 3]
        ]
        self.plan = {"family": "momentum", "grid": [{"lookback": n, "threshold_bps": 50} for n in (12, 24, 48, 72)],
                     "train": self.train, "validation": self.validation, "test": self.test,
                     "methodology": engine.methodology(), "inference_budget": engine.MULTIPLICITY}

    def test_test_data_changes_results_without_affecting_selection(self):
        baseline = engine.evaluate(self.plan, engine.Market(self.rows))
        changed = deepcopy(self.rows)
        test_start = history.timestamp(self.test[0])
        for row in changed:
            if row[0] >= test_start:
                row[1:5] = [value * 2 for value in row[1:5]]
        alternative = engine.evaluate(self.plan, engine.Market(changed))
        self.assertEqual(alternative["parameter_trials"], baseline["parameter_trials"])
        self.assertEqual(alternative["validation_choice"], baseline["validation_choice"])
        self.assertEqual(alternative["validation_regimes"], baseline["validation_regimes"])
        self.assertNotEqual(alternative["test_metrics"], baseline["test_metrics"])

    def test_isolated_market_prefixes_and_no_stress_retuning(self):
        original_simulate = engine.Market.simulate
        launches = []

        def watch(market, family, params, dates, **kwargs):
            launches.append((market.end, dates, params, kwargs.get("slippage_bps")))
            return original_simulate(market, family, params, dates, **kwargs)

        with patch.object(engine.Market, "simulate", watch):
            report = engine.evaluate(self.plan, engine.Market(self.rows))
        self.assertTrue(all(end == history.timestamp(dates[1]) for end, dates, _, _ in launches))
        self.assertEqual(sum(dates == self.train for _, dates, _, _ in launches), 4)
        self.assertEqual(sum(dates == self.validation for _, dates, _, _ in launches), 4)
        selected = report["validation_choice"]["parameters"]
        tested = [(params, slippage) for _, dates, params, slippage in launches if dates == self.test]
        self.assertEqual(tested, [(selected, 5), (selected, 20)])
        self.assertEqual(report["stress"]["parameters"], selected)
        self.assertEqual(report["stress"]["costs_per_side"]["slippage"], 0.002)

    def test_overlap_and_unregistered_methodology_fail_before_selection(self):
        for change in (
            {"test": ("2024-03-31", "2024-06-01")},
            {"methodology": {**engine.methodology(), "minimum_test_days": 1}},
            {"inference_budget": 18},
        ):
            with self.subTest(change=change), patch.object(engine, "select") as select:
                with self.assertRaises(ValueError):
                    engine.evaluate({**self.plan, **change}, engine.Market(self.rows))
                select.assert_not_called()

    def test_identical_inputs_reproduce_reports_and_never_promote(self):
        baseline = engine.evaluate(self.plan, engine.Market(self.rows))
        repeat = engine.evaluate(deepcopy(self.plan), engine.Market(deepcopy(self.rows)))
        self.assertEqual(json.dumps(baseline, allow_nan=False), json.dumps(repeat, allow_nan=False))
        self.assertEqual(baseline["classification"], "retrospective")
        self.assertEqual(baseline["paper_candidates"], [])

    def test_stress_costs_apply_identically_to_matched_single_fill_round_trips(self):
        rows = [[row[0], 100, 100, 100, 100, 1] for row in self.rows]
        market = engine.Market(rows)
        with patch.object(market, "signals", return_value=(True, False)):
            base, *_ = market.simulate("trend", {}, self.test, slippage_bps=5)
            stress, _, hold, _, _ = market.simulate("trend", {}, self.test, slippage_bps=20)
        self.assertEqual(stress["realized_costs_eur"], hold["realized_costs_eur"])
        self.assertLess(stress["net_return"], base["net_return"])
        self.assertAlmostEqual(stress["realized_costs_eur"]["total"], -stress["net_return"] * 1000)
        self.assertAlmostEqual(stress["max_drawdown"], -stress["net_return"])
        self.assertEqual(stress["exposure_fraction_of_hours"], hold["exposure_fraction_of_hours"])
        self.assertAlmostEqual(stress["closed_trades_per_30_days"], 30 / 61)

    def test_inference_minimums_constant_sample_and_familywise_budget(self):
        weekly = [0.002 + i / 100000 for i in range(56)]
        for daily, trades, reason in ((weekly[:-1], 20, "insufficient_sample"),
                                      (weekly, 19, "insufficient_sample"),
                                      ([0.001] * 56, 20, "constant_differences")):
            with self.subTest(reason=reason, trades=trades), patch.object(engine.stats, "bootstrap") as draw:
                result = engine.compare_scenario(daily, [0.0] * len(daily), trades)
                self.assertEqual(result["cash"]["status"], reason)
                self.assertIsNone(result["cash"]["p_one_sided"])
                draw.assert_not_called()
        benchmark = [0.0] * len(weekly)
        result = engine.compare_scenario(weekly, benchmark, 20)
        for comparison in result.values():
            self.assertEqual(comparison["status"], "tested")
            self.assertEqual(comparison["p_one_sided"], 1 / 2001)
            self.assertEqual(comparison["p_adjusted_experiment_budget"], 36 / 2001)

    def test_even_favorable_statistics_are_retrospective(self):
        favorable = {"status": "tested", "mean_daily_excess": 0.01, "p_adjusted_experiment_budget": 0.01}
        with patch.object(engine, "compare_scenario", return_value={"cash": favorable, "buy_hold": favorable}):
            report = engine.evaluate(self.plan, engine.Market(self.rows))
            with patch.object(engine, "PREVIOUSLY_EXPLORED", self.test):
                explored = engine.evaluate(self.plan, engine.Market(self.rows))
        self.assertTrue(report["hypothesis_supported_in_historical_window"])
        self.assertEqual(report["decision"], "historical_signal_only")
        self.assertEqual(report["paper_candidates"], [])
        self.assertTrue(explored["overlaps_prior_exploration"])
        self.assertFalse(explored["hypothesis_supported_in_historical_window"])
