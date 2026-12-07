"""Subgroups page of Meta-analysis of effect estimates in the Qt dialog and the translated subgroup sheets, offscreen:
no subgroup key without a column, the base fields that the heterogeneity model replaces, the singleton hint that
disables separate tau², the order list with its keys, the saved recipe, Italian captions and every digit on screen.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
from pathlib import Path
import unittest

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import numpy as np
import pandas as pd

from analisi import meta_analysis as ma
from analisi import meta_subgroups as ms
from analisi.i18n import set_language

DATA = Path(__file__).resolve().parent / "data" / "meta_subgroups"
BASE = {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se", ma.MEASURE: ma.DIFFERENCE}


def _frame():
    frame = pd.read_csv(DATA / "dati" / "varianze-diverse.csv", dtype={"gruppo": str, "studio": str})
    frame = frame[frame["dataset"] == "singleton"].reset_index(drop=True)
    return pd.DataFrame({"studio": frame["studio"], "gruppo": frame["gruppo"], "y": frame["y"],
                         "se": np.sqrt(frame["v"])})


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class SubgroupPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.frame = _frame()

    def setUp(self):
        ms.clear_cache()

    def tearDown(self):
        set_language("en")

    def dialog(self, options=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frame, current=(ma.META_ANALYSIS, {**BASE, **(options or {})}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    @staticmethod
    def choose(box, value):
        box.setCurrentIndex(box.findData(value))

    def tab_titles(self, dialog):
        return [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]

    def test_page_without_a_column_adds_no_key_and_leaves_the_base_fields(self):
        dialog = self.dialog()
        self.assertIn("Subgroups", self.tab_titles(dialog))
        editor = dialog.meta_subgroups
        self.assertIsNotNone(editor)
        self.assertEqual(editor.options(), {})
        self.assertFalse(any(key in dialog.options() for key in ms.FIELDS))
        for name in (ma.MODEL, ma.INTERVAL, ma.LEAVE_ONE_OUT):
            self.assertTrue(dialog.controls[name][1].isEnabled(), name)
        self.assertTrue(editor.model.isHidden())

    def test_a_column_replaces_the_pooling_fields_and_reads_the_levels(self):
        dialog = self.dialog()
        editor = dialog.meta_subgroups
        self.choose(editor.column, "gruppo")
        self.app.processEvents()
        for name in (ma.MODEL, ma.INTERVAL, ma.LEAVE_ONE_OUT):
            self.assertFalse(dialog.controls[name][1].isEnabled(), name)
        self.assertEqual(editor.order.values(), ["Alpha", "Beta", "Gamma"])
        options = dialog.options()
        self.assertEqual(options[ms.SUBGROUP], "gruppo")
        self.assertEqual(options[ms.HETEROGENEITY], ms.SHARED)
        self.assertEqual(options[ms.ORDER], ["Alpha", "Beta", "Gamma"])

    def test_singleton_disables_separate_tau2_and_names_the_subgroup(self):
        dialog = self.dialog({ms.SUBGROUP: "gruppo"})
        editor = dialog.meta_subgroups
        item = editor.model.model().item(editor.model.findData(ms.SEPARATE))
        self.assertFalse(item.isEnabled())
        self.assertFalse(editor.singleton_note.isHidden())
        self.assertIn("Gamma", editor.singleton_note.text())

    def test_order_moves_with_alt_arrows_and_restore_and_is_saved(self):
        dialog = self.dialog({ms.SUBGROUP: "gruppo"})
        order = dialog.meta_subgroups.order
        order.list.setCurrentRow(2)
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(order.values(), ["Alpha", "Gamma", "Beta"])
        self.assertEqual(dialog.options()[ms.ORDER], ["Alpha", "Gamma", "Beta"])
        order.restore()
        self.assertEqual(order.values(), ["Alpha", "Beta", "Gamma"])
        saved = self.dialog({ms.SUBGROUP: "gruppo", ms.ORDER: ["Gamma", "Alpha", "Beta"],
                             ms.HETEROGENEITY: ms.COMMON, ms.PAIRWISE: True})
        self.assertEqual(saved.meta_subgroups.order.values(), ["Gamma", "Alpha", "Beta"])
        self.assertEqual(saved.meta_subgroups.model.currentData(), ms.COMMON)
        self.assertTrue(saved.meta_subgroups.pairwise.isChecked())

    def test_other_methods_have_no_subgroup_page(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from analisi.meta_regression import METHOD as META_REGRESSION
        dialog = AnalysisDialog(None, self.frame, current=(META_REGRESSION, {}))
        self.addCleanup(dialog.deleteLater)
        self.assertIsNone(dialog.meta_subgroups)
        self.assertNotIn("Subgroups", self.tab_titles(dialog))

    def test_italian_captions(self):
        set_language("it")
        dialog = self.dialog({ms.SUBGROUP: "gruppo"})
        self.assertIn("Sottogruppi", self.tab_titles(dialog))
        editor = dialog.meta_subgroups
        self.assertEqual(editor.model.itemText(editor.model.findData(ms.SEPARATE)),
                         "Tau² separata per sottogruppo (REML)")
        self.assertIn("Gamma", editor.singleton_note.text())


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class SubgroupSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        ms.clear_cache()
        cls.tables = ma.meta_analysis(_frame(), {**BASE, ms.SUBGROUP: "gruppo", ms.HETEROGENEITY: ms.SHARED,
                                                 ms.PAIRWISE: True, ma.PREDICTION: True}).tables

    def tearDown(self):
        set_language("en")

    def test_italian_titles_headers_and_words_keep_the_frames(self):
        from trama_qt.result_tabs import result_cells, result_labels
        set_language("it")
        frame = self.tables[ms.SUMMARY_SHEET]
        caption, headers = result_labels(ma.META_ANALYSIS, ms.SUMMARY_SHEET, frame)
        self.assertEqual(caption, "Sottogruppi")
        self.assertEqual(headers["SE (model scale)"], "ES (scala del modello)")
        shown = result_cells(ma.META_ANALYSIS, ms.SUMMARY_SHEET, frame)
        self.assertEqual(shown["Estimate"].tolist(), frame["Estimate"].tolist())
        self.assertNotEqual(shown["Prediction status"].tolist(), frame["Prediction status"].tolist())
        self.assertIn(ms.PI_FEW, frame["Prediction status"].tolist(), "the canonical frame changed")
        caption, _ = result_labels(ma.META_ANALYSIS, ms.DIFFERENCES_SHEET, self.tables[ms.DIFFERENCES_SHEET])
        self.assertEqual(caption, "Differenze tra sottogruppi")

    def test_english_view_is_the_frame(self):
        from trama_qt.result_tabs import result_cells, result_labels
        frame = self.tables[ms.SUMMARY_SHEET]
        self.assertEqual(result_labels(ma.META_ANALYSIS, ms.SUMMARY_SHEET, frame)[0], ms.SUMMARY_SHEET)
        self.assertIs(result_cells(ma.META_ANALYSIS, ms.SUMMARY_SHEET, frame), frame)

    def test_every_digit_is_shown(self):
        from trama_qt.models import FrameModel
        frame = self.tables[ms.SUMMARY_SHEET]
        model = FrameModel(frame)
        column = list(frame.columns).index("SE (model scale)") + 1
        for row in range(len(frame)):
            text = model.data(model.index(row, column))
            self.assertEqual(float(text.replace(",", "")), float(frame["SE (model scale)"].iloc[row]))


if __name__ == "__main__":
    unittest.main()
