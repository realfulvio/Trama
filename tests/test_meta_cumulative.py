"""Cumulative mode of Meta-analysis of effect estimates: the delivered case and its verifier, metafor cumul on unequal
variances (common effect, Paule–Mandel with the normal and the modified Knapp–Hartung interval, ratios, tau² at the
boundary), the last step equal to the pooled estimate digit for digit, order rules (ties, descending, sheet order,
exact 64-bit integers), field errors with the source row, recipes without the mode unchanged, leave one out together,
cancel between steps, and the linked graph drawn from the sheet.
"""
import contextlib
import importlib.util
import io
import json
import math
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import meta_analysis as ma
from analisi import meta_cumulative as mc
from analisi import meta_cumulative_plot as plot
from analisi import meta_subgroups as ms
from analisi.field_error import FieldError
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "meta_cumulative"
sys.path.insert(0, str(ROOT))
import meta_cumulative_adapter as adapter  # noqa: E402

MODELS = {"FE": (ma.COMMON, ma.NORMAL), "PM": (ma.RANDOM, ma.NORMAL), "PM-adhoc": (ma.RANDOM, ma.MODIFIED_KH)}
VALUES = ("Estimate", "SE (analysis scale)", "Lower", "Upper", "Q", "Tau²", "I² (%)")


def _verifier():
    spec = importlib.util.spec_from_file_location("meta_cumulative_verifica", DATA / "verifica.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def unequal(name):
    data = pd.read_csv(DATA / "dati" / "varianze-diverse.csv", dtype={"studio": str})
    return data[data["dataset"] == name].reset_index(drop=True).drop(columns="dataset")


def recipe(name, model="FE", **extra):
    return {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se",
            ma.MEASURE: ma.RATIO if name == "rapporti" else ma.DIFFERENCE, ma.MODEL: MODELS[model][0],
            ma.INTERVAL: MODELS[model][1], mc.CUMULATIVE: True, mc.ORDER_COLUMN: "anno", **extra}


def simple(estimates, ses=None, order=None):
    count = len(estimates)
    frame = pd.DataFrame({"s": [f"S{index + 1}" for index in range(count)], "y": estimates,
                          "se": ses if ses is not None else [.5] * count})
    if order is not None:
        frame["o"] = order
    return frame


BASE = {ma.STUDY: "s", ma.ESTIMATE: "y", ma.SE: "se", ma.MEASURE: ma.DIFFERENCE}


class DeliveredCaseTests(unittest.TestCase):
    def test_engine_passes_the_package_verifier(self):
        verifier = _verifier()
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        verifier.compare(expected, verifier.reference())
        verifier.compare(expected, adapter.engine_result())

    def test_last_prefix_matches_the_pooled_sheet(self):
        data = adapter.frame()
        for options in adapter.CASES.values():
            tables = ma.meta_analysis(data, {**options, **adapter.ORDER}).tables
            last, pooled = tables[mc.SHEET].iloc[-1], tables[ma.POOLED_SHEET].iloc[0]
            for column, other in (("Estimate", "Estimate"), ("SE (analysis scale)", "SE"), ("Lower", "Lower"),
                                  ("Upper", "Upper")):
                self.assertEqual(repr(float(last[column])), repr(float(pooled[other])), column)
            self.assertEqual(repr(float(last["Q"])), repr(float(tables[ma.HETEROGENEITY_SHEET]["Q"].iloc[0])))

    def test_rows_ties_duplicates_and_omitted_row(self):
        tables = ma.meta_analysis(adapter.frame(), {**adapter.CASES["comune"], **adapter.ORDER}).tables
        sheet = tables[mc.SHEET]
        self.assertEqual(list(sheet.columns), mc.COLUMNS)
        self.assertEqual(sheet["Source row"].tolist(), [2, 4, 1, 3])  # 2022 tie: row 1 before row 3
        self.assertEqual(sheet["Study added"].tolist(), ["Studio $", "Quarto", "Studio $", "Terzo"])
        self.assertEqual(sheet["Order"].tolist(), [2020, 2021, 2022, 2022])
        self.assertEqual(str(sheet["Order"].dtype), "int64")
        self.assertEqual(sheet["Studies"].tolist(), [1, 2, 3, 4])
        self.assertNotIn(5, sheet["Source row"].tolist())
        first = sheet.iloc[0]
        self.assertTrue(np.isnan(first["Q"]) and np.isnan(first["I² (%)"]) and np.isnan(first["Tau²"]))
        self.assertEqual(first["Note"], mc.FIRST_NOTE)
        self.assertEqual(sheet["Note"].iloc[1:].tolist(), ["", "", ""])
        self.assertEqual(sheet.attrs[mc.ATTRS]["measure"], ma.DIFFERENCE)


class MetaforTests(unittest.TestCase):
    """metafor 4.4.0 cumul (R 4.3.3), see oracolo-metafor.R: every value of every step from 2 on, rel 1e-12."""

    @classmethod
    def setUpClass(cls):
        cls.reference = pd.read_csv(DATA / "metafor-cumul.csv")

    def test_every_step_against_metafor(self):
        worst = 0.0
        for (name, model), block in self.reference.groupby(["dataset", "model"], sort=False):
            with self.subTest(dataset=name, model=model):
                sheet = ma.meta_analysis(unequal(name), recipe(name, model)).tables[mc.SHEET]
                self.assertEqual(sheet["Source row"].tolist(), block["riga"].tolist())
                pairs = [("stima", "Estimate"), ("se", "SE (analysis scale)"), ("inferiore", "Lower"),
                         ("superiore", "Upper"), ("Q", "Q")]
                if model == "FE":
                    pairs.append(("I2", "I² (%)"))  # metafor's I² of a random model uses tau², Trama's uses Q
                else:
                    pairs.append(("tau2", "Tau²"))
                for theirs, ours in pairs:
                    found = sheet[ours].to_numpy(dtype=float)[1:]
                    expected = block[theirs].to_numpy(dtype=float)[1:]
                    scale = np.maximum(np.abs(expected), 1.0 if theirs in ("tau2", "I2") else 1e-300)
                    gap = float(np.max(np.abs(found - expected) / scale))
                    worst = max(worst, gap)
                    self.assertLess(gap, 1e-12, f"{name} {model} {ours}")
                # Step 1: the study and its normal interval; metafor writes Q = I² = tau² = 0 where Trama leaves
                # the cells empty (not defined for one study).
                for theirs, ours in pairs[:4]:
                    self.assertAlmostEqual(sheet[ours].iloc[0] / block[theirs].iloc[0], 1.0, delta=1e-13)
                self.assertTrue(np.isnan(sheet["Q"].iloc[0]))
                self.assertEqual(block["Q"].iloc[0], 0.0)
        self.assertLess(worst, 1e-12)

    def test_boundary_tau2_is_exactly_zero(self):
        sheet = ma.meta_analysis(unequal("confine"), recipe("confine", "PM")).tables[mc.SHEET]
        self.assertTrue((sheet["Tau²"].iloc[1:] == 0.0).all())
        tau = ma.meta_analysis(unequal("eterogeneo"), recipe("eterogeneo", "PM")).tables[mc.SHEET]["Tau²"]
        self.assertTrue((tau.iloc[1:] == 0).any() and (tau.iloc[1:] > 0).any())

    def test_last_step_is_the_pooled_estimate_for_every_model(self):
        for name in ("eterogeneo", "rapporti", "confine"):
            for model in MODELS:
                tables = ma.meta_analysis(unequal(name), recipe(name, model)).tables
                last, pooled = tables[mc.SHEET].iloc[-1], tables[ma.POOLED_SHEET].iloc[0]
                for column, other in (("Estimate", "Estimate"), ("SE (analysis scale)", "SE"), ("Lower", "Lower"),
                                      ("Upper", "Upper")):
                    self.assertEqual(repr(float(last[column])), repr(float(pooled[other])), (name, model, column))
                heterogeneity = tables[ma.HETEROGENEITY_SHEET].iloc[0]
                self.assertEqual(repr(float(last["Q"])), repr(float(heterogeneity["Q"])))
                self.assertEqual(repr(float(last["I² (%)"])), repr(float(heterogeneity["I² (%)"])))
                self.assertEqual(repr(float(last["Tau²"])), repr(float(heterogeneity["Tau²"])))


class OrderTests(unittest.TestCase):
    def sheet(self, frame, **options):
        return ma.meta_analysis(frame, {**BASE, mc.CUMULATIVE: True, **options}).tables[mc.SHEET]

    def test_sheet_order_and_empty_order_column(self):
        sheet = self.sheet(simple([1., 2., 3.]), **{mc.ORDER_COLUMN: ""})
        self.assertEqual(sheet["Source row"].tolist(), [1, 2, 3])
        self.assertTrue(sheet["Order"].isna().all())
        self.assertEqual(sheet.attrs[mc.ATTRS]["order"], "")

    def test_descending_keeps_the_sheet_order_of_ties(self):
        frame = simple([1., 2., 3., 4., 5.], order=[2001, 2003, 2001, 2003, 2002])
        sheet = self.sheet(frame, **{mc.ORDER_COLUMN: "o", mc.DIRECTION: mc.DESCENDING})
        self.assertEqual(sheet["Source row"].tolist(), [2, 4, 5, 1, 3])
        sheet = self.sheet(frame, **{mc.ORDER_COLUMN: "o", mc.DIRECTION: mc.ASCENDING})
        self.assertEqual(sheet["Source row"].tolist(), [1, 3, 5, 2, 4])

    def test_inverse_order_ends_on_the_same_pooled_estimate(self):
        frame = unequal("eterogeneo")
        up = ma.meta_analysis(frame, recipe("eterogeneo", "PM")).tables
        down = ma.meta_analysis(frame, recipe("eterogeneo", "PM", **{mc.DIRECTION: mc.DESCENDING})).tables
        self.assertNotEqual(up[mc.SHEET]["Source row"].tolist(), down[mc.SHEET]["Source row"].tolist())
        for column in VALUES:
            self.assertEqual(repr(float(up[mc.SHEET][column].iloc[-1])), repr(float(down[mc.SHEET][column].iloc[-1])))

    def test_two_studies(self):
        frame = simple([0., 2.], [.5, .25])
        tables = ma.meta_analysis(frame, {**BASE, ma.MODEL: ma.RANDOM, ma.INTERVAL: ma.MODIFIED_KH,
                                          mc.CUMULATIVE: True}).tables
        sheet = tables[mc.SHEET]
        self.assertEqual(len(sheet), 2)
        z = ma._quantile(95.0)
        self.assertEqual(sheet["Lower"].iloc[0], 0. - z * .5)  # step 1: normal interval even with Knapp–Hartung
        self.assertEqual(repr(float(sheet["Upper"].iloc[1])), repr(float(tables[ma.POOLED_SHEET]["Upper"].iloc[0])))

    def test_exact_64_bit_identifiers(self):
        big = 2 ** 63 - 1
        frame = simple([1., 2., 3.], order=pd.Series([big, big - 1, 2 ** 53], dtype="int64"))
        sheet = self.sheet(frame, **{mc.ORDER_COLUMN: "o"})
        self.assertEqual(sheet["Source row"].tolist(), [3, 2, 1])
        self.assertEqual(sheet["Order"].tolist(), [2 ** 53, big - 1, big])
        unsigned = simple([1., 2., 3.], order=pd.Series([2 ** 64 - 1, 2 ** 64 - 2, 5], dtype=object))
        sheet = self.sheet(unsigned, **{mc.ORDER_COLUMN: "o"})
        self.assertEqual(sheet["Source row"].tolist(), [3, 2, 1])
        self.assertEqual(sheet["Order"].tolist(), [5, 2 ** 64 - 2, 2 ** 64 - 1])
        text = simple([1., 2., 3.], order=["9007199254740993", "9007199254740992", "1,5"])
        self.assertEqual(self.sheet(text, **{mc.ORDER_COLUMN: "o"})["Source row"].tolist(), [3, 2, 1])

    def test_omitted_rows_do_not_need_an_order(self):
        frame = simple([1., None, 3.], order=[3., None, 1.])
        self.assertEqual(self.sheet(frame, **{mc.ORDER_COLUMN: "o"})["Source row"].tolist(), [3, 1])


class ErrorTests(unittest.TestCase):
    def error(self, frame, **options):
        with self.assertRaises(FieldError) as caught:
            ma.meta_analysis(frame, {**BASE, mc.CUMULATIVE: True, **options})
        with self.assertRaises(FieldError) as checked:
            ma.check_options(frame, {**BASE, mc.CUMULATIVE: True, **options})
        self.assertEqual(str(caught.exception), str(checked.exception))
        return caught.exception

    def test_order_cells_name_the_source_row(self):
        cases = ((["2001", None, "2003"], "Cumulative order column: source row 2 is blank."),
                 (["2001", "x", "2003"], "Cumulative order column: source row 2 is not a number (x)."),
                 ([2001., np.inf, 2003.], "Cumulative order column: source row 2 must be a finite number."),
                 ([2001, True, 2003], "Cumulative order column: source row 2 is not a number (True)."))
        for order, message in cases:
            error = self.error(simple([1., 2., 3.], order=pd.Series(order, dtype=object)), **{mc.ORDER_COLUMN: "o"})
            self.assertEqual((error.field, str(error)), (mc.ORDER_COLUMN, message))

    def test_excluded_order_cell(self):
        frame = simple([1., 2., 3.], order=[1., 2., 3.])
        frame.attrs["excluded_cells"] = [(2, "o")]
        error = self.error(frame, **{mc.ORDER_COLUMN: "o"})
        self.assertEqual(str(error), "Cumulative order column: source row 3 is excluded.")

    def test_fields(self):
        error = self.error(simple([1., 2.]), **{mc.ORDER_COLUMN: "missing"})
        self.assertEqual(error.field, mc.ORDER_COLUMN)
        error = self.error(simple([1., 2.]), **{mc.DIRECTION: "Up"})
        self.assertEqual(error.field, mc.DIRECTION)
        error = self.error(simple([1., 2.], order=[1, 2]), **{mc.ORDER_COLUMN: "o", mc.GRAPH: "yes"})
        self.assertEqual(error.field, mc.GRAPH)

    def test_refused_with_subgroups(self):
        frame = simple([1., 2., 3., 4.])
        frame["g"] = ["a", "a", "b", "b"]
        error = self.error(frame, **{ms.SUBGROUP: "g"})
        self.assertEqual(error.field, mc.CUMULATIVE)
        self.assertIn("subgroup", str(error))

    def test_200_studies_limit(self):
        with self.assertRaises(FieldError):
            ma.meta_analysis(simple(list(np.arange(201.))), {**BASE, mc.CUMULATIVE: True})

    def test_italian_messages(self):
        from trama_qt.meta_cumulative_dialog import message  # noqa: PLC0415 - Qt-free helper module imports PySide6
        set_language("it")
        try:
            self.assertEqual(message(FieldError(mc.ORDER_COLUMN, "Cumulative order column: source row 7 is blank.")),
                             "Colonna dell'ordine cumulativo: la riga di origine 7 è vuota.")
        finally:
            set_language("en")


class CompatibilityTests(unittest.TestCase):
    def test_recipes_without_the_mode_are_unchanged(self):
        frame = unequal("eterogeneo")
        old = {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se", ma.MEASURE: ma.DIFFERENCE, ma.MODEL: ma.RANDOM,
               ma.LEAVE_ONE_OUT: True}
        with mock.patch.object(mc, "table", side_effect=AssertionError("cumulative steps without the mode")):
            reference = ma.meta_analysis(frame, old)
            off = ma.meta_analysis(frame, {**old, mc.CUMULATIVE: False, mc.ORDER_COLUMN: "anno"})
        self.assertEqual(list(reference.tables), [ma.STUDIES_SHEET, ma.POOLED_SHEET, ma.HETEROGENEITY_SHEET,
                                                  ma.LOO_SHEET])
        for name, table in reference.tables.items():
            pd.testing.assert_frame_equal(off.tables[name], table, check_exact=True)
        self.assertFalse(ma.cancellable(ma.META_ANALYSIS, {mc.CUMULATIVE: False}))
        self.assertTrue(ma.cancellable(ma.META_ANALYSIS, {mc.CUMULATIVE: True}))

    def test_leave_one_out_and_cumulative_together(self):
        frame = unequal("eterogeneo")
        options = recipe("eterogeneo", "PM", **{ma.LEAVE_ONE_OUT: True})
        tables = ma.meta_analysis(frame, options).tables
        self.assertEqual(list(tables), [ma.STUDIES_SHEET, ma.POOLED_SHEET, ma.HETEROGENEITY_SHEET, ma.LOO_SHEET,
                                        mc.SHEET])
        alone = ma.meta_analysis(frame, {**options, ma.LEAVE_ONE_OUT: False}).tables
        pd.testing.assert_frame_equal(tables[mc.SHEET], alone[mc.SHEET], check_exact=True)

    def test_cancel_between_steps(self):
        class Cancel:
            def __init__(self, after):
                self.calls, self.after = 0, after

            def is_set(self):
                self.calls += 1
                return self.calls > self.after

        frame = unequal("eterogeneo")
        cancel = Cancel(after=6)
        with self.assertRaises(ma.MetaAnalysisCancelled):
            ma.meta_analysis(frame, recipe("eterogeneo", "PM"), cancel=cancel)
        self.assertEqual(cancel.calls, 7)  # stopped inside the cumulative loop, before the figure
        ma.meta_analysis(frame, recipe("eterogeneo", "PM"), cancel=threading.Event())

    def test_step_not_pooled_keeps_its_row(self):
        frame = simple([0., 1., 2.], order=[1, 2, 3])
        original = ma._pool
        calls = []

        def failing(scaled, index, *args):
            calls.append(len(index))
            if len(index) == 2:
                raise FieldError(ma.MODEL, "Pooling model: the Paule–Mandel estimate of tau² did not converge.")
            return original(scaled, index, *args)

        with mock.patch.object(ma, "_pool", failing):
            sheet = ma.meta_analysis(frame, {**BASE, mc.CUMULATIVE: True, mc.ORDER_COLUMN: "o"}).tables[mc.SHEET]
        self.assertTrue(np.isnan(sheet["Estimate"].iloc[1]))
        self.assertEqual(sheet["Note"].iloc[1], "Not calculated: Pooling model: the Paule–Mandel estimate of tau² did "
                                                "not converge.")
        self.assertTrue(np.isfinite(sheet["Estimate"].iloc[2]))


class BaseReferenceTests(unittest.TestCase):
    """References written by tests/data/meta_cumulative/base_senza_cumulativa.py with the 0.152 base (74915f7c)."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("meta_cumulative_base", DATA / "base_senza_cumulativa.py")
        cls.base = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.base)
        cls.reference = json.loads((DATA / "base-senza-cumulativa.json").read_text(encoding="utf-8"))

    def assert_legacy_sheets(self, result, name, context):
        actual = self.base.sheets(result)
        expected = self.reference[name]
        # The 0.152 engine itself differs by one ULP from the saved reference on other builds.
        self.assertEqual(list(actual), list(expected), context)
        for sheet, rows in expected.items():
            self.assertEqual(len(actual[sheet]), len(rows), context)
            for actual_row, expected_row in zip(actual[sheet], rows, strict=True):
                self.assertEqual(list(actual_row), list(expected_row), context)
                for column, value in expected_row.items():
                    cell = actual_row[column]
                    if (isinstance(cell, float) and isinstance(value, float) and math.isfinite(value)
                            and abs(cell - value) <= math.ulp(value)):
                        actual_row[column] = value
        self.assertEqual(actual, expected, context)

    def test_without_the_option_the_base_sheets_are_unchanged_cell_for_cell(self):
        for name, frame, options in self.base.cases():
            for off in ({}, {mc.CUMULATIVE: False}, {mc.CUMULATIVE: False, mc.ORDER_COLUMN: "anno"}):
                result = ma.meta_analysis(frame, {**options, **off})
                self.assert_legacy_sheets(result, name, f"{name} {off}")
                self.assertFalse(hasattr(result.figure.axes[0], "_tramastat_meta_cumulative"))

    def test_project_saved_by_0152_reopens_with_the_same_sheets(self):
        from analisi.data import load_project
        project = load_project(DATA / "progetto-0152.alab")
        self.assertEqual(list(project), [name for name, _frame, _options in self.base.cases()])
        for name, dataset in project.items():
            (method, options), = dataset.analyses
            self.assertEqual(method, ma.META_ANALYSIS)
            self.assertFalse(mc.active(options))
            self.assert_legacy_sheets(ma.meta_analysis(dataset.raw, options), name, name)


class ExampleProjectTests(unittest.TestCase):
    def test_example_project_reopens_and_recalculates_to_the_guide_numbers(self):
        from analisi.data import load_project
        project = load_project(ROOT.parent / "docs" / "examples" / "Meta-analisi-cumulativa.alab")
        self.assertEqual(list(project), ["Studi", "Rapporti"])
        for name, dataset in project.items():
            self.assertEqual([method for method, _options in dataset.analyses], [ma.META_ANALYSIS, plot.METHOD])
            self.assertEqual(dataset.analysis_sources[1].table, mc.SHEET)
            self.assertEqual(dataset.analysis_sources[1].analysis_id, dataset.analysis_ids[0])
            tables = ma.meta_analysis(dataset.raw, dataset.analyses[0][1]).tables
            sheet = tables[mc.SHEET]
            self.assertEqual(sheet["Estimate"].iloc[-1], tables[ma.POOLED_SHEET]["Estimate"].iloc[0], name)
        sheet = ma.meta_analysis(project["Studi"].raw, project["Studi"].analyses[0][1]).tables[mc.SHEET]
        self.assertEqual(sheet["Source row"].tolist(), [2, 4, 1, 3])
        self.assertEqual(sheet["Study added"].tolist(), ["Studio $", "Quarto", "Studio $", "Terzo"])
        self.assertEqual(sheet["Estimate"].tolist()[:2] + sheet["Estimate"].tolist()[3:], [0.0, 1.5, 2.0])
        self.assertEqual(sheet["Q"].tolist()[1:], [18.0, 34.666666666666664, 40.0])


class GraphTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def figure(self, frame, options):
        sheet = ma.meta_analysis(frame, options).tables[mc.SHEET]
        return plot.graph(sheet.copy(deep=True)).figure, sheet

    def test_difference_rows_reference_and_literal_labels(self):
        figure, sheet = self.figure(adapter.frame(), {**adapter.CASES["comune"], **adapter.ORDER})
        axes = figure.axes[0]
        labels = [text.get_text() for text in axes.get_yticklabels()]
        self.assertEqual(labels, ["1. + Studio $ (row 2)", "2. + Quarto (row 4)", "3. + Studio $ (row 1)",
                                  "4. + Terzo (row 3)"])
        self.assertTrue(all(not text.get_parse_math() for text in axes.get_yticklabels()))
        self.assertEqual(axes.get_xscale(), "linear")
        artists = axes._tramastat_meta_cumulative
        self.assertEqual(artists["reference"].get_xdata()[0], 0.0)
        self.assertEqual(artists["final"].get_xdata()[0], sheet["Estimate"].iloc[-1])
        self.assertEqual(list(artists["first"].get_xdata()), [sheet["Estimate"].iloc[0]])
        self.assertEqual(list(artists["points"].get_xdata()), sheet["Estimate"].iloc[1:-1].tolist())
        segments = artists["intervals"].get_segments()
        self.assertEqual([(segment[0][0], segment[1][0]) for segment in segments],
                         list(zip(sheet["Lower"], sheet["Upper"])))
        self.assertLess(axes.get_ylim()[1], axes.get_ylim()[0])  # step 1 on top
        buffer = io.StringIO()
        figure.savefig(buffer, format="svg")
        for gid in (plot.GID_INTERVALS, plot.GID_POINTS, plot.GID_FIRST, plot.GID_FINAL, plot.GID_REFERENCE):
            self.assertIn(f'id="{gid}"', buffer.getvalue())

    def test_ratio_on_a_log_axis_with_reference_one(self):
        figure, _ = self.figure(adapter.frame(), {**adapter.CASES["pm_rapporti"], **adapter.ORDER})
        axes = figure.axes[0]
        self.assertEqual(axes.get_xscale(), "log")
        self.assertEqual(axes._tramastat_meta_cumulative["reference"].get_xdata()[0], 1.0)
        self.assertEqual(axes.get_xlabel(), "Ratio (log10 scale)")

    def test_italian_text_and_missing_sheet(self):
        set_language("it")
        figure, _ = self.figure(adapter.frame(), {**adapter.CASES["comune"], **adapter.ORDER})
        axes = figure.axes[0]
        self.assertEqual(axes.get_title(), "Meta-analisi cumulativa")
        self.assertEqual(axes.get_yticklabels()[0].get_text(), "1. + Studio $ (riga 2)")
        with self.assertRaises(FieldError):
            plot.graph(pd.DataFrame({"x": [1]}))

    def test_step_not_calculated_is_named(self):
        sheet = ma.meta_analysis(simple([0., 1., 2.]), {**BASE, mc.CUMULATIVE: True}).tables[mc.SHEET]
        sheet.loc[1, ["Estimate", "Lower", "Upper"]] = np.nan
        axes = plot.graph(sheet).figure.axes[0]
        self.assertTrue(axes.get_yticklabels()[1].get_text().endswith("not calculated"))
        self.assertEqual(len(axes._tramastat_meta_cumulative["intervals"].get_segments()), 2)


if __name__ == "__main__":
    unittest.main()
