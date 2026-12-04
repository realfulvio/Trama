"""Lepage shows Monte Carlo settings only for that method and does not enumerate on open."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi.i18n import set_language, tr
from analisi.lepage import METHOD, MONTE_CARLO, P_METHOD, PERMUTATIONS
from trama_qt.analysis_dialog import AnalysisDialog


class LepageDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("en")

    def test_exact_hides_the_monte_carlo_settings(self):
        frame = pd.DataFrame({"X": [1.0, 2, 3, 4, 5, 6], "Y": [2.0, 4, 5, 4, 6, 8],
                              "Group": ["a", "a", "b", "b", "c", "c"]})
        dialog = AnalysisDialog(None, frame, current=(METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        self.assertIn(PERMUTATIONS, dialog.hidden)
        method = dialog.controls[P_METHOD][1]
        method.setCurrentIndex(method.findData(MONTE_CARLO))
        self.assertNotIn(PERMUTATIONS, dialog.hidden)
        set_language("it")
        self.assertEqual(tr("lepage.method"), "Test di Lepage")
        italian = AnalysisDialog(None, frame, current=(METHOD, {}))
        self.addCleanup(italian.deleteLater)
        choice = italian.controls[P_METHOD][1]
        self.assertEqual(choice.itemText(choice.findData(MONTE_CARLO)), "Monte Carlo")
