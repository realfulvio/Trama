"""Cox regression on intervals (start, stop]: the R reference, the risk-set convention and the validation.

``data/cox-intervals`` holds the synthetic inputs of the delivery packet and ``atteso.json``, written by
``oracolo.py`` through ``survival::coxph(Surv(Inizio, Fine, Evento) ~ X + Arm + strata(Sito))`` (R 4.6.2, survival
3.8.12; reproduced with R 4.3.3, survival 3.5.8). Tolerance: relative 1e-7.
"""
import json
from pathlib import Path
import threading
import unittest

import numpy as np
import pandas as pd

from analisi import cox_intervals as ci, cox_outputs, workbench
from analisi.i18n import active_language, set_language
from analisi.processing import FieldError

DATA = Path(__file__).resolve().parent / "data" / "cox-intervals"
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
NAMES = {"X": "X", "Arm [B]": "ArmB"}


def options(ties="Efron", robust=False, **extra):
    return {ci.FORMAT: ci.INTERVALS, ci.SUBJECT: "ID", ci.START: "Inizio", "Time": "Fine", "Event": "Evento",
            "Predictors": ["X", "Arm"], "Categorical predictors": ["Arm"], "Ties": ties, "Strata": "Sito",
            "Event value": "1", "Censor value": "0", ci.VARIANCE: ci.ROBUST_SE if robust else ci.MODEL_SE, **extra}


def read(name):
    return pd.read_csv(DATA / f"{name}.csv")


def candidate(result):
    """The packet's JSON shape, read from the sheets that were produced."""
    tables = result.tables
    model = tables[ci.MODEL]["Value"]
    return {
        "riepilogo": {"soggetti": int(model["Subjects"]), "intervalli": int(model["Intervals"]),
                      "eventi": int(model["Events"]), "loglik0": float(model["Log likelihood (null model)"]),
                      "loglik": float(model["Log likelihood"])},
        "coefficienti": [{"termine": NAMES[name], "beta": row["Estimate"], "se": row["SE"], "hr": row["Exp(estimate)"],
                          "ci_low": row["Exp CI 95% low"], "ci_high": row["Exp CI 95% high"]}
                         for name, row in tables[ci.COEFFICIENTS].iterrows()],
        "rischio": [{"strato": row["Stratum"], "tempo": int(row["Time"]), "a_rischio": int(row["At risk"]),
                     "eventi": int(row["Events"]), "H0": row["Baseline cumulative hazard"]}
                    for _, row in tables[ci.RISK_SHEET].iterrows()],
    }


class ReferenceTests(unittest.TestCase):
    CASES = (("intervalli_breslow", "intervalli", "Breslow", False), ("intervalli_efron", "intervalli", "Efron", False),
             ("intervalli_robusto", "intervalli", "Efron", True), ("singoli_efron", "singoli", "Efron", False),
             ("spezzati_efron", "spezzati", "Efron", False))

    def assert_same(self, expected, actual, path):
        if isinstance(expected, dict):
            self.assertEqual(set(expected), set(actual), path)
            for key in expected:
                self.assert_same(expected[key], actual[key], f"{path}.{key}")
        elif isinstance(expected, list):
            self.assertEqual(len(expected), len(actual), path)
            for index, (left, right) in enumerate(zip(expected, actual, strict=True)):
                self.assert_same(left, right, f"{path}[{index}]")
        elif isinstance(expected, float):
            self.assertTrue(np.isclose(actual, expected, rtol=1e-7, atol=1e-9), f"{path}: {actual!r} vs {expected!r}")
        else:
            self.assertEqual(expected, actual, path)

    def test_the_five_fits_match_survival_coxph(self):
        for case, name, ties, robust in self.CASES:
            with self.subTest(case=case):
                result = ci.cox_intervals_result(read(name), options(ties, robust))
                self.assert_same(EXPECTED[case], candidate(result), case)

    def test_the_invalid_cards_are_blocked_and_name_the_subject(self):
        frame = read("invalidi")
        for case, part in frame.groupby("Caso", sort=False):
            with self.subTest(case=case), self.assertRaises(ci.StructureError) as caught:
                ci.cox_intervals_result(part.drop(columns="Caso").reset_index(drop=True), options())
            self.assertEqual(EXPECTED["invalidi"][case],
                             {"esito": "errore_strutturale", "id": caught.exception.subject})
            self.assertIn(f'"{caught.exception.subject}"', str(caught.exception))

    def test_an_entry_at_an_event_time_is_not_at_risk_at_that_time(self):
        frame = read("intervalli")
        entry = frame.loc[frame["ID"] == "S49", "Inizio"].iat[0]
        risk = ci.cox_intervals_result(frame, options()).tables[ci.RISK_SHEET]
        nord = risk[(risk["Stratum"] == "Nord") & (risk["Time"] == entry)]
        self.assertEqual(nord["At risk"].iat[0], 23)
        earlier = frame.astype({"Inizio": float})
        earlier.loc[earlier["ID"] == "S49", "Inizio"] = entry - 0.5
        risk = ci.cox_intervals_result(earlier, options()).tables[ci.RISK_SHEET]
        self.assertEqual(risk[(risk["Stratum"] == "Nord") & (risk["Time"] == entry)]["At risk"].iat[0], 24)

    def test_any_row_order_gives_the_same_sheets_bit_for_bit(self):
        frame = read("intervalli")
        first = ci.cox_intervals_result(frame, options(robust=True)).tables
        for seed in (1, 2, 3):
            shuffled = frame.sample(frac=1, random_state=seed).reset_index(drop=True)
            again = ci.cox_intervals_result(shuffled, options(robust=True)).tables
            for name in (ci.COEFFICIENTS, ci.RISK_SHEET):
                pd.testing.assert_frame_equal(again[name], first[name], check_exact=True)
            pd.testing.assert_frame_equal(again[ci.MODEL], first[ci.MODEL], check_exact=True)

    def test_split_and_whole_follow_up_give_the_same_fit(self):
        whole = ci.cox_intervals_result(read("singoli"), options()).tables
        split = ci.cox_intervals_result(read("spezzati"), options()).tables
        pd.testing.assert_frame_equal(split[ci.COEFFICIENTS], whole[ci.COEFFICIENTS], rtol=1e-12)
        self.assertAlmostEqual(split[ci.MODEL]["Value"]["Log likelihood"], whole[ci.MODEL]["Value"]["Log likelihood"],
                               places=11)
        self.assertEqual(split[ci.MODEL]["Value"]["Intervals"], 96)
        self.assertEqual(whole[ci.MODEL]["Value"]["Intervals"], 48)

    def test_intervals_from_zero_agree_with_the_single_time_fit(self):
        frame = read("singoli")
        single = cox_outputs.cox_result(frame, {"Time": "Fine", "Event": "Evento", "Predictors": ["X", "Arm"],
                                                "Categorical predictors": ["Arm"], "Ties": "Efron", "Strata": "Sito",
                                                "Event value": "1", "Censor value": "0"}).tables
        intervals = ci.cox_intervals_result(frame, options()).tables
        for column in ("Estimate", "SE", "p"):
            np.testing.assert_allclose(intervals[ci.COEFFICIENTS][column], single["Coefficients"][column], rtol=1e-9)
        self.assertAlmostEqual(intervals[ci.MODEL]["Value"]["Log likelihood"],
                               single["Model"]["Value"]["Log likelihood"], places=10)

    def test_robust_errors_change_neither_the_estimate_nor_the_likelihood(self):
        frame = read("intervalli")
        model = ci.cox_intervals_result(frame, options()).tables
        robust = ci.cox_intervals_result(frame, options(robust=True)).tables
        pd.testing.assert_series_equal(robust[ci.COEFFICIENTS]["Estimate"], model[ci.COEFFICIENTS]["Estimate"],
                                       check_exact=True)
        pd.testing.assert_frame_equal(robust[ci.MODEL], model[ci.MODEL], check_exact=True)
        pd.testing.assert_series_equal(robust[ci.COEFFICIENTS]["Model SE"], model[ci.COEFFICIENTS]["SE"],
                                       check_names=False, check_exact=True)
        self.assertNotIn("Model SE", model[ci.COEFFICIENTS])
        self.assertTrue((robust[ci.COEFFICIENTS]["SE"] != model[ci.COEFFICIENTS]["SE"]).all())
        notes = robust[ci.NOTES_SHEET]["Note"]
        self.assertIn("clustered by subject", notes["Standard errors"])

    def test_the_notes_name_the_reference_and_the_subjects_with_gaps(self):
        frame = read("intervalli")
        notes = ci.cox_intervals_result(frame, options()).tables[ci.NOTES_SHEET]["Note"]
        self.assertEqual(notes["Baseline hazard"], "Cumulative hazard at X = 0, Arm = A; predictors not centred.")
        self.assertEqual(notes["Gaps"], "2 subjects have gaps between intervals and are not at risk during them: "
                                        "S13, S39.")
        self.assertEqual(notes["Ties"], "Efron")
        without = ci.cox_intervals_result(read("spezzati"), options()).tables[ci.NOTES_SHEET]["Note"]
        self.assertEqual(without["Gaps"], "No gaps between the intervals of a subject.")


class ValidationTests(unittest.TestCase):
    def test_an_empty_or_excluded_cell_excludes_the_whole_subject(self):
        frame = read("intervalli")
        rows = np.flatnonzero(frame["ID"] == "S05")
        self.assertEqual(len(rows), 2)
        broken = frame.copy()
        broken["X"] = broken["X"].astype(object)
        broken.loc[rows[1], "X"] = None
        broken.attrs["excluded_cells"] = {(int(np.flatnonzero(frame["ID"] == "S07")[0]), "Arm")}
        result = ci.cox_intervals_result(broken, options()).tables
        excluded = result[ci.EXCLUDED_SHEET]
        self.assertEqual(excluded["Subject"].tolist(), ["S05", "S07"])
        self.assertEqual(excluded["Problem"].tolist(), [ci.EMPTY_CELL, ci.EXCLUDED_CELL])
        self.assertEqual(excluded["Source rows"].iat[0], str(rows[1] + 1))
        model = result[ci.MODEL]["Value"]
        removed = frame[~frame["ID"].isin(["S05", "S07"])].reset_index(drop=True)
        reference = ci.cox_intervals_result(removed, options()).tables
        pd.testing.assert_frame_equal(result[ci.COEFFICIENTS], reference[ci.COEFFICIENTS], check_exact=True)
        self.assertEqual(model["Excluded subjects"], 2)
        self.assertEqual(model["Excluded rows"], int(frame["ID"].isin(["S05", "S07"]).sum()))
        self.assertEqual(model["Subjects"], 47)

    def test_a_text_covariate_excludes_its_subject_and_blank_rows_are_ignored(self):
        frame = read("intervalli").astype({"X": object})
        frame.loc[0, "X"] = "n.d."
        blank = pd.DataFrame([[None] * len(frame.columns)], columns=frame.columns)
        result = ci.cox_intervals_result(pd.concat([frame, blank], ignore_index=True), options()).tables
        self.assertEqual(result[ci.EXCLUDED_SHEET]["Problem"].tolist(), [ci.NOT_A_NUMBER])
        self.assertEqual(result[ci.EXCLUDED_SHEET]["Subject"].tolist(), [frame.loc[0, "ID"]])

    def test_a_row_without_subject_blocks_the_fit_on_the_subject_control(self):
        frame = read("intervalli").astype({"ID": object})
        frame.loc[3, "ID"] = None
        with self.assertRaises(ci.StructureError) as caught:
            ci.cox_intervals_result(frame, options())
        self.assertEqual(caught.exception.field, ci.SUBJECT)
        self.assertIn("Row 4", str(caught.exception))

    def test_an_excluded_subject_id_cannot_identify_an_interval(self):
        frame = read("intervalli")
        frame.attrs["excluded_cells"] = {(3, "ID")}
        with self.assertRaises(ci.StructureError) as caught:
            ci.read_intervals(frame, options())
        self.assertEqual((caught.exception.field, caught.exception.kind), (ci.SUBJECT, "missing_subject"))
        self.assertIn("is excluded", str(caught.exception))

    def test_excluded_event_and_stratum_cells_are_ignored_by_structure_checks(self):
        frame = read("intervalli")
        rows = np.flatnonzero(frame["ID"] == "S05")
        self.assertEqual(len(rows), 2)
        for column, value in (("Evento", 7), ("Sito", "Altrove")):
            with self.subTest(column=column):
                edited = frame.copy()
                edited.loc[rows[0], column] = value
                edited.attrs["excluded_cells"] = {(int(rows[0]), column)}
                result = ci.read_intervals(edited, options())
                self.assertNotIn("S05", result.subject)
                self.assertEqual(result.excluded["Subject"].tolist(), ["S05"])
                self.assertEqual(result.excluded["Problem"].tolist(), [ci.EXCLUDED_CELL])

    def test_bounds_must_be_finite_and_start_nonnegative(self):
        for column, value, field, kind in (("Inizio", -1, ci.START, "negative_start"),
                                           ("Fine", np.inf, "Time", "invalid_bound"),
                                           ("Inizio", 20, ci.START, "empty_interval")):
            frame = read("intervalli")
            frame[column] = frame[column].astype(float)
            frame.loc[0, column] = value
            with self.subTest(column=column, value=value), self.assertRaises(ci.StructureError) as caught:
                ci.cox_intervals_result(frame, options())
            self.assertEqual((caught.exception.field, caught.exception.kind), (field, kind))
            self.assertEqual(caught.exception.subject, frame.loc[0, "ID"])

    def test_two_events_of_one_subject_are_refused(self):
        frame = pd.DataFrame({"ID": ["A", "A", "B", "C"], "Inizio": [0, 2, 0, 0], "Fine": [2, 5, 4, 6],
                              "Evento": [1, 1, 1, 0], "X": [0., 1., 2., 3.], "Arm": ["A", "B", "A", "B"],
                              "Sito": ["Nord"] * 4})
        with self.assertRaises(ci.StructureError) as caught:
            ci.cox_intervals_result(frame, options())
        self.assertEqual((caught.exception.subject, caught.exception.kind), ("A", "event_not_last"))

    def test_roles_and_outputs_are_refused_on_their_control(self):
        frame = read("intervalli")
        cases = ((options(Ties="Exact (conditional)"), "Ties"),
                 ({**options(), "Predict survival": True}, "Predict survival"),
                 ({**options(), "Proportional hazards test": True}, "Proportional hazards test"),
                 ({**options(), "Graph display": "Predicted survival"}, "Graph display"),
                 ({**options(), ci.START: "Fine"}, "Time"), ({**options(), ci.SUBJECT: None}, ci.SUBJECT),
                 ({**options(), "Predictors": ["X", "Inizio"]}, "Predictors"),
                 ({**options(), "Strata": "ID"}, "Strata"))
        for recipe, field in cases:
            with self.subTest(field=field), self.assertRaises(FieldError) as caught:
                ci.cox_intervals_result(frame, recipe)
            self.assertEqual(caught.exception.field, field)

    def test_robust_errors_are_refused_with_a_single_time(self):
        frame = read("singoli")
        recipe = {"Time": "Fine", "Event": "Evento", "Predictors": ["X"], "Categorical predictors": [],
                  "Ties": "Efron", ci.FORMAT: ci.SINGLE, ci.VARIANCE: ci.ROBUST_SE}
        with self.assertRaises(FieldError) as caught:
            workbench.analyse("Cox regression", frame, recipe)
        self.assertEqual(caught.exception.field, ci.VARIANCE)

    def test_a_cancelled_fit_publishes_nothing(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ci.CoxIntervalsCancelled):
            workbench.analyse("Cox regression", read("intervalli"), options(), cancel=cancel)

    def test_a_previous_recipe_and_the_single_time_format_keep_the_original_sheets(self):
        frame = read("singoli")
        legacy = {"Time": "Fine", "Event": "Evento", "Predictors": ["X", "Arm"], "Categorical predictors": ["Arm"],
                  "Ties": "Efron"}
        before = workbench.analyse("Cox regression", frame, legacy).tables
        after = workbench.analyse("Cox regression", frame, {**legacy, ci.FORMAT: ci.SINGLE}).tables
        self.assertEqual(list(before), list(after))
        for name in before:
            pd.testing.assert_frame_equal(after[name], before[name], check_exact=True)

    def test_text_event_codes_are_read_as_in_the_single_time_dialog(self):
        frame = read("intervalli")
        frame["Evento"] = frame["Evento"].map({1: "morto", 0: "vivo"})
        coded = ci.cox_intervals_result(frame, {**options(), "Event value": "morto", "Censor value": "vivo"})
        reference = ci.cox_intervals_result(read("intervalli"), options())
        pd.testing.assert_frame_equal(coded.tables[ci.COEFFICIENTS], reference.tables[ci.COEFFICIENTS],
                                      check_exact=True)


class ItalianTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")

    def test_messages_and_fixed_words_are_translated(self):
        from analisi import cox_intervals_labels as labels
        frame = read("invalidi")
        part = frame[frame["Caso"] == "sovrapposto"].drop(columns="Caso").reset_index(drop=True)
        with self.assertRaises(ci.StructureError) as caught:
            ci.cox_intervals_result(part, options())
        self.assertEqual(labels.message(caught.exception), 'Soggetto "S01": gli intervalli delle righe 1, 2 si '
                                                           "sovrappongono. Gli intervalli di un soggetto non devono "
                                                           "sovrapporsi.")
        tables = ci.cox_intervals_result(read("intervalli"), options(robust=True)).tables
        caption, headers = labels.labels(ci.RISK_SHEET, tables[ci.RISK_SHEET])
        self.assertEqual((caption, headers["At risk"]), ("Insiemi a rischio", "A rischio"))
        self.assertEqual(labels.labels(ci.COEFFICIENTS, tables[ci.COEFFICIENTS])[1], {"Model SE": "ES del modello"})
        notes = labels.cells(ci.NOTES_SHEET, tables[ci.NOTES_SHEET])
        self.assertEqual(notes["Note"].iat[4], "2 soggetti hanno lacune fra gli intervalli e non sono a rischio "
                                               "durante le lacune: S13, S39.")
        self.assertEqual(notes["Note"].iat[3], "Rischio cumulato con X = 0, Arm = A; predittori non centrati.")
        shown = labels.cells(ci.MODEL, tables[ci.MODEL])
        self.assertEqual(shown.index[0], "Soggetti")
        self.assertFalse(labels.owns("Model", pd.DataFrame({"Value": [1]}, index=["N"])))


if __name__ == "__main__":
    unittest.main()
