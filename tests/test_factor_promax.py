"""Promax rotation and parallel analysis in Exploratory factor analysis: R references (fit and promax, null matrices),
the oblique outputs and their identities, order and signs from Varimax, one factor, nearly independent factors, the
power range, a rotation of insufficient rank, the old recipe and the switched-off options, the simulation stream, the
recommendation (tie, zero, above the identification limit), the work check, cancellation and the separate caches."""
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import factor_analysis as efa
from analisi.field_error import FieldError
from analisi.i18n import set_language
from analisi.workbench import analyse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factor_analysis_adapter as adapter  # noqa: E402
import factor_promax_check as check  # noqa: E402

FACTORS = ["Factor 1", "Factor 2"]


def independent(n=400, seed=11):
    """Two uncorrelated factors, three variables each."""
    rng = np.random.default_rng(seed)
    first, second = rng.normal(size=n), rng.normal(size=n)
    columns = {f"A{i}": first * .8 + rng.normal(scale=.6, size=n) for i in range(1, 4)}
    columns.update({f"B{i}": second * .8 + rng.normal(scale=.6, size=n) for i in range(1, 4)})
    return pd.DataFrame(columns)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()

    def test_acceptance_check_passes(self):
        result = subprocess.run([sys.executable, str(Path(check.__file__))], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith("PASS"), result.stdout)

    def test_rows_of_the_delivery(self):
        expected = check.json.loads((check.DATA / "atteso.json").read_text(encoding="utf-8"))
        tables = analyse(efa.METHOD, check.read(), check.recipe()).tables
        fit = tables[efa.FIT].iloc[0]
        self.assertEqual((int(fit["Rows used"]), int(fit["Factors"]), fit["Rotation"]),
                         (expected["righe_usate"], expected["fattori"], efa.PROMAX))
        omitted = tables[efa.OMITTED_SHEET]
        self.assertEqual(omitted["Row identifier"].tolist(), expected["righe_omesse"])
        self.assertEqual(omitted["Reason"].tolist(), ["X4 missing"])  # the package text says X3; the file has X4 blank
        settings = tables[efa.SETTINGS_SHEET]["Value"]
        self.assertEqual(settings["Promax power"], expected["potenza_promax"])

    def test_promax_of_r_initial_loadings_for_every_power(self):
        errors = []
        self.assertLess(check.check_rotation(check.reference(), errors), check.ROTATION_TOLERANCE)
        self.assertEqual(errors, [])

    def test_same_null_matrices_as_r(self):
        errors = []
        self.assertLess(check.check_nulls(errors), check.NULL_TOLERANCE)
        self.assertEqual(errors, [])


class ObliqueTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()
        self.frame = check.read()

    def tables(self, **values):
        return analyse(efa.METHOD, self.frame, check.recipe(**values)).tables

    def test_identities_of_pattern_structure_and_phi(self):
        tables = self.tables()
        pattern = tables[efa.LOADINGS][FACTORS].to_numpy()
        phi = tables[efa.PHI].to_numpy()
        structure = tables[efa.STRUCTURE].to_numpy()
        np.testing.assert_array_equal(phi, phi.T)
        np.testing.assert_array_equal(np.diag(phi), [1.0, 1.0])
        self.assertGreater(np.min(np.linalg.eigvalsh(phi)), 0)
        np.testing.assert_allclose(structure, pattern @ phi, rtol=0, atol=1e-15)
        uniqueness = tables[efa.LOADINGS]["Uniqueness"].to_numpy()
        np.testing.assert_allclose(tables[efa.REPRODUCED].to_numpy(), pattern @ phi @ pattern.T + np.diag(uniqueness),
                                   rtol=0, atol=1e-15)
        np.testing.assert_allclose(tables[efa.LOADINGS]["Communality"], np.diag(pattern @ phi @ pattern.T), atol=1e-15)
        orthogonal = self.tables(**{efa.ROTATION: efa.VARIMAX})
        np.testing.assert_allclose(tables[efa.REPRODUCED], orthogonal[efa.REPRODUCED], atol=1e-13)
        np.testing.assert_allclose(tables[efa.LOADINGS]["Communality"], orthogonal[efa.LOADINGS]["Communality"],
                                   atol=1e-13)
        self.assertEqual(tables[efa.FIT]["Chi-square"].iloc[0], orthogonal[efa.FIT]["Chi-square"].iloc[0])
        unrotated = self.tables(**{efa.ROTATION: efa.NO_ROTATION})[efa.LOADINGS][FACTORS].to_numpy()
        rotation = tables[efa.ROTATION_SHEET].to_numpy()
        np.testing.assert_allclose(unrotated @ rotation, pattern, atol=1e-13)
        inverse = np.linalg.inv(rotation)
        np.testing.assert_allclose(inverse @ inverse.T, phi, atol=1e-13)

    def test_order_and_signs_follow_the_varimax_solution(self):
        tables = self.tables()
        varimax = self.tables(**{efa.ROTATION: efa.VARIMAX})[efa.LOADINGS][FACTORS].to_numpy()
        pattern = tables[efa.LOADINGS][FACTORS].to_numpy()
        for column in range(2):  # the same factor in the same column, with the same orientation
            self.assertEqual(np.argmax(np.abs(pattern[:, column])), np.argmax(np.abs(varimax[:, column])))
            self.assertGreater(float(pattern[:, column] @ varimax[:, column]), 0)
        squares = np.sum(varimax ** 2, axis=0)
        self.assertGreaterEqual(squares[0], squares[1])
        self.assertGreater(tables[efa.PHI].iloc[0, 1], 0.5)  # X1–X3 and X4–X6 correlate positively here
        self.assertEqual(list(tables[efa.PHI].index), FACTORS)

    def test_scores_use_the_structure(self):
        tables = self.tables()
        x = self.frame.dropna()[check.VARIABLES].to_numpy(dtype=float)
        z = (x - x.mean(axis=0)) / x.std(axis=0, ddof=1)
        r = np.corrcoef(x, rowvar=False)
        structure = tables[efa.STRUCTURE].to_numpy()
        np.testing.assert_allclose(tables[efa.SCORES_SHEET][FACTORS].to_numpy(), z @ np.linalg.solve(r, structure),
                                   atol=1e-12)
        self.assertNotIn(23, tables[efa.SCORES_SHEET]["Source row"].tolist())

    def test_oblique_variance_is_not_presented_as_additive_shares(self):
        tables = self.tables()
        variance = tables[efa.VARIANCE]
        self.assertEqual(list(variance.index), list(efa.OBLIQUE_VARIANCE_ROWS))
        self.assertNotIn(efa.WORDS["word.cumulative"], variance.index)
        structure = tables[efa.STRUCTURE].to_numpy()
        pattern = tables[efa.LOADINGS][FACTORS].to_numpy()
        np.testing.assert_allclose(variance.iloc[0], np.sum(structure ** 2, axis=0), atol=1e-15)
        np.testing.assert_allclose(variance.iloc[1], np.sum(pattern ** 2, axis=0), atol=1e-15)
        common = tables[efa.COMMON]["Value"]
        total = tables[efa.LOADINGS]["Communality"].sum()
        self.assertAlmostEqual(common.iloc[0], total, places=14)
        self.assertAlmostEqual(common.iloc[1], total / 6, places=14)
        self.assertAlmostEqual(common.iloc[3], common.iloc[2] - common.iloc[0], places=14)
        self.assertGreater(common.iloc[3], 0)  # correlated factors overlap
        orthogonal = self.tables(**{efa.ROTATION: efa.VARIMAX})
        for name in (efa.STRUCTURE, efa.PHI, efa.COMMON):
            self.assertNotIn(name, orthogonal)

    def test_one_factor_keeps_the_unrotated_loadings_and_phi_one(self):
        options = {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5"], efa.ID: "id", efa.FACTORS: 1, efa.SCORES: True}
        frame = adapter.read("un-fattore")
        promax = analyse(efa.METHOD, frame, {**options, efa.ROTATION: efa.PROMAX}).tables
        plain = analyse(efa.METHOD, frame, {**options, efa.ROTATION: efa.NO_ROTATION}).tables
        pd.testing.assert_series_equal(promax[efa.LOADINGS]["Factor 1"], plain[efa.LOADINGS]["Factor 1"])
        self.assertEqual(promax[efa.PHI].to_numpy().tolist(), [[1.0]])
        pd.testing.assert_series_equal(promax[efa.STRUCTURE]["Factor 1"], plain[efa.LOADINGS]["Factor 1"],
                                       check_names=False)
        pd.testing.assert_frame_equal(promax[efa.SCORES_SHEET], plain[efa.SCORES_SHEET])
        self.assertNotIn(efa.ROTATION_SHEET, promax)
        self.assertEqual(int(promax[efa.FIT]["Varimax iterations"].iloc[0]), 0)

    def test_nearly_independent_factors_stay_close_to_varimax(self):
        frame = independent()
        options = {efa.VARIABLES: list(frame.columns), efa.FACTORS: 2}
        promax = analyse(efa.METHOD, frame, {**options, efa.ROTATION: efa.PROMAX}).tables
        varimax = analyse(efa.METHOD, frame, {**options, efa.ROTATION: efa.VARIMAX}).tables
        self.assertLess(abs(promax[efa.PHI].iloc[0, 1]), .1)
        self.assertLess(np.max(np.abs(promax[efa.LOADINGS][FACTORS].to_numpy()
                                      - varimax[efa.LOADINGS][FACTORS].to_numpy())), .05)
        self.assertLess(abs(promax[efa.COMMON]["Value"].iloc[3]), .1)

    def test_power_range_and_its_effect(self):
        for value in (1, 7, 2.5, "4", True):
            with self.subTest(power=value), self.assertRaises(FieldError) as raised:
                efa.check_options(self.frame, check.recipe(**{efa.POWER: value}))
            self.assertEqual(raised.exception.field, efa.POWER)
            self.assertIn("from 2 to 6", str(raised.exception))
        correlations = []
        for power in (2, 4.0, 6):
            tables = self.tables(**{efa.POWER: power})
            correlations.append(tables[efa.PHI].iloc[0, 1])
            self.assertEqual(tables[efa.SETTINGS_SHEET]["Value"]["Promax power"], int(power))
        self.assertLess(correlations[0], correlations[1])  # a higher power gives more oblique factors
        self.assertLess(correlations[1], correlations[2])
        efa.check_options(self.frame, check.recipe(**{efa.ROTATION: efa.VARIMAX, efa.POWER: "abc"}))  # unused

    def test_rotation_of_insufficient_rank_is_refused(self):
        loadings = np.array([[.8, 0], [.7, 0], [.6, 0], [.5, 0], [.4, 0]])
        with self.assertRaises(FieldError) as raised:
            efa.promax(loadings)
        self.assertEqual(raised.exception.field, efa.ROTATION)
        self.assertIn("rank 1 of 2", str(raised.exception))
        frame = check.read()
        with mock.patch.object(efa, "solve_triangular", return_value=np.zeros((2, 2))):
            with self.assertRaises(FieldError) as raised:
                analyse(efa.METHOD, frame, check.recipe())
        self.assertEqual(raised.exception.field, efa.ROTATION)
        self.assertIn("singular", str(raised.exception))
        with self.assertRaises(FieldError) as raised:
            efa.factor_correlations(2 * np.eye(2))  # unit diagonal violated
        self.assertIn("not a correlation matrix", str(raised.exception))
        self.assertEqual(len(efa._CACHE), 1)  # the fit stays cached: Varimax answers at once
        fits = efa.STATS["fits"]
        analyse(efa.METHOD, frame, check.recipe(**{efa.ROTATION: efa.VARIMAX}))
        self.assertEqual(efa.STATS["fits"], fits)

    def test_italian_view_of_the_oblique_tables(self):
        from analisi import factor_analysis_labels as labels
        tables = self.tables(**{efa.PARALLEL: True, efa.SIMULATIONS: 99})
        set_language("it")
        try:
            self.assertEqual(labels.labels(efa.PHI, tables[efa.PHI])[0], "AFE correlazioni fra fattori")
            self.assertEqual(list(labels.cells(efa.PHI, tables[efa.PHI]).index), ["Fattore 1", "Fattore 2"])
            self.assertEqual(labels.cells(efa.VARIANCE, tables[efa.VARIANCE]).index[0],
                             "Somma dei quadrati della struttura (fattore da solo)")
            self.assertEqual(labels.cells(efa.COMMON, tables[efa.COMMON]).index[3],
                             "Sovrapposizione dei fattori correlati (somma da soli − totale)")
            parallel = labels.cells(efa.PARALLEL_SHEET, tables[efa.PARALLEL_SHEET])
            self.assertEqual(set(parallel["Above threshold"]), {"Sì", "No"})
            settings = tables[efa.SETTINGS_SHEET]
            shown = labels.cells(efa.SETTINGS_SHEET, settings)
            for (name, value), (_, italian) in zip(settings["Value"].items(), shown["Value"].items()):
                if name in labels._FIXED_VALUES and isinstance(value, str) and name not in (
                        "Reference", "Reference (Promax)", "Reference (parallel analysis)", "Promax", "Rotation"):
                    self.assertNotEqual(value, italian, name)  # every fixed sentence has its Italian text
            self.assertIn("Potenza Promax", shown.index)
            self.assertIn("Seme", shown.index)
        finally:
            set_language("en")


class RecipeTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()
        self.frame = adapter.read("due-fattori")

    def test_old_recipe_equals_the_new_defaults(self):
        old = {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6"], efa.ID: "id", efa.FACTORS: 2,
               efa.ROTATION: efa.VARIMAX, efa.TOLERANCE: 1e-05, efa.SCORES: True, efa.SHOW_GRAPH: True}
        new = {**old, efa.POWER: 4, efa.PARALLEL: False, efa.SIMULATIONS: 499, efa.PERCENTILE: 95, efa.SEED: 0}
        first, second = analyse(efa.METHOD, self.frame, old), analyse(efa.METHOD, self.frame, new)
        self.assertEqual(list(first.tables), list(second.tables))
        for name, table in first.tables.items():
            pd.testing.assert_frame_equal(second.tables[name], table, check_exact=True, obj=name)
        for name in (efa.STRUCTURE, efa.PHI, efa.COMMON, efa.PARALLEL_SHEET, efa.PARALLEL_SUMMARY):
            self.assertNotIn(name, first.tables)
        self.assertEqual(efa.DEFAULTS[efa.ROTATION], efa.VARIMAX)

    def test_switched_off_options_are_not_read(self):
        simulations = efa.STATS["simulations"]
        recipe = {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6"], efa.FACTORS: 2, efa.PARALLEL: False,
                  efa.SIMULATIONS: "abc", efa.PERCENTILE: 1000, efa.SEED: -5, efa.ROTATION: efa.NO_ROTATION,
                  efa.POWER: 99, efa.TOLERANCE: "x"}
        result = analyse(efa.METHOD, self.frame, recipe)
        self.assertNotIn(efa.PARALLEL_SHEET, result.tables)
        self.assertEqual(efa.STATS["simulations"], simulations)
        line_ids = [line.get_gid() for line in result.figure.axes[0].lines]
        self.assertNotIn(efa.GID_PARALLEL, line_ids)

    def test_simulation_fields_are_checked_when_on(self):
        cases = ((efa.SIMULATIONS, 98, "from 99 to 4,999"), (efa.SIMULATIONS, 5000, "from 99 to 4,999"),
                 (efa.SIMULATIONS, 199.5, "whole number"), (efa.PERCENTILE, 89, "from 90 to 99"),
                 (efa.PERCENTILE, 100, "from 90 to 99"), (efa.PERCENTILE, 95.5, "whole number"),
                 (efa.SEED, -1, "from 0 to 18446744073709551615"), (efa.SEED, 2 ** 64, "18446744073709551615"),
                 (efa.SEED, 1.0, "whole number"), (efa.SEED, True, "whole number"), (efa.SEED, "7", "whole number"))
        base = {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6"], efa.FACTORS: 2, efa.PARALLEL: True}
        for name, value, text in cases:
            with self.subTest(name=name, value=value):
                with mock.patch.object(efa, "null_eigenvalues", side_effect=AssertionError("simulated")):
                    with self.assertRaises(FieldError) as raised:
                        efa.check_options(self.frame, {**base, name: value})
                self.assertEqual(raised.exception.field, name)
                self.assertIn(text, str(raised.exception))
        efa.check_options(self.frame, {**base, efa.SEED: 2 ** 64 - 1, efa.SIMULATIONS: 4999, efa.PERCENTILE: 90})

    def test_work_is_checked_before_anything_is_allocated(self):
        recipe = {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6"], efa.FACTORS: 2, efa.PARALLEL: True,
                  efa.SIMULATIONS: 499}
        work = efa.parallel_work(240, 6, 1)
        with mock.patch.object(efa, "MAX_PARALLEL_WORK", work * 150), \
                mock.patch.object(efa, "null_eigenvalues", side_effect=AssertionError("allocated")):
            with self.assertRaises(FieldError) as raised:
                analyse(efa.METHOD, self.frame, recipe)
        self.assertEqual(raised.exception.field, efa.SIMULATIONS)
        self.assertIn("use at most 150 Simulations", str(raised.exception))
        with mock.patch.object(efa, "MAX_PARALLEL_WORK", work * 50):
            with self.assertRaises(FieldError) as raised:
                efa.check_options(self.frame, recipe)
        self.assertIn("even with 99 Simulations", str(raised.exception))
        self.assertEqual(efa.parallel_work(5_000_000, 200, 4999) > efa.MAX_PARALLEL_WORK, True)


class ParallelTests(unittest.TestCase):
    def setUp(self):
        efa.clear_cache()
        self.frame = check.read()

    def recipe(self, **values):
        return check.recipe(**{efa.PARALLEL: True, efa.SIMULATIONS: 199, efa.SEED: 7, **values})

    def test_tables_thresholds_and_recommendation(self):
        result = analyse(efa.METHOD, self.frame, self.recipe())
        table = result.tables[efa.PARALLEL_SHEET]
        simulated = efa.null_eigenvalues(95, 6, 199, 7)
        np.testing.assert_array_equal(table["Threshold"], np.quantile(simulated, .95, axis=0))
        np.testing.assert_array_equal(table["Simulated mean"], simulated.mean(axis=0))
        np.testing.assert_array_equal(table["Observed eigenvalue"], result.tables[efa.EIGENVALUES]["Eigenvalue"])
        self.assertEqual(table["Above threshold"].tolist(), [efa.YES] + [efa.NO] * 5)
        summary = result.tables[efa.PARALLEL_SUMMARY].iloc[0]
        self.assertEqual((int(summary["Recommended factors"]), int(summary["Identified up to"]),
                          int(summary["Factors in the model"]), summary["Seed"], summary["Note"]),
                         (1, 3, 2, "7", efa.OK))
        self.assertEqual(int(result.tables[efa.FIT]["Factors"].iloc[0]), 2)  # the recommendation never changes k
        line = next(line for line in result.figure.axes[0].lines if line.get_gid() == efa.GID_PARALLEL)
        np.testing.assert_array_equal(line.get_ydata(), table["Threshold"].to_numpy())
        self.assertIn("95th percentile of 199 simulations", line.get_label())

    def test_simulation_streams(self):
        first = efa.null_eigenvalues(30, 4, 199, 3)
        self.assertFalse(first.flags.writeable)
        np.testing.assert_array_equal(efa.null_eigenvalues(30, 4, 99, 3), first[:99])  # one stream per simulation
        efa.clear_cache()
        np.testing.assert_array_equal(efa.null_eigenvalues(30, 4, 199, 3), first)  # the seed repeats it
        self.assertFalse(np.array_equal(efa.null_eigenvalues(30, 4, 199, 4), first))
        rows = efa.BLOCK_VALUES // 6 * 2 + 17  # three blocks
        stream = np.random.Generator(np.random.PCG64(np.random.SeedSequence(9).spawn(1)[0]))
        np.testing.assert_allclose(efa._simulate_one(rows, 6, stream, None),
                                   efa.null_eigenvalues_of(efa.null_matrix(rows, 6, 9, 0)), rtol=0, atol=1e-13)
        self.assertAlmostEqual(float(np.sum(first[0])), 4.0, places=12)  # trace of a correlation matrix

    def test_recommendation_tie_zero_and_above_the_limit(self):
        self.assertEqual(efa.recommended([2.0, 1.5, 1.0], [1.5, 1.5, 0.5]), 1)  # a tie is not above
        self.assertEqual(efa.recommended([2.0, 1.6, 1.0], [1.5, 1.5, 0.5]), 3)
        self.assertEqual(efa.recommended([1.0, 1.6], [1.5, 1.5]), 0)
        rng = np.random.default_rng(5)
        noise = pd.DataFrame(rng.normal(size=(60, 4)), columns=["N1", "N2", "N3", "N4"])
        result = analyse(efa.METHOD, noise, {efa.VARIABLES: list(noise.columns), efa.FACTORS: 1, efa.PARALLEL: True,
                                             efa.SIMULATIONS: 199, efa.SEED: 1})
        summary = result.tables[efa.PARALLEL_SUMMARY].iloc[0]
        self.assertEqual((int(summary["Recommended factors"]), summary["Note"]), (0, efa.NOTE_ZERO))
        self.assertTrue(any("no eigenvalue is above the 95th percentile" in text for text in result.notices))
        first, second = rng.normal(size=300), rng.normal(size=300)
        two = pd.DataFrame({name: base + rng.normal(scale=.3, size=300)
                            for name, base in (("A1", first), ("A2", first), ("B1", second), ("B2", second))})
        result = analyse(efa.METHOD, two, {efa.VARIABLES: list(two.columns), efa.FACTORS: 1, efa.PARALLEL: True,
                                           efa.SIMULATIONS: 199})
        summary = result.tables[efa.PARALLEL_SUMMARY].iloc[0]
        self.assertEqual((int(summary["Recommended factors"]), int(summary["Identified up to"]), summary["Note"]),
                         (2, 1, efa.NOTE_ABOVE))
        self.assertTrue(any("2 eigenvalues are above the threshold, but 4 variables identify at most 1" in text
                            for text in result.notices))

    def test_caches_are_separate(self):
        fits, simulations = efa.STATS["fits"], efa.STATS["simulations"]
        analyse(efa.METHOD, self.frame, self.recipe())
        for change in ({efa.PERCENTILE: 99}, {efa.ROTATION: efa.VARIMAX}, {efa.POWER: 2}, {efa.SHOW_GRAPH: False},
                       {efa.SCORES: False}, {efa.PARALLEL: False}, {}):
            analyse(efa.METHOD, self.frame, self.recipe(**change))
        self.assertEqual((efa.STATS["fits"], efa.STATS["simulations"]), (fits + 1, simulations + 1))
        analyse(efa.METHOD, self.frame, self.recipe(**{efa.SEED: 8}))
        analyse(efa.METHOD, self.frame, self.recipe(**{efa.FACTORS: 1}))
        self.assertEqual((efa.STATS["fits"], efa.STATS["simulations"]), (fits + 2, simulations + 2))

    def test_progress_and_cancel_publish_nothing(self):
        reports = []
        efa.factor_analysis(self.frame, self.recipe(), progress=lambda done, total: reports.append((done, total)))
        self.assertEqual(reports[-1], (199, 199))
        self.assertEqual([done for done, _ in reports], list(range(1, 200)))
        efa.clear_cache()
        cancel = threading.Event()

        def stop(done, total):
            if done == 50:
                cancel.set()

        with self.assertRaises(efa.FactorCancelled):
            efa.factor_analysis(self.frame, self.recipe(), cancel=cancel, progress=stop)
        self.assertEqual(len(efa._SIMULATIONS), 0)
        self.assertEqual(len(efa._CACHE), 1)  # the finished fit is kept; no table was published


class ItalianIndexTests(unittest.TestCase):
    def test_factor_index_names_are_translated(self):
        from analisi import factor_analysis_labels as labels
        tables = analyse(efa.METHOD, check.read(), check.recipe()).tables
        set_language("it")
        try:
            names = {title: labels.cells(title, tables[title]).index.name
                     for title in (efa.PHI, efa.ROTATION_SHEET, efa.STRUCTURE)}
        finally:
            set_language("en")
        self.assertEqual(names, {efa.PHI: "Fattore", efa.ROTATION_SHEET: "Fattore", efa.STRUCTURE: "Variabile"})


class ExampleProjectTests(unittest.TestCase):
    """docs/examples/Analisi-fattoriale-Promax.alab reopens and recalculates to the R reference."""

    def test_example_project_reopens_and_passes_the_r_check(self):
        from analisi.data import load_project
        efa.clear_cache()
        sheets = dict(load_project(check.ROOT / "docs" / "examples" / "Analisi-fattoriale-Promax.alab"))
        self.assertEqual(list(sheets), ["fattori-correlati"])
        data = sheets["fattori-correlati"]
        [(method, options)] = data.analyses
        self.assertEqual(method, efa.METHOD)
        self.assertEqual((options[efa.ROTATION], options[efa.POWER], options[efa.PARALLEL], options[efa.SIMULATIONS],
                          options[efa.PERCENTILE], options[efa.SEED]), (efa.PROMAX, 4, True, 499, 95, 144056))
        tables = analyse(method, data.frame(), options).tables
        errors = []
        check.check_fit(check.candidate(tables), check.reference(), errors)
        self.assertEqual(errors, [])
        summary = tables[efa.PARALLEL_SUMMARY].iloc[0]
        self.assertEqual((int(summary["Recommended factors"]), int(summary["Identified up to"]),
                          int(summary["Factors in the model"])), (1, 3, 2))


if __name__ == "__main__":
    unittest.main()
