"""Verify analysis-output formatting against the real metric and value layouts."""

import unittest

import numpy as np
import pandas as pd

from analisi import result_display as output
from analisi.i18n import active_language, set_language
from analisi.workbench import analyse
from tests.test_survival_comparisons import BASE as SURVIVAL_OPTIONS, fixture as survival_frame
from tests.test_ttest_inputs import COLUMNS, WIDE

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


SURVIVAL = "Kaplan–Meier survival"
NONLINEAR = "Nonlinear regression"
TEST_OPTIONS = {**COLUMNS, "Design": "Paired", "Show paired t-test details": True}
DISPLAY = {output.DIGITS: 4, output.P_STYLE: output.VALUE_AND_STARS}


def nonlinear_frame():
    time = np.repeat(np.arange(6, dtype=float), 2)
    return pd.DataFrame({"X": time, "Y": 1 + 8*np.exp(-.4*time) + np.tile([-.17, .13], 6)})


NONLINEAR_OPTIONS = {"X": "X", "Y columns": ["Y"], "Model": "One-phase decay", "Replicate lack of fit": True}


@unittest.skipIf(QApplication is None, "PySide6 is not importable")
class ReportDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-report-display", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")

    def test_breakpoint_components_have_bilingual_labels_and_copy_full_precision(self):
        from PySide6.QtCore import Qt
        from tests.test_breakpoint_profile import LEVEL, OPTIONS, SHEET, local_minimum_example
        from trama_qt.models import FrameModel
        from trama_qt.result_tabs import result_cells, result_labels

        report = analyse(NONLINEAR, local_minimum_example(), {**OPTIONS, LEVEL: 65}).tables[SHEET]
        for language, title, lower, selected, status in (
            ("en", "Breakpoint confidence set", "Lower limit", "Yes", "Data bound"),
            ("it", "Insieme di confidenza del punto di cambio", "Limite inferiore", "Sì", "Limite dai dati"),
        ):
            set_language(language)
            caption, headers = result_labels(NONLINEAR, SHEET, report)
            self.assertEqual(caption, title)
            display = result_cells(NONLINEAR, SHEET, report)
            model = FrameModel(display, header_labels=headers)
            self.assertEqual(model.headerData(1, Qt.Orientation.Horizontal), lower)
            self.assertEqual(model.index(0, 3).data(), selected)
            self.assertEqual(model.index(2, 5).data(), status)
            self.assertEqual(float(model.plain_text(0, 1).replace(",", ".")), report.at[1, "Lower limit"])

    def test_p_value_row_is_formatted_in_both_short_and_multiresponse_reports(self):
        from trama_qt.models import FrameModel

        paired = analyse("t-test", WIDE, TEST_OPTIONS).tables["t-test"]
        paired_model = FrameModel(paired, result_display=output.renderer("t-test", DISPLAY))
        for label in ("p", "Pairing p (positive association)"):
            index = paired.index.get_loc(label)
            self.assertIn("(", paired_model.index(index, 1).data())
            self.assertEqual(float(paired_model.plain_text(index, 1)), paired.at[label, "Value"])
        self.assertNotIn("(", paired_model.index(paired.index.get_loc("Mean first"), 1).data())

        frame = survival_frame()
        frame["Event copy"] = frame[SURVIVAL_OPTIONS["Event"]]
        options = dict(SURVIVAL_OPTIONS)
        options["Event columns"] = [options.pop("Event"), "Event copy"]
        options["Grouping variables"] = [options.pop("Group")]
        table = analyse(SURVIVAL, frame, options).tables["Log-rank test"]
        p_rows = np.flatnonzero(table["Metric"].eq("p").to_numpy())
        self.assertEqual(len(p_rows), 2)
        model = FrameModel(table, result_display=output.renderer(SURVIVAL, DISPLAY))
        value_column = table.columns.get_loc("Value") + 1
        for row in p_rows:
            self.assertIn("(", model.index(int(row), value_column).data())
            self.assertEqual(float(model.plain_text(int(row), value_column)), table.at[row, "Value"])

    def test_nonlinear_parameters_and_diagnostics_use_independent_formats(self):
        from trama_qt.models import FrameModel

        frame = nonlinear_frame()
        original = analyse(NONLINEAR, frame, NONLINEAR_OPTIONS)
        styled = analyse(NONLINEAR, frame, {**NONLINEAR_OPTIONS, **DISPLAY})
        self.assertEqual(list(original.tables), list(styled.tables))
        render = output.renderer(NONLINEAR, DISPLAY)
        for title, table in styled.tables.items():
            pd.testing.assert_frame_equal(table, original.tables[title], check_exact=True)
        parameters = next(table for title, table in styled.tables.items() if title.startswith("Parameters:"))
        estimate = parameters.columns.get_loc("Estimate") + 1
        model = FrameModel(parameters, result_display=render)
        self.assertEqual(model.index(0, estimate).data(), f'{parameters["Estimate"].iloc[0]:.4g}')
        diagnosis = next(table for title, table in styled.tables.items() if title.startswith("Replicate lack of fit"))
        model = FrameModel(diagnosis, result_display=render)
        self.assertIn("(", model.index(diagnosis.index.get_loc("p"), 1).data())
        self.assertIsNone(render("At risk", np.int64(12857)))

    def test_output_controls_restore_and_default_keys_are_omitted(self):
        from trama_qt.analysis_dialog import AnalysisDialog

        examples = (("t-test", WIDE, TEST_OPTIONS), (NONLINEAR, nonlinear_frame(), NONLINEAR_OPTIONS),
                    (SURVIVAL, survival_frame(), SURVIVAL_OPTIONS))
        for method, frame, options in examples:
            with self.subTest(method=method):
                dialog = AnalysisDialog(None, frame, current=(method, {**options, **DISPLAY}), only=method)
                self.addCleanup(dialog.deleteLater)
                values = dialog.options()
                self.assertEqual({key: values[key] for key in DISPLAY}, DISPLAY)
                dialog.controls[output.DIGITS][1].setText("0")
                style = dialog.controls[output.P_STYLE][1]
                style.setCurrentIndex(style.findData(output.AUTO))
                self.assertFalse(output.OPTIONS.keys() & dialog.options().keys())

    def test_clustering_precision_formats_values_and_keeps_counts_and_copy(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.models import FrameModel

        frame = pd.DataFrame({"X": [0., 2., 4.], "Y": [0., 3., 2.]})
        for method in ("Hierarchical clustering", "K-means clustering", "K-means model selection"):
            with self.subTest(method=method):
                dialog = AnalysisDialog(None, frame, current=(method, {"Variables": ["X", "Y"], output.DIGITS: 3}),
                                        only=method)
                self.addCleanup(dialog.deleteLater)
                self.assertEqual(dialog.options()[output.DIGITS], 3)
                self.assertNotIn(output.P_STYLE, dialog.controls)
                dialog.controls[output.DIGITS][1].setText("0")
                self.assertNotIn(output.DIGITS, dialog.options())

        distance = np.sqrt(2.)
        merges = pd.DataFrame({"Node A": [1001.], "Node B": [2001.], "Distance": [distance], "Count": [1024.]})
        render = output.renderer("Hierarchical clustering", {output.DIGITS: 3}, table="Row Merges")
        model = FrameModel(merges, result_display=render)
        self.assertEqual([model.index(0, c).data() for c in range(1, 5)], ["1001", "2001", "1.41", "1024"])
        self.assertEqual(float(model.plain_text(0, 3)), distance)
        self.assertEqual(merges.at[0, "Distance"], distance)
        self.assertEqual(output.renderer("K-means clustering", {output.DIGITS: 3})("p", distance), "1.41")
