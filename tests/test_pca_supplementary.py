"""Supplementary observations projected on an existing PCA: the R oracle, identity, reasons, reuse of the fit, graph.

The oracle is ``tests/data/pca_supplementary/oracolo.R`` (``prcomp`` + ``predict``, with the largest absolute
coefficient of each eigenvector made positive, as Trama does). ``atteso.csv`` holds its scores for the six new rows,
with and without standardization; the comparison is at 1e-8 absolute and relative.
"""
from pathlib import Path
import time
import tracemalloc
import unittest

import numpy as np
import pandas as pd

from analisi import pca_retention
from analisi import pca_supplementary as supp
from analisi.field_error import FieldError
from analisi.graph_legend import collect_legend_entries
from analisi.pca_graphs import BIPLOT, GRAPH, HORIZONTAL, LABEL, SCORES, SCREE, SHOW_LABELS, VERTICAL
from analisi.workbench import analyse

DATA = Path(__file__).parent / "data" / "pca_supplementary"
PCA = "Principal component analysis"
VARIABLES = ["Durezza", "Massa", "Luce"]
MAP = {"Durezza": "Hard", "Massa": "Weight", "Luce": "Light"}
COMPONENTS = ["PC1", "PC2", "PC3"]


def training():
    return pd.read_csv(DATA / "stima.csv")


def new_rows():
    return pd.read_csv(DATA / "nuove.csv")


def expected(standardize):
    table = pd.read_csv(DATA / "atteso.csv")
    return table[table["standardizza"] == standardize].reset_index(drop=True)


def recipe(standardize=True, **extra):
    return {"Variables": list(VARIABLES), "Standardize": standardize, supp.ENABLE: True, supp.SHEET: "nuove",
            supp.COLUMNS: dict(MAP), supp.LABEL: "ID", supp.GRAPH: True, **extra}


def run(options, sheet=None, frame=None):
    return analyse(PCA, training() if frame is None else frame, options,
                   join_data=new_rows() if sheet is None else sheet)


class OracleTests(unittest.TestCase):
    def setUp(self):
        supp.clear_cache()

    def assert_close(self, got, want):
        got, want = np.asarray(got, dtype=float), np.asarray(want, dtype=float)
        np.testing.assert_array_equal(np.isnan(got), np.isnan(want))
        mask = ~np.isnan(want)
        np.testing.assert_allclose(got[mask], want[mask], rtol=1e-8, atol=1e-8)

    def test_scores_match_r_with_and_without_standardization(self):
        for standardize in (False, True):
            for graph in ({}, {GRAPH: SCORES, HORIZONTAL: 1, VERTICAL: 2}):
                with self.subTest(standardize=standardize, graph=bool(graph)):
                    table = run(recipe(standardize, **graph)).tables[supp.SCORES_SHEET]
                    truth = expected(standardize)
                    self.assertEqual(table["Source row"].tolist(), truth["riga"].tolist())
                    self.assertEqual(table["Label"].tolist(), truth["id"].tolist())
                    self.assert_close(table[COMPONENTS], truth[COMPONENTS])

    def test_mean_row_lands_on_the_origin_and_a_repeated_row_gets_its_scores(self):
        for standardize in (False, True):
            result = run(recipe(standardize))
            table = result.tables[supp.SCORES_SHEET]
            self.assertLess(np.max(np.abs(table.loc[1, COMPONENTS].to_numpy(dtype=float))), 1e-12)
            np.testing.assert_allclose(table.loc[2, COMPONENTS].to_numpy(dtype=float),
                                       result.tables["Scores"].iloc[0].to_numpy(dtype=float), atol=1e-12)

    def test_fewer_components_only_cut_the_columns(self):
        full = run(recipe()).tables[supp.SCORES_SHEET]
        for kept in (2, 1):
            options = recipe(**{pca_retention.SELECTION: pca_retention.FIXED, pca_retention.RETAINED: kept})
            table = run(options).tables[supp.SCORES_SHEET]
            names = COMPONENTS[:kept]
            self.assertEqual([name for name in table.columns if name.startswith("PC")], names)
            pd.testing.assert_frame_equal(table[names], full[names])
            self.assertEqual(table["Status"].tolist(), full["Status"].tolist())
            # One component with the scores graph still reports, and still draws PC1/PC2 of the fit.
            with_graph = run({**options, GRAPH: SCORES, HORIZONTAL: 1, VERTICAL: 2})
            self.assertEqual(list(with_graph.tables[supp.SCORES_SHEET].filter(like="PC").columns), names)
            self.assertIsNotNone(with_graph.figure)


class IdentityAndReasonTests(unittest.TestCase):
    def setUp(self):
        supp.clear_cache()

    def test_rows_keep_their_identity_labels_repeat_and_reasons_name_the_variable(self):
        table = run(recipe()).tables[supp.SCORES_SHEET]
        self.assertEqual(list(table.columns), ["Source row", "Row identity", "Label", *COMPONENTS, "Status"])
        self.assertEqual(table["Row identity"].tolist(), [f"base:{n}" for n in range(1, 7)])
        self.assertEqual(table["Label"].tolist().count("D"), 2)
        self.assertFalse(np.allclose(table.loc[4, COMPONENTS].to_numpy(float), table.loc[5, COMPONENTS].to_numpy(float)))
        self.assertEqual(table["Status"].tolist()[:5], [supp.PROJECTED] * 5)
        self.assertEqual(table.loc[6, "Status"], 'Missing value in "Massa" (column "Weight")')
        self.assertEqual(run(recipe()).tables[supp.MAPPING_SHEET]["Column"].tolist(), ["Hard", "Weight", "Light"])

    def test_excluded_text_and_blank_rows(self):
        sheet = new_rows()
        sheet[["Light", "Hard"]] = sheet[["Light", "Hard"]].astype(object)
        sheet.loc[1, "Light"] = "alto"
        sheet.loc[2, "Hard"] = "12,5"  # a decimal comma in a text cell is a number
        sheet.loc[3, "Hard"] = np.nan
        sheet = pd.concat([sheet, pd.DataFrame([[None] * sheet.shape[1]], columns=sheet.columns)], ignore_index=True)
        sheet.attrs["excluded_cells"] = {(3, "Hard")}
        table = run(recipe(), sheet).tables[supp.SCORES_SHEET]
        self.assertEqual(len(table), 6)  # the empty last row is skipped
        self.assertEqual(table.loc[2, "Status"], 'Not a number in "Luce" (column "Light"): "alto"')
        self.assertEqual(table.loc[3, "Status"], supp.PROJECTED)
        self.assertEqual(table.loc[4, "Status"], 'Excluded value in "Durezza" (column "Hard")')
        self.assertTrue(np.isnan(table.loc[2, COMPONENTS].to_numpy(float)).all())

    def test_column_order_is_free_and_the_label_is_optional(self):
        sheet = new_rows()[["Weight", "Nota", "ID", "Hard", "Light"]]
        options = recipe()
        del options[supp.LABEL]
        table = run(options, sheet).tables[supp.SCORES_SHEET]
        self.assertNotIn("Label", table)
        truth = expected(True)
        np.testing.assert_allclose(table[COMPONENTS].to_numpy(float)[:5], truth[COMPONENTS].to_numpy(float)[:5],
                                   rtol=1e-8, atol=1e-8)


class FitReuseTests(unittest.TestCase):
    def setUp(self):
        supp.clear_cache()

    def test_changing_the_supplementary_sheet_reuses_the_fit_and_keeps_the_eigenvalues(self):
        first = run(recipe())
        fits = supp.STATS["fits"]
        sheet = new_rows()
        sheet.loc[2, "Weight"] = 99.0  # Weight of E
        second = run(recipe(), sheet)
        self.assertEqual(supp.STATS["fits"], fits)
        for name in ("Explained variance", "Eigenvectors", "Scores"):
            pd.testing.assert_frame_equal(first.tables[name], second.tables[name])
        self.assertNotEqual(first.tables[supp.SCORES_SHEET].loc[3, "PC1"], second.tables[supp.SCORES_SHEET].loc[3, "PC1"])
        changed = training()
        changed.loc[0, "Massa"] = 12
        run(recipe(), frame=changed)
        self.assertEqual(supp.STATS["fits"], fits + 1)
        run(recipe(), frame=changed)
        self.assertEqual(supp.STATS["fits"], fits + 1)

    def test_the_option_off_leaves_the_historical_result(self):
        for extra in ({}, {GRAPH: SCORES, HORIZONTAL: 1, VERTICAL: 2}):
            plain = {"Variables": list(VARIABLES), "Standardize": True, **extra}
            off = {**recipe(**extra), supp.ENABLE: False, supp.SHEET: "gone", supp.COLUMNS: {"x": 1}}
            base = analyse(PCA, training(), plain)
            for options in (off, {k: v for k, v in off.items() if k != supp.COLUMNS}):
                other = analyse(PCA, training(), options)
                self.assertEqual(list(base.tables), list(other.tables))
                for name in base.tables:
                    pd.testing.assert_frame_equal(base.tables[name], other.tables[name])
                self.assertIsNone(other.figure.axes[0].get_legend())

    def test_the_cached_fit_is_a_copy(self):
        options = recipe(**{GRAPH: SCORES})
        first = run(options).tables["Scores"].copy()
        scores = run(options).tables["Scores"]
        scores.iloc[:, :] = 0
        pd.testing.assert_frame_equal(run(options).tables["Scores"], first)


class ErrorTests(unittest.TestCase):
    def field(self, options, sheet=None):
        with self.assertRaises(FieldError) as caught:
            run(options, sheet)
        return caught.exception.field, str(caught.exception)

    def test_map_problems_name_their_field(self):
        twice = recipe(**{supp.COLUMNS: {**MAP, "Luce": "Hard"}})
        self.assertEqual(self.field(twice)[0], supp.COLUMNS)
        self.assertIn('"Hard" is assigned to both "Durezza" and "Luce"', self.field(twice)[1])
        missing = recipe(**{supp.COLUMNS: {"Durezza": "Hard", "Massa": "Weight"}})
        self.assertEqual(self.field(missing), (supp.COLUMNS, supp.message("columns_missing", name="Luce")))
        unknown = recipe(**{supp.COLUMNS: {**MAP, "Other": "Nota"}})
        self.assertEqual(self.field(unknown)[0], supp.COLUMNS)
        absent = recipe(**{supp.COLUMNS: {**MAP, "Luce": "Lux"}})
        self.assertEqual(self.field(absent)[0], supp.COLUMNS)
        self.assertEqual(self.field(recipe(**{supp.LABEL: "Nome"}))[0], supp.LABEL)
        self.assertEqual(self.field(recipe(**{supp.SHEET: ""}))[0], supp.SHEET)
        gone = FieldError(supp.SHEET, supp.message("sheet_missing", name="nuove"))
        self.assertEqual(self.field(recipe(), gone)[0], supp.SHEET)
        self.assertEqual(self.field(recipe(**{supp.ENABLE: "yes"}))[0], supp.ENABLE)

    def test_dialog_problem_list(self):
        found = supp.problems(VARIABLES, {"Durezza": "Hard", "Massa": "Hard", "Luce": "Lux"}, ["Hard", "Light"])
        self.assertEqual(found, {"Durezza": "twice", "Massa": "twice", "Luce": "absent"})
        self.assertEqual(supp.problems(VARIABLES, {"Durezza": ""}, ["Hard"])["Massa"], "missing")


class GraphTests(unittest.TestCase):
    def setUp(self):
        supp.clear_cache()

    def scores(self, standardize=True, **extra):
        return run(recipe(standardize, **{GRAPH: SCORES, HORIZONTAL: 1, VERTICAL: 2, **extra}))

    @staticmethod
    def artist(figure, gid):
        return next(item for item in figure.axes[0].collections if item.get_gid() == gid)

    def test_supplementary_points_have_their_own_marker_and_legend_entry(self):
        result = self.scores()
        points = self.artist(result.figure, supp.SUPPLEMENTARY_GID)
        truth = expected(True)
        np.testing.assert_allclose(points.get_offsets(), truth[["PC1", "PC2"]].to_numpy(float)[:5], atol=1e-8)
        self.assertEqual([entry.key for entry in collect_legend_entries(result.figure)],
                         [f"gid:{supp.ACTIVE_GID}", f"gid:{supp.SUPPLEMENTARY_GID}"])
        hidden = run(recipe(**{GRAPH: SCORES, supp.GRAPH: False}))
        self.assertFalse(any(item.get_gid() == supp.SUPPLEMENTARY_GID for item in hidden.figure.axes[0].collections))
        self.assertIn(supp.SCORES_SHEET, hidden.tables)

    def test_groups_and_regions_ignore_the_supplementary_rows(self):
        frame = training().assign(Lotto=["a", "a", "a", "b", "b", "b"])
        overlay = {"Color groups by": "Lotto", "PCA overlay": "Data ellipse", "PCA overlay grouping": "All plotted points"}
        options = {"Variables": list(VARIABLES), "Standardize": True, GRAPH: SCORES, **overlay}
        base = analyse(PCA, frame, options)
        with_rows = analyse(PCA, frame, {**recipe(), **options}, join_data=new_rows())
        for name in base.tables:
            pd.testing.assert_frame_equal(base.tables[name], with_rows.tables[name])
        keys = [entry.key for entry in collect_legend_entries(with_rows.figure)]
        self.assertEqual(keys, ["group:str:a", "group:str:b", f"gid:{supp.SUPPLEMENTARY_GID}"])

    def test_labels_biplot_scree_and_the_historical_scatter(self):
        labelled = self.scores(**{LABEL: "ID", SHOW_LABELS: True})
        texts = [text.get_text() for text in labelled.figure.axes[0].texts]
        self.assertEqual(texts.count("D"), 2)
        biplot = self.scores(**{GRAPH: BIPLOT})
        coordinates = self.artist(biplot.figure, supp.SUPPLEMENTARY_GID).get_offsets()
        eigenvalues = biplot.tables["Explained variance"]["Eigenvalue"].to_numpy()
        root = np.sqrt(np.sqrt(eigenvalues[:2] * (len(training()) - 1)))
        np.testing.assert_allclose(coordinates, expected(True)[["PC1", "PC2"]].to_numpy(float)[:5] / root, atol=1e-8)
        scree = self.scores(**{GRAPH: SCREE})
        self.assertIn(supp.SCORES_SHEET, scree.tables)
        legacy = run(recipe())  # no graph keys: the PC1/PC2 scatter of the first versions
        self.artist(legacy.figure, supp.SUPPLEMENTARY_GID)
        self.assertEqual(len(legacy.figure.axes[0].get_legend().get_texts()), 2)

    def test_saved_directions_flip_the_projection_with_the_scores(self):
        plain = self.scores()
        vectors = plain.tables["Eigenvectors"]
        saved = {"PC1": {name: -float(vectors.loc[name, "PC1"]) for name in VARIABLES}}
        flipped = self.scores(**{"PCA saved component directions": saved})
        np.testing.assert_allclose(flipped.tables[supp.SCORES_SHEET]["PC1"].to_numpy(float)[:5],
                                   -plain.tables[supp.SCORES_SHEET]["PC1"].to_numpy(float)[:5], atol=1e-12)
        np.testing.assert_allclose(flipped.tables[supp.SCORES_SHEET].loc[2, COMPONENTS].to_numpy(float),
                                   flipped.tables["Scores"].iloc[0].to_numpy(float), atol=1e-12)


class LargeSheetTests(unittest.TestCase):
    def test_fifty_thousand_rows_one_fit(self):
        supp.clear_cache()
        generator = np.random.default_rng(7)
        sheet = pd.DataFrame({"ID": [f"N{i}" for i in range(50_000)],
                              "Hard": generator.normal(5, 2, 50_000), "Weight": generator.normal(14, 4, 50_000),
                              "Light": generator.normal(38, 8, 50_000)})
        fits = supp.STATS["fits"]
        tracemalloc.start()
        start = time.perf_counter()
        table = run(recipe(), sheet).tables[supp.SCORES_SHEET]
        elapsed = time.perf_counter() - start
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertEqual(len(table), 50_000)
        self.assertEqual(supp.STATS["fits"], fits + 1)
        self.assertLess(elapsed, 60)
        self.assertLess(peak, 512 * 2 ** 20)


if __name__ == "__main__":
    unittest.main()
