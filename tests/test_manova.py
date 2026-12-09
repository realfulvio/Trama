"""MANOVA engine: the delivered R reference through the delivered verifier, further R references (no covariate,
additive model, reversed responses, rescaled units, one factor with a covariate), E and H against R, invariance to the
order and the units of the responses, the refusals on their field (collinear, constant and exactly fitted responses,
empty cells, levels whose rows are all omitted, constant or dependent covariates, too few residual degrees of
freedom, recipe errors), statistics that are not estimable, cell statistics, omitted rows, exclusions, the fit cache,
cancel, Italian tables and the absence of any matrix of all rows against all rows.
"""
import csv
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import tracemalloc
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi import manova as mv
from analisi.field_error import FieldError
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "manova"
sys.path.insert(0, str(ROOT))
import manova_adapter as adapter  # noqa: E402


def _reference(name):
    with (DATA / name).open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _close(actual, expected, relative=1e-9, absolute=0.0):
    return math.isclose(float(actual), float(expected), rel_tol=relative, abs_tol=absolute)


class DeliveredReferenceTests(unittest.TestCase):
    def setUp(self):
        mv.clear_cache()

    def test_engine_passes_the_delivered_verifier(self):
        with tempfile.TemporaryDirectory() as folder:
            path = adapter.write(Path(folder) / "risultato.csv",
                                 {case: adapter.engine_tests(case) for case in adapter.CASES})
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: 20", result.stdout)

    def test_delivered_values_to_twelve_digits(self):
        worst = 0.0
        for row in _reference("atteso.csv"):
            tests = adapter.engine_tests(row["Case"])
            found = tests[(tests["Term"] == row["Term"]) & (tests["Statistic"] == row["Statistic"])]
            self.assertEqual(len(found), 1, row)
            found = found.iloc[0]
            self.assertEqual(found["Df"], abs(int(row["Df"])))
            for sheet, name in (("Value", "Value"), ("Approx. F", "F"), ("Num df", "NumDf"), ("Den df", "DenDf"),
                                ("p", "P")):
                worst = max(worst, abs(found[sheet] - float(row[name])) / abs(float(row[name])))
        self.assertLess(worst, 1e-12)

    def test_further_r_references(self):
        rows = _reference("atteso_casi.csv")
        self.assertEqual({row["Case"] for row in rows}, set(adapter.EXTRA))
        for case in adapter.EXTRA:
            tests = adapter.engine_tests(case)
            expected = [row for row in rows if row["Case"] == case]
            self.assertEqual(len(tests), len(expected), case)
            for row in expected:
                found = tests[(tests["Term"] == row["Term"])
                              & (tests["Statistic"] == row["Statistic"])].iloc[0]
                self.assertEqual(found["Df"], int(row["Df"]), (case, row["Term"]))
                for sheet, name in (("Value", "Value"), ("Approx. F", "F"), ("Num df", "NumDf"),
                                    ("Den df", "DenDf"), ("p", "P")):
                    self.assertTrue(_close(found[sheet], row[name], 1e-9, 1e-14 if name == "P" else 0),
                                    (case, row["Term"], row["Statistic"], name, found[sheet], row[name]))

    def test_e_and_h_against_r(self):
        options = {**adapter.recipe("due-fattori-dose"), mv.MATRICES: mv.MATRICES_SSCP}
        matrices = mv.run(adapter.frame("fattoriale"), options)[0][mv.MATRIX_SHEET]
        expected = _reference("atteso_matrici.csv")
        self.assertEqual(len(matrices), len(expected))
        for (_index, found), row in zip(matrices.iterrows(), expected):
            self.assertEqual((found["Matrix"], found["Response"]), (row["Matrix"], row["Response"]))
            for name in ("R1", "R2", "R3"):
                self.assertTrue(_close(found[name], row[name], 1e-9, 1e-12), (row["Matrix"], name))
        per_df = mv.run(adapter.frame("fattoriale"), {**options, mv.MATRICES: mv.MATRICES_DF})[0][mv.MATRIX_SHEET]
        np.testing.assert_allclose(per_df[["R1", "R2", "R3"]].to_numpy(),
                                   matrices[["R1", "R2", "R3"]].to_numpy() / matrices[["Df"]].to_numpy(), rtol=1e-15)


class InvarianceTests(unittest.TestCase):
    def _tests(self, data, **changes):
        return mv.run(data, {**adapter.recipe("due-fattori-dose"), **changes})[0][mv.TESTS]

    def test_reversed_order_and_rescaled_units_give_the_same_tests(self):
        data = adapter.frame("fattoriale")
        base = self._tests(data)
        reversed_ = self._tests(data, **{mv.RESPONSES: ["R3", "R2", "R1"]})
        scaled = data.assign(R1=data["R1"] * 1e9, R2=data["R2"] * 1e-9, Dose=data["Dose"] * 1e-6)
        rescaled = self._tests(scaled)
        for other in (reversed_, rescaled):
            for name in ("Value", "Approx. F", "Num df", "Den df", "p"):
                np.testing.assert_allclose(other[name].to_numpy(), base[name].to_numpy(), rtol=1e-10, atol=1e-15,
                                           err_msg=name)

    def test_level_order_does_not_change_the_tests(self):
        data = adapter.frame("fattoriale")
        shuffled = data.iloc[::-1].reset_index(drop=True)
        np.testing.assert_allclose(self._tests(shuffled)["Value"].to_numpy(), self._tests(data)["Value"].to_numpy(),
                                   rtol=1e-12)

    def test_extreme_scales_keep_their_precision(self):
        data = adapter.frame("fattoriale")
        huge = data.assign(R1=data["R1"] * 1e150, R2=data["R2"] * 1e-150)
        np.testing.assert_allclose(self._tests(huge)["p"].to_numpy(), self._tests(data)["p"].to_numpy(), rtol=1e-10)


class RefusalTests(unittest.TestCase):
    def refuse(self, data, options, field):
        with self.assertRaises(FieldError) as raised:
            mv.run(data, options)
        self.assertEqual(raised.exception.field, field, str(raised.exception))
        return str(raised.exception)

    def test_collinear_responses_are_explained_on_the_responses(self):
        data = adapter.frame("risposte-collineari")
        text = self.refuse(data, {**adapter.recipe("due-fattori-dose"), mv.RESPONSES: ["R1", "R2", "Doppio_R1"]},
                           mv.RESPONSES)
        self.assertIn('"R1", "Doppio_R1"', text)
        self.assertIn("linearly dependent", text)
        self.assertNotIn("R2", text.split("after")[0].replace("Responses", ""))

    def test_constant_and_exactly_fitted_responses(self):
        data = adapter.frame("fattoriale").assign(C=5.0)
        self.assertIn('"C" is constant', self.refuse(data, {**adapter.recipe("un-fattore"),
                                                            mv.RESPONSES: ["R1", "C"]}, mv.RESPONSES))
        means = data.groupby("Gruppo")["R1"].transform("mean")
        data = data.assign(F=means * 3 + 1)
        self.assertIn('"F" is fitted exactly', self.refuse(data, {**adapter.recipe("un-fattore"),
                                                                  mv.RESPONSES: ["R1", "F"]}, mv.RESPONSES))

    def test_an_empty_cell_refuses_the_interaction_only(self):
        data = adapter.frame("fattoriale")
        data = data[~((data["Gruppo"] == "G2") & (data["Regime"] == "R2"))].reset_index(drop=True)
        text = self.refuse(data, adapter.recipe("due-fattori-dose"), mv.INTERACTION)
        self.assertIn("G2 × R2", text)
        tests = mv.run(data, {**adapter.recipe("due-fattori-dose"), mv.INTERACTION: False})[0][mv.TESTS]
        self.assertEqual(tests["Term"].unique().tolist(), ["Gruppo", "Regime", "Dose"])

    def test_a_cell_emptied_by_exclusions_is_refused_too(self):
        data = adapter.frame("fattoriale")
        rows = np.flatnonzero(((data["Gruppo"] == "G1") & (data["Regime"] == "R2")).to_numpy())
        data.attrs["excluded_cells"] = [(int(row), "R2") for row in rows]
        self.assertIn("G1 × R2", self.refuse(data, adapter.recipe("due-fattori-dose"), mv.INTERACTION))

    def test_levels_whose_rows_are_all_missing(self):
        data = adapter.frame("fattoriale")
        extra = pd.DataFrame({"id": ["X1", "X2", "X3"], "Gruppo": ["G4", "G5", "G5"], "Regime": ["R1", "R2", "R1"],
                              "Dose": [1.0, 2.0, 3.0], "R1": [np.nan, np.nan, np.nan], "R2": [1.0, 2.0, 3.0],
                              "R3": [1.0, 2.0, 3.0]})
        data = pd.concat([data, extra], ignore_index=True)
        sheets = mv.run(data, adapter.recipe("due-fattori-dose"))[0]
        settings = sheets[mv.SETTINGS_SHEET]["Value"]
        self.assertEqual(settings["Levels without complete rows"], "Gruppo: G4, G5")
        self.assertEqual(settings["Rows used"], 44)
        self.assertEqual(sheets[mv.OMITTED_SHEET]["Row identifier"].tolist(), ["M015", "X1", "X2", "X3"])
        expected = adapter.engine_tests("due-fattori-dose")
        np.testing.assert_allclose(sheets[mv.TESTS]["Value"].to_numpy(), expected["Value"].to_numpy(), rtol=1e-12)
        only = data[data["Gruppo"].isin(["G1", "G4", "G5"])].reset_index(drop=True)
        text = self.refuse(only, adapter.recipe("un-fattore"), mv.FACTOR_A)
        self.assertIn("G4, G5", text)
        self.assertIn("1 (G1)", text)

    def test_covariates(self):
        data = adapter.frame("fattoriale").assign(K=2.0)
        self.refuse(data, {**adapter.recipe("due-fattori-dose"), mv.COVARIATES: ["K"]}, mv.COVARIATES)
        data = data.assign(D2=data["Dose"] * 3 - 1)
        text = self.refuse(data, {**adapter.recipe("due-fattori-dose"), mv.COVARIATES: ["Dose", "D2"]},
                           mv.COVARIATES)
        self.assertIn('"D2"', text)
        self.refuse(data, {**adapter.recipe("due-fattori-dose"), mv.COVARIATES: ["Dose", "D2", "K"]}, mv.COVARIATES)

    def test_too_few_residual_degrees_of_freedom(self):
        data = adapter.frame("fattoriale").iloc[[0, 1, 2, 15, 16, 17]].reset_index(drop=True)
        data["R4"], data["R5"] = data["R1"] ** 2, data["R2"] ** 3
        text = self.refuse(data, {**adapter.recipe("un-fattore"), mv.RESPONSES: ["R1", "R2", "R3", "R4", "R5"]},
                           mv.RESPONSES)
        self.assertIn("6 complete rows and 2 model columns leave 4 residual degrees of freedom", text)

    def test_recipe_errors(self):
        data = adapter.frame("fattoriale")
        base = adapter.recipe("due-fattori-dose")
        for changes, field in (({mv.RESPONSES: ["R1"]}, mv.RESPONSES),
                               ({mv.RESPONSES: [f"R{i}" for i in range(11)]}, mv.RESPONSES),
                               ({mv.RESPONSES: ["R1", "R1"]}, mv.RESPONSES),
                               ({mv.RESPONSES: "R1"}, mv.RESPONSES),
                               ({mv.FACTOR_A: ""}, mv.FACTOR_A), ({mv.FACTOR_A: "R1"}, mv.FACTOR_A),
                               ({mv.FACTOR_B: "Gruppo"}, mv.FACTOR_B), ({mv.FACTOR_B: "gone"}, mv.FACTOR_B),
                               ({mv.COVARIATES: ["R2"]}, mv.COVARIATES), ({mv.ID: "Dose"}, mv.ID),
                               ({mv.INTERACTION: "yes"}, mv.INTERACTION), ({mv.STATISTIC: "Lawley"}, mv.STATISTIC),
                               ({mv.MATRICES: "raw"}, mv.MATRICES)):
            with self.subTest(changes=changes):
                self.refuse(data, {**base, **changes}, field)
        self.refuse(data.iloc[:0], {**base}, mv.RESPONSES)


class StatisticTests(unittest.TestCase):
    def test_p_below_the_double_range_is_noted(self):
        found = mv.statistic("Roy", [400.0, 1.0], 2, 3, 50_000)
        self.assertEqual(found.p, 0.0)
        self.assertEqual(found.note, f"{mv.ROY_BOUND}; {mv.UNDERFLOW}")
        self.assertEqual(mv.statistic("Pillai", [400.0, 1.0], 2, 3, 50_000).note, mv.UNDERFLOW)
        self.assertEqual(mv.statistic("Pillai", [0.1, 0.01], 2, 3, 50).note, "")
        from analisi.manova_labels import note
        set_language("it")
        try:
            self.assertEqual(note(f"{mv.ROY_BOUND}; {mv.UNDERFLOW}"),
                             "Roy: F è un limite superiore, p un limite inferiore; p sotto 5e-324, il più piccolo "
                             "numero rappresentabile in doppia precisione: mostrato come 0")
        finally:
            set_language("en")

    def test_not_estimable_statistics_stay_empty_with_a_note(self):
        # df residual = p: Hotelling–Lawley has 2(sn + 1) = 2 − s ≤ 0 denominator degrees of freedom.
        rng = np.random.default_rng(3)
        data = pd.DataFrame({"G": ["a", "b", "c"] * 2, "Y1": rng.normal(size=6), "Y2": rng.normal(size=6),
                             "Y3": rng.normal(size=6)})
        tests = mv.run(data, {mv.RESPONSES: ["Y1", "Y2", "Y3"], mv.FACTOR_A: "G", mv.STATISTIC: mv.ALL})[0][mv.TESTS]
        row = tests.set_index("Statistic").loc["Hotelling-Lawley"]
        self.assertTrue(np.isfinite(row["Value"]))
        self.assertTrue(all(np.isnan(row[name]) for name in ("Approx. F", "Num df", "Den df", "p")))
        self.assertEqual(row["Note"], mv.NO_DENOMINATOR)
        self.assertTrue(np.isfinite(tests.set_index("Statistic").loc["Pillai", "p"]))

    def test_roy_note_and_statistic_choice(self):
        data = adapter.frame("fattoriale")
        for choice, name in mv.STATISTIC_NAMES.items():
            tests = mv.run(data, {**adapter.recipe("due-fattori-dose"), mv.STATISTIC: choice})[0][mv.TESTS]
            self.assertEqual(set(tests["Statistic"]), {name})
            self.assertEqual(tests["Term"].tolist(), ["Gruppo", "Regime", "Dose", "Gruppo:Regime"])
        roy = mv.run(data, {**adapter.recipe("due-fattori-dose"), mv.STATISTIC: mv.ROY})[0][mv.TESTS]
        self.assertEqual(roy["Note"].tolist(), [mv.ROY_BOUND, "", "", mv.ROY_BOUND])

    def test_default_statistic_is_pillai(self):
        options = dict(adapter.recipe("un-fattore"))
        del options[mv.STATISTIC]
        tests = mv.run(adapter.frame("fattoriale"), options)[0][mv.TESTS]
        self.assertEqual(tests["Statistic"].tolist(), ["Pillai"])


class SheetTests(unittest.TestCase):
    def test_cells_omitted_settings_and_exclusions(self):
        data = adapter.frame("fattoriale")
        sheets = mv.run(data, adapter.recipe("due-fattori-dose"))[0]
        self.assertEqual(list(sheets), [mv.TESTS, mv.CELLS, mv.OMITTED_SHEET, mv.SETTINGS_SHEET])
        cells = sheets[mv.CELLS]
        used = data.dropna()
        for (group, regime), part in used.groupby(["Gruppo", "Regime"]):
            for name in ("R1", "R2", "R3"):
                row = cells[(cells["Gruppo"] == group) & (cells["Regime"] == regime) & (cells["Response"] == name)]
                self.assertEqual(int(row["n"].iloc[0]), len(part))
                self.assertAlmostEqual(row["Mean"].iloc[0], part[name].mean(), places=13)
                self.assertAlmostEqual(row["SD"].iloc[0], part[name].std(), places=13)
        overall = cells[cells["Gruppo"] == mv.ALL_ROWS]
        self.assertEqual(overall["n"].tolist(), [44, 44, 44])
        omitted = sheets[mv.OMITTED_SHEET]
        self.assertEqual(omitted.to_dict("list"), {"Source row": [15], "Row identifier": ["M015"],
                                                   "Reason": ["R3: missing"]})
        settings = sheets[mv.SETTINGS_SHEET]["Value"]
        self.assertEqual(settings["Model"], "R1, R2, R3 ~ Gruppo + Regime + Dose + Gruppo:Regime")
        self.assertTrue(math.isclose(float(settings["Covariate centre"].split(" = ")[1]), used["Dose"].mean(),
                                     rel_tol=1e-15))
        self.assertEqual(settings["Test type"], mv.TEST_TYPE)
        self.assertEqual(settings["Residual df"], 37)
        data.attrs["excluded_cells"] = [(0, "Dose"), (3, "Gruppo")]
        sheets = mv.run(data, adapter.recipe("due-fattori-dose"))[0]
        self.assertEqual(sheets[mv.OMITTED_SHEET]["Reason"].tolist(),
                         ["Dose: excluded", "Gruppo: excluded", "R3: missing"])
        self.assertEqual(sheets[mv.SETTINGS_SHEET]["Value"]["Rows used"], 42)

    def test_text_numbers_and_typed_levels(self):
        data = adapter.frame("fattoriale")
        data["R2"] = data["R2"].astype(object)
        data.loc[1, "R2"] = "abc"
        data.loc[2, "R2"] = np.inf
        omitted = mv.run(data, adapter.recipe("un-fattore"))[0][mv.OMITTED_SHEET]
        self.assertEqual(omitted["Reason"].tolist(), ["R2: not a number", "R2: not finite", "R3: missing"])
        typed = pd.DataFrame({"G": [1, "1", 1.0, "1", 2, 2], "Y1": [1.0, 2, 3, 5, 4, 7], "Y2": [2.0, 1, 5, 3, 3, 9]})
        sheets = mv.run(typed, {mv.RESPONSES: ["Y1", "Y2"], mv.FACTOR_A: "G"})[0]
        self.assertEqual(sheets[mv.SETTINGS_SHEET]["Value"]["Levels"], "G: 1 (number), 1 (text), 2")

    def test_units_in_the_matrices(self):
        data = adapter.frame("fattoriale").rename(columns={"R1": "Peso (kg)", "R2": "Dose [mg]", "R3": "R3"})
        data = data.rename(columns={"Dose": "Dosaggio"})
        options = {**adapter.recipe("due-fattori-dose"), mv.RESPONSES: ["Peso (kg)", "Dose [mg]", "R3"],
                   mv.COVARIATES: ["Dosaggio"], mv.MATRICES: mv.MATRICES_SSCP}
        matrices = mv.run(data, options)[0][mv.MATRIX_SHEET]
        self.assertEqual(matrices["Unit"].tolist()[:3], ["kg", "mg", ""])
        self.assertEqual(list(matrices.columns), ["Matrix", "Df", "Response", "Unit", "Peso (kg)", "Dose [mg]", "R3"])

    def test_italian_tables(self):
        from analisi import manova_labels
        sheets = mv.run(adapter.frame("fattoriale"), {**adapter.recipe("due-fattori-dose"), mv.STATISTIC: mv.ROY})[0]
        set_language("it")
        try:
            caption, headers = manova_labels.labels(mv.TESTS, sheets[mv.TESTS])
            self.assertEqual(caption, "MANOVA: test multivariati")
            self.assertEqual(headers["Approx. F"], "F approssimata")
            shown = manova_labels.cells(mv.TESTS, sheets[mv.TESTS])
            self.assertEqual(shown["Note"].iloc[0], "Roy: F è un limite superiore, p un limite inferiore")
            settings = manova_labels.cells(mv.SETTINGS_SHEET, sheets[mv.SETTINGS_SHEET])
            self.assertIn("Tipo di test", settings.index)
            self.assertIn("tipo III", settings.loc["Tipo di test", "Value"])
            self.assertEqual(settings.loc["Statistica mostrata", "Value"], "Radice massima di Roy")
            omitted = manova_labels.cells(mv.OMITTED_SHEET, sheets[mv.OMITTED_SHEET])
            self.assertEqual(omitted["Reason"].tolist(), ["R3: vuota"])
            cells = manova_labels.cells(mv.CELLS, sheets[mv.CELLS])
            self.assertIn("Tutte le righe", cells["Gruppo"].tolist())
        finally:
            set_language("en")


class CacheCancelMemoryTests(unittest.TestCase):
    def test_rejects_an_oversized_design_before_coding_factors(self):
        frame = adapter.frame("fattoriale")
        options = adapter.recipe("due-fattori-dose")
        prepared = mv.prepare(frame, mv.read_settings(frame, options))
        with patch.object(mv, "MAX_WORK", 1), patch.object(mv, "_sum_coded", wraps=mv._sum_coded) as code:
            with self.assertRaises(FieldError):
                mv.build_design(prepared)
        code.assert_not_called()

    def test_statistic_and_matrices_reuse_the_fit(self):
        mv.clear_cache()
        data = adapter.frame("fattoriale")
        fits = mv.STATS["fits"]
        mv.run(data, adapter.recipe("due-fattori-dose"))
        self.assertEqual(mv.STATS["fits"], fits + 1)
        for changes in ({mv.STATISTIC: mv.WILKS}, {mv.MATRICES: mv.MATRICES_DF}, {mv.ID: None}):
            mv.run(data, {**adapter.recipe("due-fattori-dose"), **changes})
        self.assertEqual(mv.STATS["fits"], fits + 1)
        mv.run(data, {**adapter.recipe("due-fattori-dose"), mv.INTERACTION: False})
        self.assertEqual(mv.STATS["fits"], fits + 2)

    def test_cancel_publishes_nothing(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(mv.ManovaCancelled):
            mv.manova(adapter.frame("fattoriale"), adapter.recipe("due-fattori-dose"), cancel=cancel)

    def test_no_matrix_of_all_rows_against_all_rows(self):
        rows = 20_000
        rng = np.random.default_rng(7)
        data = pd.DataFrame({"A": rng.integers(0, 4, rows).astype(str), "B": rng.integers(0, 3, rows).astype(str),
                             **{f"Y{i}": rng.normal(size=rows) for i in range(6)},
                             "C1": rng.normal(size=rows), "C2": rng.normal(size=rows)})
        options = {mv.RESPONSES: [f"Y{i}" for i in range(6)], mv.FACTOR_A: "A", mv.FACTOR_B: "B",
                   mv.COVARIATES: ["C1", "C2"], mv.STATISTIC: mv.ALL, mv.MATRICES: mv.MATRICES_SSCP}
        mv.clear_cache()
        tracemalloc.start()
        try:
            mv.run(data, options)
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 64 * 2 ** 20)  # an N×N matrix of doubles would need 3.2 GB


class ExampleProjectTests(unittest.TestCase):
    """docs/examples/MANOVA.alab reopens, and its saved recipes recalculate to the delivered values."""

    def test_example_project_reopens_and_passes_the_verifier(self):
        from analisi.data import load_project
        sheets = dict(load_project(ROOT.parent / "docs" / "examples" / "MANOVA.alab"))
        self.assertEqual(list(sheets), ["fattoriale", "collineari"])
        found = {}
        for name, (source, options) in adapter.CASES.items():
            saved = [recipe for method, recipe in sheets[source].analyses if method == mv.METHOD
                     and all(recipe.get(key) == value for key, value in options.items())]
            self.assertTrue(saved, name)
            found[name] = mv.run(sheets[source].frame(), saved[0])[0][mv.TESTS]
        with tempfile.TemporaryDirectory() as folder:
            path = adapter.write(Path(folder) / "esempio.csv", found)
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
