"""HC3 robust inference of the Multifactor ANOVA: engine, recipe, fixtures of the acceptance package.

The reference here is independent of ``analisi.anova_hc3``: it builds the sum-coded design of each case by hand,
takes ``numpy.linalg.pinv`` and forms B diag((eᵢ/(1 − hᵢᵢ))²) Bᵀ directly (as ``tests/data/anova_hc3/oracolo.py``).
"""
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import anova_hc3 as hc3  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402
from analisi.workbench import analyse  # noqa: E402
from tests import anova_hc3_adapter as adapter  # noqa: E402

METHOD = "Multifactor ANOVA"
DATA = ROOT / "tests" / "data" / "anova_hc3"
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
TOLERANCE = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))


def _sum_columns(values, levels):
    """Deviation coding: the last level (sorted text) is the reference that carries −1."""
    columns = np.zeros((len(values), len(levels) - 1))
    for row, value in enumerate(values):
        position = levels.index(value)
        if position == len(levels) - 1:
            columns[row] = -1.0
        else:
            columns[row, position] = 1.0
    return columns


def reference(frame, response, a, b, cells=(), alpha=0.05):
    """Independent HC3 for the full 2-factor model: Wald F per term and the contrasts of ``cells``."""
    la, lb = sorted(frame[a].astype(str).unique()), sorted(frame[b].astype(str).unique())

    def rows(va, vb):
        ca, cb = _sum_columns(list(va), la), _sum_columns(list(vb), lb)
        inter = (ca[:, :, None] * cb[:, None, :]).reshape(len(ca), -1)
        return np.column_stack([np.ones(len(ca)), ca, cb, inter])

    data = frame.dropna(subset=[response, a, b])
    x = rows(data[a].astype(str), data[b].astype(str))
    y = data[response].to_numpy(float)
    inverse = np.linalg.pinv(x)
    beta = inverse @ y
    residual = y - x @ beta
    h = (x * inverse.T).sum(axis=1)
    cov = (inverse * (residual / (1 - h)) ** 2) @ inverse.T
    df = len(y) - x.shape[1]
    pa, pb = len(la) - 1, len(lb) - 1
    blocks = {"A": list(range(1, 1 + pa)), "B": list(range(1 + pa, 1 + pa + pb)),
              "A:B": list(range(1 + pa + pb, x.shape[1]))}
    tests = {}
    for term, index in blocks.items():
        estimate = beta[index]
        f = float(estimate @ np.linalg.solve(cov[np.ix_(index, index)], estimate) / len(index))
        tests[term] = (f, float(stats.f.sf(f, len(index), df)))
    contrasts = []
    q = stats.t.ppf(1 - alpha / 2, df)
    for first, second in cells:
        vector = rows([first[0]], [first[1]])[0] - rows([second[0]], [second[1]])[0]
        estimate, se = float(vector @ beta), float(np.sqrt(vector @ cov @ vector))
        contrasts.append((estimate, se, estimate - q * se, estimate + q * se,
                          float(2 * stats.t.sf(abs(estimate / se), df))))
    return tests, contrasts


def close(test, got, want, what=""):
    test.assertTrue(math.isclose(got, want, rel_tol=1e-9, abs_tol=1e-12), f"{what}: {got!r} != {want!r}")


def recipe(**extra):
    return {**adapter.recipe(), **extra}


class RequestTests(unittest.TestCase):
    def test_absent_none_and_hc3(self):
        self.assertFalse(hc3.requested({}))
        self.assertFalse(hc3.requested({hc3.KEY: hc3.NONE}))
        self.assertTrue(hc3.requested({hc3.KEY: hc3.HC3}))
        self.assertTrue(hc3.requested({hc3.KEY: hc3.HC3}, sums_of_squares=None))

    def test_unknown_value_and_scope_are_field_errors(self):
        for value in ("hc3", "HC0", 1, True):
            with self.assertRaises(FieldError) as raised:
                hc3.requested({hc3.KEY: value})
            self.assertEqual(raised.exception.field, hc3.KEY)
        for kind in ("Type I", "Type II"):
            with self.assertRaises(FieldError) as raised:
                hc3.requested({hc3.KEY: hc3.HC3}, sums_of_squares=kind)
            self.assertEqual(str(raised.exception), hc3.ERRORS["scope"])
        with self.assertRaises(FieldError):
            hc3.requested({hc3.KEY: hc3.HC3}, covariates=["Age"])
        self.assertFalse(hc3.requested({hc3.KEY: hc3.NONE}, sums_of_squares="Type I", covariates=["Age"]))

    def test_type_one_recipe_is_refused_by_the_analysis(self):
        with self.assertRaises(FieldError) as raised:
            analyse(METHOD, adapter.frame("sbilanciata"), recipe(**{"Sums of squares": "Type I"}))
        self.assertEqual(raised.exception.field, hc3.KEY)

    def test_italian_message_names_the_field(self):
        from analisi.anova_diagnostics import format_anova_error
        from analisi.i18n import active_language, set_language
        language = active_language()
        self.addCleanup(set_language, language)
        set_language("it")
        message = format_anova_error(FieldError(hc3.KEY, hc3.ERRORS["scope"]))
        self.assertEqual(message, "Inferenza robusta: L’inferenza robusta HC3 richiede somme dei quadrati di Tipo III "
                                  "e nessuna covariata.")


class AcceptanceTests(unittest.TestCase):
    def test_portable_verifier_does_not_launch_a_second_application(self):
        from unittest.mock import patch
        with patch("subprocess.run", side_effect=AssertionError("Trama.exe is not a Python interpreter")):
            self.assertEqual(adapter.check(DATA / "atteso.json"), (True, "PASS"))
            self.assertFalse(adapter.check(DATA / "tolleranze.json")[0])
        self.assertIn("tests/anova_hc3_adapter.py;tests", (ROOT / "build.ps1").read_text(encoding="utf-8"))

    """The delivered fixtures, through the calculation the Qt worker runs."""

    def test_expected_json(self):
        result = adapter.engine_result()
        adapter_check = adapter.case  # the same reading the window adapter uses
        self.assertIs(adapter_check, adapter.case)
        for key, want in EXPECTED.items():
            got = result[key]
            for name in ("n", "df_residual", "hc3_status"):
                self.assertEqual(got[name], want[name], (key, name))
            close(self, got["residual_ss_classical"], want["residual_ss_classical"], key)
            if want["hc3_tests"] is None:
                self.assertIsNone(got["hc3_tests"])
                continue
            for term, values in want["hc3_tests"].items():
                self.assertEqual(got["hc3_tests"][term]["df"], values["df"])
                for name in ("f", "p"):
                    self.assertTrue(math.isclose(got["hc3_tests"][term][name], values[name],
                                                 rel_tol=TOLERANCE["relative"], abs_tol=TOLERANCE["absolute"]),
                                    (term, name))
            for name, value in want["hc3_contrast_A0B0_minus_A1B2"].items():
                self.assertTrue(math.isclose(got["hc3_contrast_A0B0_minus_A1B2"][name], value,
                                             rel_tol=TOLERANCE["relative"], abs_tol=TOLERANCE["absolute"]), name)

    def test_unit_leverage_keeps_the_classical_anova_and_names_the_row(self):
        tables = analyse(METHOD, adapter.frame("leva-unitaria"), recipe()).tables
        self.assertIn("ANOVA (type III)", tables)
        self.assertIn("Planned contrasts", tables)
        self.assertNotIn(hc3.WALD_SHEET, tables)
        self.assertNotIn(hc3.CONTRAST_SHEET, tables)
        summary = tables[hc3.SUMMARY_SHEET]["Value"]
        self.assertEqual(summary["Status"], hc3.UNIT_LEVERAGE)
        self.assertEqual(summary["Reason"], hc3.REASONS[hc3.UNIT_LEVERAGE])
        self.assertEqual(summary["Rows with unit leverage"], "22")
        leverage = tables[hc3.LEVERAGE_SHEET]
        self.assertEqual(leverage["Worksheet row"].tolist(), [22])
        self.assertEqual(leverage["Cell"].tolist(), ["A1 × B2"])
        self.assertLessEqual(float(leverage["1 − leverage"].iloc[0]), hc3.LEVERAGE_TOLERANCE)

    def test_without_the_option_nothing_changes(self):
        """A recipe saved before HC3 (no key) or with None: same sheets, same classical numbers."""
        data = adapter.frame("sbilanciata")
        legacy = {key: value for key, value in recipe().items() if key != hc3.KEY}
        before = analyse(METHOD, data, legacy).tables
        explicit = analyse(METHOD, data, {**legacy, hc3.KEY: hc3.NONE}).tables
        robust = analyse(METHOD, data, recipe()).tables
        self.assertEqual(list(before), list(explicit))
        self.assertFalse(set(before) & set(hc3.SHEETS))
        for name, table in before.items():
            pd.testing.assert_frame_equal(table, explicit[name])
            pd.testing.assert_frame_equal(table, robust[name])  # classical sheets are the same with HC3
        self.assertEqual([name for name in robust if name not in before],
                         [hc3.SUMMARY_SHEET, hc3.WALD_SHEET, hc3.CONTRAST_SHEET])
        self.assertEqual(list(robust).index(hc3.CONTRAST_SHEET), list(robust).index("Planned contrast weights") + 1)


class ExampleTests(unittest.TestCase):
    """docs/examples/ANOVA-HC3.alab opens and its saved recipes give the expected numbers."""

    def test_only_robust_inference_needs_a_reader_that_understands_hc3(self):
        from analisi.data import Dataset, load_project, project_document
        path = ROOT / "docs" / "examples" / "ANOVA-HC3.alab"
        data = load_project(path)["sbilanciata"]
        (_, classic), (_, robust) = data.analyses
        for recipe, needs_hc3 in ((classic, False), ({**classic, hc3.KEY: hc3.NONE}, False), (robust, True)):
            with self.subTest(choice=recipe.get(hc3.KEY)):
                table = Dataset(data.raw.copy(), analyses=[(METHOD, recipe)])
                self.assertEqual(project_document({"Data": table})["version"] >= 50, needs_hc3)
        self.assertGreaterEqual(json.loads(path.read_text(encoding="utf-8"))["version"], 50)

    def test_example_project(self):
        from analisi.data import load_project
        project = load_project(ROOT / "docs" / "examples" / "ANOVA-HC3.alab")
        self.assertEqual(list(project), ["sbilanciata", "leva-unitaria"])
        unbalanced = project["sbilanciata"]
        (_, classic), (_, robust) = unbalanced.analyses
        self.assertNotIn(hc3.KEY, classic)  # the first recipe is the one saved before the option existed
        frame = unbalanced.frame(mask_excluded=True)
        self.assertFalse(set(analyse(METHOD, frame, classic).tables) & set(hc3.SHEETS))
        case = adapter.case(analyse(METHOD, frame, robust).tables)
        for term, values in EXPECTED["unbalanced"]["hc3_tests"].items():
            self.assertTrue(math.isclose(case["hc3_tests"][term]["f"], values["f"],
                                         rel_tol=TOLERANCE["relative"], abs_tol=TOLERANCE["absolute"]), term)
        leverage = project["leva-unitaria"]
        (_, recipe_), = leverage.analyses
        case = adapter.case(analyse(METHOD, leverage.frame(mask_excluded=True), recipe_).tables)
        self.assertEqual(case["hc3_status"], "unit_leverage")
        self.assertEqual(case["unit_leverage_rows"], [22])


class RobustnessTests(unittest.TestCase):
    def numbers(self, tables):
        wald = tables[hc3.WALD_SHEET].set_index("Term")
        contrast = tables[hc3.CONTRAST_SHEET].iloc[0]
        return wald[["F", "p"]].to_numpy(), contrast[["Estimate", "SE", "Pointwise p"]].to_numpy(float)

    def test_against_independent_reference_at_90_and_95(self):
        data = adapter.frame("sbilanciata")
        for alpha in (0.10, 0.05):
            tables = analyse(METHOD, data, recipe(**{"Planned contrast alpha": alpha})).tables
            tests, contrasts = reference(data, "Y", "A", "B", [(("A0", "B0"), ("A1", "B2"))], alpha)
            wald = tables[hc3.WALD_SHEET].set_index("Term")
            for term, (f, p) in tests.items():
                close(self, wald.loc[term, "F"], f, term)
                close(self, wald.loc[term, "p"], p, term)
                self.assertEqual(wald.loc[term, "Status"], hc3.OK)
            row = tables[hc3.CONTRAST_SHEET].iloc[0]
            for name, value in zip(("Estimate", "SE", "Pointwise CI low", "Pointwise CI high", "Pointwise p"),
                                   contrasts[0]):
                close(self, row[name], value, f"{alpha} {name}")
            summary = tables[hc3.SUMMARY_SHEET]["Value"]
            self.assertEqual(summary["Planned contrast alpha"], alpha)
            self.assertEqual(summary["Robust inference"], hc3.HC3)
        narrow = analyse(METHOD, data, recipe(**{"Planned contrast alpha": 0.10})).tables[hc3.CONTRAST_SHEET].iloc[0]
        wide = analyse(METHOD, data, recipe()).tables[hc3.CONTRAST_SHEET].iloc[0]
        self.assertGreater(narrow["Pointwise CI low"], wide["Pointwise CI low"])
        self.assertEqual(narrow["Pointwise p"], wide["Pointwise p"])

    def test_renamed_columns_and_levels_with_separators(self):
        data = adapter.frame("sbilanciata")
        renamed = data.rename(columns={"A": "Dose : $", "B": "Visit | x", "Y": "Risposta [mg]"})
        options = recipe(**{"Response": "Risposta [mg]", "Factors": ["Dose : $", "Visit | x"],
                            "Planned contrast factors": ["Dose : $", "Visit | x"]})
        base = self.numbers(analyse(METHOD, data, recipe()).tables)
        moved = analyse(METHOD, renamed, options).tables
        np.testing.assert_allclose(self.numbers(moved)[0], base[0], rtol=1e-12)
        np.testing.assert_allclose(self.numbers(moved)[1], base[1], rtol=1e-12)
        self.assertEqual(moved[hc3.WALD_SHEET]["Term"].tolist(), list(moved["ANOVA (type III)"].index[:-1]))

    def test_reordered_rows(self):
        data = adapter.frame("sbilanciata")
        shuffled = data.sample(frac=1.0, random_state=7).reset_index(drop=True)
        base = self.numbers(analyse(METHOD, data, recipe()).tables)
        moved = self.numbers(analyse(METHOD, shuffled, recipe()).tables)
        np.testing.assert_allclose(moved[0], base[0], rtol=1e-11)
        np.testing.assert_allclose(moved[1], base[1], rtol=1e-11)
        lonely = adapter.frame("leva-unitaria")
        order = np.r_[21, 0:21]  # the single A1·B2 row goes first
        moved = analyse(METHOD, lonely.iloc[order].reset_index(drop=True), recipe()).tables
        self.assertEqual(moved[hc3.LEVERAGE_SHEET]["Worksheet row"].tolist(), [1])

    def test_excluded_rows_follow_the_mask_and_keep_worksheet_positions(self):
        data = adapter.frame("sbilanciata")
        holed = data.copy()
        holed.loc[[3, 9], "Y"] = np.nan  # blank (or excluded) responses
        holed.loc[15, "B"] = None
        kept = data.drop(index=[3, 9, 15]).reset_index(drop=True)
        got = analyse(METHOD, holed, recipe()).tables
        want = analyse(METHOD, kept, recipe()).tables
        np.testing.assert_allclose(self.numbers(got)[0], self.numbers(want)[0], rtol=1e-12)
        self.assertEqual(got[hc3.SUMMARY_SHEET]["Value"]["N"], 23)
        # Leave A1·B2 with one row: its worksheet row (22, the first of that cell) is reported, not its rank.
        lonely = data.copy()
        lonely.loc[22:25, "Y"] = np.nan
        tables = analyse(METHOD, lonely, recipe()).tables
        self.assertEqual(tables[hc3.LEVERAGE_SHEET]["Worksheet row"].tolist(), [22])

    def test_singular_covariance_block_is_not_estimable(self):
        """Residuals only in the cell A0·B0: the robust covariance has rank 1, the two-column blocks are singular."""
        rows = []
        for a in ("A0", "A1"):
            for b in ("B0", "B1", "B2"):
                values = [3.0, 5.0, 10.0] if (a, b) == ("A0", "B0") else [7.0, 7.0]
                rows += [(a, b, value + (a == "A1") * 2 + int(b[1])) for value in values]
        data = pd.DataFrame(rows, columns=["A", "B", "Y"])
        options = recipe()
        options["Planned contrasts"] = [
            options["Planned contrasts"][0],
            {"name": "A1 B1 − A1 B2", "weights": [{"levels": ["A1", "B1"], "coefficient": 1.0},
                                                  {"levels": ["A1", "B2"], "coefficient": -1.0}]}]
        tables = analyse(METHOD, data, options).tables
        self.assertEqual(tables[hc3.SUMMARY_SHEET]["Value"]["Status"], hc3.OK)
        wald = tables[hc3.WALD_SHEET].set_index("Term")
        for term in ("B", "A:B"):
            self.assertEqual(wald.loc[term, "Status"], hc3.NOT_ESTIMABLE)
            self.assertEqual(wald.loc[term, "Reason"], hc3.SINGULAR_BLOCK)
            self.assertTrue(np.isnan(wald.loc[term, "F"]) and np.isnan(wald.loc[term, "p"]))
        self.assertEqual(wald.loc["A", "Status"], hc3.OK)
        contrasts = tables[hc3.CONTRAST_SHEET].set_index("Contrast")
        self.assertEqual(contrasts.loc["A0 B0 − A1 B2", "Status"], hc3.OK)
        self.assertEqual(contrasts.loc["A1 B1 − A1 B2", "Status"], hc3.NOT_ESTIMABLE)
        self.assertTrue(np.isnan(contrasts.loc["A1 B1 − A1 B2", "SE"]))
        self.assertTrue(np.isfinite(contrasts.loc["A1 B1 − A1 B2", "Estimate"]))
        classical = tables["ANOVA (type III)"]
        self.assertTrue(np.isfinite(classical["F"].iloc[:-1]).all())  # the classical ANOVA stays available

    def test_zero_contrast_has_no_inference(self):
        data = adapter.frame("sbilanciata")
        options = recipe(**{"Interaction order": 1, "Planned contrast factors": ["A", "B"]})
        options["Planned contrasts"] = [{"name": "interaction", "weights": [
            {"levels": ["A0", "B0"], "coefficient": 1.0}, {"levels": ["A0", "B1"], "coefficient": -1.0},
            {"levels": ["A1", "B0"], "coefficient": -1.0}, {"levels": ["A1", "B1"], "coefficient": 1.0}]}]
        row = analyse(METHOD, data, options).tables[hc3.CONTRAST_SHEET].iloc[0]
        self.assertEqual(row["Status"], hc3.NO_INFERENCE)
        self.assertEqual(row["Estimate"], 0.0)

    def test_selected_terms_and_additive_model(self):
        data = adapter.frame("sbilanciata")
        options = recipe(**{"Term selection": "Selected terms", "Model terms": [["A"], ["B"]]})
        tables = analyse(METHOD, data, options).tables
        self.assertEqual(tables[hc3.WALD_SHEET]["Term"].tolist(), ["A", "B"])
        self.assertEqual(tables[hc3.WALD_SHEET]["Numerator df"].tolist(), [1, 2])
        self.assertEqual(tables[hc3.SUMMARY_SHEET]["Value"]["Rank"], 4)

    def test_non_finite_weights_are_reported(self):
        x = np.column_stack([np.ones(4), [1.0, -1.0, 1.0, -1.0]])
        covariance = hc3.Covariance(x, np.array([1.0, np.inf, -1.0, 0.5]))
        self.assertEqual(covariance.status, hc3.NON_FINITE)
        self.assertIsNone(covariance.matrix)

    def test_memory_stays_proportional_to_the_design(self):
        import tracemalloc
        rng = np.random.default_rng(5)
        n, p = 50_000, 12
        x = np.column_stack([np.ones(n), rng.choice([-1.0, 0.0, 1.0], size=(n, p - 1))])
        residuals = rng.normal(size=n)
        tracemalloc.start()
        hc3.Covariance(x, residuals)
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertLess(peak, 6 * x.nbytes)  # a few copies of the design; an N × N matrix would be 20 GB


if __name__ == "__main__":
    unittest.main()
