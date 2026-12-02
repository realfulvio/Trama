"""New observations assigned to an existing K-means fit: the package oracle, elementary formulas, identity, reasons,
reuse of the fit, limits and cancellation.

``tests/data/kmeans_new_observations`` holds the delivery fixture: ``stima.csv`` (four estimation rows), ``nuovi.csv``
(eight new rows, columns in another order and under other names, two rows with the same label) and ``atteso.csv``,
the independent Euclidean oracle of the package for the centers (-2, -100) and (2, 100) with no scaling, centering and
sample standardization. Clusters are compared through the aliases N and P, read from the stored centers.
"""
from pathlib import Path
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import kmeans_new_observations as new
from analisi.field_error import FieldError
from analisi.workbench import analyse

try:
    from sklearn.cluster import KMeans
except ImportError:  # scikit-learn is a test-only reference, not a dependency of Trama.
    KMeans = None

DATA = Path(__file__).parent / "data" / "kmeans_new_observations"
METHOD = "K-means clustering"
MAP = {"X": "misura_x", "Y": "misura_y"}
SCALES = {"nessuna": "Unscaled", "centrata": "Centered", "standardizzata": "Standardized"}


def training():
    return pd.read_csv(DATA / "stima.csv")


def new_rows():
    return pd.read_csv(DATA / "nuovi.csv")


def recipe(scale="Unscaled", **extra):
    return {"Variables": ["X", "Y"], "Clusters": 2, "Seed": 42, "Column scaling": scale, new.ENABLE: True,
            new.SHEET: "nuovi", new.COLUMNS: dict(MAP), new.LABEL: "id", **extra}


def run(options, sheet=None, frame=None, cancel=None):
    return analyse(METHOD, training() if frame is None else frame, options,
                   join_data=new_rows() if sheet is None else sheet, cancel=cancel)


def aliases(result):
    model = result.tables[new.MODEL_SHEET]
    return {j: "N" if model.loc[1, f"Cluster {j}"] < 0 else "P"
            for j in range(1, sum(name.startswith("Cluster ") for name in model.columns) + 1)}


class OracleTests(unittest.TestCase):
    def setUp(self):
        new.clear_cache()

    def test_three_euclidean_scalings_match_the_package_oracle(self):
        truth = pd.read_csv(DATA / "atteso.csv", keep_default_na=False)
        for scala, scale in SCALES.items():
            with self.subTest(scale=scale):
                result = run(recipe(scale))
                model = result.tables[new.MODEL_SHEET]
                centers = sorted(tuple(model[f"Cluster {j}"]) for j in (1, 2))
                np.testing.assert_allclose(centers, [(-2, -100), (2, 100)], rtol=0, atol=1e-12)
                alias = aliases(result)
                self.assertEqual(alias[1], "N")  # the stored order: atteso.csv uses --primo N
                table = result.tables[new.ASSIGNMENTS_SHEET]
                want = truth[truth["scala"] == scala].reset_index(drop=True)
                self.assertEqual(table["Source row"].tolist(), want["riga"].tolist())
                self.assertEqual(table["Label"].tolist(), want["id"].tolist())
                for index, row in want.iterrows():
                    got = table.iloc[index]
                    if row["stato"] == "mancante":
                        self.assertTrue(pd.isna(got["Cluster"]))
                        self.assertTrue(np.isnan(got["Distance"]))
                        continue
                    self.assertEqual(alias[got["Cluster"]], row["gruppo"])
                    self.assertEqual(alias[got["Second cluster"]], row["secondo"])
                    self.assertEqual(got["Status"], {"ok": new.ASSIGNED, "pari": new.TIE}[row["stato"]])
                    for mine, theirs in (("Distance", "distanza"), ("Second distance", "distanza2"),
                                         ("Margin", "margine")):
                        self.assertTrue(np.isclose(got[mine], float(row[theirs]), rtol=1e-10, atol=1e-10),
                                        (scale, index, mine, got[mine], row[theirs]))

    def test_extreme_rows_report_finite_distances_or_a_local_diagnosis(self):
        sheet = new_rows().iloc[:3].copy()
        sheet["misura_x"] = [3e200, 1.6e308, 2.]
        sheet["misura_y"] = [4e200, 1.6e308, 100.]
        result = run(recipe(**{new.DETAIL: True}), sheet)
        table = result.tables[new.ASSIGNMENTS_SHEET]
        self.assertAlmostEqual(table.loc[1, "Distance"] / 1e200, 5.)
        self.assertNotEqual(table.loc[1, "Cluster"], table.loc[1, "Second cluster"])
        self.assertTrue(pd.isna(table.loc[2, "Cluster"]))
        self.assertTrue(pd.isna(table.loc[2, "Distance"]))
        self.assertTrue(pd.isna(result.tables[new.DISTANCES_SHEET].loc[2, "Distance to cluster 1"]))
        self.assertEqual(table.loc[3, "Distance"], 0.)

    def test_scale_row_changes_cluster_with_standardization_and_duplicates_stay_two_rows(self):
        plain = run(recipe("Unscaled")).tables[new.ASSIGNMENTS_SHEET]
        scaled = run(recipe("Standardized")).tables[new.ASSIGNMENTS_SHEET]
        self.assertNotEqual(plain.loc[3, "Cluster"], scaled.loc[3, "Cluster"])
        duplicates = plain[plain["Label"] == "dup"]
        self.assertEqual(len(duplicates), 2)
        self.assertEqual(duplicates["Row identity"].nunique(), 2)
        self.assertNotEqual(duplicates["Cluster"].iloc[0], duplicates["Cluster"].iloc[1])

    @unittest.skipIf(KMeans is None, "scikit-learn is not installed")
    def test_scikit_learn_reference_for_the_euclidean_case(self):
        frame, sheet = training(), new_rows().dropna()
        for scale in SCALES.values():
            with self.subTest(scale=scale):
                values = frame[["X", "Y"]].to_numpy(float)
                points = sheet[["misura_x", "misura_y"]].to_numpy(float)
                if scale != "Unscaled":
                    mean = values.mean(axis=0)
                    sd = values.std(axis=0, ddof=1) if scale == "Standardized" else 1
                    values, points = (values - mean) / sd, (points - mean) / sd
                model = KMeans(n_clusters=2, n_init=10, random_state=0).fit(values)
                result = run(recipe(scale))
                table = result.tables[new.ASSIGNMENTS_SHEET].dropna(subset=["Cluster"])
                mine = np.sort(result.tables["Centers (fitting scale)"].to_numpy(float), axis=0)
                np.testing.assert_allclose(mine, np.sort(model.cluster_centers_, axis=0), atol=1e-12)
                # sklearn numbers its clusters its own way: compare the centers each row was sent to.
                stored = result.tables["Centers (fitting scale)"].to_numpy(float)
                got = stored[table["Cluster"].to_numpy(int) - 1]
                tied = (table["Status"] == new.TIE).to_numpy()
                want = model.cluster_centers_[model.predict(points)]
                np.testing.assert_allclose(got[~tied], want[~tied], atol=1e-12)
                # sklearn expands |x - c|^2 = |x|^2 - 2 x.c + |c|^2, which loses digits near zero: Trama's direct
                # difference gives 1e-16 where sklearn gives 1.5e-8, hence the absolute tolerance.
                np.testing.assert_allclose(np.sort(model.transform(points), axis=1)[:, 0], table["Distance"],
                                           rtol=1e-12, atol=1e-7)


class FormulaTests(unittest.TestCase):
    """Manhattan, cosine and Pearson distances against their elementary definitions."""

    def setUp(self):
        new.clear_cache()
        rng = np.random.default_rng(7)
        self.frame = pd.DataFrame(rng.normal(size=(40, 3)) + [0, 5, 10], columns=["a", "b", "c"])
        self.sheet = pd.DataFrame(rng.normal(size=(12, 3)) * 2 + [0, 5, 10], columns=["c", "a", "b"])

    def options(self, distance, scale, **extra):
        return {"Variables": ["a", "b", "c"], "Clusters": 3, "Seed": 11, "Column scaling": scale,
                "K-means distance": distance, new.ENABLE: True, new.SHEET: "s",
                new.COLUMNS: {"a": "a", "b": "b", "c": "c"}, new.DETAIL: True, **extra}

    def test_each_distance_and_scaling_follows_the_definition(self):
        definitions = {
            "Euclidean": lambda u, v: np.sqrt(np.sum((u - v) ** 2)),
            "Manhattan": lambda u, v: np.sum(np.abs(u - v)),
            "Cosine": lambda u, v: 1 - u @ v / np.linalg.norm(u) / np.linalg.norm(v),
            "Pearson correlation": lambda u, v: 1 - np.corrcoef(u, v)[0, 1],
        }
        for distance, formula in definitions.items():
            for scale in SCALES.values():
                with self.subTest(distance=distance, scale=scale):
                    result = analyse(METHOD, self.frame, self.options(distance, scale), join_data=self.sheet)
                    values = self.frame.to_numpy(float)
                    shift = values.mean(axis=0) if scale != "Unscaled" else 0
                    divisor = values.std(axis=0, ddof=1) if scale == "Standardized" else 1
                    points = (self.sheet[["a", "b", "c"]].to_numpy(float) - shift) / divisor
                    centers = result.tables["Centers (fitting scale)"].to_numpy(float)
                    want = np.array([[formula(point, center) for center in centers] for point in points])
                    detail = result.tables[new.DISTANCES_SHEET][[f"Distance to cluster {j}" for j in (1, 2, 3)]]
                    np.testing.assert_allclose(detail.to_numpy(float), want, rtol=1e-12, atol=1e-12)
                    table = result.tables[new.ASSIGNMENTS_SHEET]
                    self.assertEqual(table["Cluster"].tolist(), (want.argmin(axis=1) + 1).tolist())
                    np.testing.assert_allclose(table["Distance"], want.min(axis=1), rtol=1e-12, atol=1e-12)
                    ordered = np.sort(want, axis=1)
                    np.testing.assert_allclose(table["Second distance"], ordered[:, 1], rtol=1e-12, atol=1e-12)
                    np.testing.assert_allclose(table["Margin"], ordered[:, 1] - ordered[:, 0], atol=1e-12)
                    model = result.tables[new.MODEL_SHEET]
                    np.testing.assert_allclose(model[[f"Cluster {j}" for j in (1, 2, 3)]].to_numpy(float).T,
                                               centers * divisor + shift, rtol=1e-12, atol=1e-12)

    def test_estimation_rows_projected_again_keep_their_cluster_and_reported_distance(self):
        for distance in ("Euclidean", "Manhattan", "Cosine", "Pearson correlation"):
            with self.subTest(distance=distance):
                options = self.options(distance, "Standardized", **{"Report assigned distances": True})
                result = analyse(METHOD, self.frame, options, join_data=self.frame)
                table = result.tables[new.ASSIGNMENTS_SHEET]
                self.assertEqual(table["Cluster"].tolist(), result.tables["Assignments"]["Cluster"].tolist())
                np.testing.assert_allclose(table["Distance"], result.tables["Assigned distances"]["Distance (k=3)"],
                                           rtol=1e-12, atol=1e-12)
                self.assertEqual(result.tables[new.RULE_SHEET].loc["Estimation rows not at their nearest center",
                                                                   "Value"], 0)

    def test_zero_vector_and_constant_row_are_diagnosed_locally(self):
        sheet = pd.DataFrame({"a": [0.0, 2, 1], "b": [0.0, 2, 2], "c": [0.0, 2, 3]})
        cosine = analyse(METHOD, self.frame, self.options("Cosine", "Unscaled"), join_data=sheet)
        status = cosine.tables[new.ASSIGNMENTS_SHEET]["Status"].tolist()
        self.assertEqual(status[0], "Zero vector: no direction for the cosine distance")
        self.assertEqual(status[1:], [new.ASSIGNED] * 2)
        pearson = analyse(METHOD, self.frame, self.options("Pearson correlation", "Unscaled"), join_data=sheet)
        status = pearson.tables[new.ASSIGNMENTS_SHEET]["Status"].tolist()
        self.assertEqual(status[:2], ["Constant row: no Pearson correlation"] * 2)
        self.assertEqual(status[2], new.ASSIGNED)
        self.assertTrue(np.isnan(pearson.tables[new.DISTANCES_SHEET].iloc[0, 2:]).all())


class IdentityAndReasonTests(unittest.TestCase):
    def setUp(self):
        new.clear_cache()

    def test_columns_identity_and_missing_reason(self):
        table = run(recipe()).tables[new.ASSIGNMENTS_SHEET]
        self.assertEqual(list(table.columns), ["Source row", "Row identity", "Label", "Cluster", "Distance",
                                               "Second cluster", "Second distance", "Margin", "Status"])
        self.assertEqual(table["Row identity"].tolist(), [f"base:{n}" for n in range(1, 9)])
        self.assertEqual(table.loc[5, "Status"], 'Missing value in "X" (column "misura_x")')
        self.assertTrue(pd.isna(table.loc[5, "Second cluster"]))
        self.assertEqual(run(recipe()).tables[new.MODEL_SHEET]["Column"].tolist(), ["misura_x", "misura_y"])

    def test_excluded_text_and_blank_rows(self):
        sheet = new_rows().astype({"misura_x": object})
        sheet.loc[0, "misura_x"] = "alto"
        sheet.loc[1, "misura_x"] = "2,0"  # a decimal comma in a text cell is a number
        sheet.loc[2, "misura_y"] = np.nan
        sheet = pd.concat([sheet, pd.DataFrame([[None] * 3], columns=sheet.columns)], ignore_index=True)
        sheet.attrs["excluded_cells"] = {(2, "misura_y")}
        table = run(recipe(), sheet).tables[new.ASSIGNMENTS_SHEET]
        self.assertEqual(len(table), 8)  # the empty last row is skipped
        self.assertEqual(table.loc[1, "Status"], 'Not a number in "X" (column "misura_x"): "alto"')
        self.assertEqual(table.loc[2, "Status"], new.ASSIGNED)
        self.assertEqual(table.loc[3, "Status"], 'Excluded value in "Y" (column "misura_y")')

    def test_one_cluster_leaves_second_and_margin_empty(self):
        table = run(recipe(Clusters=1)).tables[new.ASSIGNMENTS_SHEET]
        good = table["Status"] == new.ASSIGNED
        self.assertTrue(good.sum() == 7)
        self.assertEqual(set(table.loc[good, "Cluster"]), {1})
        self.assertTrue(table["Second cluster"].isna().all())
        self.assertTrue(table[["Second distance", "Margin"]].isna().all().all())
        np.testing.assert_allclose(table.loc[1, "Distance"], np.hypot(2, 100))

    def test_zero_distance_rows(self):
        sheet = pd.DataFrame({"id": ["a", "b"], "misura_x": [-2.0, 2.0], "misura_y": [-100.0, 100.0]})
        for scale in SCALES.values():
            table = run(recipe(scale), sheet).tables[new.ASSIGNMENTS_SHEET]
            np.testing.assert_allclose(table["Distance"], [0, 0], atol=1e-15)

    def test_center_order_decides_ties_and_seed_changes_nothing_else(self):
        hartigan = {"K-means algorithm": "Hartigan–Wong", "Initial worksheet rows": "1,3"}
        first = run(recipe(**hartigan))
        swapped = run(recipe(**{**hartigan, "Initial worksheet rows": "3,1"}))
        self.assertEqual(aliases(first), {1: "N", 2: "P"})
        self.assertEqual(aliases(swapped), {1: "P", 2: "N"})
        a, b = first.tables[new.ASSIGNMENTS_SHEET], swapped.tables[new.ASSIGNMENTS_SHEET]
        self.assertEqual(a.loc[4, "Status"], new.TIE)
        self.assertEqual((aliases(first)[a.loc[4, "Cluster"]], aliases(swapped)[b.loc[4, "Cluster"]]), ("N", "P"))
        good = a["Status"] == new.ASSIGNED
        self.assertEqual([aliases(first)[c] for c in a.loc[good, "Cluster"]],
                         [aliases(swapped)[c] for c in b.loc[good, "Cluster"]])
        rule = first.tables[new.RULE_SHEET]["Value"]
        self.assertIn("Hartigan–Wong", rule.index)
        self.assertEqual(rule["Rows tied"], 1)
        other_seed = run(recipe(Seed=7)).tables[new.ASSIGNMENTS_SHEET]
        pd.testing.assert_series_equal(other_seed["Distance"], run(recipe()).tables[new.ASSIGNMENTS_SHEET]["Distance"])

    def test_rule_table_declares_the_rule_and_no_probability(self):
        rule = run(recipe()).tables[new.RULE_SHEET]["Value"]
        self.assertEqual(rule["Assignment rule"], "Nearest final center in the selected distance")
        self.assertEqual(rule["Distance"], "Euclidean (not squared)")
        self.assertEqual(rule["Probabilities"], "None: a distance is not a probability")
        self.assertNotIn("Hartigan–Wong", rule.index)


class RecipeTests(unittest.TestCase):
    def setUp(self):
        new.clear_cache()

    def test_option_off_keeps_the_historical_tables(self):
        base = {"Variables": ["X", "Y"], "Clusters": 2, "Seed": 42, "Column scaling": "Standardized",
                "Report assigned distances": True, "Report cluster details": True}
        historical = analyse(METHOD, training(), base)
        fits = new.STATS["fits"]
        for options in (base, {**base, new.ENABLE: False, new.SHEET: "nuovi"}):
            result = analyse(METHOD, training(), options)
            self.assertEqual(list(result.tables), list(historical.tables))
            for title, table in historical.tables.items():
                pd.testing.assert_frame_equal(result.tables[title], table)
        self.assertEqual(new.STATS["fits"], fits)  # the cache is used only with the option on

    def test_settings_errors_name_the_field(self):
        cases = [({new.SHEET: ""}, new.SHEET), ({new.COLUMNS: "X"}, new.COLUMNS),
                 ({new.COLUMNS: {"X": "misura_x"}}, new.COLUMNS),
                 ({new.COLUMNS: {"X": "misura_x", "Y": "misura_x"}}, new.COLUMNS),
                 ({new.COLUMNS: {**MAP, "Z": "a"}}, new.COLUMNS), ({new.DETAIL: "yes"}, new.DETAIL)]
        for change, field in cases:
            with self.subTest(change=change):
                with self.assertRaises(FieldError) as caught:
                    new.settings(recipe(**change))
                self.assertEqual(caught.exception.field, field)
        self.assertIsNone(new.settings({**recipe(), new.ENABLE: False, new.COLUMNS: "stale"}))

    def test_missing_sheet_and_absent_column_fail_on_their_field(self):
        with self.assertRaises(FieldError) as caught:
            analyse(METHOD, training(), recipe())  # enabled, no worksheet handed over
        self.assertEqual(caught.exception.field, new.SHEET)
        with self.assertRaises(FieldError) as caught:
            run(recipe(), new_rows().rename(columns={"misura_y": "y"}))
        self.assertEqual(caught.exception.field, new.COLUMNS)
        with self.assertRaises(FieldError) as caught:
            run(recipe(), FieldError(new.SHEET, new.message("sheet_missing", name="nuovi")))
        self.assertEqual(caught.exception.field, new.SHEET)


class ReuseLimitAndCancelTests(unittest.TestCase):
    def setUp(self):
        new.clear_cache()

    def test_new_sheet_changes_reuse_the_fit_and_training_changes_refit_once(self):
        start = new.STATS["fits"]
        first = run(recipe("Standardized"))
        self.assertEqual(new.STATS["fits"], start + 1)
        edited = new_rows()
        edited.loc[2, "misura_x"] = -3
        second = run(recipe("Standardized"), edited)
        self.assertEqual(new.STATS["fits"], start + 1)
        self.assertNotEqual(first.tables[new.ASSIGNMENTS_SHEET].loc[3, "Cluster"],
                            second.tables[new.ASSIGNMENTS_SHEET].loc[3, "Cluster"])
        frame = training()
        frame.loc[0, "X"] = -4
        run(recipe("Standardized"), frame=frame)
        self.assertEqual(new.STATS["fits"], start + 2)
        run(recipe("Standardized", Seed=43))
        self.assertEqual(new.STATS["fits"], start + 3)

    def test_cached_fit_cannot_be_changed_by_a_caller(self):
        first = run(recipe())
        first.tables["Centers (fitting scale)"].iloc[0, 0] = 99
        again = run(recipe())
        self.assertNotEqual(again.tables["Centers (fitting scale)"].iloc[0, 0], 99)

    def test_detail_limit_is_checked_before_allocation(self):
        with mock.patch.object(new, "DETAIL_LIMIT", 10), mock.patch.object(new, "distances") as distances:
            with self.assertRaises(FieldError) as caught:
                run(recipe(**{new.DETAIL: True}))
        self.assertEqual(caught.exception.field, new.DETAIL)
        self.assertIn("16 cells", str(caught.exception))  # 8 rows x 2 clusters
        distances.assert_not_called()  # refused before any distance or the table is allocated
        self.assertIn(new.DISTANCES_SHEET, run(recipe(**{new.DETAIL: True})).tables)
        self.assertNotIn(new.DISTANCES_SHEET, run(recipe()).tables)

    def test_cancel_returns_no_partial_result(self):
        from analisi.analysis_chain import ChainCancelled
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            run(recipe(), cancel=cancel)


if __name__ == "__main__":
    unittest.main()
