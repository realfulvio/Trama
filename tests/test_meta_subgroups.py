"""Subgroup meta-analysis: the five acceptance cases of the package, the independent metafor check (unequal variances,
a singleton subgroup, tau² at the boundary, long labels), the base path without subgroups cell for cell, the level
order rule, the causes of omitted rows, the singleton refusals, the graph selection and the fit cache.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analisi import meta_analysis as ma  # noqa: E402
from analisi import meta_subgroups as ms  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402
from analisi.i18n import set_language  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "meta_subgroups"


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ADAPTER = _module("meta_subgroups_adapter_tests", DATA / "adattatore.py")
VERIFIER = _module("meta_subgroups_verifier_tests", DATA / "verifica.py")
BASE = _module("meta_subgroups_base_tests", DATA / "base_senza_sottogruppi.py")


def unequal(dataset):
    frame = pd.read_csv(DATA / "dati" / "varianze-diverse.csv", dtype={"gruppo": str, "studio": str})
    frame = frame[frame["dataset"] == dataset].reset_index(drop=True)
    return pd.DataFrame({"studio": frame["studio"], "gruppo": frame["gruppo"], "y": frame["y"],
                         "se": np.sqrt(frame["v"])})


def recipe(model=ms.SHARED, **extra):
    return {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se", ma.MEASURE: ma.DIFFERENCE, ma.LEVEL: 95.0,
            ma.SHOW_GRAPH: True, ms.SUBGROUP: "gruppo", ms.HETEROGENEITY: model, **extra}


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        set_language("en")
        ms.clear_cache()

    def test_the_five_cases_of_the_package_pass_the_delivered_verifier(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        VERIFIER.compare(expected, ADAPTER.engine_results())

    def test_metafor_check_with_unequal_variances_singleton_boundary_and_labels(self):
        completed = subprocess.run([sys.executable, str(DATA / "confronto_metafor.py")], capture_output=True,
                                   text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("PASS", completed.stdout)

    def test_without_a_subgroup_column_the_base_sheets_are_unchanged_cell_for_cell(self):
        reference = json.loads((DATA / "base-senza-sottogruppi.json").read_text(encoding="utf-8"))
        for name, ratio in (("bilanciato", False), ("rapporti", True)):
            for empty in ({}, {ms.SUBGROUP: None}, {ms.SUBGROUP: ""}):
                options = {**BASE.recipe(ratio), **empty}
                self.assertFalse(ms.active(options))
                result = ma.meta_analysis(ADAPTER.frame("bilanciato", ratio=ratio), options)
                self.assertEqual(BASE.sheets(result), reference[name], f"{name} {empty}")
                self.assertFalse(hasattr(result.figure.axes[0], "_tramastat_meta_subgroups"))


class RuleTests(unittest.TestCase):
    def setUp(self):
        set_language("en")
        ms.clear_cache()

    def test_level_order_keeps_saved_levels_and_appends_new_ones_without_merging(self):
        self.assertEqual(ms.resolve_order(["B", "A", "C"], ["C", "A"]), (["C", "A", "B"], ["B"], []))
        self.assertEqual(ms.resolve_order(["A", "B"], ["B", "Gone", "A"]), (["B", "A"], [], ["Gone"]))
        self.assertEqual(ms.resolve_order(["01", "1"], []), (["01", "1"], [], []))
        self.assertEqual(ms.change_text(["B"], ["Gone"]), "added at the end: B; no longer present: Gone")
        self.assertEqual(ms.change_text([], []), ms.NO_CHANGES)

    def test_saved_order_drives_sheets_and_reports_level_changes(self):
        frame = unequal("singleton")
        result = ma.meta_analysis(frame, recipe(ms.SHARED, **{ms.ORDER: ["Gamma", "Old", "Alpha"]}))
        summary = result.tables[ms.SUMMARY_SHEET]
        self.assertEqual(summary["Subgroup"].tolist()[:2], ["Gamma", "Alpha"])
        changes = result.tables[ms.MODEL_SHEET]["Level changes"].iloc[0]
        self.assertIn("no longer present: Old", changes)
        self.assertIn("added at the end:", changes)

    def test_labels_stay_literal_and_rejected_rows_name_their_cause(self):
        frame = unequal("etichette").astype({"gruppo": object, "y": object, "se": object})
        extra = pd.DataFrame({"studio": ["X1", "X2", "X3", "X4"], "gruppo": [None, "1", "01", "1"],
                              "y": [0.4, "abc", 0.3, 0.2], "se": [0.3, 0.2, -0.1, None]})
        frame = pd.concat([frame, extra], ignore_index=True)
        result = ma.meta_analysis(frame, recipe(ms.SHARED))
        levels = result.tables[ms.SUMMARY_SHEET]["Subgroup"].tolist()
        self.assertIn("01", levels)
        self.assertIn("1", levels)
        omitted = result.tables[ms.OMITTED_SHEET]
        self.assertEqual(omitted["Study"].tolist(), ["X1", "X2", "X3", "X4"])
        causes = omitted["Cause"].tolist()
        self.assertEqual(causes[0], "Subgroup: blank")
        self.assertEqual(causes[1], "Estimate: not a number")
        self.assertEqual(causes[2], "Standard error: not positive")
        self.assertEqual(causes[3], "Standard error: blank")
        self.assertTrue(set(causes) <= set(ms.CAUSES))

    def test_excluded_cells_are_omitted_with_their_cause(self):
        frame = unequal("confine")
        frame.attrs["excluded_cells"] = {(1, "y")}
        result = ma.meta_analysis(frame, recipe(ms.SHARED))
        omitted = result.tables[ms.OMITTED_SHEET]
        self.assertEqual(omitted["Source row"].tolist(), [2])
        self.assertEqual(omitted["Cause"].tolist(), ["Estimate: excluded"])

    def test_separate_tau2_refuses_a_singleton_naming_it_before_any_fit(self):
        frame = unequal("singleton")
        self.assertEqual(ms.singletons(frame, recipe(ms.SEPARATE)), ["Gamma"])
        before = ms.STATS["fits"]
        with self.assertRaises(FieldError) as raised:
            ma.check_options(frame, recipe(ms.SEPARATE))
        self.assertEqual(raised.exception.field, ms.HETEROGENEITY)
        self.assertIn("Gamma", str(raised.exception))
        self.assertEqual(ms.STATS["fits"], before)
        for model in (ms.SHARED, ms.COMMON):
            result = ma.meta_analysis(frame, recipe(model))
            self.assertEqual(result.tables[ms.SUMMARY_SHEET]["Studies"].tolist(), [4, 3, 1])

    def test_shared_tau2_needs_more_studies_than_subgroups(self):
        frame = pd.DataFrame({"studio": ["a", "b"], "gruppo": ["A", "B"], "y": [0.1, 0.4], "se": [0.2, 0.3]})
        with self.assertRaises(FieldError) as raised:
            ma.check_options(frame, recipe(ms.SHARED))
        self.assertEqual(raised.exception.field, ms.HETEROGENEITY)
        ma.meta_analysis(frame, recipe(ms.COMMON))  # the common effect needs no tau²

    def test_level_limits(self):
        one = unequal("confine").assign(gruppo="Solo")
        with self.assertRaises(FieldError) as raised:
            ma.check_options(one, recipe(ms.SHARED))
        self.assertEqual(raised.exception.field, ms.SUBGROUP)
        many = pd.DataFrame({"studio": [f"s{n}" for n in range(66)], "gruppo": [f"G{n // 2}" for n in range(66)],
                             "y": np.linspace(0, 1, 66), "se": np.full(66, .2)})
        with self.assertRaises(FieldError) as raised:
            ma.check_options(many, recipe(ms.SHARED))
        self.assertIn("32", str(raised.exception))

    def test_common_effect_has_no_prediction_interval(self):
        result = ma.meta_analysis(unequal("singleton"), recipe(ms.COMMON, **{ma.PREDICTION: True}))
        summary = result.tables[ms.SUMMARY_SHEET]
        self.assertTrue(summary["Prediction lower"].isna().all())
        self.assertEqual(set(summary["Prediction status"]), {ms.PI_COMMON})

    def test_prediction_interval_needs_three_studies_in_the_subgroup(self):
        result = ma.meta_analysis(unequal("singleton"), recipe(ms.SHARED, **{ma.PREDICTION: True}))
        status = dict(zip(result.tables[ms.SUMMARY_SHEET]["Subgroup"],
                          result.tables[ms.SUMMARY_SHEET]["Prediction status"], strict=True))
        self.assertEqual(status["Gamma"], ms.PI_FEW)
        self.assertEqual(status["Alpha"], ms.PI_DONE)


class ExampleProjectTests(unittest.TestCase):
    def test_example_project_reopens_and_recalculates_to_the_guide_numbers(self):
        from analisi.data import load_project
        project = load_project(Path(__file__).resolve().parents[1] / "docs" / "examples"
                               / "Meta-analisi-sottogruppi.alab")
        self.assertEqual(list(project), ["Differenze", "Rapporti", "Varianze diverse"])
        dataset = project["Differenze"]
        (method, options), = dataset.analyses
        self.assertEqual(method, ma.META_ANALYSIS)
        tables = ma.meta_analysis(dataset.raw, options).tables
        self.assertEqual(tables[ms.SUMMARY_SHEET]["Estimate"].tolist(), [1.0, 3.0])
        self.assertEqual(float(tables[ms.MODEL_SHEET]["Tau²"].iloc[0]), 3.0)
        self.assertEqual(float(tables[ms.DIFFERENCES_SHEET]["Statistic"].iloc[0]), 1.5)
        self.assertIn(ms.PAIRS_SHEET, tables)
        unequal = project["Varianze diverse"]
        (_method, options), = unequal.analyses
        with self.assertRaises(FieldError):
            ma.check_options(unequal.raw, {**options, ms.HETEROGENEITY: ms.SEPARATE})


class GraphTests(unittest.TestCase):
    def setUp(self):
        set_language("en")
        ms.clear_cache()

    @staticmethod
    def big(studies=3000, groups=8):
        rng = np.random.default_rng(7)
        group = rng.integers(0, groups, studies)
        se = rng.uniform(.05, .6, studies)
        return pd.DataFrame({"studio": [f"s{n}" for n in range(studies)], "gruppo": [f"G{g + 1}" for g in group],
                             "y": .2 * group + rng.normal(0, np.sqrt(se ** 2 + .04)), "se": se})

    def test_all_studies_over_the_drawing_limit_needs_an_explicit_selection(self):
        frame = self.big()
        with self.assertRaises(FieldError) as raised:
            ma.check_options(frame, recipe(ms.SHARED))
        self.assertEqual(raised.exception.field, ms.STUDIES_SHOWN)
        result = ma.meta_analysis(frame, recipe(ms.SHARED, **{ms.STUDIES_SHOWN: ms.LARGEST, ms.PER_GROUP: 5}))
        self.assertEqual(len(result.tables[ms.STUDIES_SHEET]), 3000)
        info = result.figure.axes[0]._tramastat_meta_subgroups
        self.assertEqual((info["drawn"], info["estimated"]), (40, 3000))
        self.assertEqual(result.figure.axes[0].get_legend().get_title().get_text(), "Studies drawn: 40 of 3,000")

    def test_graph_choices_reuse_the_fit_and_keep_the_sheets(self):
        frame = unequal("singleton")
        first = ma.meta_analysis(frame, recipe(ms.SHARED))
        fits = ms.STATS["fits"]
        for extra in ({ms.STUDY_ORDER: ms.ASCENDING}, {ms.STUDIES_SHOWN: ms.SUMMARIES},
                      {ms.STUDIES_SHOWN: ms.LARGEST, ms.PER_GROUP: 2}, {ma.SHOW_GRAPH: False}):
            again = ma.meta_analysis(frame, recipe(ms.SHARED, **extra))
            for name, table in first.tables.items():
                pd.testing.assert_frame_equal(again.tables[name], table, check_exact=True)
        self.assertEqual(ms.STATS["fits"], fits)
        ma.meta_analysis(frame, recipe(ms.COMMON))
        self.assertEqual(ms.STATS["fits"], fits + 1)

    def test_forest_plot_has_headers_diamonds_and_a_log_axis_for_ratios(self):
        result = ma.meta_analysis(ADAPTER.frame("bilanciato", ratio=True), ADAPTER.recipe("bilanciato_rapporti"))
        axes = result.figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        labels = [label.get_text() for label in axes.get_yticklabels()]
        self.assertIn("Alpha (k = 3)", labels)
        gids = {patch.get_gid() for patch in axes.patches}
        self.assertTrue({"meta-subgroup-diamond-1", "meta-subgroup-diamond-2"} <= gids)
        self.assertEqual(axes._tramastat_meta_subgroups["reference"].get_xdata()[0], 1.0)
        summary = result.tables[ms.SUMMARY_SHEET]
        self.assertTrue((summary["Estimate"] > 0).all())  # ratios shown once exponentiated
        self.assertTrue((summary["SE (model scale)"] > 0).all())


if __name__ == "__main__":
    unittest.main()
