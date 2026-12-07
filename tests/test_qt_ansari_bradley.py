"""The Ansari–Bradley dialog keeps the Monte Carlo recipe and shows the assignment estimate."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtWidgets import QApplication, QLabel

from analisi.ansari_bradley import GREATER, METHOD, MONTE_CARLO, P_METHOD, PERMUTATIONS, SEED
from analisi.i18n import set_language, tr
from trama_qt.analysis_dialog import AnalysisDialog


class AnsariBradleyDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("en")

    def test_the_estimate_is_shown_and_the_monte_carlo_recipe_is_kept(self):
        frame = pd.DataFrame({"X": [1.0, 4, 9, 10, 3, 5], "Y": [6.0, 7, 8, 2, 3, 4]})
        dialog = AnalysisDialog(None, frame, current=(METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        _caption, control, form = dialog.rows[PERMUTATIONS]
        self.assertFalse(form.isRowVisible(control))
        self.assertNotIn(PERMUTATIONS, dialog.hidden)
        self.assertNotIn(SEED, dialog.hidden)
        labels = [child.text() for child in dialog.findChildren(QLabel)]
        self.assertTrue(any("924" in text for text in labels), labels)
        method = dialog.controls[P_METHOD][1]
        method.setCurrentIndex(method.findData(MONTE_CARLO))
        self.assertTrue(form.isRowVisible(control))
        options = dialog.options()
        self.assertEqual(options[SEED], 1)
        self.assertEqual(options["Alternative"], GREATER)
        set_language("it")
        italian = AnalysisDialog(None, frame, current=(METHOD, {}))
        self.addCleanup(italian.deleteLater)
        choice = italian.controls["Alternative"][1]
        self.assertEqual(choice.itemText(choice.findData(GREATER)), "Scala A maggiore")
        self.assertEqual(tr("ansari.method"), "Test di Ansari–Bradley")
