"""Principal coordinates and PERMDISP engine: the delivered R reference (vegan cmdscale/betadisper), refusals, rank
zero, one axis, residual variance zero, budgets checked before any allocation, seed reproducibility, reuse of the
ordination when only the test changes, the explicit index matrix, cancel and the Italian view.
"""
import io
from contextlib import redirect_stdout
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import pcoa
from analisi import pcoa_labels as labels
from analisi import pcoa_plot as plot
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import pcoa_adapter as adapter  # noqa: E402

VERIFIER = ROOT / "data" / "pcoa" / "verifica.py"


def recipe(**extra):
    options = {pcoa.VARIABLES: ["X", "Y", "Z"], pcoa.GROUP: "Gruppo", pcoa.ID: "ID"}
    options.update(extra)
    return options


def verify(values, view):
    import importlib.util
    spec = importlib.util.spec_from_file_location("pcoa_verifier", VERIFIER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "risultato.tsv"
        adapter.write(values, path)
        printed = io.StringIO()
        with redirect_stdout(printed), mock.patch.object(sys, "argv", ["verifica.py", str(path), "--vista", view]):
            module.main()
    return printed.getvalue()


class DeliveredReference(unittest.TestCase):
    def test_engine_matches_the_r_reference_with_the_delivered_permutations(self):
        self.assertIn("PASS: 543 valori in 5 casi (motore)", verify(adapter.engine_candidate(), "motore"))

    def test_window_view_with_the_seed(self):
        values = {}
        for case, (name, _options) in adapter.CASES.items():
            sheets, _outcome = pcoa.run(adapter.frame(name), adapter.recipe(case, seed=147, permutations=999))
            values.update(adapter.candidate(case, sheets))
        self.assertIn("PASS: 333 valori in 5 casi (finestra)", verify(values, "finestra"))

    def test_bray_reports_the_original_minimum_and_the_lingoes_constant(self):
        sheets, _outcome = pcoa.run(adapter.frame("bray"), adapter.recipe("bray_lingoes"))
        summary = sheets[pcoa.SUMMARY].iloc[0]
        self.assertLess(float(summary["Minimum eigenvalue (original)"]), 0)
        self.assertAlmostEqual(float(summary["Lingoes constant"]), 0.0964410713343029, places=13)
        self.assertEqual(int(summary["Positive axes"]), 5)

    def test_signs_are_deterministic_and_coordinates_keep_the_distances(self):
        frame = adapter.frame("euclidea")
        first, _ = pcoa.run(frame, recipe())
        again, _ = pcoa.run(frame.sample(frac=1, random_state=3).sort_index(), recipe())
        pd.testing.assert_frame_equal(first[pcoa.COORDINATES], again[pcoa.COORDINATES])
        coordinates = first[pcoa.COORDINATES]
        axes = [name for name in coordinates.columns if name.startswith("Axis ")]
        points = coordinates[axes].to_numpy(float)
        used = frame.dropna(subset=["X", "Y", "Z"])[["X", "Y", "Z"]].to_numpy(float)
        np.testing.assert_allclose(np.linalg.norm(points[:, None] - points[None], axis=2),
                                   np.linalg.norm(used[:, None] - used[None], axis=2), atol=1e-12)
        for axis in axes:
            column = coordinates[axis].to_numpy(float)
            self.assertGreater(column[np.argmax(np.abs(column))], 0, axis)


class Refusals(unittest.TestCase):
    def check(self, name, options, field):
        with self.assertRaises(FieldError) as caught:
            pcoa.check_options(adapter.frame(name), options)
        self.assertEqual(caught.exception.field, field, str(caught.exception))
        return str(caught.exception)

    def test_negative_value_names_row_and_column(self):
        message = self.check("bray-negativo", recipe(**{pcoa.DISTANCE: pcoa.BRAY}), pcoa.DISTANCE)
        self.assertIn("8 (b08): X", message)

    def test_two_zero_rows_are_refused_one_is_allowed(self):
        message = self.check("bray-zeri", recipe(**{pcoa.DISTANCE: pcoa.BRAY}), pcoa.DISTANCE)
        self.assertIn("8 (b08), 9 (b09)", message)
        one = adapter.frame("bray-zeri").iloc[:-1]
        pcoa.check_options(one, recipe(**{pcoa.DISTANCE: pcoa.BRAY}))

    def test_single_case_group_refuses_the_test_only(self):
        message = self.check("singolo", recipe(**{pcoa.TEST: True}), pcoa.GROUP)
        self.assertIn('"D"', message)
        sheets, outcome = pcoa.run(adapter.frame("singolo"), recipe())
        self.assertIsNone(outcome.test)
        self.assertEqual(int(sheets[pcoa.SUMMARY]["N"].iloc[0]), 11)

    def test_test_needs_a_group_with_two_levels(self):
        self.check("euclidea", {pcoa.VARIABLES: ["X", "Y"], pcoa.TEST: True}, pcoa.GROUP)
        frame = adapter.frame("euclidea").assign(Gruppo="A")
        with self.assertRaises(FieldError) as caught:
            pcoa.check_options(frame, recipe(**{pcoa.TEST: True}))
        self.assertEqual(caught.exception.field, pcoa.GROUP)

    def test_roles_must_be_distinct_and_two_variables(self):
        self.check("euclidea", recipe(**{pcoa.VARIABLES: ["X"]}), pcoa.VARIABLES)
        self.check("euclidea", recipe(**{pcoa.VARIABLES: ["X", "X"]}), pcoa.VARIABLES)
        self.check("euclidea", recipe(**{pcoa.ID: "X"}), pcoa.ID)

    def test_constant_column_refuses_standardization(self):
        frame = adapter.frame("euclidea").assign(Z=1.0)
        with self.assertRaises(FieldError) as caught:
            pcoa.check_options(frame, recipe(**{pcoa.DISTANCE: pcoa.STANDARDIZED}))
        self.assertEqual(caught.exception.field, pcoa.VARIABLES)

    def test_permutations_and_seed_ranges(self):
        for value in (98, 10_000, 99.5, "x"):
            self.check("euclidea", recipe(**{pcoa.TEST: True, pcoa.PERMUTATIONS: value}), pcoa.PERMUTATIONS)
        self.check("euclidea", recipe(**{pcoa.TEST: True, pcoa.SEED: -1}), pcoa.SEED)


class Budgets(unittest.TestCase):
    def test_bray_limit_is_refused_before_any_matrix(self):
        rows = pcoa.BRAY_ROWS + 1
        frame = pd.DataFrame({"X": np.arange(rows, dtype=float) + 1, "Y": 1.0, "Gruppo": "A"})
        with mock.patch.object(pcoa, "bray_distances", side_effect=AssertionError("allocated")):
            with self.assertRaises(FieldError) as caught:
                pcoa.run(frame, {pcoa.VARIABLES: ["X", "Y"], pcoa.DISTANCE: pcoa.BRAY})
        self.assertEqual(caught.exception.field, pcoa.DISTANCE)

    def test_permutation_work_is_refused_before_any_permutation(self):
        with mock.patch.object(pcoa, "PERMUTATION_WORK", 100):
            with self.assertRaises(FieldError) as caught:
                pcoa.check_options(adapter.frame("euclidea"), recipe(**{pcoa.TEST: True}))
        self.assertEqual(caught.exception.field, pcoa.PERMUTATIONS)

    def test_euclidean_never_builds_a_square_matrix(self):
        rows = 3_000
        rng = np.random.default_rng(1)
        frame = pd.DataFrame(rng.normal(size=(rows, 4)), columns=list("ABCD")).assign(G=np.arange(rows) % 3)
        real = np.zeros

        def guarded(shape, *args, **kwargs):
            if isinstance(shape, tuple) and len(shape) == 2 and shape[0] >= rows and shape[1] >= rows:
                raise AssertionError(f"square matrix {shape}")
            return real(shape, *args, **kwargs)

        with mock.patch.object(pcoa.np, "zeros", side_effect=guarded), \
                mock.patch.object(pcoa, "bray_distances", side_effect=AssertionError("distances")):
            sheets, _ = pcoa.run(frame, {pcoa.VARIABLES: list("ABCD"), pcoa.GROUP: "G", pcoa.TEST: True,
                                         pcoa.PERMUTATIONS: 99})
        self.assertEqual(int(sheets[pcoa.SUMMARY]["Positive axes"].iloc[0]), 4)


class EdgeCases(unittest.TestCase):
    def test_rank_zero(self):
        sheets, outcome = pcoa.run(adapter.frame("piatto"), recipe(**{pcoa.TEST: True, pcoa.SEED: 1}))
        self.assertEqual(sheets[pcoa.SUMMARY]["Status"].iloc[0], pcoa.RANK_ZERO)
        self.assertEqual(int(sheets[pcoa.SUMMARY]["Positive axes"].iloc[0]), 0)
        frame = sheets[pcoa.COORDINATES]
        with self.assertRaises(FieldError):
            plot.graph(plot.ORDINATION_METHOD, frame, {})

    def test_one_axis(self):
        sheets, _ = pcoa.run(adapter.frame("rango-uno"), adapter.recipe("rango_uno"))
        self.assertEqual(int(sheets[pcoa.SUMMARY]["Positive axes"].iloc[0]), 1)
        result = plot.graph(plot.ORDINATION_METHOD, sheets[pcoa.COORDINATES], {})
        meta = getattr(result.figure, plot.ATTR_DATA)
        self.assertEqual(meta["axes_shown"][1], plot.OFF)

    def test_residual_variance_zero(self):
        frame = pd.DataFrame({"ID": list("abcdef"), "Gruppo": list("AABBCC"), "X": [0., 2., 10., 14., 20., 20.],
                              "Y": [0., 0., 0., 0., 5., 11.], "Z": [1.] * 6})
        sheets, outcome = pcoa.run(frame, recipe(**{pcoa.TEST: True, pcoa.PERMUTATIONS: 99}))
        summary = sheets[pcoa.SUMMARY].iloc[0]
        self.assertTrue(pd.isna(summary["F"]) and pd.isna(summary["p"]))
        self.assertEqual(summary["Status"], pcoa.RESIDUAL_ZERO)
        self.assertIn(pcoa.RESIDUAL_ZERO, pcoa.notices(outcome))

    def test_missing_and_excluded_rows_are_listed(self):
        frame = adapter.frame("euclidea")
        frame.loc[2, "Gruppo"] = None
        sheets, _ = pcoa.run(frame, recipe())
        omitted = sheets[pcoa.OMITTED_SHEET]
        self.assertEqual(sorted(omitted["Row identifier"].astype(str)), ["r03", "r11"])
        self.assertEqual(int(sheets[pcoa.SUMMARY]["N"].iloc[0]), 9)

    def test_duplicate_identifiers_keep_distinct_rows(self):
        frame = adapter.frame("euclidea")
        frame.loc[1, "ID"] = "r01"
        sheets, _ = pcoa.run(frame, recipe())
        tokens = sheets[pcoa.COORDINATES].attrs[pcoa.ROWS_ATTR]
        self.assertEqual(len(set(tokens)), len(tokens))


class PermutationTest(unittest.TestCase):
    def test_same_seed_same_p_other_seed_reuses_the_ordination(self):
        frame = adapter.frame("euclidea")
        options = recipe(**{pcoa.TEST: True, pcoa.SEED: 147, pcoa.PERMUTATIONS: 999})
        first, _ = pcoa.run(frame, options)
        before = dict(pcoa.COUNTERS)
        again, _ = pcoa.run(frame, options)
        other, _ = pcoa.run(frame, {**options, pcoa.SEED: 148})
        self.assertEqual(pcoa.COUNTERS["decompositions"], before["decompositions"])
        self.assertEqual(pcoa.COUNTERS["permutations"] - before["permutations"], 2 * 999)
        pd.testing.assert_frame_equal(first[pcoa.SUMMARY], again[pcoa.SUMMARY])
        self.assertNotEqual(float(other[pcoa.SUMMARY]["p"].iloc[0]), -1)

    def test_explicit_index_matrix(self):
        frame = adapter.frame("euclidea")
        matrix = adapter.index_matrix("euclidea")
        sheets, outcome = pcoa.run(frame, recipe(**{pcoa.TEST: True}), index_matrix=matrix, keep=True)
        self.assertEqual(int(sheets[pcoa.SUMMARY]["Permutations"].iloc[0]), len(matrix))
        self.assertEqual(len(outcome.test.examples), len(matrix))

    def test_cancel_leaves_no_result(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(pcoa.PcoaCancelled):
            pcoa.run(adapter.frame("euclidea"), recipe(**{pcoa.TEST: True}), cancel=stop)

    def test_p_formula(self):
        sheets, outcome = pcoa.run(adapter.frame("euclidea"), recipe(**{pcoa.TEST: True, pcoa.SEED: 5,
                                                                         pcoa.PERMUTATIONS: 199}))
        summary = sheets[pcoa.SUMMARY].iloc[0]
        self.assertEqual(float(summary["p"]), (int(summary["Extreme permutations"]) + 1) / 200)


class Interfaces(unittest.TestCase):
    def test_inertia_caption_fits_short_and_full_height_plots(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        self.addCleanup(set_language, active_language())
        sheets, _ = pcoa.run(adapter.frame("euclidea"), recipe(**{pcoa.TEST: True, pcoa.PERMUTATIONS: 99}))
        for language in ("it", "en"):
            set_language(language)
            figure = plot.graph(plot.ORDINATION_METHOD, sheets[pcoa.COORDINATES], {}).figure
            canvas = FigureCanvasAgg(figure)
            label = figure.axes[0].yaxis.label
            caption = label.get_text()
            for dpi, height in ((150, 2.2), (100, 6), (100, 2.2)):
                with self.subTest(language=language, dpi=dpi, height=height):
                    figure.set_dpi(dpi)
                    figure.set_size_inches(7.5, height)
                    canvas.draw()
                    bounds = label.get_window_extent(canvas.get_renderer())
                    self.assertGreaterEqual(bounds.y0, 0)
                    self.assertLessEqual(bounds.y1, figure.bbox.height)
                    self.assertEqual(label.get_text(), caption)
                    if height == 6:
                        self.assertLess(bounds.width, 2 * dpi * label.get_fontsize() / 72)

    def test_italian_view(self):
        previous = active_language()
        try:
            set_language("it")
            sheets, _ = pcoa.run(adapter.frame("euclidea"), recipe(**{pcoa.TEST: True, pcoa.PERMUTATIONS: 99}))
            caption, headers = labels.labels(pcoa.COORDINATES, sheets[pcoa.COORDINATES])
            self.assertEqual(caption, "Coordinate per osservazione")
            self.assertEqual(headers["Axis 1"], "Asse 1")
            figure = plot.graph(plot.ORDINATION_METHOD, sheets[pcoa.COORDINATES], {}).figure
            self.assertEqual(figure.axes[0].get_xlabel(), "Asse 1 (65,78464309059292 % dell’inerzia)")
            caption, _ = labels.labels(pcoa.TABLE, sheets[pcoa.TABLE])
            self.assertEqual(caption, "Tabella PERMDISP")
        finally:
            set_language(previous)

    def test_graph_options_are_checked(self):
        with self.assertRaises(FieldError):
            plot.read_graph_options({plot.X_AXIS: 1, plot.Y_AXIS: 1}, 3)
        with self.assertRaises(FieldError):
            plot.read_graph_options({plot.X_AXIS: 4, plot.Y_AXIS: 1}, 3)


if __name__ == "__main__":
    unittest.main()
