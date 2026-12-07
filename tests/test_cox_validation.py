"""External validation of a Cox model: the engine against the package oracles and the rules of the specification.

The isolated case of the package (fixture risks in place of a fit) must give ``atteso.json`` exactly; the real fit on
the R cohorts must give R survival's predictions before its metrics are compared. Every other test pins one rule:
pairs and ties, an event at the horizon, G = 0 and the end of the estimation follow-up, a category the model never
saw, the fit cache (only the second worksheet changed), cancellation and the refusals of the recipe.
"""
import importlib.util
from itertools import product
from pathlib import Path
import threading
import unittest

import numpy as np
import pandas as pd

from analisi import cox_validation as cv
from analisi.field_error import FieldError
from analisi.workbench import analyse

DATA = Path(__file__).resolve().parent / "data" / "cox_validation"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"coxval_{name}", DATA / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def estimation(n=40, seed=3):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    group = np.where(rng.random(n) < 0.5, "a", "b")
    time = np.round(rng.exponential(4 / np.exp(0.5 * x), n), 2) + 0.01
    event = (rng.random(n) < 0.7).astype(int)
    return pd.DataFrame({"tempo": time, "evento": event, "x": x, "gruppo": group})


def options(**extra):
    base = {"Time": "tempo", "Event": "evento", "Predictors": ["x", "gruppo"], "Categorical predictors": ["gruppo"],
            "Ties": "Efron", "Event value": "1", "Censor value": "0", cv.ENABLE: True, cv.SHEET: "verifica",
            cv.TIME: "t", cv.EVENT: "e", cv.COLUMNS: {"x": "xv", "gruppo": "g"}, cv.UNITS: True,
            cv.HORIZONS: [1, 2, 3], cv.TAU: 3, cv.CALIBRATION_TIME: 2, cv.GROUPS: 3}
    base.update(extra)
    return base


def validation_sheet(n=30, seed=5):
    source = estimation(n, seed)
    return pd.DataFrame({"t": source["tempo"], "e": source["evento"], "xv": source["x"], "g": source["gruppo"]})


class PackageOracles(unittest.TestCase):
    def test_isolated_case_gives_the_expected_values(self):
        import json
        verifier = _load("verifica")
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        verifier.compare(expected, _load("risultato_motore").result())  # raises with the path of a difference

    def test_real_fit_matches_r_predictions_then_metrics(self):
        comparison = _load("confronto_r")
        found = comparison.differences(comparison.engine_tables())
        self.assertEqual(list(found)[:2], ["predittore lineare", "sopravvivenza"])
        for name, difference in found.items():
            self.assertLessEqual(difference, 1e-10, name)


class Concordance(unittest.TestCase):
    @staticmethod
    def brute(time, event, risk, weight=None):
        num = den = 0.0
        for i, j in product(range(len(time)), repeat=2):
            if not event[i] or i == j:
                continue
            if time[j] > time[i] or (time[j] == time[i] and not event[j]):
                w = 1.0 if weight is None else weight[i]
                den += w
                num += w * (0.5 if risk[i] == risk[j] else float(risk[i] > risk[j]))
        return num / den if den else np.nan, den

    def test_fast_counts_equal_every_pair_with_ties_of_time_and_risk(self):
        rng = np.random.default_rng(11)
        for trial in range(40):
            n = int(rng.integers(2, 35))
            time = rng.integers(1, 8, n).astype(float)  # many tied times
            event = rng.random(n) < 0.6
            risk = rng.integers(0, 5, n).astype(float)  # many tied risks
            weight = rng.random(n) + 0.1
            conc = cv.Concordance(time, event, risk)
            c, den, *_ = cv.concordance_index(conc, event)
            expected, expected_den = self.brute(time, event, risk)
            self.assertAlmostEqual(den, expected_den, places=9, msg=trial)
            if np.isnan(expected):
                self.assertTrue(np.isnan(c))
            else:
                self.assertAlmostEqual(c, expected, places=12, msg=trial)
            c, den, *_ = cv.concordance_index(conc, event, pair_weight=weight)
            expected, expected_den = self.brute(time, event, risk, weight)
            self.assertAlmostEqual(den, expected_den, places=9, msg=trial)

    def test_pairs_of_the_specification(self):
        # two events at time 2 form no pair; a censoring at 2 is a partner of both; equal risks count one half
        time = np.array([2.0, 2.0, 2.0, 5.0])
        event = np.array([True, True, False, False])
        risk = np.array([1.0, 3.0, 1.0, 0.0])
        c, den, concordant, discordant, tied = cv.concordance_index(cv.Concordance(time, event, risk), event)
        self.assertEqual(den, 4.0)  # (0,2), (0,3), (1,2), (1,3)
        self.assertEqual((concordant, discordant, tied), (3.0, 0.0, 1.0))
        self.assertEqual(c, 3.5 / 4)
        self.assertEqual(cv.tied_event_pairs(time, event), 1)


class Brier(unittest.TestCase):
    def test_event_at_the_horizon_counts_as_an_event(self):
        censoring = cv.censoring_curve(np.array([1.0, 2.0, 6.0]), np.array([True, False, True]))
        horizon = cv._brier_horizon(2.0, np.array([2.0, 3.0]), np.array([1, 0]), np.array([0.8, 0.6]), censoring)
        self.assertEqual(horizon.status, cv.OK)
        # G(2−) = 1 for the event at 2, G(2) = 1/2 for the subject still at risk
        np.testing.assert_allclose(horizon.contributions, [0.64 / 1.0, 0.16 / 0.5])

    def test_events_leave_before_a_censoring_at_the_same_time(self):
        censoring = cv.censoring_curve(np.array([1.0, 1.0, 2.0, 3.0]), np.array([True, False, False, True]))
        # at 1: one event leaves first, then one censoring out of three still at risk
        self.assertAlmostEqual(float(censoring.at(1.0)), 2 / 3)
        self.assertEqual(float(censoring.before(1.0)), 1.0)
        self.assertAlmostEqual(float(censoring.at(2.0)), 2 / 3 * 1 / 2)

    def test_g_zero_and_beyond_the_follow_up(self):
        censoring = cv.censoring_curve(np.array([1.0, 2.0, 4.0]), np.array([True, False, False]))
        time, event, s = np.array([1.5, 3.0]), np.array([1, 0]), np.array([0.7, 0.5])
        self.assertEqual(cv._brier_horizon(4.0, time, event, s, censoring).status, cv.STATUS["g_zero"])
        beyond = cv._brier_horizon(4.5, time, event, s, censoring)
        self.assertEqual(beyond.status, cv.STATUS["beyond"].format(limit="4"))
        self.assertIsNone(beyond.contributions)

    def test_integrated_score_stops_at_an_invalid_horizon(self):
        ok = [cv.Horizon(1.0, cv.OK), cv.Horizon(2.0, cv.OK), cv.Horizon(4.0, cv.OK)]
        self.assertEqual(cv.integrated(ok, [0.1, 0.2, 0.2])[0], (0.15 + 0.4) / 3)
        broken = [ok[0], cv.Horizon(2.0, "x"), ok[2]]
        self.assertEqual(cv.integrated(broken, [0.1, np.nan, 0.2])[3], cv.STATUS["broken"].format(time="2"))
        self.assertEqual(cv.integrated(ok[:1], [0.1])[3], cv.STATUS["few"])


class Calibration(unittest.TestCase):
    def test_equal_risks_stay_in_one_group(self):
        risk = np.array([0.1, 0.2, 0.2, 0.2, 0.3, 0.4])
        groups = cv.calibration_groups(risk, np.arange(6), 2)
        self.assertEqual(groups.tolist(), [1, 1, 1, 1, 2, 2])
        self.assertEqual(cv.calibration_groups(np.full(5, 0.3), np.arange(5), 3).tolist(), [1] * 5)


class Analysis(unittest.TestCase):
    def setUp(self):
        cv.clear_cache()

    def test_a_recipe_without_the_option_is_unchanged(self):
        plain = {key: value for key, value in options().items() if key not in cv.OPTION_NAMES}
        before = analyse("Cox regression", estimation(), plain)
        self.assertFalse(set(cv.SHEETS) & set(before.tables))
        self.assertIsNone(cv.read_settings({**plain, cv.ENABLE: False}))

    def test_new_category_and_bad_cells_are_reported_per_row(self):
        sheet = validation_sheet()
        sheet.loc[0, "g"] = "c"
        sheet.loc[1, "t"] = np.nan
        sheet.loc[2, "e"] = 7
        sheet.loc[3, "t"] = -1
        result = cv.analysis(estimation(), options(), sheet)
        outcome = result.tables["Predictions"]["Outcome"].tolist()
        self.assertEqual(outcome[0], 'Category "c" of "gruppo" (column "g") was not seen in the estimation data')
        self.assertEqual(outcome[1], 'Missing value in Time (column "t")')
        self.assertIn("neither the event value nor the censor value", outcome[2])
        self.assertEqual(outcome[3], 'Negative time in column "t": -1')
        self.assertEqual(set(outcome[4:]), {cv.USED})
        measures = result.tables["Validation"]
        self.assertEqual(int(measures.loc["Harrell C", "Subjects"]), len(sheet) - 4)

    def test_italian_reasons_translate_the_roles_and_keep_worksheet_text(self):
        from analisi import cox_validation_labels as labels
        from analisi.i18n import active_language, set_language
        sheet = validation_sheet()
        sheet.loc[0, "g"] = "c"
        sheet.loc[1, "t"] = np.nan
        result = cv.analysis(estimation(), options(), sheet)
        previous = active_language()
        set_language("it")
        try:
            shown = labels.cells(cv.PREDICTIONS_SHEET, result.tables[cv.PREDICTIONS_SHEET])["Outcome"].tolist()
        finally:
            set_language(previous)
        self.assertEqual(shown[:3], ['La categoria "c" di "gruppo" (colonna "g") non compare nei dati di stima',
                                     'Valore mancante in Tempo (colonna "t")', "Usata"])

    def test_only_the_second_sheet_changed_reuses_the_fit(self):
        frame, recipe = estimation(), options()
        cv.analysis(frame, recipe, validation_sheet())
        fits = cv.STATS["fits"]
        changed = validation_sheet()
        changed.loc[0, "xv"] = 3.0
        cv.analysis(frame, recipe, changed)
        cv.analysis(frame, {**recipe, cv.HORIZONS: [1, 2]}, changed)
        self.assertEqual(cv.STATS["fits"], fits)
        frame.loc[0, "x"] = 2.5
        cv.analysis(frame, recipe, changed)
        self.assertEqual(cv.STATS["fits"], fits + 1)

    def test_horizon_beyond_the_follow_up_gives_no_score(self):
        frame = estimation()
        last = float(frame["tempo"].max())
        result = cv.analysis(frame, options(**{cv.HORIZONS: [1, last + 5]}), validation_sheet())
        brier = result.tables["Brier"]
        self.assertTrue(np.isnan(brier["Brier"].iloc[1]))
        self.assertTrue(brier["Status"].iloc[1].startswith("Beyond the estimation follow-up"))
        self.assertTrue(result.tables["Predictions"][f"Survival at {cv.number_text(last + 5)}"].isna().all())

    def test_bootstrap_is_reproducible_and_cancellable(self):
        recipe = options(**{cv.BOOTSTRAP: True, cv.REPLICATES: 200, cv.SEED: 9})
        first = cv.analysis(estimation(), recipe, validation_sheet()).tables["Validation"]
        second = cv.analysis(estimation(), recipe, validation_sheet()).tables["Validation"]
        pd.testing.assert_frame_equal(first, second)
        self.assertEqual(int(first.loc["Harrell C", "Valid replicates"]), 200)
        self.assertLess(first.loc["Harrell C", "CI lower"], first.loc["Harrell C", "CI upper"])
        from analisi.analysis_chain import ChainCancelled
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            cv.analysis(estimation(), recipe, validation_sheet(), cancel=cancel)

    def test_bootstrap_hands_the_gil_to_the_window_and_reports_progress(self):
        # On Windows a tight loop of short numpy calls kept the GIL: the window froze until the end (no progress bar,
        # no Cancel). The loop now sleeps briefly every YIELD_EVERY seconds of work.
        from unittest import mock
        seen = []
        recipe = options(**{cv.BOOTSTRAP: True, cv.REPLICATES: 300, cv.SEED: 1})
        with mock.patch.object(cv, "YIELD_EVERY", 0.0), mock.patch.object(cv.time, "sleep") as sleep:
            cv.analysis(estimation(), recipe, validation_sheet(), progress=lambda done, total: seen.append(done))
        self.assertGreater(sleep.call_count, 0)
        self.assertEqual(seen[-1], 300)
        self.assertEqual(seen, sorted(seen))

    def test_refusals_of_the_recipe(self):
        cases = [({"Time format": "Intervals (start, stop]"}, cv.ENABLE), ({"Strata": "gruppo"}, cv.ENABLE), ({"Ties": "Exact"}, cv.ENABLE),
                 ({cv.UNITS: False}, cv.UNITS), ({cv.HORIZONS: []}, cv.HORIZONS),
                 ({cv.HORIZONS: [2, 2]}, cv.HORIZONS), ({cv.TAU: 0}, cv.TAU), ({cv.GROUPS: 11}, cv.GROUPS),
                 ({cv.LEVEL: 100}, cv.LEVEL), ({cv.CENSOR_VALUE: "1"}, cv.CENSOR_VALUE),
                 ({cv.BOOTSTRAP: True, cv.REPLICATES: 50}, cv.REPLICATES)]
        for change, field in cases:
            with self.subTest(change=change):
                with self.assertRaises(FieldError) as raised:
                    cv.read_settings(options(**change), ["x", "gruppo"])
                self.assertEqual(raised.exception.field, field)
        with self.assertRaises(FieldError) as raised:
            cv.analysis(estimation(), options(), None)
        self.assertEqual(raised.exception.field, cv.SHEET)


if __name__ == "__main__":
    unittest.main()
