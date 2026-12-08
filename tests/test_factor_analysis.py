"""Exploratory factor analysis engine: the delivered oracle (R factanal + varimax), the checks before the fit,
Heywood cases, ill-conditioning and non-convergence as distinct outcomes, df = 0, omitted rows, scores, KMO and
Bartlett by their formulas, the order and sign convention, the Varimax tolerance, the cache and cancellation."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import factor_analysis as efa
from analisi.field_error import FieldError
from analisi.workbench import GROUPS, METHODS, analyse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factor_analysis_adapter as adapter  # noqa: E402

DATA = adapter.DATA


def recipe(**values):
    return {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6"], efa.ID: "id", efa.FACTORS: 2,
            efa.ROTATION: efa.VARIMAX, efa.SCORES: True, **values}


def synthetic(n=300, seed=7, noise=(0.6, 0.7, 0.8, 0.9, 1.0), first=None):
    rng = np.random.default_rng(seed)
    factor = rng.normal(size=n)
    columns = {f"V{i + 1}": factor * (1 - s / 2) + rng.normal(scale=s, size=n) for i, s in enumerate(noise)}
    if first is not None:
        columns["V1"] = factor + rng.normal(scale=first, size=n)
    return pd.DataFrame(columns)


class DeliveredOracleTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()

    def test_verifier_passes_on_the_engine(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "risultato.json"
            path.write_text(json.dumps(adapter.run()), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: 4 casi", result.stdout)

    def test_uniquenesses_and_unrotated_loadings_are_close_to_r_beyond_the_tolerance(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        for name in ("due-fattori-nessuna", "un-fattore"):
            sheet, k, rotation = adapter.CASES[name]
            tables = analyse(efa.METHOD, adapter.read(sheet), adapter.recipe(name)).tables
            found = adapter.case(tables)
            self.assertLess(np.max(np.abs(np.array(found["unicita"]) - expected[name]["unicita"])), 1e-6, name)
            self.assertLess(np.max(np.abs(np.array(found["carichi"]) - expected[name]["carichi"])), 1e-6, name)
            self.assertAlmostEqual(found["chi2"], expected[name]["chi2"], places=8)

    def test_catalog_entry_next_to_pca(self):
        group = GROUPS["Data Exploration and Summary"]
        self.assertEqual(group.index(efa.METHOD), group.index("Principal component analysis") + 1)
        self.assertIs(METHODS[efa.METHOD], efa.OPTIONS)


class ChecksBeforeTheFitTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()
        self.frame = adapter.read("due-fattori")

    def refused(self, frame, options, field, text):
        with mock.patch.object(efa, "fit", side_effect=AssertionError("fit started")):
            with self.assertRaises(FieldError) as raised:
                efa.check_options(frame, options)
        self.assertEqual(raised.exception.field, field)
        self.assertIn(text, str(raised.exception))
        return raised.exception

    def test_duplicated_column_is_refused_with_its_names(self):
        frame = adapter.read("singolare")
        error = self.refused(frame, adapter.recipe("singolare"), efa.VARIABLES, '"X1" and "Copia" are perfectly')
        self.assertEqual(adapter.error_code(error), "rango_insufficiente")

    def test_linear_combination_is_refused_without_a_pseudoinverse(self):
        frame = self.frame.assign(X7=lambda f: f["X1"] + 2 * f["X2"] - f["X3"])
        self.refused(frame, recipe(**{efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6", "X7"]}), efa.VARIABLES,
                     "rank 6 of 7")

    def test_constant_column(self):
        self.refused(self.frame.assign(X6=4.0), recipe(), efa.VARIABLES, '"X6" has the same value')

    def test_not_identified_and_factor_range(self):
        self.refused(self.frame, recipe(**{efa.FACTORS: 4}), efa.FACTORS, "degrees of freedom")
        self.refused(self.frame, recipe(**{efa.FACTORS: 4}), efa.FACTORS, "Use at most 3 factors")
        self.refused(self.frame, recipe(**{efa.FACTORS: 0}), efa.FACTORS, "from 1 to 3")
        self.refused(self.frame, recipe(**{efa.FACTORS: 2.5}), efa.FACTORS, "whole number")
        self.assertEqual([efa.max_factors(p) for p in range(4, 11)], [1, 2, 3, 3, 4, 5, 6])

    def test_variables_rows_and_identifier(self):
        self.refused(self.frame, recipe(**{efa.VARIABLES: ["X1", "X2", "X3"]}), efa.VARIABLES, "at least 4")
        self.refused(self.frame, recipe(**{efa.VARIABLES: ["X1", "X2", "X1", "X3"]}), efa.VARIABLES, "chosen twice")
        self.refused(self.frame, recipe(**{efa.ID: "X1"}), efa.ID, "also one of the analysed")
        self.refused(self.frame.head(6), recipe(), efa.VARIABLES, "6 complete rows for 6 variables")
        self.refused(self.frame, recipe(**{efa.ROTATION: "Oblimin"}), efa.ROTATION, "choose one")
        self.refused(self.frame, recipe(**{efa.TOLERANCE: 0}), efa.TOLERANCE, "greater than 0")
        efa.check_options(self.frame, recipe(**{efa.ROTATION: efa.NO_ROTATION, efa.TOLERANCE: "abc"}))  # unused


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()

    def test_df_zero_estimates_without_a_p_value(self):
        frame = adapter.read("due-fattori")
        result = analyse(efa.METHOD, frame, recipe(**{efa.FACTORS: 3}))
        fit = result.tables[efa.FIT].iloc[0]
        self.assertEqual(int(fit["df"]), 0)
        self.assertTrue(np.isfinite(fit["Chi-square"]))
        self.assertTrue(np.isnan(fit["p"]))
        self.assertTrue(any("0 degrees of freedom" in text for text in result.notices))

    def test_heywood_case_is_a_result_with_its_own_status(self):
        frame = synthetic(first=1e-4)
        options = {efa.VARIABLES: list(frame.columns), efa.FACTORS: 1}
        result = analyse(efa.METHOD, frame, options)
        loadings = result.tables[efa.LOADINGS]
        self.assertEqual(loadings.loc["V1", "Uniqueness"], efa.LOWER)
        self.assertEqual(loadings.loc["V1", "At lower bound"], efa.YES)
        self.assertEqual(set(loadings["At lower bound"].iloc[1:]), {efa.NO})
        self.assertIn(efa.BOUND, result.tables[efa.FIT]["Status"].iloc[0])
        self.assertTrue(any("V1" in text and "Heywood" in text for text in result.notices))

    def test_ill_conditioned_matrix_is_flagged_not_refused(self):
        frame = synthetic()
        frame["V6"] = frame["V2"] + np.random.default_rng(3).normal(scale=1e-5, size=len(frame))
        result = analyse(efa.METHOD, frame, {efa.VARIABLES: list(frame.columns), efa.FACTORS: 1})
        fit = result.tables[efa.FIT].iloc[0]
        self.assertGreater(fit["Condition number"], efa.ILL_CONDITION)
        self.assertIn(efa.ILL, fit["Status"])

    def test_no_converged_start_is_an_error_on_the_factors(self):
        frame = adapter.read("due-fattori")
        failed = lambda r, k, start, cancel: (start, 1.0, False)  # noqa: E731
        with mock.patch.object(efa, "_minimize", side_effect=failed):
            with self.assertRaises(FieldError) as raised:
                analyse(efa.METHOD, frame, recipe())
        self.assertEqual(raised.exception.field, efa.FACTORS)
        self.assertIn("did not converge", str(raised.exception))
        self.assertEqual(adapter.error_code(raised.exception), "not_converged")
        self.assertEqual(len(efa._CACHE), 0)

    def test_omitted_rows_and_their_reasons(self):
        frame = adapter.read("due-fattori").astype({"X2": object, "X4": object})
        frame.loc[3, "X2"] = "n.d."
        frame.loc[5, "X4"] = float("inf")
        frame.attrs["excluded_cells"] = {(7, "X3"), (9, "id")}
        result = analyse(efa.METHOD, frame, recipe())
        omitted = result.tables[efa.OMITTED_SHEET]
        self.assertEqual(omitted["Source row"].tolist(), [4, 6, 8])
        self.assertEqual(omitted["Row identity"].tolist(), ["base:4", "base:6", "base:8"])
        self.assertEqual(omitted["Row identifier"].tolist(), ["r004", "r006", "r008"])
        self.assertEqual(omitted["Reason"].tolist(), ["X2 not a number", "X4 not finite", "X3 excluded"])
        fit = result.tables[efa.FIT].iloc[0]
        self.assertEqual((int(fit["Rows used"]), int(fit["Rows omitted"])), (237, 3))
        scores = result.tables[efa.SCORES_SHEET]
        self.assertNotIn(4, scores["Source row"].tolist())
        self.assertIn(10, scores["Source row"].tolist())  # an excluded identifier does not leave the row out


class EstimateTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()
        self.frame = adapter.read("due-fattori")

    def test_order_and_sign_convention(self):
        for rotation in efa.ROTATIONS:
            loadings = analyse(efa.METHOD, self.frame, recipe(**{efa.ROTATION: rotation})).tables[efa.LOADINGS]
            values = loadings[["Factor 1", "Factor 2"]].to_numpy()
            squares = np.sum(values ** 2, axis=0)
            self.assertGreaterEqual(squares[0], squares[1])
            for column in values.T:
                self.assertGreater(column[np.argmax(np.abs(column))], 0)

    def test_rotation_keeps_communalities_uniquenesses_fit_and_reproduced_correlations(self):
        rotated = analyse(efa.METHOD, self.frame, recipe()).tables
        plain = analyse(efa.METHOD, self.frame, recipe(**{efa.ROTATION: efa.NO_ROTATION})).tables
        for column in ("Communality", "Uniqueness"):
            np.testing.assert_allclose(rotated[efa.LOADINGS][column], plain[efa.LOADINGS][column], atol=1e-14)
        np.testing.assert_allclose(rotated[efa.REPRODUCED], plain[efa.REPRODUCED], atol=1e-14)
        self.assertEqual(rotated[efa.FIT]["Chi-square"].iloc[0], plain[efa.FIT]["Chi-square"].iloc[0])
        matrix = rotated[efa.ROTATION_SHEET].to_numpy()
        np.testing.assert_allclose(matrix.T @ matrix, np.eye(2), atol=1e-14)
        np.testing.assert_allclose(plain[efa.LOADINGS][["Factor 1", "Factor 2"]].to_numpy() @ matrix,
                                   rotated[efa.LOADINGS][["Factor 1", "Factor 2"]].to_numpy(), atol=1e-13)
        self.assertNotIn(efa.ROTATION_SHEET, plain)
        residual = rotated[efa.RESIDUAL].to_numpy()
        np.testing.assert_allclose(residual, rotated[efa.OBSERVED].to_numpy() - rotated[efa.REPRODUCED].to_numpy())

    def test_smaller_varimax_tolerance_reaches_a_higher_criterion(self):
        def criterion(values):
            z = values / np.sqrt(np.sum(values ** 2, axis=1))[:, None]
            return float(np.sum(np.sum(z ** 4, axis=0) - np.sum(z ** 2, axis=0) ** 2 / len(z)))

        r_like = analyse(efa.METHOD, self.frame, recipe()).tables
        fine = analyse(efa.METHOD, self.frame, recipe(**{efa.TOLERANCE: 1e-12})).tables
        columns = ["Factor 1", "Factor 2"]
        self.assertGreater(criterion(fine[efa.LOADINGS][columns].to_numpy()),
                           criterion(r_like[efa.LOADINGS][columns].to_numpy()))
        self.assertGreater(int(fine[efa.FIT]["Varimax iterations"].iloc[0]),
                           int(r_like[efa.FIT]["Varimax iterations"].iloc[0]))

    def test_one_factor_is_not_rotated(self):
        frame = adapter.read("un-fattore")
        varimax = analyse(efa.METHOD, frame, adapter.recipe("un-fattore") | {efa.ROTATION: efa.VARIMAX}).tables
        plain = analyse(efa.METHOD, frame, adapter.recipe("un-fattore")).tables
        pd.testing.assert_frame_equal(varimax[efa.LOADINGS], plain[efa.LOADINGS])
        self.assertNotIn(efa.ROTATION_SHEET, varimax)
        self.assertEqual(int(varimax[efa.FIT]["Varimax iterations"].iloc[0]), 0)

    def test_scores_follow_the_formula_and_carry_the_row_identity(self):
        result = analyse(efa.METHOD, self.frame, recipe())
        scores = result.tables[efa.SCORES_SHEET]
        loadings = result.tables[efa.LOADINGS][["Factor 1", "Factor 2"]].to_numpy()
        x = self.frame[["X1", "X2", "X3", "X4", "X5", "X6"]].to_numpy(dtype=float)
        z = (x - x.mean(axis=0)) / x.std(axis=0, ddof=1)
        r = np.corrcoef(x, rowvar=False)
        np.testing.assert_allclose(scores[["Factor 1", "Factor 2"]].to_numpy(), z @ np.linalg.solve(r, loadings),
                                   atol=1e-12)
        self.assertEqual(scores["Source row"].tolist(), list(range(1, 241)))
        self.assertEqual(scores["Row identity"].iloc[0], "base:1")
        self.assertEqual(scores["Row identifier"].iloc[-1], "r240")
        self.assertNotIn(efa.SCORES_SHEET, analyse(efa.METHOD, self.frame, recipe(**{efa.SCORES: False})).tables)

    def test_kmo_and_bartlett_by_their_formulas(self):
        result = analyse(efa.METHOD, self.frame, recipe())
        x = self.frame[["X1", "X2", "X3", "X4", "X5", "X6"]].to_numpy(dtype=float)
        r = np.corrcoef(x, rowvar=False)
        inverse = np.linalg.inv(r)
        partial = -inverse / np.sqrt(np.outer(np.diag(inverse), np.diag(inverse)))
        off = ~np.eye(6, dtype=bool)
        r2, q2 = (r ** 2) * off, (partial ** 2) * off
        adequacy = result.tables[efa.ADEQUACY]["KMO"]
        self.assertAlmostEqual(adequacy.iloc[-1], r2.sum() / (r2.sum() + q2.sum()), places=14)
        np.testing.assert_allclose(adequacy.iloc[:-1], r2.sum(1) / (r2.sum(1) + q2.sum(1)), atol=1e-14)
        bartlett = result.tables[efa.BARTLETT].iloc[0]
        self.assertAlmostEqual(bartlett["Chi-square"], -(240 - 1 - 17 / 6) * np.log(np.linalg.det(r)), places=9)
        self.assertEqual(int(bartlett["df"]), 15)
        eigen = result.tables[efa.EIGENVALUES]
        np.testing.assert_allclose(eigen["Eigenvalue"], np.sort(np.linalg.eigvalsh(r))[::-1], atol=1e-13)
        self.assertEqual(eigen["Component"].tolist(), [1, 2, 3, 4, 5, 6])

    def test_scree_plot_reads_the_result_eigenvalues(self):
        result = analyse(efa.METHOD, self.frame, recipe())
        line = next(line for line in result.figure.axes[0].lines if line.get_gid() == efa.GID_EIGEN)
        np.testing.assert_array_equal(line.get_ydata(), result.tables[efa.EIGENVALUES]["Eigenvalue"].to_numpy())
        np.testing.assert_array_equal(line.get_xdata(), np.arange(1, 7))
        self.assertIsNone(analyse(efa.METHOD, self.frame, recipe(**{efa.SHOW_GRAPH: False})).figure)


class ReuseTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()
        self.frame = adapter.read("due-fattori")

    def test_rotation_scores_graph_and_repeat_do_not_fit_again(self):
        fits = efa.STATS["fits"]
        first = analyse(efa.METHOD, self.frame, recipe())
        for change in ({efa.ROTATION: efa.NO_ROTATION}, {efa.TOLERANCE: 1e-9}, {efa.SCORES: False},
                       {efa.SHOW_GRAPH: False}, {}):
            analyse(efa.METHOD, self.frame, recipe(**change))
        self.assertEqual(efa.STATS["fits"], fits + 1)
        again = analyse(efa.METHOD, self.frame.copy(), recipe())
        for name, table in first.tables.items():
            pd.testing.assert_frame_equal(again.tables[name], table, check_exact=True, obj=name)
        analyse(efa.METHOD, self.frame, recipe(**{efa.FACTORS: 1}))
        self.assertEqual(efa.STATS["fits"], fits + 2)

    def test_deterministic_starts_give_the_same_result_after_clearing_the_cache(self):
        first = analyse(efa.METHOD, self.frame, recipe()).tables[efa.LOADINGS]
        efa.clear_cache()
        second = analyse(efa.METHOD, self.frame, recipe()).tables[efa.LOADINGS]
        pd.testing.assert_frame_equal(first, second, check_exact=True)

    def test_cancel_stops_the_estimate_and_caches_nothing(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(efa.FactorCancelled):
            analyse(efa.METHOD, self.frame, recipe(), cancel=cancel)
        self.assertEqual(len(efa._CACHE), 0)
        calls = []
        real = efa._minimize

        def then_cancel(*args):
            calls.append(1)
            cancel.set()
            return real(*args)

        cancel.clear()
        with mock.patch.object(efa, "_minimize", side_effect=then_cancel):
            with self.assertRaises(efa.FactorCancelled):
                analyse(efa.METHOD, self.frame, recipe(), cancel=cancel)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(efa._CACHE), 0)


if __name__ == "__main__":
    unittest.main()
