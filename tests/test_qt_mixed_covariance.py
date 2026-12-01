"""CSH, ARH1 and UN in the Classic Qt mixed-model dialog and result view."""
import unittest

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence, QShortcut
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

import pandas as pd

from analisi import mixed_marginal as mm
from analisi.ar1 import AR1, COVARIANCE, SUBJECT_EFFECTS, VISIT_ORDER
from analisi.i18n import active_language, set_language
from analisi.marginal_covariance import ARH1, CSH, UN
from tests.reml_covariance_export import HERE, VISITS, recipe

METHOD = "Mixed-effects model (REML)"


def _app():
    app = QApplication.instance() or QApplication(["trama-mixed-covariance", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def data(name="parziali"):
    return pd.read_csv(HERE / f"visite-{name}.csv")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class MixedCovarianceDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")

    def dialog(self, saved, name="parziali", language="en"):
        from trama_qt.analysis_dialog import AnalysisDialog

        set_language(language)
        dialog = AnalysisDialog(None, data(name), current=(METHOD, dict(saved)), only=METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_the_three_structures_are_offered_and_hide_the_denominator(self):
        dialog = self.dialog(recipe(UN))
        covariance = dialog.controls[COVARIANCE][1]
        offered = [covariance.itemData(index) for index in range(covariance.count())]
        self.assertEqual(offered, [SUBJECT_EFFECTS, AR1, CSH, ARH1, UN])
        for structure in (CSH, ARH1, UN):
            covariance.setCurrentIndex(covariance.findData(structure))
            self.app.processEvents()
            self.assertIn("Denominator method", dialog.hidden)
            self.assertNotIn(VISIT_ORDER, dialog.hidden)
            self.assertNotIn(mm.GRAPH, dialog.hidden)
        for structure in (SUBJECT_EFFECTS, AR1):
            covariance.setCurrentIndex(covariance.findData(structure))
            self.app.processEvents()
            self.assertIn(mm.GRAPH, dialog.hidden)
        covariance.setCurrentIndex(covariance.findData(SUBJECT_EFFECTS))
        self.app.processEvents()
        self.assertNotIn("Denominator method", dialog.hidden)
        self.assertNotIn(mm.GRAPH, dialog.options())
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)

    def test_note_states_wald_df_and_arh1_asks_to_confirm_the_order(self):
        dialog = self.dialog(recipe(ARH1))
        editor = dialog.controls[VISIT_ORDER][1]
        self.assertEqual(editor.values(), VISITS)
        self.assertEqual(editor.note.objectName(), "infoBanner")
        self.assertIn("N − rank(X) = 281", editor.note.text())
        self.assertIn("confirm it", editor.note.text())
        dialog.controls[COVARIANCE][1].setCurrentIndex(dialog.controls[COVARIANCE][1].findData(CSH))
        self.app.processEvents()
        self.assertNotIn("confirm it", editor.note.text())

    def test_un_shows_the_pairs_without_information_next_to_the_order(self):
        saved = recipe(UN)
        saved.pop(VISIT_ORDER)
        dialog = self.dialog(saved, "coppie-separate")
        editor = dialog.controls[VISIT_ORDER][1]
        self.assertEqual(editor.values(), VISITS)
        self.assertIn("V1–V10, V1–V11, V2–V10, V2–V11", editor.note.text())
        self.assertTrue(editor.list.isEnabled())
        dialog.accept()
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)  # the report carries the reason and the pair counts

    def test_duplicates_are_refused_on_the_subject_field_in_italian(self):
        dialog = self.dialog(recipe(CSH), "duplicate", language="it")
        editor = dialog.controls[VISIT_ORDER][1]
        self.assertIn("Righe doppie soggetto-visita: 1", editor.note.text())
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, "Subject")
        self.assertIn("Misure doppie soggetto-visita: 1", dialog.banner.text())

    def test_italian_choices_and_tab_enter_run(self):
        dialog = self.dialog(recipe(UN, Graph=mm.CORRELATION_GRAPH), language="it")
        covariance = dialog.controls[COVARIANCE][1]
        self.assertEqual(covariance.currentText(), "Non strutturata (UN)")
        self.assertEqual(dialog.controls[mm.GRAPH][1].currentText(), "Matrice di correlazione delle visite")
        self.assertFalse(any(shortcut.key() == QKeySequence("F1") for shortcut in dialog.findChildren(QShortcut)))
        editor = dialog.controls[VISIT_ORDER][1]
        editor.list.setFocus()
        editor.list.setCurrentRow(3)
        QTest.keyClick(editor.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(editor.values(), ["V1", "V2", "V11", "V10"])
        QTest.keyClick(editor.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(editor.values(), VISITS)
        QTest.keyClick(editor.list, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        _method, options = dialog.result
        self.assertEqual(options[COVARIANCE], UN)
        self.assertEqual(options[VISIT_ORDER], VISITS)
        self.assertEqual(options[mm.GRAPH], mm.CORRELATION_GRAPH)
        self.assertNotIn("Denominator method", options)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class MixedCovarianceResultLabelsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self.addCleanup(set_language, active_language())

    def test_italian_view_keeps_the_english_frames(self):
        from analisi.repeated_workbench import mixed_analysis
        from trama_qt.result_tabs import result_cells, result_labels

        tables = mixed_analysis(data("coppie-separate"), recipe(UN)).tables
        set_language("it")
        caption, headers = result_labels(METHOD, mm.PAIRS, tables[mm.PAIRS])
        self.assertEqual(caption, "Coppie di visite")
        self.assertEqual(headers["Subjects with both"], "Soggetti con entrambe")
        model = result_cells(METHOD, mm.MODEL, tables[mm.MODEL])
        self.assertIn("Coppie senza informazione: V1–V10", model["Status"].iloc[0])
        self.assertEqual(model["Covariance"].iloc[0], "Non strutturata (UN)")
        self.assertIn("Unstructured covariance", tables[mm.MODEL]["Status"].iloc[0])
        comparison = result_cells(METHOD, mm.COMPARISON, tables[mm.COMPARISON])
        self.assertEqual(comparison["Status"].iloc[0], "Convergenza raggiunta")
        self.assertIn("Simmetria composta eterogenea (CSH)", comparison.index)
        # Subject-effect reports keep their established view.
        base = mixed_analysis(data(), {**recipe(SUBJECT_EFFECTS), COVARIANCE: SUBJECT_EFFECTS}).tables
        self.assertEqual(result_labels(METHOD, "Model", base["Model"]), ("Model", {}))
        self.assertIs(result_cells(METHOD, "Model", base["Model"]), base["Model"])
        set_language("en")
        self.assertEqual(result_labels(METHOD, mm.PAIRS, tables[mm.PAIRS]), (mm.PAIRS, {}))


if __name__ == "__main__":
    unittest.main()
