"""Shewhart control charts (I–MR and X̄–R): the delivered oracle and verifier, rational limits, the sequence and its
gaps, phases, subgroups, the signal rules, degenerate references, refusals, Italian words and the two linked graphs.
"""
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

from analisi import control_chart as cc
from analisi import control_chart_labels as labels
from analisi import control_chart_plot as plot
from analisi.field_error import FieldError
from analisi.i18n import set_language
from analisi.workbench import analyse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "control_chart"
sys.path.insert(0, str(ROOT))
import control_chart_adapter as adapter  # noqa: E402

sys.path.insert(0, str(DATA))
import verifica  # noqa: E402


def imr(values, phases=None, **options):
    """A worksheet of one measurement with a phase column; the first half is the reference by default."""
    count = len(values)
    if phases is None:
        phases = ["ref"] * (count // 2) + ["mon"] * (count - count // 2)
    frame = pd.DataFrame({"ID": [f"P{i + 1:02d}" for i in range(count)], "Phase": phases, "X": values})
    recipe = {cc.CHART: cc.IMR, cc.VALUES: "X", cc.PHASE: "Phase", cc.REFERENCE: "ref", cc.MONITORING: "mon",
              cc.ID: "ID", **options}
    return frame, recipe


def run(frame, recipe):
    return cc.run(frame, recipe)


class OracleTests(unittest.TestCase):
    def test_delivered_cases_pass_the_verifier(self):
        found = adapter.candidate(adapter.engine_tables(cc.IMR), adapter.engine_tables(cc.XBAR))
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        verifica.compare(expected, found, "risultati")

    def test_limits_are_the_rational_values_rounded_once(self):
        values = [Fraction(v) for v in ("10", "11", "10", "9", "10", "11", "9", "10")]
        mean = sum(values) / len(values)
        mrbar = sum(abs(b - a) for a, b in zip(values, values[1:])) / 7
        width = 3 * mrbar / Fraction("1.128")
        _tables, _plan, estimate = run(adapter.frame("individuali"), adapter.RECIPES[cc.IMR])
        self.assertEqual((estimate.location.center, estimate.location.lower, estimate.location.upper),
                         (float(mean), float(mean - width), float(mean + width)))
        self.assertEqual((estimate.dispersion.center, estimate.dispersion.lower, estimate.dispersion.upper),
                         (float(mrbar), 0.0, float(Fraction("3.267") * mrbar)))
        self.assertEqual(estimate.sigma, float(mrbar / Fraction("1.128")))
        lots = adapter.frame("sottogruppi").groupby("Lotto")["Valore"]
        base = [[Fraction(repr(float(v))) for v in lots.get_group(lot)] for lot in "ABCD"]
        center = sum(sum(lot) for lot in base) / 12
        rbar = sum(max(lot) - min(lot) for lot in base) / 4
        _tables, _plan, estimate = run(adapter.frame("sottogruppi"), adapter.RECIPES[cc.XBAR])
        self.assertEqual((estimate.location.center, estimate.location.lower, estimate.location.upper),
                         (float(center), float(center - Fraction("1.023") * rbar),
                          float(center + Fraction("1.023") * rbar)))
        self.assertEqual(estimate.location.lower, 8.037333333333333)  # the oracle, to the last digit
        self.assertEqual(estimate.dispersion.upper, float(Fraction("2.574") * rbar))

    def test_exact_means_do_not_overflow_or_lose_small_terms(self):
        frame, recipe = imr([8e307, -8e307, 8e307, -8e307, 1.0, 2.0], phases=["ref"] * 4 + ["mon"] * 2)
        _tables, _plan, estimate = run(frame, recipe)
        self.assertEqual(estimate.location.center, 0.0)
        self.assertEqual(estimate.location.upper, math.inf)  # beyond the doubles, not an error
        frame, recipe = imr([1e16, 1.0, -1e16, 1.0, 5.0, 5.0], phases=["ref"] * 4 + ["mon"] * 2)
        _tables, _plan, estimate = run(frame, recipe)
        self.assertEqual(estimate.location.center, 0.5)

    def test_tables_and_settings(self):
        tables, _plan, _estimate = run(adapter.frame("individuali"), adapter.RECIPES[cc.IMR])
        self.assertEqual(list(tables), list(cc.SHEETS))
        settings = tables[cc.SETTINGS_SHEET]["Value"]
        self.assertEqual(settings["Reference interval"], "1–8")
        self.assertEqual(settings["Monitoring interval"], "9–19")
        self.assertEqual(settings["Order"], "Worksheet order")
        self.assertEqual(settings["Points"], 19)
        statistics = tables[cc.STATISTICS]["Value"]
        self.assertEqual((statistics["Gaps"], statistics["Signal points"], statistics["Omitted rows"]), (1, 2, 1))
        omitted = tables[cc.OMITTED]
        self.assertEqual(omitted["Reason"].tolist(), ["Valore: missing"])
        self.assertEqual(int(omitted["Position"].iloc[0]), 11)
        signals = tables[cc.SIGNALS]
        self.assertEqual(signals["Rule"].tolist(), [cc.BEYOND_UCL, cc.RUN_ABOVE])
        self.assertEqual(signals["Point"].tolist(), ["I10", "I19"])

    def test_subgroups_keep_the_gap_and_report_n(self):
        tables, plan, _estimate = run(adapter.frame("sottogruppi"), adapter.RECIPES[cc.XBAR])
        points = tables[cc.POINTS]
        self.assertEqual(points["Point"].tolist(), list("ABCDEFG"))
        self.assertEqual(points["Source rows"].tolist(), ["1–3", "4–6", "7–9", "10–12", "13–15", "16–18", "19–21"])
        self.assertTrue(math.isnan(points["Subgroup mean"].iloc[5]))
        self.assertEqual(points["Status"].iloc[5], cc.GAP)
        omitted = tables[cc.OMITTED]
        subgroup = omitted[omitted["Kind"] == cc.SUBGROUP_KIND].iloc[0]
        self.assertEqual((subgroup["Point"], int(subgroup["Position"]), int(subgroup["n expected"]),
                          int(subgroup["n valid"]), subgroup["Reason"]), ("F", 6, 3, 2, cc.INCOMPLETE))
        identities = points.attrs[cc.ROWS_ATTR]
        self.assertEqual(identities[4], ("base:13", "base:14", "base:15"))


class SequenceTests(unittest.TestCase):
    def test_value_on_the_limit_is_not_a_signal(self):
        frame, recipe = imr([10., 11., 10., 9., 10., 11., 9., 10., 0., 0.], phases=["ref"] * 8 + ["mon"] * 2)
        _tables, _plan, estimate = run(frame, recipe)
        upper = estimate.location.upper
        frame.loc[8, "X"] = upper
        frame.loc[9, "X"] = np.nextafter(upper, np.inf)
        tables, _plan, estimate = run(frame, recipe)
        self.assertEqual(estimate.location.upper, upper)  # the monitoring rows do not move the limits
        self.assertEqual(list(estimate.value_signal[8:]), ["", cc.ABOVE])

    def test_negative_lower_limit(self):
        frame, recipe = imr([0.5, 3.0, 0.2, 2.8, 0.4, 3.1, 1.0, 2.0])
        _tables, _plan, estimate = run(frame, recipe)
        self.assertLess(estimate.location.lower, 0)

    def test_phase_must_be_contiguous(self):
        frame, recipe = imr([10, 11, 10, 9, 10, 11], phases=["ref", "ref", "mon", "ref", "mon", "mon"])
        with self.assertRaises(FieldError) as caught:
            run(frame, recipe)
        self.assertEqual(caught.exception.field, cc.PHASE)
        self.assertIn("worksheet row 4", str(caught.exception))

    def test_constant_reference_gives_degenerate_limits(self):
        frame, recipe = imr([5, 5, 5, 5, 5, 5, 5.5], phases=["ref"] * 6 + ["mon"])
        result = analyse(cc.METHOD, frame, recipe)
        limits = result.tables[cc.LIMITS]
        self.assertEqual(limits[["Center", "LCL", "UCL"]].iloc[0].tolist(), [5.0, 5.0, 5.0])
        self.assertEqual(limits["Note"].iloc[0], cc.DEGENERATE)
        self.assertEqual(result.notices, (cc.DEGENERATE_NOTICE,))
        points = result.tables[cc.POINTS]
        self.assertEqual(points["Value signal"].tolist(), [""] * 6 + [cc.ABOVE])
        self.assertEqual(points["Dispersion signal"].iloc[6], "")  # no MR at the change of phase

    def test_blank_middle_row_is_a_gap_that_breaks_the_moving_range(self):
        frame = pd.DataFrame({"Phase": ["ref"] * 4 + [None] + ["ref"] * 3 + ["mon"] * 2,
                              "X": [10, 11, 10, 9, None, 10, 11, 9, 10, 12]})
        recipe = {cc.CHART: cc.IMR, cc.VALUES: "X", cc.PHASE: "Phase", cc.REFERENCE: "ref", cc.MONITORING: "mon"}
        tables, plan, estimate = run(frame, recipe)
        self.assertEqual(len(plan.sequence), 10)
        self.assertTrue(np.isnan(estimate.spread[4]) and np.isnan(estimate.spread[5]))
        self.assertEqual(estimate.reference_spreads, 5)
        omitted = tables[cc.OMITTED]
        self.assertEqual(omitted["Reason"].iloc[0], "X: missing; Phase: phase missing")
        self.assertEqual(omitted["Point"].iloc[0], "5")  # no identifier: the worksheet row

    def test_excluded_and_text_cells_are_gaps(self):
        frame, recipe = imr([10, 11, "abc", 9, 10, 11, 9, 10, 10, 10])
        frame.attrs["excluded_cells"] = [(5, "X")]
        tables, _plan, estimate = run(frame, recipe)
        self.assertEqual(tables[cc.OMITTED]["Reason"].tolist(), ["X: not a number", "X: excluded"])
        self.assertEqual(int((tables[cc.POINTS]["Status"] == cc.GAP).sum()), 2)

    def test_too_few_moving_ranges(self):
        frame, recipe = imr([10, None, 11, None, 12, 13])
        with self.assertRaises(FieldError) as caught:
            run(frame, recipe)
        self.assertEqual(caught.exception.field, cc.VALUES)
        self.assertIn("0 valid moving ranges", str(caught.exception))

    def test_order_column_with_ties_and_missing_keys(self):
        frame = pd.DataFrame({"Phase": ["ref"] * 6 + ["mon"] * 2, "T": [3, 1, 2, 2, None, 4, 5, 6],
                              "X": [1., 2., 3., 4., 5., 6., 7., 8.]})
        recipe = {cc.CHART: cc.IMR, cc.VALUES: "X", cc.PHASE: "Phase", cc.REFERENCE: "ref", cc.MONITORING: "mon",
                  cc.ORDER: "T"}
        tables, plan, _estimate = run(frame, recipe)
        self.assertEqual(plan.sequence.tolist(), [1, 2, 3, 0, 5, 6, 7])  # ties keep the worksheet order
        self.assertEqual(tables[cc.OMITTED]["Reason"].tolist(), ["T: order key missing"])
        self.assertIsNone(tables[cc.OMITTED]["Position"].iloc[0] if not pd.isna(tables[cc.OMITTED]["Position"].iloc[0])
                          else None)
        with self.assertRaises(FieldError):
            run(frame.assign(T=list("abcdefgh")), recipe)

    def test_eight_on_one_side_resets(self):
        values = [10, 11, 9, 10, 11, 9, 10, 10] + [10.5] * 7 + [10] + [10.5] * 8
        frame, recipe = imr(values, phases=["ref"] * 8 + ["mon"] * 16, **{cc.RULE8: True})
        _tables, _plan, estimate = run(frame, recipe)
        self.assertEqual(np.flatnonzero(estimate.run).tolist(), [23])  # 7, then the center, then 8
        frame.loc[20, "X"] = None
        _tables, _plan, estimate = run(frame, recipe)
        self.assertFalse(estimate.run.any())
        recipe[cc.RULE8] = False
        frame.loc[20, "X"] = 10.5
        _tables, _plan, estimate = run(frame, recipe)
        self.assertFalse(estimate.run.any())
        below = [10, 11, 9, 10, 11, 9, 10, 10] + [9.5] * 8
        frame, recipe = imr(below, phases=["ref"] * 8 + ["mon"] * 8, **{cc.RULE8: True})
        tables, _plan, estimate = run(frame, recipe)
        self.assertEqual(estimate.run[-1], -1)
        self.assertEqual(tables[cc.SIGNALS]["Rule"].tolist(), [cc.RUN_BELOW])

    def test_run_does_not_cross_the_change_of_phase(self):
        values = [10, 11, 9, 10, 10.5, 10.5, 10.5, 10.5] + [10.5] * 7
        frame, recipe = imr(values, phases=["ref"] * 8 + ["mon"] * 7, **{cc.RULE8: True})
        _tables, _plan, estimate = run(frame, recipe)
        self.assertFalse(estimate.run.any())

    def test_monitoring_edit_keeps_the_limits(self):
        frame = adapter.frame("individuali")
        _tables, _plan, before = run(frame, adapter.RECIPES[cc.IMR])
        frame.loc[14, "Valore"] = 99.0
        _tables, _plan, after = run(frame, adapter.RECIPES[cc.IMR])
        self.assertEqual((before.location, before.dispersion), (after.location, after.dispersion))
        self.assertEqual(after.values[14], 99.0)
        frame.loc[2, "Valore"] = 12.0
        _tables, _plan, changed = run(frame, adapter.RECIPES[cc.IMR])
        self.assertNotEqual(changed.location, before.location)


class SubgroupTests(unittest.TestCase):
    def recipe(self, **options):
        return {**adapter.RECIPES[cc.XBAR], **options}

    def test_group_across_phases_is_refused(self):
        frame = adapter.frame("sottogruppi")
        frame.loc[12, "Fase"] = "base"
        frame.loc[13, "Lotto"] = "D"
        with self.assertRaises(FieldError) as caught:
            run(frame, self.recipe())
        self.assertEqual(caught.exception.field, cc.SUBGROUP)

    def test_group_in_two_stretches_is_refused(self):
        frame = adapter.frame("sottogruppi")
        frame.loc[4, "Lotto"] = "A"
        with self.assertRaises(FieldError) as caught:
            run(frame, self.recipe())
        self.assertIn("two separate stretches", str(caught.exception))

    def test_too_few_complete_reference_subgroups(self):
        frame = adapter.frame("sottogruppi")
        frame.loc[[1, 4, 7], "Valore"] = None
        with self.assertRaises(FieldError) as caught:
            run(frame, self.recipe())
        self.assertIn("1 complete subgroups", str(caught.exception))

    def test_oversize_group_and_constants(self):
        frame = adapter.frame("sottogruppi")
        plan = cc.check_options(frame, self.recipe(**{cc.SIZE: 2}))
        self.assertEqual([group.reason for group in plan.groups], [cc.OVERSIZE] * 7)
        with self.assertRaises(FieldError):
            cc.calculate(plan)
        frame = pd.DataFrame({"Fase": ["base"] * 10 + ["monitoraggio"] * 5, "Lotto": np.repeat(list("ABC"), 5),
                              "Valore": np.arange(15.)})
        _tables, _plan, estimate = run(frame, self.recipe(**{cc.SIZE: 5, cc.ID: None}))
        self.assertEqual(estimate.constants, cc.SUBGROUP_CONSTANTS[5])
        self.assertEqual(estimate.location.upper, 4.5 + 0.577 * 4.0)

    def test_size_must_be_two_to_ten(self):
        for size in (1, 11, 2.5, "x", True):
            with self.assertRaises(FieldError):
                cc.read_settings(adapter.frame("sottogruppi"), self.recipe(**{cc.SIZE: size}))

    def test_seven_and_more_have_a_lower_range_limit(self):
        rng = np.random.default_rng(4)
        frame = pd.DataFrame({"Fase": ["a"] * 21 + ["b"] * 7, "Lotto": np.repeat(np.arange(4), 7),
                              "Valore": rng.normal(10, 1, 28)})
        _tables, _plan, estimate = run(frame, {cc.CHART: cc.XBAR, cc.VALUES: "Valore", cc.PHASE: "Fase",
                                               cc.REFERENCE: "a", cc.MONITORING: "b", cc.SUBGROUP: "Lotto",
                                               cc.SIZE: 7})
        self.assertAlmostEqual(estimate.dispersion.lower, 0.076 * estimate.dispersion.center, places=15)


class RecipeTests(unittest.TestCase):
    def test_refusals(self):
        frame = adapter.frame("individuali")
        base = dict(adapter.RECIPES[cc.IMR])
        for change, field in (({cc.VALUES: None}, cc.VALUES), ({cc.VALUES: "gone"}, cc.VALUES),
                              ({cc.REFERENCE: "x"}, cc.REFERENCE), ({cc.MONITORING: "base"}, cc.MONITORING),
                              ({cc.CHART: "P chart"}, cc.CHART), ({cc.ORDER: "id"}, cc.ORDER),
                              ({cc.RULE8: "yes"}, cc.RULE8), ({cc.PHASE: "Valore"}, cc.PHASE)):
            with self.subTest(change=change), self.assertRaises(FieldError) as caught:
                cc.check(frame, {**base, **change})
            self.assertEqual(caught.exception.field, field)

    def test_numeric_phase_levels_and_defaults(self):
        frame = pd.DataFrame({"Stage": [1.0] * 5 + [2.0] * 3, "X": [3., 4., 3., 5., 4., 6., 3., 4.]})
        self.assertEqual(cc.levels(frame, "Stage"), ["1", "2"])
        self.assertEqual(cc.defaults(frame), {cc.PHASE: "Stage", cc.REFERENCE: "1", cc.MONITORING: "2",
                                              cc.VALUES: "X"})
        recipe = {cc.CHART: cc.IMR, cc.VALUES: "X", cc.PHASE: "Stage", cc.REFERENCE: 1, cc.MONITORING: "2"}
        tables, _plan, _estimate = run(frame, recipe)
        self.assertEqual(tables[cc.POINTS]["Phase value"].tolist(), ["1"] * 5 + ["2"] * 3)
        proposal = cc.defaults(adapter.frame("sottogruppi"))
        self.assertEqual(proposal, {cc.ID: "id", cc.PHASE: "Fase", cc.REFERENCE: "base",
                                    cc.MONITORING: "monitoraggio", cc.SUBGROUP: "Lotto", cc.VALUES: "Valore"})


class LabelTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_italian_words_and_literal_worksheet_text(self):
        tables, _plan, _estimate = run(adapter.frame("sottogruppi"), adapter.RECIPES[cc.XBAR])
        set_language("it")
        caption, headers = labels.labels(cc.OMITTED, tables[cc.OMITTED])
        self.assertEqual(caption, "Righe omesse")
        self.assertEqual(headers["n expected"], "n previsto")
        shown = labels.cells(cc.OMITTED, tables[cc.OMITTED])
        self.assertEqual(shown["Reason"].tolist(), ["Valore: vuota", "sottogruppo incompleto"])
        self.assertEqual(shown["Kind"].tolist(), ["Riga", "Sottogruppo"])
        points = labels.cells(cc.POINTS, tables[cc.POINTS])
        self.assertEqual(points["Phase value"].iloc[0], "base")
        self.assertEqual(points["Phase"].iloc[0], "Riferimento")
        settings = labels.cells(cc.SETTINGS_SHEET, tables[cc.SETTINGS_SHEET])
        self.assertEqual(settings.loc["Carta", "Value"], "Media e range per sottogruppi (X̄–R)")
        self.assertEqual(settings.loc["Colonna della fase", "Value"], "Fase")
        self.assertEqual([labels.labels(name)[0] for name in cc.SHEETS],
                         ["Statistiche", "Limiti", "Segnali", "Righe omesse", "Punti", "Impostazioni"])
        set_language("en")
        self.assertEqual(labels.labels(cc.STATISTICS)[0], "Statistics")


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.tables = adapter.engine_tables(cc.IMR)

    def test_two_graphs_share_the_axis_and_mark_the_gap(self):
        points = self.tables[cc.POINTS]
        figures = [plot.graph(method, points).figure for method in plot.METHODS]
        limits = {tuple(figure.axes[0].get_xlim()) for figure in figures}
        self.assertEqual(limits, {(0.5, 19.5)})
        for figure in figures:
            gids = {line.get_gid() for line in figure.axes[0].lines}
            self.assertTrue({plot.GID_CENTER, plot.GID_UCL, plot.GID_LCL, plot.GID_PHASE, plot.GID_GAPS} <= gids)
            gaps = next(line for line in figure.axes[0].lines if line.get_gid() == plot.GID_GAPS)
            self.assertEqual(gaps.get_xdata().tolist(), [11.0])
        values = figures[0].axes[0]
        beyond = next(line for line in values.lines if line.get_gid() == plot.GID_BEYOND)
        run_marks = next(line for line in values.lines if line.get_gid() == plot.GID_RUN)
        self.assertEqual((beyond.get_xdata().tolist(), run_marks.get_xdata().tolist()), ([10.0], [19.0]))
        legend = [text.get_text() for text in figures[0].legends[0].get_texts()]
        self.assertIn("UCL = 13.03951367781155", legend)
        self.assertIn("LCL = 6.96048632218845", legend)

    def test_legend_keeps_every_digit_and_fits_a_narrow_window(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        for language in ("en", "it"):
            set_language(language)
            for chart in (cc.IMR, cc.XBAR):
                points = adapter.engine_tables(chart)[cc.POINTS]
                for method in plot.METHODS:
                    for size in ((8, 5), (5.5, 4)):  # the page of a 1024×768 window is about 7 in wide
                        figure = plot.graph(method, points).figure
                        figure.set_size_inches(*size)
                        canvas = FigureCanvasAgg(figure)
                        canvas.draw()
                        legend = figure.legends[0].get_window_extent(canvas.get_renderer())
                        self.assertTrue(figure.bbox.x0 <= legend.x0 and legend.x1 <= figure.bbox.x1,
                                        (language, chart, method, size))
                        ticks = figure.axes[0].get_xticks()
                        self.assertTrue(all(float(tick).is_integer() for tick in ticks), ticks)
        set_language("en")

    def test_compact_chart_keeps_axis_caption_and_signal_marker_visible(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        set_language("it")
        self.addCleanup(set_language, "en")
        points = adapter.engine_tables(cc.XBAR)[cc.POINTS]
        figure = plot.graph(plot.DISPERSION_METHOD, points).figure
        figure.set_size_inches(7.55, 2.55)
        figure.set_dpi(150)
        canvas = FigureCanvasAgg(figure)
        canvas.draw()
        renderer = canvas.get_renderer()
        axes = figure.axes[0]
        caption = axes.yaxis.label.get_window_extent(renderer)
        marker = next(line for line in axes.lines if line.get_gid() == plot.GID_BEYOND)
        _, height = axes.transData.transform(marker.get_xydata()).T
        radius = renderer.points_to_pixels((marker.get_markersize() + marker.get_markeredgewidth()) / 2)
        self.assertGreaterEqual(caption.y0, figure.bbox.y0)
        self.assertLessEqual(caption.y1, figure.bbox.y1)
        self.assertGreaterEqual(height.min() - radius, axes.bbox.y0)
        self.assertLessEqual(height.max() + radius, axes.bbox.y1)

    def test_vector_exports_keep_the_gap(self):
        points = self.tables[cc.POINTS]
        figure = plot.graph(plot.VALUES_METHOD, points).figure
        plot.highlight(figure, 9)  # the ring is for the screen only
        svg = io.StringIO()
        figure.savefig(svg, format="svg")
        self.assertIn('id="spc-gaps', svg.getvalue())
        ids = __import__("re").findall(r' id="([^"]+)"', svg.getvalue())
        self.assertEqual(len(ids), len(set(ids)))  # a layout of the two charts refuses duplicate ids
        self.assertNotIn(plot.GID_SELECTED, svg.getvalue())
        pdf = io.BytesIO()
        figure.savefig(pdf, format="pdf")
        self.assertTrue(pdf.getvalue().startswith(b"%PDF"))

    def test_line_breaks_at_the_gap_and_the_phase(self):
        figure = plot.graph(plot.VALUES_METHOD, self.tables[cc.POINTS]).figure
        lines = [line for line in figure.axes[0].lines if str(line.get_gid()).startswith(plot.GID_LINE)]
        self.assertEqual(len(lines), 2)  # one per phase
        self.assertTrue(np.isnan(lines[1].get_ydata()).any())  # I11 breaks the monitoring line

    def test_nearest_and_highlight(self):
        figure = plot.graph(plot.VALUES_METHOD, self.tables[cc.POINTS]).figure
        figure.canvas.draw()
        axes = figure.axes[0]
        meta = getattr(figure, plot.ATTR_DATA)
        pixel = axes.transData.transform((10, 14))
        self.assertEqual(plot.nearest(meta, 10, 14, axes, pixel), 9)
        self.assertIsNone(plot.nearest(meta, 11, 7, axes, axes.transData.transform((11, 7))))
        plot.highlight(figure, 9)
        self.assertEqual(meta["selected"], 9)
        self.assertEqual(sum(line.get_gid() == plot.GID_SELECTED for line in axes.lines), 1)
        plot.highlight(figure, None)
        self.assertEqual(sum(line.get_gid() == plot.GID_SELECTED for line in axes.lines), 0)

    def test_wrong_sheet_is_refused(self):
        with self.assertRaises(FieldError):
            plot.graph(plot.VALUES_METHOD, self.tables[cc.LIMITS])


if __name__ == "__main__":
    unittest.main()
