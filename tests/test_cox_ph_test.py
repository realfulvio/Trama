"""Cox regression: the proportional hazards test (score test of the interactions with time).

The expected values are those of ``survival::cox.zph(terms = TRUE, singledf = FALSE, global = TRUE)`` written by
``tests/data/cox-ph-test/oracolo.R`` and ``oracolo-casi.R`` (R 4.6.2, survival 3.8.12). They are compared to
1e-6 absolute and relative, with the degrees of freedom exact.
"""
from pathlib import Path
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import cox_exact, cox_newton, cox_outputs as cox, cox_ph_test as ph
from analisi.processing import FieldError

DATA = Path(__file__).resolve().parent / "data" / "cox-ph-test"
TRANSFORMS = {"km": ph.KM, "rank": ph.RANK, "identity": ph.IDENTITY}
FIELDS = {"Time": "Tempo", "Event": "Evento", "Predictors": ["X", "Gruppo"], "Categorical predictors": ["Gruppo"]}


def options(ties="Efron", transform=None, **extra):
    return {**FIELDS, "Ties": ties, cox.PH_TEST: True, **({ph.TRANSFORM: transform} if transform else {}), **extra}


def close(actual, expected, message=""):
    assert abs(actual - expected) <= 1e-6 + 1e-6 * abs(expected), f"{message}: {actual!r} != {expected!r}"


def compare(test, sheet, expected, label):
    test.assertEqual(list(sheet.index), [name if name != "GLOBAL" else ph.GLOBAL for name in expected["term"]], label)
    test.assertEqual(sheet["df"].tolist(), expected["df"].tolist(), label)
    for (term, row), (_, wanted) in zip(sheet.iterrows(), expected.iterrows()):
        close(row["Chi-square"], wanted["chisq"], f"{label} {term} chisq")
        close(row["p"], wanted["p"], f"{label} {term} p")
        test.assertEqual(row["Note"], "", label)


class OracleTests(unittest.TestCase):
    def test_every_ties_method_and_transform_matches_cox_zph(self):
        data, expected = pd.read_csv(DATA / "dati.csv"), pd.read_csv(DATA / "atteso.csv")
        self.assertEqual(len(expected), 18)
        for ties in ("Breslow", "Efron"):
            for key, transform in TRANSFORMS.items():
                tables = cox.cox_result(data, options(ties, transform)).tables
                compare(self, tables[ph.SHEET], expected[(expected["ties"] == ties.lower())
                                                         & (expected["transform"] == key)], f"{ties} {key}")

    def test_the_default_transform_is_kaplan_meier(self):
        data = pd.read_csv(DATA / "dati.csv")
        explicit = cox.cox_result(data, options("Efron", ph.KM)).tables[ph.SHEET]
        pd.testing.assert_frame_equal(cox.cox_result(data, options("Efron")).tables[ph.SHEET], explicit,
                                      check_exact=True)

    def test_filtered_translated_recoded_and_reordered_designs_match_cox_zph(self):
        expected = pd.read_csv(DATA / "atteso-casi.csv")
        base = pd.read_csv(DATA / "dati.csv")
        filtered = pd.read_csv(DATA / "dati-filtro.csv")
        shifted = base.assign(X=base["X"] + 1000)
        recoded = base.assign(Gruppo=base["Gruppo"].map({"A": "Z", "B": "Y", "C": "X"}))
        frames = {"filtro": filtered, "traslazione": shifted, "ricodifica": recoded, "riordino": base.iloc[::-1]}
        self.assertEqual(set(frames), set(expected["case"]))
        for case, frame in frames.items():
            for ties in ("Breslow", "Efron"):
                for key, transform in TRANSFORMS.items():
                    tables = cox.cox_result(frame, options(ties, transform)).tables
                    rows = expected[(expected["case"] == case) & (expected["ties"] == ties.lower())
                                    & (expected["transform"] == key)]
                    compare(self, tables[ph.SHEET], rows, f"{case} {ties} {key}")

    def test_a_factor_level_lost_to_the_filter_is_not_a_degree_of_freedom(self):
        filtered = pd.read_csv(DATA / "dati-filtro.csv")
        self.assertEqual(sorted(filtered["Gruppo"].unique()), ["A", "B", "C", "D"])
        sheet = cox.cox_result(filtered, options()).tables[ph.SHEET]
        self.assertEqual(sheet["df"].tolist(), [1, 2, 3])
        self.assertEqual(cox.cox_result(filtered, options()).tables["Model"].at["N", "Value"], 90)

    def test_the_global_test_is_joint_and_not_the_sum_of_the_terms(self):
        sheet = cox.cox_result(pd.read_csv(DATA / "dati.csv"), options()).tables[ph.SHEET]
        self.assertNotAlmostEqual(sheet["Chi-square"].iloc[:-1].sum(), sheet.at[ph.GLOBAL, "Chi-square"], places=6)
        self.assertEqual(sheet.at["Gruppo", "df"], 2)


class BaseFitTests(unittest.TestCase):
    def test_turning_the_test_on_changes_no_number_of_the_base_sheets(self):
        data = pd.read_csv(DATA / "dati.csv")
        for ties in ("Breslow", "Efron"):
            on = cox.cox_result(data, options(ties)).tables
            off = cox.cox_result(data, {**options(ties), cox.PH_TEST: False}).tables
            legacy = cox.cox_result(data, {**FIELDS, "Ties": ties}).tables
            self.assertEqual(list(off), list(legacy))
            self.assertEqual(list(on), [*off, ph.SHEET, ph.SETUP_SHEET])
            for name in off:
                pd.testing.assert_frame_equal(on[name], off[name], check_exact=True)
                pd.testing.assert_frame_equal(off[name], legacy[name], check_exact=True)

    def test_the_test_adds_no_second_estimate(self):
        data = pd.read_csv(DATA / "dati.csv")
        with mock.patch.object(cox_newton, "fit", wraps=cox_newton.fit) as spy:
            cox.cox_result(data, options("Efron", transform=ph.RANK, **{cox.SCALED: True, cox.COX_SNELL: True}))
        self.assertEqual(spy.call_count, 1)

    def test_a_bad_transform_names_its_control(self):
        data = pd.read_csv(DATA / "dati.csv")
        with self.assertRaises(FieldError) as caught:
            cox.cox_result(data, options(transform="Log"))
        self.assertEqual(caught.exception.field, ph.TRANSFORM)

    def test_the_exact_conditional_method_is_refused_on_the_control_and_never_swapped(self):
        data = pd.read_csv(DATA / "dati.csv")
        with self.assertRaises(FieldError) as caught:
            cox_exact.cox_exact_result(data, options(cox_exact.EXACT))
        self.assertEqual(caught.exception.field, ph.PH_TEST)
        self.assertIn("Exact (conditional)", str(caught.exception))
        result = cox_exact.cox_exact_result(data, {**options(cox_exact.EXACT), cox.PH_TEST: False})
        self.assertNotIn(ph.SHEET, result.tables)

    def test_only_censored_rows_fail_in_the_base_fit_with_no_test_sheet(self):
        data = pd.read_csv(DATA / "dati.csv").assign(Evento=0)
        with self.assertRaises(FieldError) as caught:
            cox.cox_result(data, options())
        self.assertEqual(caught.exception.field, cox.EVENT_VALUE)
        with self.assertRaises(ValueError) as caught:
            cox.cox_result(data.assign(Evento=[1] + [0] * (len(data) - 1)), options())
        self.assertIn("at least two events", str(caught.exception))


class DegenerateTests(unittest.TestCase):
    def frame(self):
        # Every event happens at t = 5: no transformation of time varies across the events.
        return pd.DataFrame({"Tempo": [5, 5, 5, 5, 5, 5, 9, 9, 7, 8, 6, 9],
                             "Evento": [1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0],
                             "X": [.2, -.4, .9, 1.4, -1.1, .3, .5, -.7, 1.0, -.2, .1, .8],
                             "Gruppo": list("ABCABCABCABC")})

    def test_times_without_information_give_a_note_and_no_p_value(self):
        for ties in ("Breslow", "Efron"):
            for transform in ph.TRANSFORMS:
                result = cox.cox_result(self.frame(), options(ties, transform))
                sheet = result.tables[ph.SHEET]
                self.assertTrue(sheet["Chi-square"].isna().all(), (ties, transform))
                self.assertTrue(sheet["p"].isna().all(), (ties, transform))
                self.assertEqual(set(sheet["Note"]), {ph.NOTES["time"]})
                self.assertEqual(sheet["df"].tolist(), [1, 2, 3])
                # The base estimate is intact.
                off = cox.cox_result(self.frame(), {**options(ties, transform), cox.PH_TEST: False})
                pd.testing.assert_frame_equal(result.tables["Coefficients"], off.tables["Coefficients"],
                                              check_exact=True)

    def test_a_singular_efficient_information_is_a_note_and_not_a_number(self):
        chi, note = ph._statistic(np.ones(2), np.eye(2), np.ones((2, 2)), np.ones((2, 2)), [0, 1])
        self.assertTrue(np.isnan(chi))
        self.assertEqual(note, ph.NOTES["singular"])

    def test_transforms_of_a_small_sample_by_hand(self):
        time, event = [1., 2., 2., 3.], [1, 1, 0, 1]
        np.testing.assert_allclose(ph.transformed_time(time, event, ph.KM), [0, .25, .25, .5], atol=1e-15)
        np.testing.assert_array_equal(ph.transformed_time(time, event, ph.RANK), [1, 2.5, 2.5, 4])
        np.testing.assert_array_equal(ph.transformed_time(time, event, ph.IDENTITY), time)


class ScaleTests(unittest.TestCase):
    def test_identity_accepts_small_time_units_and_large_origins(self):
        frame = pd.read_csv(DATA / "dati.csv")
        opts = options("Efron", ph.IDENTITY)
        reference = cox.cox_result(frame, opts).tables[ph.SHEET]
        for scale, offset in ((1e-14, 0), (1, 1e14)):
            with self.subTest(scale=scale, offset=offset):
                changed = frame.assign(Tempo=frame["Tempo"] * scale + offset)
                sheet = cox.cox_result(changed, opts).tables[ph.SHEET]
                pd.testing.assert_frame_equal(sheet, reference, rtol=1e-9, atol=1e-9)

    def test_a_translation_a_rescaling_and_a_time_unit_change_nothing(self):
        rng = np.random.default_rng(7)
        n = 400
        frame = pd.DataFrame({"Tempo": np.round(rng.exponential(10, n), 1) + .1, "Evento": rng.random(n) < .7,
                              "X": rng.normal(size=n), "Gruppo": rng.choice(list("ABC"), n)}).astype({"Evento": int})
        reference = cox.cox_result(frame, options("Efron", ph.IDENTITY)).tables[ph.SHEET]
        for changed in (frame.assign(X=frame["X"] * 1e3 + 5e5), frame.assign(Tempo=frame["Tempo"] * 3600),
                        frame.sample(frac=1, random_state=3)):
            sheet = cox.cox_result(changed, options("Efron", ph.IDENTITY)).tables[ph.SHEET]
            for term in reference.index:
                close(sheet.at[term, "Chi-square"], reference.at[term, "Chi-square"], term)
                close(sheet.at[term, "p"], reference.at[term, "p"], term)


if __name__ == "__main__":
    unittest.main()
