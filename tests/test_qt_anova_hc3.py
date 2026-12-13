"""HC3 robust inference in the Qt Multifactor ANOVA dialog and result view (offscreen).

The option shows only for Type III without covariates, a new recipe keeps the key out unless HC3 is chosen, a saved
recipe reopens with its choice, a recipe saved before the option reopens with it off, Type I with HC3 is refused on
its field before any calculation, and the robust sheets are worded in Italian while their frames stay canonical.
"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import anova_hc3 as hc3  # noqa: E402
from analisi.anova_covariates import COVARIATES  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402
from analisi.i18n import active_language, set_language  # noqa: E402
from analisi.workbench import analyse  # noqa: E402
from tests import anova_hc3_adapter as adapter  # noqa: E402

METHOD = "Multifactor ANOVA"
LEGACY = {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2}


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _choose(dialog, field, value):
    combo = dialog.controls[field][1]
    index = combo.findData(value)
    assert index >= 0, (field, value)
    combo.setCurrentIndex(index)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class RobustDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self.language = active_language()
        self.addCleanup(set_language, self.language)
        self.frame = adapter.frame("sbilanciata").assign(X=range(26))

    def dialog(self, recipe):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frame, current=(METHOD, deepcopy(recipe)), only=METHOD)
        dialog.show()
        self.app.processEvents()
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        return dialog

    def canonical(self, dialog):
        return dialog.anova.canonical(dialog.options())

    def test_legacy_recipe_opens_with_the_option_off_and_writes_no_key(self):
        dialog = self.dialog(LEGACY)
        combo = dialog.controls[hc3.KEY][1]
        self.assertFalse(combo.isHidden())
        self.assertEqual(combo.currentData(), hc3.NONE)
        self.assertTrue(dialog.anova.robust_note.isHidden())
        self.assertNotIn(hc3.KEY, self.canonical(dialog))
        _choose(dialog, hc3.KEY, hc3.HC3)
        self.app.processEvents()
        self.assertFalse(dialog.anova.robust_note.isHidden())
        self.assertEqual(self.canonical(dialog)[hc3.KEY], hc3.HC3)
        # The option sits right after Sums of squares in the canonical recipe.
        keys = list(self.canonical(dialog))
        self.assertLess(keys.index("Sums of squares") if "Sums of squares" in keys else -1, keys.index(hc3.KEY))

    def test_saved_choice_is_kept_and_none_stays_explicit(self):
        dialog = self.dialog({**LEGACY, hc3.KEY: hc3.HC3})
        self.assertEqual(dialog.controls[hc3.KEY][1].currentData(), hc3.HC3)
        self.assertEqual(self.canonical(dialog)[hc3.KEY], hc3.HC3)
        dialog = self.dialog({**LEGACY, hc3.KEY: hc3.NONE})
        self.assertEqual(self.canonical(dialog)[hc3.KEY], hc3.NONE)

    def test_hidden_for_type_one_two_and_covariates(self):
        dialog = self.dialog({**LEGACY, hc3.KEY: hc3.HC3})
        combo = dialog.controls[hc3.KEY][1]
        for kind in ("Type I", "Type II"):
            _choose(dialog, "Sums of squares", kind)
            self.app.processEvents()
            self.assertTrue(combo.isHidden(), kind)
            self.assertTrue(dialog.anova.robust_note.isHidden(), kind)
            self.assertNotIn(hc3.KEY, self.canonical(dialog), kind)
        _choose(dialog, "Sums of squares", "Type III")
        self.app.processEvents()
        self.assertFalse(combo.isHidden())
        self.assertEqual(combo.currentData(), hc3.HC3)  # the draft survives the round trip
        panel = dialog.controls[COVARIATES][1]
        for row in range(panel.columns.count()):
            item = panel.columns.item(row)
            if item.text() == "X":
                item.setCheckState(Qt.CheckState.Checked)
        self.app.processEvents()
        self.assertTrue(combo.isHidden())
        self.assertNotIn(hc3.KEY, self.canonical(dialog))

    def test_type_one_with_hc3_is_refused_before_the_calculation(self):
        dialog = self.dialog(LEGACY)
        options = {**adapter.recipe(), "Sums of squares": "Type I"}
        with mock.patch("analisi.workbench.analyse", side_effect=AssertionError("calculated in the dialog")):
            with self.assertRaises(FieldError) as raised:
                dialog.anova.check(options)
        self.assertEqual(raised.exception.field, hc3.KEY)
        set_language("it")
        self.assertTrue(dialog.anova.message(raised.exception).startswith("Inferenza robusta: "))

    def test_italian_caption_and_choices(self):
        set_language("it")
        dialog = self.dialog(LEGACY)
        combo = dialog.controls[hc3.KEY][1]
        self.assertEqual(dialog.rows[hc3.KEY][0].text(), "Inferenza robusta")
        self.assertEqual([combo.itemText(i) for i in range(combo.count())], ["Nessuna", "HC3"])
        self.assertIn("Tabella ANOVA classica non cambia".lower(), dialog.anova.robust_note.text().lower())


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class RobustResultLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.tables = analyse(METHOD, adapter.frame("sbilanciata"), adapter.recipe()).tables
        cls.lonely = analyse(METHOD, adapter.frame("leva-unitaria"), adapter.recipe()).tables

    def setUp(self):
        self.language = active_language()
        self.addCleanup(set_language, self.language)

    def test_english_keeps_the_canonical_frames(self):
        from trama_qt.result_tabs import result_cells, result_labels
        set_language("en")
        for title in (hc3.SUMMARY_SHEET, hc3.WALD_SHEET, hc3.CONTRAST_SHEET):
            caption, headers = result_labels(METHOD, title, self.tables[title])
            self.assertEqual((caption, headers), (title, {}))
            self.assertIs(result_cells(METHOD, title, self.tables[title]), self.tables[title])

    def test_italian_titles_headers_words_and_summary(self):
        from trama_qt.result_tabs import result_cells, result_labels
        set_language("it")
        caption, headers = result_labels(METHOD, hc3.WALD_SHEET, self.tables[hc3.WALD_SHEET])
        self.assertEqual(caption, "Test di Wald HC3")
        self.assertEqual(headers["Numerator df"], "Gdl numeratore")
        self.assertEqual(headers["Residual df"], "Gdl residui")
        caption, headers = result_labels(METHOD, hc3.CONTRAST_SHEET, self.tables[hc3.CONTRAST_SHEET])
        self.assertEqual(caption, "Contrasti pianificati HC3")
        self.assertEqual(headers["Pointwise p"], "p puntuale")
        self.assertEqual(headers["Pointwise CI low"], "IC puntuale inf.")
        summary = result_cells(METHOD, hc3.SUMMARY_SHEET, self.tables[hc3.SUMMARY_SHEET])
        self.assertEqual(summary.loc["Inferenza robusta", "Valore" if "Valore" in summary else "Value"], "HC3")
        self.assertEqual(summary["Value"]["Distribuzione di riferimento"], "F(q, N − rango), approssimata")
        self.assertEqual(summary["Value"]["N"], 26)
        lonely = result_cells(METHOD, hc3.SUMMARY_SHEET, self.lonely[hc3.SUMMARY_SHEET])
        self.assertEqual(lonely["Value"]["Stato"], "Leva unitaria")
        self.assertEqual(lonely["Value"]["Righe con leva unitaria"], "22")
        self.assertTrue(lonely["Value"]["Motivo"].startswith("Almeno un’osservazione ha leva 1"))
        self.assertEqual(self.lonely[hc3.SUMMARY_SHEET]["Value"]["Status"], hc3.UNIT_LEVERAGE)  # frames stay English
        caption, headers = result_labels(METHOD, hc3.LEVERAGE_SHEET, self.lonely[hc3.LEVERAGE_SHEET])
        self.assertEqual((caption, headers["Worksheet row"]), ("Leva unitaria HC3", "Riga del foglio"))

    def test_every_fixed_sentence_has_an_italian_version(self):
        from analisi.anova_hc3_text import SUMMARY, WORDS
        values = [value for value in self.tables[hc3.SUMMARY_SHEET]["Value"] if isinstance(value, str)]
        values += [value for value in self.lonely[hc3.SUMMARY_SHEET]["Value"] if isinstance(value, str)]
        names = list(self.tables[hc3.SUMMARY_SHEET].index) + list(self.lonely[hc3.SUMMARY_SHEET].index)
        missing = [text for text in values + names
                   if text not in SUMMARY and text not in WORDS and text not in ("HC3", "22")]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
