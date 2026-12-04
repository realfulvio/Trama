"""Canonical correlation engine: the delivered oracle, the invariances, the conventions, the refusals and the reuse."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

from analisi import canonical_correlation as cca
from analisi.field_error import FieldError
from analisi.workbench import analyse

sys.path.insert(0, str(Path(__file__).parent))
import canonical_adapter  # noqa: E402

DATA = canonical_adapter.DATA
VERIFIER = DATA.parent / "verifica.py"


def read(name):
    return canonical_adapter.read(name)


def run(frame, options, sheet=None):
    return analyse(cca.METHOD, frame, options, join_data=sheet)


def base_recipe(**extra):
    return {cca.X_VARIABLES: ["X1", "X2", "X3"], cca.Y_VARIABLES: ["Y1", "Y2"], cca.ROW_LABELS: "id", **extra}


class OracleTests(unittest.TestCase):
    def test_adapter_on_the_engine_passes_the_delivered_verifier(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "risultato.json"
            target.write_text(json.dumps(canonical_adapter.run()), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(VERIFIER), str(target)], capture_output=True, text=True,
                                       check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("PASS: 3 casi", completed.stdout)

    def test_scores_have_unit_variance_and_correlate_as_reported(self):
        result = run(read("stima"), base_recipe())
        scores = result.tables[cca.SCORE_TABLE]
        used = scores[scores["Status"] == cca.USED]
        r = result.tables[cca.CORRELATIONS]["Canonical correlation"].to_numpy()
        for pair in (1, 2):
            u, v = used[f"U{pair}"].to_numpy(), used[f"V{pair}"].to_numpy()
            self.assertAlmostEqual(u.var(ddof=1), 1.0, places=12)
            self.assertAlmostEqual(v.var(ddof=1), 1.0, places=12)
            self.assertAlmostEqual(abs(u.mean()), 0.0, places=12)
            self.assertAlmostEqual(np.corrcoef(u, v)[0, 1], r[pair - 1], places=12)
        u1, u2 = used["U1"].to_numpy(), used["U2"].to_numpy()
        self.assertAlmostEqual(np.corrcoef(u1, u2)[0, 1], 0.0, places=12)
        # Incomplete rows stay listed with their status and no scores.
        self.assertEqual(scores["Status"].tolist().count(cca.INCOMPLETE), 2)
        self.assertTrue(scores.loc[scores["Status"] == cca.INCOMPLETE, "U1"].isna().all())
        self.assertEqual(scores["Label"].iloc[1], "r002")

    def test_sign_convention(self):
        weights = run(read("stima"), base_recipe()).tables[cca.WEIGHTS]
        x = weights[weights["Block"] == "X"]
        for pair in ("Pair 1", "Pair 2"):
            column = x[pair].to_numpy()
            self.assertGreater(column[np.argmax(np.abs(column))], 0)


class InvarianceTests(unittest.TestCase):
    def setUp(self):
        cca.clear_cache()
        self.frame = read("stima")
        self.result = run(self.frame, base_recipe())

    def test_swapping_x_and_y_keeps_roots_and_lambda_and_swaps_redundancy(self):
        swapped = run(self.frame, base_recipe(**{cca.X_VARIABLES: ["Y1", "Y2"], cca.Y_VARIABLES: ["X1", "X2", "X3"]}))
        first, second = self.result.tables, swapped.tables
        for column in ("Canonical correlation", "Squared correlation", "Wilks' lambda"):
            np.testing.assert_allclose(second[cca.CORRELATIONS][column], first[cca.CORRELATIONS][column],
                                       rtol=1e-13, atol=1e-14)
        np.testing.assert_allclose(second[cca.REDUNDANCY]["X redundancy"], first[cca.REDUNDANCY]["Y redundancy"],
                                   rtol=1e-12, atol=1e-14)
        np.testing.assert_allclose(second[cca.REDUNDANCY]["Y redundancy"], first[cca.REDUNDANCY]["X redundancy"],
                                   rtol=1e-12, atol=1e-14)
        # The variates only change sign at most (the sign follows the X block).
        u = first[cca.SCORE_TABLE].dropna(subset=["U1"])
        w = second[cca.SCORE_TABLE].dropna(subset=["U1"])
        for pair in (1, 2):
            np.testing.assert_allclose(np.abs(w[f"U{pair}"]), np.abs(u[f"V{pair}"]), rtol=1e-10, atol=1e-12)

    def test_constant_shift_and_positive_scale_change_nothing(self):
        frame = self.frame.copy()
        frame["X2"] = frame["X2"] * 1000.0 + 37.5
        frame["Y1"] = frame["Y1"] * 0.001 - 4.0
        moved = run(frame, base_recipe()).tables
        for title in (cca.CORRELATIONS, cca.WEIGHTS, cca.STRUCTURE, cca.CROSS, cca.REDUNDANCY):
            numbers = [column for column in moved[title].columns if moved[title][column].dtype.kind == "f"]
            np.testing.assert_allclose(moved[title][numbers], self.result.tables[title][numbers], rtol=1e-9,
                                       atol=1e-11, err_msg=title)
        np.testing.assert_allclose(moved[cca.SCORE_TABLE][["U1", "U2", "V1", "V2"]],
                                   self.result.tables[cca.SCORE_TABLE][["U1", "U2", "V1", "V2"]], rtol=1e-9,
                                   atol=1e-10)

    def test_order_of_a_block_permutes_the_rows_only(self):
        reordered = run(self.frame, base_recipe(**{cca.X_VARIABLES: ["X3", "X1", "X2"]})).tables[cca.WEIGHTS]
        first = self.result.tables[cca.WEIGHTS].set_index("Variable")
        self.assertEqual(reordered["Variable"].tolist()[:3], ["X3", "X1", "X2"])
        np.testing.assert_allclose(reordered.set_index("Variable").loc[first.index, ["Pair 1", "Pair 2"]],
                                   first[["Pair 1", "Pair 2"]], rtol=1e-11, atol=1e-13)


class EqualRootsTests(unittest.TestCase):
    def test_equal_roots_identify_a_subspace(self):
        rng = np.random.default_rng(3)
        raw = rng.normal(size=(40, 5))
        raw -= raw.mean(axis=0)
        q, _ = np.linalg.qr(raw)
        c, s = 0.6, 0.8
        frame = pd.DataFrame({"A": q[:, 0], "B": q[:, 1], "C": q[:, 4] + 0.3 * q[:, 0],
                              "P": c * q[:, 0] + s * q[:, 2], "Q": c * q[:, 1] + s * q[:, 3]})
        result = run(frame, {cca.X_VARIABLES: ["A", "B", "C"], cca.Y_VARIABLES: ["P", "Q"]})
        r = result.tables[cca.CORRELATIONS]["Canonical correlation"].to_numpy()
        np.testing.assert_allclose(r, [c, c], rtol=0, atol=1e-12)
        notes = result.tables[cca.NOTES]["Note"].tolist()
        self.assertTrue(any("Pairs 1, 2 have equal canonical correlations" in note for note in notes), notes)
        # Only the plane is identified: compare it with the plane of (A, B) through orthogonal projectors.
        scores = result.tables[cca.SCORE_TABLE][["U1", "U2"]].to_numpy()
        basis, _ = np.linalg.qr(scores)
        expected, _ = np.linalg.qr(q[:, :2])
        np.testing.assert_allclose(basis @ basis.T, expected @ expected.T, atol=1e-10)


class RefusalTests(unittest.TestCase):
    def code(self, frame, options, sheet=None):
        with self.assertRaises(FieldError) as caught:
            run(frame, options, sheet)
        return caught.exception.field, canonical_adapter.error_code(caught.exception)

    def test_reasons_before_any_result(self):
        frame = read("singolare")
        fits = cca.STATS["fits"]
        self.assertEqual(self.code(frame, base_recipe(**{cca.X_VARIABLES: ["X1", "X2", "X3", "CopiaX1"]})),
                         (cca.X_VARIABLES, "rango_insufficiente"))
        constant = read("stima").assign(K=5.0)
        self.assertEqual(self.code(constant, base_recipe(**{cca.Y_VARIABLES: ["Y1", "K"]})),
                         (cca.Y_VARIABLES, "colonna_costante"))
        self.assertEqual(self.code(read("stima").head(6), base_recipe()), (cca.X_VARIABLES, "righe_insufficienti"))
        self.assertEqual(self.code(read("stima"), base_recipe(**{cca.Y_VARIABLES: ["Y1", "X2"]})),
                         (cca.Y_VARIABLES, "gruppi_sovrapposti"))
        duplicated = base_recipe(**{cca.SHEET: "proiezione", cca.COLUMNS: {**canonical_adapter.PROJECTION,
                                                                          "Y2": "B1"}})
        self.assertEqual(self.code(read("stima"), duplicated, read("proiezione")), (cca.COLUMNS, "mappa_duplicata"))
        self.assertEqual(self.code(read("stima"), base_recipe(**{cca.X_VARIABLES: ["X1"]})), (cca.X_VARIABLES, "few"))
        self.assertEqual(self.code(read("stima"), base_recipe(**{cca.PAIRS: 3})), (cca.PAIRS, "pairs_many"))
        self.assertEqual(cca.STATS["fits"], fits)

    def test_rows_with_six_complete_rows_are_enough_for_two_plus_three(self):
        frame = read("stima").dropna().head(6)
        self.assertEqual(int(run(frame, base_recipe()).tables[cca.SUMMARY].set_index("Item").loc["Rows used",
                                                                                                    "Value"]), 6)

    def test_text_cell_names_variable_row_and_value(self):
        frame = read("stima").astype({"X2": object})
        frame.loc[4, "X2"] = "n.d."
        with self.assertRaises(FieldError) as caught:
            run(frame, base_recipe())
        self.assertEqual(str(caught.exception), 'X2 is not a number in row 5: "n.d.".')
        frame.loc[4, "X2"] = "0,25"  # the decimal comma is read
        self.assertEqual(run(frame, base_recipe()).tables[cca.SUMMARY].set_index("Item").loc["Rows used", "Value"],
                         94)

    def test_excluded_cells_exclude_the_row(self):
        frame = read("stima")
        frame.attrs["excluded_cells"] = {(0, "Y2")}
        tables = run(frame, base_recipe()).tables
        summary = tables[cca.SUMMARY].set_index("Item")["Value"]
        self.assertEqual((summary["Rows used"], summary["Rows excluded"], summary["Rows incomplete"]), (93, 1, 2))
        self.assertEqual(tables[cca.SCORE_TABLE]["Status"].iloc[0], cca.EXCLUDED)


class ProjectionAndReuseTests(unittest.TestCase):
    def setUp(self):
        cca.clear_cache()
        self.recipe = canonical_adapter.recipe("stima")

    def test_projection_rows_keep_order_reason_and_use_the_fit_only(self):
        tables = run(read("stima"), self.recipe, read("proiezione")).tables
        projected = tables[cca.PROJECTED_TABLE]
        self.assertEqual(projected["Label"].tolist(), ["s1", "s2", "s3", "s4"])
        self.assertEqual(projected["Status"].tolist(), [cca.PROJECTED, cca.PROJECTED, cca.MISSING_VALUE,
                                                        cca.PROJECTED])
        self.assertEqual(projected["Reason"].iloc[2], "Missing value in A1 (X1)")
        self.assertTrue(projected.iloc[2][["U1", "U2", "V1", "V2"]].isna().all())
        mapping = tables[cca.MAPPING_TABLE]
        self.assertEqual(mapping["Column"].tolist(), ["A1", "A2", "A3", "B1", "B2"])
        # An estimation row copied into the projection sheet gets its own scores.
        frame = read("stima")
        row = frame.iloc[0]
        sheet = pd.DataFrame({"id": ["copy"], "A1": [row.X1], "A2": [row.X2], "A3": [row.X3], "B1": [row.Y1],
                              "B2": [row.Y2]})
        again = run(frame, self.recipe, sheet).tables
        np.testing.assert_allclose(again[cca.PROJECTED_TABLE][["U1", "U2", "V1", "V2"]].to_numpy()[0],
                                   again[cca.SCORE_TABLE][["U1", "U2", "V1", "V2"]].to_numpy()[0], rtol=1e-13,
                                   atol=1e-14)

    def test_only_the_projection_changes_no_fit_and_estimation_edit_fits_once(self):
        frame = read("stima")
        run(frame, self.recipe, read("proiezione"))
        fits = cca.STATS["fits"]
        sheet = read("proiezione")
        sheet.loc[2, "A1"] = 0.4
        run(frame, self.recipe, sheet)
        run(frame, {**self.recipe, cca.PAIRS: 1, cca.GRAPH: True, cca.GRAPH_PAIR: 1, cca.SCORES: False}, sheet)
        self.assertEqual(cca.STATS["fits"], fits)
        edited = frame.copy()
        edited.loc[0, "X1"] = 3.5
        run(edited, self.recipe, sheet)
        run(edited, self.recipe, read("proiezione"))
        self.assertEqual(cca.STATS["fits"], fits + 1)

    def test_pairs_shown_limits_the_tables_not_the_roots(self):
        tables = run(read("stima"), {**self.recipe, cca.PAIRS: 1}, read("proiezione")).tables
        self.assertEqual(len(tables[cca.CORRELATIONS]), 2)
        self.assertEqual([c for c in tables[cca.WEIGHTS].columns if c.startswith("Pair")], ["Pair 1"])
        self.assertEqual([c for c in tables[cca.SCORE_TABLE].columns if c[0] in "UV"], ["U1", "V1"])
        self.assertEqual([c for c in tables[cca.PROJECTED_TABLE].columns if c[0] in "UV"], ["U1", "V1"])
        self.assertEqual(len(tables[cca.REDUNDANCY]), 1)
        self.assertTrue(any("1 of 2 canonical pairs" in note for note in tables[cca.NOTES]["Note"]))

    def test_graph_draws_the_chosen_pair_from_the_fit(self):
        result = run(read("stima"), {**self.recipe, cca.GRAPH: True, cca.GRAPH_PAIR: 2}, read("proiezione"))
        axes = result.figure.axes[0]
        points = {str(artist.get_gid()): artist.get_offsets() for artist in axes.collections}
        self.assertEqual(len(points[cca.ESTIMATION_GID]), 94)
        self.assertEqual(len(points[cca.PROJECTION_GID]), 3)
        scores = result.tables[cca.SCORE_TABLE].dropna(subset=["U2"])
        np.testing.assert_array_equal(np.asarray(points[cca.ESTIMATION_GID]),
                                      scores[["U2", "V2"]].to_numpy(dtype=float))
        with self.assertRaises(FieldError):
            run(read("stima"), {**self.recipe, cca.PAIRS: 1, cca.GRAPH: True, cca.GRAPH_PAIR: 2})


class ExampleProjectTests(unittest.TestCase):
    """docs/examples/Correlazione-canonica.alab reopens and recalculates to the delivered oracle."""

    def test_example_project_reopens_and_passes_the_verifier(self):
        from analisi.data import load_project
        path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Correlazione-canonica.alab"
        sheets = dict(load_project(path))
        self.assertEqual(list(sheets), ["stima", "proiezione"])
        [(method, options)] = sheets["stima"].analyses
        self.assertEqual(method, cca.METHOD)
        cca.clear_cache()
        result = run(sheets["stima"].frame(), options, sheets[options[cca.SHEET]].frame())
        try:
            run(read("singolare"), canonical_adapter.recipe("singolare"))
            singular = None
        except FieldError as error:
            singular = error
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "risultato.json"
            target.write_text(json.dumps(canonical_adapter.cases(result, singular)), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(VERIFIER), str(target)], capture_output=True, text=True,
                                       check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("PASS: 3 casi", completed.stdout)


if __name__ == "__main__":
    unittest.main()
