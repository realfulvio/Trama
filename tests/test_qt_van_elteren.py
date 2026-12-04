"""The van Elteren dialog names the first group and does not enumerate while it is built."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi.i18n import set_language, tr
from analisi.van_elteren import FIRST, GROUP, METHOD, P_METHOD, RESPONSE, STRATUM
from trama_qt.analysis_dialog import AnalysisDialog


class VanElterenDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        set_language("en")

    def test_three_groups_are_a_field_error_and_the_caption_is_translated(self):
        frame = pd.DataFrame({"Y": [1.0, 2, 3, 4, 5, 6], "Group": ["a", "a", "b", "b", "c", "c"],
                              "Factor": ["L", "L", "H", "H", "L", "H"]})
        dialog = AnalysisDialog(None, frame, current=(METHOD, {
            RESPONSE: "Y", GROUP: "Group", STRATUM: "Factor", FIRST: "a", P_METHOD: "Normal"}))
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.controls[FIRST][1].currentData(), "a")
        self.assertEqual(dialog.options()[P_METHOD], "Normal")
        set_language("it")
        self.assertEqual(tr("ve.method"), "Test di van Elteren")
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
