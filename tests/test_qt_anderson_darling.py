"""The k-sample Anderson–Darling dialog keeps the recipe and shows the assignment estimate."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtWidgets import QApplication, QLabel

from analisi.anderson_darling import EXACT, METHOD, P_METHOD, PERMUTATIONS, SEED, SELECTED, SHOW_GRAPH
from analisi.i18n import set_language, tr
from analisi.ttest_options import GROUPED
from trama_qt.analysis_dialog import AnalysisDialog


class AndersonDarlingDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("en")

    def test_the_estimate_is_shown_and_hidden_rows_stay_in_the_recipe(self):
        frame = pd.DataFrame({
            "Y": [1.0, 2, 4, 3, 5, 6, 7, 8],
            "Group": ["A", "A", "A", "B", "B", "B", "C", "C"],
        })
        dialog = AnalysisDialog(None, frame, current=(METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        method = dialog.controls[P_METHOD][1]
        method.setCurrentIndex(method.findData(EXACT))
        _caption, control, form = dialog.rows[PERMUTATIONS]
        self.assertFalse(form.isRowVisible(control))
        self.assertNotIn(PERMUTATIONS, dialog.hidden)
        self.assertNotIn(SEED, dialog.hidden)
        self.assertFalse(dialog.controls["Pairwise comparisons"][1].isChecked())
        self.assertFalse(dialog.controls[SHOW_GRAPH][1].isChecked())
        selected = dialog.rows[SELECTED]
        self.assertFalse(selected[2].isRowVisible(selected[1]))
        self.assertNotIn(SELECTED, dialog.hidden)
        labels = [child.text() for child in dialog.findChildren(QLabel)]
        self.assertTrue(any("560" in text for text in labels), labels)
        options = dialog.options()
        self.assertEqual(options[SEED], 1)
        self.assertEqual(options[P_METHOD], EXACT)
        set_language("it")
        italian = AnalysisDialog(None, frame, current=(METHOD, {}))
        self.addCleanup(italian.deleteLater)
        choice = italian.controls[P_METHOD][1]
        self.assertEqual(choice.itemText(choice.findData(EXACT)), "Esatto")
        self.assertEqual(tr("adk.method"), "Anderson–Darling per più campioni")
        self.assertEqual(italian.controls["Sample format"][1].currentData(), GROUPED)
