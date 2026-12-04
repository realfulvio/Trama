"""The ordinary ANOVA dialog keeps Fligner–Killeen on Diagnostics/Assumptions."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi import variance_assumptions
from analisi.i18n import set_language, tr
from trama_qt.analysis_dialog import AnalysisDialog


class FlignerDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("en")

    def test_the_check_is_off_and_welch_keeps_it_without_showing_the_tab(self):
        frame = pd.DataFrame({"Y": [1.0, 2, 3, 4, 5, 6], "Group": ["a", "a", "b", "b", "c", "c"]})
        dialog = AnalysisDialog(None, frame, current=("One-way ANOVA", {}))
        self.addCleanup(dialog.deleteLater)
        titles = [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())]
        self.assertIn("Diagnostics/Assumptions", titles)
        box = dialog.controls[variance_assumptions.FLIGNER][1]
        self.assertFalse(box.isChecked())
        self.assertFalse(dialog.options()[variance_assumptions.FLIGNER])
        method = dialog.controls["Method"][1]
        method.setCurrentIndex(method.findData("Welch"))
        index = dialog.tabs.indexOf(dialog._variance_scroll)
        self.assertFalse(dialog.tabs.isTabVisible(index))
        box.setChecked(True)
        options = dialog.options()
        self.assertTrue(options[variance_assumptions.FLIGNER])
        self.assertEqual(options["Method"], "Welch")
        set_language("it")
        dialog.deleteLater()
        italian = AnalysisDialog(None, frame, current=("One-way ANOVA", {}))
        self.addCleanup(italian.deleteLater)
        self.assertIn(tr("variance.assumptions.tab"),
                      [italian.tabs.tabText(i) for i in range(italian.tabs.count())])
        self.assertEqual(italian.rows[variance_assumptions.FLIGNER][0].text(),
                         "Fligner–Killeen (omogeneità delle varianze)")
