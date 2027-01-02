"""Linear discriminant analysis engine: the delivered cases and MASS, axes and their orientation, invariances, folds,
refusals, rows and reasons, the second worksheet, what fits again, cancellation, labels and the linked graph."""
import io
import json
import math
from pathlib import Path
import re
import sys
import threading
import unittest
from unittest import mock
import warnings

import numpy as np
import pandas as pd

from analisi import lda as engine
from analisi import lda_labels as labels
from analisi import lda_plot as plot
from analisi.analysis_chain import ChainCancelled
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.workbench import GROUPS, METHODS, analyse

sys.path.insert(0, str(Path(__file__).parent))
import lda_adapter as adapter  # noqa: E402

DATA = adapter.DATA
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
RULES = {"Empirical": "empiriche", "Uniform": "uniformi"}


def reference(name):
    """{(study, priors, quantity): matrix} of a file written by one of the R scripts."""
    found = {}
    for line in (DATA / name).read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        keys = parts[:3] if name.startswith("assi") else parts[:2]
        if parts[0] != "prior_tipo":
            found.setdefault(tuple(keys), []).append([float(value) for value in parts[len(keys) + 1:]])
    return {key: np.array(rows) for key, rows in found.items()}


def summary(result):
    table = result.tables[engine.SUMMARY]
    return dict(zip(table["Item"], table["Value"]))


def probabilities(result, title=engine.APPARENT):
    table = result.tables[title]
    columns = [name for name in table.columns if name.startswith("P(")]
    return table.loc[table["Status"].isin([engine.USED, engine.CLASSIFIED]), columns].to_numpy(dtype=float)


def scores(result, kind=engine.TRAINING):
    table = result.tables[engine.SCORES]
    return table.loc[table["Set"] == kind, [name for name in table.columns if name.startswith("LD")]].to_numpy(float)


def options(target="G", predictors=("A", "B"), **extra):
    return {engine.CLASS: target, engine.PREDICTORS: list(predictors), **extra}


def groups(rows=60, classes=3, predictors=4, seed=5):
    rng = np.random.default_rng(seed)
    codes = np.arange(rows) % classes
    x = rng.normal(size=(rows, predictors)) + rng.normal(size=(classes, predictors))[codes] * 1.5
    frame = pd.DataFrame(x, columns=list("ABCDEFGH"[:predictors]))
    frame["G"] = np.array(["z", "a", "m", "b"])[codes]
    frame["F"] = np.arange(rows) // classes % 4 + 1
    return frame


class LinearDiscriminantTests(unittest.TestCase):
    def setUp(self):
        language = active_language()
        self.addCleanup(set_language, language)
        set_language("en")
        engine.clear_cache()

    def close(self, expected, actual, path="$"):
        """The rule of the delivered verifier: same shape, numbers within 1e-9, the rest exact."""
        if isinstance(expected, dict):
            self.assertEqual(set(expected), set(actual), path)
            for key in expected:
                self.close(expected[key], actual[key], f"{path}.{key}")
        elif isinstance(expected, list):
            self.assertEqual(len(expected), len(actual), path)
            for index, value in enumerate(expected):
                self.close(value, actual[index], f"{path}[{index}]")
        elif isinstance(expected, float):
            self.assertTrue(math.isclose(expected, actual, rel_tol=0, abs_tol=1e-9), f"{path}: {expected} {actual}")
        else:
            self.assertEqual(expected, actual, path)

    def refused(self, frame, recipe, field, text, **extra):
        with self.assertRaises(FieldError) as caught:
            engine.linear_discriminant(frame, recipe, **extra)
        self.assertEqual(caught.exception.field, field, str(caught.exception))
        self.assertIn(text, str(caught.exception))
        return str(caught.exception)

    # -- numbers -----------------------------------------------------------------------------------------------------
    def test_the_delivered_cases_match_the_reference(self):
        found = adapter.run()
        self.close(EXPECTED, found)
        matrix = found["empiriche"]["fuori_fold"]
        self.assertEqual([matrix["matrice"][index][index] for index in range(3)], [5, 7, 3])
        self.assertEqual(matrix["accuratezza"], 15 / 21)

    def test_the_324_values_of_mass_match(self):
        document, expected, compared = adapter.run(), reference("confronto-R.tsv"), 0
        for (rule, quantity), values in expected.items():
            found = document[rule][quantity]
            if quantity in ("stima", "cv", "esterne"):
                found = [row[2:] for row in found if row[2] is not None]
            found = np.atleast_2d(np.array(found, dtype=float))
            np.testing.assert_allclose(found, values, rtol=0, atol=1e-9, err_msg=f"{rule} {quantity}")
            compared += values.size
        self.assertEqual(compared, 324)

    def test_axes_scores_and_folds_of_other_data_match_mass_up_to_the_sign(self):
        expected = reference("assi-R.tsv")
        data, new = adapter.frames()
        two = data[data["Classe"] != "Alfa"].copy()
        two.attrs["excluded_cells"] = {(list(two.index).index(23), "X")}
        synthetic = adapter.read("sintetico")
        studies = {"stima": (data, adapter.recipe(), new), "due": (two.reset_index(drop=True), adapter.recipe(fold=None),
                                                                 new),
                   "sintetico": (synthetic, options("Gruppo", ["A", "B", "C", "D"],
                                                    **{engine.VALIDATE: True, engine.FOLD: "Parte"}), None)}
        for name, (frame, recipe, sheet) in studies.items():
            for rule in RULES:
                with self.subTest(study=name, priors=rule):
                    result = engine.linear_discriminant(frame, {**recipe, engine.PRIORS: rule}, join_data=sheet)
                    share = expected[name, rule, "share"][0]
                    np.testing.assert_allclose(result.tables[engine.AXES]["Share"], share, atol=1e-9)
                    raw = result.tables[engine.COEFFICIENTS][[f"LD{i + 1}" for i in range(len(share))]].to_numpy()
                    scaling = expected[name, rule, "scaling"]
                    sign = np.sign((raw * scaling).sum(axis=0))
                    np.testing.assert_allclose(raw * sign, scaling, rtol=1e-8, atol=1e-10)
                    np.testing.assert_allclose(scores(result) * sign, expected[name, rule, "training"], atol=1e-8)
                    np.testing.assert_allclose(probabilities(result), expected[name, rule, "posterior"], atol=1e-9)
                    if sheet is not None:
                        np.testing.assert_allclose(scores(result, engine.NEW) * sign, expected[name, rule, "new"],
                                                   atol=1e-8)
                    if name == "sintetico":
                        np.testing.assert_allclose(probabilities(result, engine.CROSS), expected[name, rule, "folds"],
                                                   atol=1e-9)

    def test_every_row_of_probabilities_adds_up_to_one_even_far_away(self):
        frame = groups()
        far = pd.DataFrame({"A": [1e5, -1e8, 1e300, 0.0], "B": [0.0, 1e8, 1.0, 0.0], "C": 0.0, "D": 0.0})
        recipe = options(predictors="ABCD", **{engine.SHEET: "n", engine.COLUMNS: {name: name for name in "ABCD"}})
        result = engine.linear_discriminant(frame, recipe, join_data=far)
        for title in (engine.APPARENT, engine.EXTERNAL):
            np.testing.assert_allclose(probabilities(result, title).sum(axis=1), 1.0, rtol=1e-14)
        self.assertEqual(result.tables[engine.EXTERNAL]["Status"].tolist(), [engine.CLASSIFIED] * 4)
        beyond = far.assign(A=1.7e308, B=-1.7e308, C=1.7e308)
        small = groups()
        small["A"] *= 1e-3
        row = engine.linear_discriminant(small, recipe, join_data=beyond).tables[engine.EXTERNAL].iloc[0]
        self.assertEqual((row["Status"], row["Reason"]), (engine.INVALID, "The values are too large to be classified"))

    def test_a_tie_goes_to_the_class_listed_first(self):
        frame = pd.DataFrame({"G": ["z", "z", "z", "z", "a", "a", "a", "a"], "A": [-2.0, -4, -3, -3, 2, 4, 3, 3],
                              "B": [1.0, 1, 0, 2, 1, 1, 0, 2]})
        middle = pd.DataFrame({"A": [0.0, 0.0, 1e-3], "B": [1.0, 77.0, 1.0]})
        recipe = options(**{engine.SHEET: "n", engine.COLUMNS: {"A": "A", "B": "B"}})
        result = engine.linear_discriminant(frame, recipe, join_data=middle)
        self.assertEqual(result.tables[engine.EXTERNAL]["Predicted class"].tolist(), ["z", "z", "a"])
        np.testing.assert_allclose(probabilities(result, engine.EXTERNAL)[:2], 0.5, rtol=1e-12)
        turned = engine.linear_discriminant(frame.iloc[::-1].reset_index(drop=True), recipe, join_data=middle)
        self.assertEqual(turned.tables[engine.EXTERNAL]["Predicted class"].tolist(), ["a", "a", "a"])

    def test_two_classes_have_one_axis(self):
        frame = groups(classes=2)
        result = engine.linear_discriminant(frame, options(predictors="ABC"))
        self.assertEqual(result.tables[engine.AXES]["Axis"].tolist(), ["LD1"])
        self.assertNotIn("LD2", result.tables[engine.SCORES].columns)

    def test_the_axes_are_orthonormal_within_the_classes_and_centred_on_the_weighted_means(self):
        frame = groups(rows=61, classes=4)
        for rule in RULES:
            result = engine.linear_discriminant(frame, options(predictors="ABCD", **{engine.PRIORS: rule}))
            z, observed = scores(result), result.tables[engine.SCORES]["Observed class"].to_numpy()
            classes = result.tables[engine.CLASSES]
            means = np.array([z[observed == label].mean(axis=0) for label in classes["Class"]])
            within = sum((z[observed == label] - mean).T @ (z[observed == label] - mean)
                         for label, mean in zip(classes["Class"], means)) / (61 - 4)
            np.testing.assert_allclose(within, np.eye(3), atol=1e-12)
            np.testing.assert_allclose(classes["Prior"].to_numpy() @ means, 0, atol=1e-12)
            between = (means * classes["Prior"].to_numpy()[:, None]).T @ means
            np.testing.assert_allclose(between, np.diag(result.tables[engine.AXES]["Between / within variance"]),
                                       atol=1e-12)
            standardized = result.tables[engine.COEFFICIENTS].filter(like="Standardized").to_numpy()
            largest = standardized[np.abs(standardized).argmax(axis=0), range(3)]
            self.assertTrue((largest > 0).all())

    def test_repeated_roots_give_the_same_plane(self):
        """Class means at the vertices of an equilateral triangle: the two axes are a basis of the plane, no more."""
        corners = np.array([[0.0, 2.0], [-math.sqrt(3), -1.0], [math.sqrt(3), -1.0]])
        around = np.array([[1.0, 0], [-1, 0], [0, 1], [0, -1]])
        x = np.vstack([corner + around for corner in corners])
        frame = pd.DataFrame({"A": x[:, 0], "B": x[:, 1], "G": np.repeat(["z", "a", "m"], 4)})
        result = engine.linear_discriminant(frame, options())
        roots = result.tables[engine.AXES]["Between / within variance"].to_numpy()
        self.assertAlmostEqual(roots[0], roots[1], places=12)
        distances = lambda z: np.linalg.norm(z[:, None] - z[None], axis=2)  # noqa: E731
        np.testing.assert_allclose(distances(scores(result)), distances(x) / math.sqrt(4 * 0.5 * 3 / 9), rtol=1e-12)

    def test_the_order_of_columns_and_rows_changes_nothing_but_the_order(self):
        frame = groups()
        base = engine.linear_discriminant(frame, options(predictors="ABCD", **{engine.VALIDATE: True, engine.FOLD: "F"}))
        turned = engine.linear_discriminant(frame, options(predictors="DBAC", **{engine.VALIDATE: True,
                                                                                 engine.FOLD: "F"}))
        for title in (engine.APPARENT, engine.CROSS):
            np.testing.assert_allclose(probabilities(base, title), probabilities(turned, title), atol=1e-12)
        np.testing.assert_allclose(scores(base), scores(turned), atol=1e-11)
        self.assertEqual(turned.tables[engine.MEANS]["Predictor"].tolist(), list("DBAC"))
        mixed = frame.sample(frac=1, random_state=2)
        shuffled = engine.linear_discriminant(mixed.reset_index(drop=True), options(predictors="ABCD"))
        names = [engine.probability_column(label) for label in base.tables[engine.CLASSES]["Class"]]
        np.testing.assert_allclose(shuffled.tables[engine.APPARENT][names].to_numpy(),
                                   base.tables[engine.APPARENT][names].to_numpy()[mixed.index], atol=1e-12)

    def test_large_shifts_and_units_do_not_change_the_probabilities(self):
        data, new = adapter.frames()
        base = engine.linear_discriminant(data, adapter.recipe(), join_data=new)
        shift = {"X": 1e9, "Y": -3e11, "Z": 7e10}
        moved, there = data.copy(), new.copy()
        for name, value in shift.items():
            moved[name], there["Alt" + name] = moved[name] + value, there["Alt" + name] + value
        result = engine.linear_discriminant(moved, adapter.recipe(), join_data=there)
        for title in (engine.APPARENT, engine.CROSS):  # whole numbers: the shift is exact
            np.testing.assert_allclose(probabilities(result, title), probabilities(base, title), atol=1e-9)
        np.testing.assert_allclose(probabilities(result, engine.EXTERNAL), probabilities(base, engine.EXTERNAL),
                                   atol=1e-3)  # E04 has decimals: 4.6 near 3e11 is rounded to 6e-5
        np.testing.assert_allclose(result.tables[engine.COVARIANCE].iloc[:, 1:].to_numpy(float),
                                   base.tables[engine.COVARIANCE].iloc[:, 1:].to_numpy(float), rtol=1e-12, atol=1e-12)
        units = data.assign(X=data["X"] * 1e-140, Y=data["Y"] * 1e140)
        scaled = engine.linear_discriminant(units, adapter.recipe(sheet=None))
        np.testing.assert_allclose(probabilities(scaled, engine.CROSS), probabilities(base, engine.CROSS), atol=1e-12)

    def test_blocks_do_not_change_the_result(self):
        frame = groups(rows=200)
        whole = engine.linear_discriminant(frame, options(predictors="ABCD"))
        engine.clear_cache()
        with mock.patch.object(engine, "BLOCK_ROWS", 17):
            split = engine.linear_discriminant(frame, options(predictors="ABCD"))
        np.testing.assert_allclose(probabilities(split), probabilities(whole), atol=1e-13)
        np.testing.assert_allclose(scores(split), scores(whole), atol=1e-12)

    def test_coinciding_means_have_no_axis_and_leave_the_priors(self):
        x = np.array([[1.0, 0], [-1, 0], [0, 1], [0, -1]])
        frame = pd.DataFrame(np.vstack([x, x, x]), columns=["A", "B"]).assign(G=["z"] * 4 + ["a"] * 8)
        result = engine.linear_discriminant(frame, options())
        self.assertEqual(summary(result)["Discriminant axes"], 0)
        np.testing.assert_allclose(probabilities(result), [[1 / 3, 2 / 3]] * 12, rtol=1e-12)
        self.assertIn("coincide", " ".join(result.tables[engine.NOTES]["Note"]))
        with self.assertRaises(FieldError):
            plot.graph(plot.METHOD, result.tables[engine.SCORES])

    # -- classes and rows --------------------------------------------------------------------------------------------
    def test_labels_are_literal_and_keep_the_order_of_first_appearance_among_the_used_rows(self):
        frame = groups(rows=40, classes=4)
        names = {"z": " B $x$ ", "a": "Used", "m": "_a", "b": "B $x$"}
        frame["G"] = frame["G"].map(names)
        frame.loc[0, "A"] = np.nan  # the first row, of the first class, is not used
        result = engine.linear_discriminant(frame, options())
        self.assertEqual(result.tables[engine.CLASSES]["Class"].tolist(), ["Used", "_a", "B $x$", " B $x$ "])
        self.assertIn("P( B $x$ )", result.tables[engine.APPARENT].columns)
        figure = plot.graph(plot.METHOD, result.tables[engine.SCORES]).figure
        figure.canvas.draw()
        self.assertEqual([text.get_text() for text in figure.legends[0].get_texts()], ["Used", "_a", "B $x$", " B $x$ "])

    def test_numbers_and_flags_are_classes_too(self):
        frame = groups(classes=2)
        for values, expected in (([3, 1], ["3", "1"]), ([0.5, 2.0], ["0.5", "2"]), ([True, False], ["True", "False"])):
            with self.subTest(values=values):
                coded = frame.assign(G=np.where(frame["G"] == "z", values[0], values[1]))
                self.assertEqual(engine.linear_discriminant(coded, options()).tables[engine.CLASSES]["Class"].tolist(),
                                 expected)
        mixed = frame.assign(G=[{"z": 1, "a": "1"}[value] for value in frame["G"]])
        self.refused(mixed, options(), engine.CLASS, "same label 1")

    def test_classes_lost_after_the_exclusions_are_told(self):
        frame = groups(classes=3)
        frame.attrs["excluded_cells"] = {(int(row), "B") for row in np.flatnonzero(frame["G"] == "a")}
        result = engine.linear_discriminant(frame, options())
        self.assertEqual(summary(result)["Classes without usable rows"], "a")
        self.assertIn("not part of the model: a.", " ".join(result.tables[engine.NOTES]["Note"]))
        frame.attrs["excluded_cells"] |= {(int(row), "B") for row in np.flatnonzero(frame["G"] == "m")}
        self.refused(frame, options(), engine.CLASS, "no usable rows (a, m)")
        frame.attrs["excluded_cells"] = {(int(row), "B") for row in np.flatnonzero(frame["G"] == "a")[1:]}
        self.refused(frame, options(), engine.CLASS, "class a has too few usable rows: 1")

    def test_discarded_rows_keep_their_place_and_reason(self):
        data, _ = adapter.frames()
        data = data.astype({"X": object})
        data.loc[1, "X"], data.loc[2, "X"], data.loc[4, "X"] = "n.d.", float("inf"), "5,0"
        result = engine.linear_discriminant(data, adapter.recipe(sheet=None))
        self.assertEqual(adapter.discarded(result), [
            ["S02", 2, engine.INVALID, 'X cannot be used: "n.d."'], ["S03", 3, engine.INVALID, "X cannot be used: inf"],
            ["S22", 22, engine.INCOMPLETE, "Missing value in Y"],
            ["S23", 23, engine.INCOMPLETE, "Missing value in Classe"],
            ["S24", 24, engine.EXCLUDED, "Excluded cell in X"]])
        for title in (engine.APPARENT, engine.CROSS):
            table = result.tables[title]
            self.assertEqual(table["Source row"].tolist(), list(range(1, 25)))
            self.assertEqual(table["Observed class"].iloc[23], "Zeta")
            skipped = table[table["Status"] != engine.USED]
            self.assertTrue(skipped.filter(regex=r"^P\(").isna().all().all())
            self.assertEqual(set(skipped["Predicted class"]), {""})
        counts, classes, number = engine.row_counts(data, "Classe", adapter.PREDICTORS)
        self.assertEqual((counts[engine.USED], number, classes), (19, 3, [("Zeta", 6), ("Alfa", 7), ("B $", 6)]))

    def test_the_inputs_are_not_changed(self):
        data, new = adapter.frames()
        before = data.copy(deep=True), new.copy(deep=True)
        analyse(engine.METHOD, data, adapter.recipe(), join_data=new)
        pd.testing.assert_frame_equal(data, before[0])
        pd.testing.assert_frame_equal(new, before[1])

    # -- refusals ----------------------------------------------------------------------------------------------------
    def test_recipe_refusals_name_their_field(self):
        data, _ = adapter.frames()
        base = adapter.recipe()
        for changes, field, text in (
                ({engine.CLASS: ""}, engine.CLASS, "known class"), ({engine.CLASS: "no"}, engine.CLASS, "no"),
                ({engine.PREDICTORS: ["X"]}, engine.PREDICTORS, "at least 2"),
                ({engine.PREDICTORS: ["X", "X"]}, engine.PREDICTORS, "twice"),
                ({engine.PREDICTORS: ["X", "Classe"]}, engine.PREDICTORS, "class column"),
                ({engine.PREDICTORS: ["X", "W"]}, engine.PREDICTORS, "W"),
                ({engine.ROW_LABELS: "W"}, engine.ROW_LABELS, "W"), ({engine.PRIORS: "Mine"}, engine.PRIORS, "Mine"),
                ({engine.FOLD: ""}, engine.FOLD, "Choose"), ({engine.FOLD: "W"}, engine.FOLD, "W"),
                ({engine.FOLD: "Classe"}, engine.FOLD, "class column"), ({engine.FOLD: "X"}, engine.FOLD, "predictor"),
                ({engine.PREDICTORS: ["X", "Y", "Z", "Fold"]}, engine.FOLD, "predictor"),
                ({engine.COLUMNS: {"X": "AltX", "Y": "AltY"}}, engine.COLUMNS, "Z"),
                ({engine.COLUMNS: {"X": "AltX", "Y": "AltX", "Z": "AltZ"}}, engine.COLUMNS, "both"),
                ({engine.COLUMNS: {**adapter.MAPPING, "Q": "ID"}}, engine.COLUMNS, "Q")):
            with self.subTest(changes=changes):
                self.refused(data, {**base, **changes}, field, text)
        wide = pd.DataFrame(np.eye(40), columns=[f"P{index}" for index in range(40)]).assign(G=["a", "b"] * 20)
        self.refused(wide, options(predictors=wide.columns[:33]), engine.PREDICTORS, "At most 32")
        off = {**base, engine.VALIDATE: False, engine.FOLD: "X"}  # the column is kept, not read
        self.assertIsNone(engine.read_recipe(data, off).fold)

    def test_dependent_and_constant_predictors_are_named(self):
        frame = groups()
        frame["Copy"] = frame["A"]
        text = self.refused(frame, options(predictors=["A", "B", "Copy"]), engine.PREDICTORS, "predictor Copy")
        self.assertIn("combination of A.", text)
        frame["Sum"] = 1e6 * (0.3 * frame["A"] - 0.7 * frame["C"]) + 5
        text = self.refused(frame, options(predictors=["B", "A", "C", "Sum"]), engine.PREDICTORS, "predictor Sum")
        self.assertIn("combination of A, C.", text)
        between = frame.assign(K=frame["G"].map({"z": 0.1, "a": 0.7, "m": 1.3}))  # it varies between classes only
        self.refused(between, options(predictors=["A", "K"]), engine.PREDICTORS, "K is constant within every class")
        self.refused(frame.assign(K=4.2e9), options(predictors=["A", "K"]), engine.PREDICTORS, "K is constant")
        # Dependent only once the class means are taken out.
        inner = frame.assign(H=frame["A"] - frame["G"].map({"z": 3.0, "a": -8.0, "m": 100.0}))
        self.refused(inner, options(predictors=["A", "H"]), engine.PREDICTORS, "Insufficient rank")

    def test_the_covariance_needs_enough_rows(self):
        frame = groups(rows=6, classes=3, predictors=4)
        text = self.refused(frame, options(predictors="ABCD"), engine.PREDICTORS, "at least 7")
        self.assertIn("6 found", text)
        self.assertEqual(engine.linear_discriminant(frame, options(predictors="ABC")).tables[engine.MEANS].shape, (3, 4))
        frame.loc[1, "D"] = np.nan
        self.refused(frame, options(predictors="ABCD"), engine.CLASS, "class a")
        empty = frame.assign(A=np.nan)
        self.refused(empty, options(), engine.PREDICTORS, "row 1 (Missing value in A)")

    def test_the_number_of_classes_is_limited(self):
        frame = groups(rows=84).assign(G=[f"k{index % 21}" for index in range(84)])
        self.refused(frame, options(), engine.CLASS, "21 classes: at most 20")
        kept = engine.linear_discriminant(frame[frame["G"] != "k20"].reset_index(drop=True), options())
        self.assertEqual(len(kept.tables[engine.CLASSES]), 20)
        self.refused(frame.assign(G="one"), options(), engine.CLASS, "one class only (one)")

    def test_values_that_cannot_be_represented_are_refused(self):
        frame = groups()
        self.refused(frame.assign(A=frame["A"] * 1e200), options(), engine.PREDICTORS, "rescale")
        self.refused(frame.assign(A=frame["A"] * 1e-200), options(), engine.PREDICTORS, "rescale")

    # -- folds -------------------------------------------------------------------------------------------------------
    def fold_options(self, predictors="ABCD", **extra):
        return options(predictors=predictors, **{engine.VALIDATE: True, engine.FOLD: "F"}, **extra)

    def test_every_fold_is_a_model_of_the_other_rows(self):
        frame = groups()
        result = engine.linear_discriminant(frame, self.fold_options())
        names = [engine.probability_column(label) for label in result.tables[engine.CLASSES]["Class"]]
        for fold in (1, 2, 3, 4):
            test = frame["F"] == fold
            alone = engine.linear_discriminant(
                frame[~test].reset_index(drop=True), options(predictors="ABCD", **{
                    engine.SHEET: "n", engine.COLUMNS: {name: name for name in "ABCD"}}),
                join_data=frame[test].reset_index(drop=True))
            np.testing.assert_allclose(result.tables[engine.CROSS].loc[test.to_numpy(), names].to_numpy(),
                                       alone.tables[engine.EXTERNAL][names].to_numpy(), atol=1e-13)
        self.assertEqual(result.tables[engine.CROSS]["Fold"].tolist(), [str(fold) for fold in frame["F"]])

    def test_the_order_of_the_classes_does_not_depend_on_the_fold(self):
        frame = groups(rows=60)
        frame["F"] = [1] * 1 + [2] * 59  # outside fold 1 the first class seen is "a"
        frame.loc[30:, "F"] = 1
        result = engine.linear_discriminant(frame, self.fold_options())
        self.assertEqual(result.tables[engine.CROSS_MATRIX]["Observed class"].tolist(), ["z", "a", "m"])
        table = result.tables[engine.CROSS]
        columns = [engine.probability_column(label) for label in ("z", "a", "m")]
        best = np.array(["z", "a", "m"])[table[columns].to_numpy().argmax(axis=1)]
        self.assertEqual(table["Predicted class"].tolist(), best.tolist())
        self.assertGreater((table["Predicted class"] == table["Observed class"]).mean(), 0.5)

    def test_a_used_row_without_a_fold_stops_the_analysis(self):
        frame = groups().astype({"F": object})
        frame.loc[7, "F"] = None
        self.refused(frame, self.fold_options(), engine.FOLD, "1, the first is row 8")
        frame.loc[7, "F"] = float("inf")
        self.refused(frame, self.fold_options(), engine.FOLD, "readable fold")
        frame.loc[7, "F"] = 1
        frame.attrs["excluded_cells"] = {(7, "F")}
        self.refused(frame, self.fold_options(), engine.FOLD, "row 8, the fold cell is excluded")
        frame.attrs["excluded_cells"] |= {(7, "A")}  # the row is not used: its fold is not needed
        self.assertEqual(summary(engine.linear_discriminant(frame, self.fold_options()))["Rows used"], 59)

    def test_wrong_partitions_name_the_fold(self):
        frame = groups()
        fits = engine.STATS["fits"]
        self.refused(frame.assign(F=1), self.fold_options(), engine.FOLD, "holds 1 groups: from 2 to 10")
        self.refused(frame.assign(F=np.arange(60) % 11), self.fold_options(), engine.FOLD, "holds 11 groups")
        whole = frame.assign(F=np.where(frame["G"] == "a", "tutti gli a", frame["F"].astype(str)))
        text = self.refused(whole, self.fold_options(), engine.FOLD, "Fold tutti gli a")
        self.assertIn("class a has 0 usable rows", text)
        self.assertEqual(engine.STATS["fits"], fits + 1)  # the full model only: no fold is estimated
        # A predictor that varies in fold 3 only is constant for the model of the others.
        odd = frame.assign(D=np.where(frame["F"] == 3, frame["D"], 1.0))
        self.refused(odd, self.fold_options(), engine.FOLD, "Fold 3: outside it the predictor D is constant")
        odd = frame.assign(D=np.where(frame["F"] == 3, frame["D"], frame["A"] * 2))
        text = self.refused(odd, self.fold_options(), engine.FOLD, "Fold 3")
        self.assertIn("combination of A.", text)
        few = groups(rows=8, classes=2, predictors=4).assign(F=[1, 1, 1, 1, 2, 2, 2, 2])
        self.refused(few, self.fold_options(), engine.FOLD, "Fold 1: outside it there are 4 usable rows, at least 6")

    def test_folds_can_be_texts_and_mean_recall_weighs_the_classes_equally(self):
        frame = groups(rows=50, classes=3)
        frame["F"] = ["sera" if index % 2 else "mattina $" for index in range(50)]
        result = engine.linear_discriminant(frame, self.fold_options())
        matrix = result.tables[engine.CROSS_MATRIX]
        self.assertAlmostEqual(summary(result)["Out-of-fold mean recall"], matrix["Recall"].mean(), places=15)
        self.assertEqual(matrix["Rows"].sum(), 50)
        self.assertEqual(set(result.tables[engine.CROSS]["Fold"]), {"sera", "mattina $"})

    # -- second worksheet --------------------------------------------------------------------------------------------
    def test_each_new_row_keeps_its_place_and_says_what_is_missing(self):
        data, new = adapter.frames()
        new = new.astype({"AltZ": object})
        new.loc[1, "AltZ"] = "?"
        new.loc[len(new)] = [None] * len(new.columns)  # an empty line is not an observation
        new.attrs["excluded_cells"] = {adapter.EXCLUDED_NEW}
        result = engine.linear_discriminant(data, adapter.recipe(), join_data=new)
        table = result.tables[engine.EXTERNAL]
        self.assertEqual(table["Source row"].tolist(), [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual([(row["Status"], row["Reason"]) for _, row in table.iloc[[1, 5, 6]].iterrows()],
                         [(engine.INVALID, 'AltZ cannot be used: "?"'), (engine.INCOMPLETE, "Missing value in AltX"),
                          (engine.EXCLUDED, "Excluded cell in AltY")])
        placed = result.tables[engine.SCORES]
        self.assertEqual(placed.loc[placed["Set"] == engine.NEW, "Source row"].tolist(), [1, 3, 4, 5])
        self.refused(data, adapter.recipe(), engine.COLUMNS, "AltY", join_data=new.drop(columns="AltY"))
        doubled = pd.concat([new, new[["ID"]]], axis=1)
        self.refused(data, adapter.recipe(), engine.SHEET, "same name", join_data=doubled)

    def test_a_missing_sheet_keeps_the_model_and_no_old_classification(self):
        data, new = adapter.frames()
        first = engine.linear_discriminant(data, adapter.recipe(), join_data=new)
        fits = engine.STATS["fits"]
        lost = engine.linear_discriminant(data, adapter.recipe(), join_data=engine.missing_sheet("nuovi"))
        self.assertEqual(engine.STATS["fits"], fits)
        self.assertNotIn(engine.EXTERNAL, lost.tables)
        self.assertEqual(set(lost.tables[engine.SCORES]["Set"]), {engine.TRAINING})
        self.assertEqual(summary(lost)["New cases sheet"], engine.UNAVAILABLE)
        self.assertIn("nuovi is not in the project. The model is still valid.",
                      " ".join(lost.tables[engine.NOTES]["Note"]))
        pd.testing.assert_frame_equal(first.tables[engine.APPARENT], lost.tables[engine.APPARENT])
        with self.assertRaises(FieldError):
            engine.linear_discriminant(data, adapter.recipe(), join_data=FieldError(engine.SHEET, "same"))

    # -- what fits again ---------------------------------------------------------------------------------------------
    def test_only_the_samples_that_change_fit_again(self):
        data, new = adapter.frames()

        def fits(frame=data, recipe=None, sheet=new):
            before = engine.STATS["fits"]
            engine.linear_discriminant(frame, recipe or adapter.recipe(), join_data=sheet)
            return engine.STATS["fits"] - before

        def edited(row, column, value):
            frame = data.copy()
            frame.loc[row, column] = value
            return frame

        self.assertEqual(fits(), 4)  # the full model and one for each of the three folds
        self.assertEqual(fits(), 0)
        self.assertEqual(fits(sheet=new.assign(AltX=1.0)), 0)
        self.assertEqual(fits(recipe=adapter.recipe(sheet=None)), 0)
        self.assertEqual(fits(recipe=adapter.recipe(engine.UNIFORM)), 0)
        self.assertEqual(fits(recipe={**adapter.recipe(), engine.ROW_LABELS: None}), 0)
        self.assertEqual(fits(edited(21, "X", 99)), 0)         # S22 is not used
        self.assertEqual(fits(edited(0, "X", 4)), 3)           # S01 is in fold 1, whose model does not contain it
        self.assertEqual(fits(edited(0, "Fold", 2)), 2)        # the samples of folds 1 and 2; the full model stays
        self.assertEqual(fits(edited(0, "Classe", "Alfa")), 4)  # Alfa comes first: every class number changes
        out = data.copy()
        out.attrs["excluded_cells"] = {adapter.EXCLUDED_TRAINING, (1, "Y")}
        self.assertEqual(fits(out), 3)
        self.assertEqual(fits(recipe=adapter.recipe(fold=None)), 0)
        set_language("it")
        self.assertEqual(fits(), 0)

    # -- cancel ------------------------------------------------------------------------------------------------------
    def test_cancel_before_a_fit_and_between_the_folds_leaves_no_result(self):
        frame = groups()
        event = threading.Event()
        event.set()
        with mock.patch.object(engine, "estimate", side_effect=AssertionError("a fit after Cancel")):
            with self.assertRaises(ChainCancelled):
                engine.linear_discriminant(frame, self.fold_options(), cancel=event)
        event, real, calls = threading.Event(), engine.estimate, []

        def estimate(*args, **kwargs):
            calls.append(1)
            if len(calls) == 3:
                event.set()
            return real(*args, **kwargs)

        fits = engine.STATS["fits"]
        with mock.patch.object(engine, "estimate", estimate), self.assertRaises(ChainCancelled):
            engine.linear_discriminant(frame, self.fold_options(), cancel=event)
        self.assertEqual((len(calls), engine.STATS["fits"] - fits, len(engine._CACHE)), (3, 2, 2))
        self.assertEqual(len(engine.linear_discriminant(frame, self.fold_options()).tables[engine.CROSS]), 60)
        self.assertEqual(engine.STATS["fits"] - fits, 5)  # the two finished samples are not fitted again

    # -- catalog, text, graph ----------------------------------------------------------------------------------------
    def test_catalog_entry(self):
        self.assertIn(engine.METHOD, METHODS)
        self.assertEqual(GROUPS["Data Exploration and Summary"][-3:-1], (engine.METHOD, "Quadratic discriminant analysis"))

    def test_every_text_has_both_languages_and_the_same_placeholders(self):
        from analisi.lda_text import EN, IT
        self.assertEqual(set(EN), set(IT))
        for key, text in EN.items():
            names = re.findall(r"{(\w+)}", text)
            self.assertEqual(len(names), len(set(names)), key)
            self.assertEqual(set(names), set(re.findall(r"{(\w+)}", IT[key])), key)

    def test_italian_tables_leave_the_worksheet_words_alone(self):
        data, new = adapter.frames()
        renamed = data.replace({"Classe": {"Alfa": "Used", "Zeta": "Empirical"}})
        result = analyse(engine.METHOD, renamed, adapter.recipe(), join_data=new)
        set_language("it")
        for title, frame in result.tables.items():
            caption, headers = labels.labels(title, frame)
            self.assertNotEqual(caption, title)
            fixed = {name for name in frame.columns if not re.match(r"(P|Cov)\(|LD\d", name)} - {"Fold"}
            self.assertLessEqual(fixed, set(headers), title)
        self.assertEqual(labels.labels(engine.MEANS, result.tables[engine.MEANS])[1]["Mean(Used)"], "Media(Used)")
        rows = labels.cells(engine.APPARENT, result.tables[engine.APPARENT])
        self.assertEqual((rows["Status"].iloc[0], rows["Observed class"].iloc[0]), ("Usata", "Empirical"))
        self.assertEqual((rows["Status"].iloc[21], rows["Reason"].iloc[21]), ("Incompleta", "Valore mancante in Y"))
        shown = labels.cells(engine.SUMMARY, result.tables[engine.SUMMARY])
        self.assertEqual(dict(zip(shown["Item"], shown["Value"]))["Probabilità a priori"], "Empiriche")
        self.assertFalse(set(shown["Item"]) & (set(engine.ITEMS) - {"Fold"}))
        classes = labels.cells(engine.CLASSES, result.tables[engine.CLASSES])
        self.assertEqual(classes["Class"].tolist(), ["Empirical", "Used", "B $"])
        lost = engine.linear_discriminant(data, adapter.recipe(), join_data=engine.missing_sheet("nuovi"))
        notes = " ".join(labels.cells(engine.NOTES, lost.tables[engine.NOTES])["Note"])
        self.assertIn("Il foglio dei nuovi casi nuovi non è nel progetto. Il modello resta valido.", notes)
        for english in lost.tables[engine.NOTES]["Note"]:
            self.assertNotIn(english, notes)
        with self.assertRaises(FieldError) as caught:
            engine.linear_discriminant(pd.DataFrame({"G": ["a", "b"], "A": [None, None], "B": 1.0}), options())
        text = labels.describe_error(caught.exception)
        self.assertIn("riga 1 (Valore mancante in A)", text)

    def test_the_graph_draws_the_scores_of_the_full_model_only(self):
        data, new = adapter.frames()
        result = engine.linear_discriminant(data, adapter.recipe(), join_data=new)
        table, fits = result.tables[engine.SCORES], engine.STATS["fits"]
        figure = analyse(plot.METHOD, table, {}).figure
        meta = getattr(figure, plot.ATTR_DATA)
        np.testing.assert_array_equal(meta["x"], table["LD1"])
        np.testing.assert_array_equal(meta["y"], table["LD2"])
        lines = {line.get_gid(): line for line in figure.axes[0].lines}
        drawn = sum(len(line.get_xdata()) for gid, line in lines.items() if gid.startswith(plot.GID_TRAINING))
        self.assertEqual(drawn, 21)
        self.assertEqual([len(lines[f"{plot.GID_NEW}-{index}"].get_xdata()) for index in (1, 2, 3)], [3, 1, 1])
        self.assertEqual(lines[f"{plot.GID_NEW}-1"].get_markerfacecolor(), "none")
        self.assertEqual([text.get_text() for text in figure.legends[0].get_texts()],
                         ["Zeta", "Alfa", "B $", "New cases, by predicted class"])
        self.assertEqual(engine.STATS["fits"], fits)
        with self.assertRaises(FieldError):
            plot.graph(plot.METHOD, table.drop(columns=["Set"]))

    def test_a_large_vector_export_holds_every_point_as_an_image(self):
        data = groups(rows=plot.RASTER_ROWS + 300, classes=3)
        recipe = options(predictors="ABCD", **{engine.SHEET: "new", engine.COLUMNS: {name: name for name in "ABCD"}})
        table = engine.linear_discriminant(data, recipe, join_data=data).tables[engine.SCORES]
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            figure = plot.graph(plot.METHOD, table).figure
        self.assertEqual(len(getattr(figure, plot.ATTR_DATA)["x"]), 2 * len(data))  # none left out
        content = io.BytesIO()
        figure.savefig(content, format="svg")
        self.assertIn(b"<image", content.getvalue())
        self.assertLess(len(content.getvalue()), 2_000_000)

    def test_one_axis_is_drawn_as_bands_without_a_second_axis(self):
        data, new = adapter.frames()
        data = data[data["Classe"] != "Alfa"].reset_index(drop=True)
        data.attrs["excluded_cells"] = {(16, "X")}
        result = engine.linear_discriminant(data, adapter.recipe(fold=None), join_data=new)
        figure = plot.graph(plot.METHOD, result.tables[engine.SCORES]).figure
        axes, meta = figure.axes[0], getattr(figure, plot.ATTR_DATA)
        self.assertEqual((axes.get_xlabel(), axes.get_ylabel()), ("LD1", "Class"))
        self.assertEqual([tick.get_text() for tick in axes.get_yticklabels()], ["Zeta", "B $"])
        place = {"Zeta": 0, "B $": 1}
        shown = np.where(meta["training"], meta["observed"], meta["predicted"])
        self.assertTrue(all(abs(y - place[label]) < 0.45 for y, label in zip(meta["y"], shown)))
        self.assertFalse(meta["plane"])


if __name__ == "__main__":
    unittest.main()
