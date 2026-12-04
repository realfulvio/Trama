"""Brant test of Ordinal logistic regression in the Qt dialog and result view, offscreen: the unchecked box on the
Options page with its note, the saved choice, the Italian captions, and the translated sheets that keep the canonical
frames and every digit.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
from pathlib import Path
import unittest

try:
    from PySide6.QtWidgets import QApplication, QCheckBox, QLabel
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import ordinal_brant as brant, ordinal_logit as ol
from analisi.i18n import set_language
from analisi.workbench import analyse

DATA = Path(__file__).resolve().parent / "data" / "ordinal_brant" / "dati"
MIXED = ["Low", "Medium", "High", "Very high"]
RECIPE = {ol.RESPONSE: "Stage", ol.PREDICTORS: ["X", "Group"], ol.CATEGORICAL: ["Group"], ol.ORDER: MIXED,
          ol.BRANT: True}


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class BrantDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.frame = pd.read_csv(DATA / "misto.csv")

    def tearDown(self):
        set_language("en")

    def dialog(self, options=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frame, current=(ol.ORDINAL_LOGIT, options or {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_unchecked_box_on_the_options_page_with_its_note(self):
        dialog = self.dialog()
        box = dialog.controls[ol.BRANT][1]
        self.assertIsInstance(box, QCheckBox)
        self.assertFalse(box.isChecked())
        options_page = dialog.tabs.widget(1).widget().layout()
        self.assertIs(dialog.rows[ol.BRANT][2], options_page)
        note = dialog.findChild(QLabel, "brantHint")
        self.assertIsNotNone(note)
        self.assertIn("χ²", note.text())
        row, _ = options_page.getWidgetPosition(note)
        self.assertEqual(row, options_page.getWidgetPosition(box)[0] + 1)

    def test_saved_choice_is_restored_and_old_recipes_stay_off(self):
        dialog = self.dialog(RECIPE)
        self.assertTrue(dialog.controls[ol.BRANT][1].isChecked())
        self.assertIs(dialog.options()[ol.BRANT], True)
        dialog.controls[ol.BRANT][1].setChecked(False)
        self.assertIs(dialog.options()[ol.BRANT], False)
        old = {key: value for key, value in RECIPE.items() if key != ol.BRANT}
        self.assertFalse(self.dialog(old).controls[ol.BRANT][1].isChecked())

    def test_italian_caption_and_note(self):
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.rows[ol.BRANT][0].text(), "Test di Brant")
        self.assertIn("Non cambia il modello ordinale", dialog.findChild(QLabel, "brantHint").text())


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class BrantSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        ol.clear_cache()
        cls.tables = analyse(ol.ORDINAL_LOGIT, pd.read_csv(DATA / "misto.csv"), RECIPE).tables
        cls.separated = analyse(ol.ORDINAL_LOGIT, pd.read_csv(DATA / "separazione.csv"),
                                {ol.RESPONSE: "Stage", ol.PREDICTORS: ["Treatment"],
                                 ol.ORDER: ["Low", "Medium", "High"], ol.BRANT: True}).tables

    def tearDown(self):
        set_language("en")

    def test_italian_titles_headers_and_words(self):
        from trama_qt.result_tabs import result_cells, result_labels
        set_language("it")
        frame = self.tables[brant.TEST_SHEET]
        caption, headers = result_labels(ol.ORDINAL_LOGIT, brant.TEST_SHEET, frame)
        self.assertEqual(caption, "Test di Brant")
        self.assertEqual(headers["Chi-square"], "Chi quadrato")
        self.assertEqual(headers["df"], "gl")
        shown = result_cells(ol.ORDINAL_LOGIT, brant.TEST_SHEET, frame)
        self.assertEqual(shown.index.tolist(), ["X", "Group", "Globale"])
        self.assertEqual(shown["Chi-square"].tolist(), frame["Chi-square"].tolist())
        self.assertEqual(frame.index.tolist(), ["X", "Group", brant.GLOBAL], "the canonical frame changed")
        fits = result_cells(ol.ORDINAL_LOGIT, brant.FITS_SHEET, self.tables[brant.FITS_SHEET])
        self.assertIn("Intercetta", fits["Term"].tolist())
        self.assertIn("Group [B]", fits["Term"].tolist())
        diagnostics = self.separated[brant.DIAGNOSTICS_SHEET]
        caption, _ = result_labels(ol.ORDINAL_LOGIT, brant.DIAGNOSTICS_SHEET, diagnostics)
        self.assertEqual(caption, "Brant: diagnostica")
        shown = result_cells(ol.ORDINAL_LOGIT, brant.DIAGNOSTICS_SHEET, diagnostics)
        self.assertEqual(shown["Status"].tolist(), ["OK", "Separazione", "Separazione"])
        self.assertTrue(shown["Note"].iloc[1].startswith("Separazione: un predittore"))
        # The existing ordinal sheets keep their current labels.
        self.assertEqual(result_labels(ol.ORDINAL_LOGIT, ol.COEFFICIENTS, self.tables[ol.COEFFICIENTS]),
                         (ol.COEFFICIENTS, {}))

    def test_english_view_is_the_frame(self):
        from trama_qt.result_tabs import result_cells, result_labels
        frame = self.tables[brant.FITS_SHEET]
        self.assertEqual(result_labels(ol.ORDINAL_LOGIT, brant.FITS_SHEET, frame), (brant.FITS_SHEET, {}))
        self.assertIs(result_cells(ol.ORDINAL_LOGIT, brant.FITS_SHEET, frame), frame)

    def test_every_digit_is_shown(self):
        from trama_qt.models import FrameModel
        frame = self.tables[brant.TEST_SHEET]
        model = FrameModel(frame)
        value = float(frame.loc[brant.GLOBAL, "Chi-square"])
        text = model.data(model.index(2, 1))
        self.assertEqual(float(text.replace(",", ".")), value)


if __name__ == "__main__":
    unittest.main()
