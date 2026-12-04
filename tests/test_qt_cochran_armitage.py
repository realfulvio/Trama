"""Trend method, alternative, event and level order appear only for the trend test."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi.contingency import EVENT, EXACT_TREND, LEVEL_ORDER, TREND, TREND_METHOD
from analisi.i18n import set_language
from trama_qt.analysis_dialog import AnalysisDialog


class TrendDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("en")

    def test_the_new_fields_wait_for_an_explicit_trend(self):
        frame = pd.DataFrame({"Dose": ["01", "02", "03"], "Event": [1, 4, 7], "No event": [9, 6, 3]})
        dialog = AnalysisDialog(None, frame, current=("Contingency table", {
            "Input format": "Count matrix", "Row titles": "Dose",
            "Count columns": ["Event", "No event"], "Test": "Automatic"}))
        self.addCleanup(dialog.deleteLater)
        for name in (TREND_METHOD, EVENT, LEVEL_ORDER):
            self.assertIn(name, dialog.hidden)
        test = dialog.controls["Test"][1]
        test.setCurrentIndex(test.findData(TREND))
        self.app.processEvents()
        for name in (TREND_METHOD, EVENT, LEVEL_ORDER):
            self.assertNotIn(name, dialog.hidden)
        self.assertEqual(dialog.controls[LEVEL_ORDER][1].values(), ["01", "02", "03"])
        set_language("it")
        italian = AnalysisDialog(None, frame, current=("Contingency table", {
            "Input format": "Count matrix", "Row titles": "Dose",
            "Count columns": ["Event", "No event"], "Test": TREND}))
        self.addCleanup(italian.deleteLater)
        method = italian.controls[TREND_METHOD][1]
        self.assertEqual(method.itemText(method.findData(EXACT_TREND)), "Esatto condizionato")
