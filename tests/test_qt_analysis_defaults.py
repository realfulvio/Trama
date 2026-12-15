"""Remember confirmed diagnostic and clustering choices without binding them to a worksheet."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipIf

import pandas as pd

from analisi import anova_diagnostics as diag, hierarchical_workbench as hierarchy, result_display
from analisi.i18n import active_language, load_preferences, save_preferences, set_language

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


@skipIf(QApplication is None, "PySide6 is not available")
class AnalysisDefaultsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-defaults", "-platform", "offscreen"])

    def setUp(self):
        from trama_qt import analysis_defaults
        self.defaults = analysis_defaults
        root = self.enterContext(TemporaryDirectory())
        self.path = Path(root) / "preferences.json"
        self.enterContext(mock.patch("trama_qt.analysis_dialog.config_path", return_value=self.path))
        self.addCleanup(set_language, active_language())
        save_preferences(self.path, language="it")
        self.data = pd.DataFrame({"X": [0., 1., 5., 8., 10., 14.], "Y": [9., 7., 8., 4., 1., 2.]})

    def dialog(self, method, frame=None, options=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        current = None if options is None else (method, options)
        dialog = AnalysisDialog(None, self.data if frame is None else frame, current=current, only=method)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        return dialog

    @staticmethod
    def pick(dialog, field, value):
        control = dialog.controls[field][1]
        control.setCurrentIndex(control.findData(value))

    def test_hierarchy_defaults_are_applied_independently_on_new_worksheets(self):
        defaults = self.defaults
        dialog = self.dialog(defaults.HIERARCHICAL, options={"Variables": ["X", "Y"]})
        for field, value in (("Direction", "Rows and columns"), ("Linkage", "single"), ("Row cut", "Count"),
                             ("Graph output", "Column distance heat map"), ("Branch style", "Dashed")):
            self.pick(dialog, field, value)
        dialog.controls["Merge map"][1].setChecked(True)
        dialog.controls[result_display.DIGITS][1].setText("8")
        dialog.hierarchy_graphs["Dendrogram"].setChecked(True)
        for box in dialog.remember_defaults.values():
            box.setChecked(True)
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        saved = load_preferences(self.path)
        self.assertEqual(saved["language"], "it")
        self.assertEqual(saved[defaults.HIERARCHY_FIT]["Direction"], "Rows and columns")
        self.assertNotIn("Variables", saved[defaults.HIERARCHY_FIT])
        self.assertTrue(saved[defaults.HIERARCHY_OUTPUT]["Merge map"])
        self.assertEqual(saved[defaults.HIERARCHY_GRAPHS][hierarchy.LINKED_GRAPHS], ["Dendrogram"])

        new = self.dialog(defaults.HIERARCHICAL, self.data.rename(columns={"X": "Dose", "Y": "Signal"}))
        self.assertFalse(any(box.isChecked() for box in new.remember_defaults.values()))
        new.accept()
        self.assertIsNotNone(new.result)
        recipe = new.result[1]
        self.assertEqual(recipe["Variables"], ["Dose", "Signal"])
        for key in ("Direction", "Linkage", "Row cut", "Graph output", "Branch style", "Merge map",
                    result_display.DIGITS, hierarchy.LINKED_GRAPHS):
            self.assertEqual(recipe[key], dialog.result[1][key])
        self.assertTrue(saved.keys().isdisjoint(recipe))

        old = self.dialog(defaults.HIERARCHICAL, options={"Variables": ["X", "Y"], "Direction": "Rows"})
        old.accept()
        self.assertEqual(old.result[1]["Direction"], "Rows")
        self.assertEqual(old.result[1]["Graph output"], "Dendrogram")
        self.assertFalse(old.result[1]["Merge map"])

        self.pick(new, "Linkage", "complete")
        new.remember_defaults[defaults.HIERARCHY_FIT].setChecked(True)
        new.reject()
        self.assertEqual(load_preferences(self.path), saved)

    def test_hierarchy_discards_unusable_defaults_and_keeps_other_preferences(self):
        defaults = self.defaults
        save_preferences(self.path, **{
            defaults.HIERARCHY_FIT: {"Row cut height": 10**400, "Clusters": True, "Direction": "unknown"},
            defaults.HIERARCHY_GRAPHS: {"Graph output": "Column distance heat map", "Branch style": "Dotted",
                                       "Branch width": 40, hierarchy.LINKED_GRAPHS: ["missing"]},
            defaults.HIERARCHY_OUTPUT: {"Merge map": True, result_display.DIGITS: "many"},
        })
        dialog = self.dialog(defaults.HIERARCHICAL)
        dialog.accept()
        recipe = dialog.result[1]
        self.assertEqual(recipe["Graph output"], "Dendrogram")
        self.assertEqual(recipe["Branch style"], "Dotted")
        self.assertEqual(recipe["Branch width"], 1.4)
        self.assertTrue(recipe["Merge map"])
        self.assertNotIn(hierarchy.LINKED_GRAPHS, recipe)
        self.assertNotIn(result_display.DIGITS, recipe)

    def test_remembered_distance_report_names_its_field_before_fitting_large_data(self):
        from analisi.field_error import FieldError

        defaults = self.defaults
        data = pd.DataFrame({"Signal": range(hierarchy.MAX_MATRIX_OBSERVATIONS + 1)})
        for field in ("Distance matrix", "Cophenetic distances"):
            with self.subTest(field=field):
                save_preferences(self.path, **{defaults.HIERARCHY_OUTPUT: {field: True}})
                dialog = self.dialog(defaults.HIERARCHICAL, data)
                recipe = dialog.options()
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.error_field, field)
                with mock.patch.object(hierarchy, "hierarchical") as fit, self.assertRaises(FieldError) as error:
                    hierarchy.hierarchical_result(data, recipe)
                self.assertEqual(error.exception.field, field)
                fit.assert_not_called()
                subset = data.astype(float)
                subset.iloc[-1, 0] = float("nan")
                hierarchy.check_hierarchical_options(subset, recipe)

    def test_anova_diagnostics_keep_the_tab_and_reuse_only_diagnostic_fields(self):
        defaults = self.defaults
        data = pd.DataFrame({"Value": [1., 2., 4., 6., 3., 4., 9., 10.],
                             "Treatment": ["A"] * 4 + ["B"] * 4, "Visit": ["1", "1", "2", "2"] * 2})
        current = {"Response": "Value", "Factors": ["Treatment", "Visit"], "Interaction order": 2}
        for language, caption in (("it", "Diagnostica"), ("en", "Diagnostics")):
            with self.subTest(language=language):
                set_language(language)
                dialog = self.dialog(defaults.ANOVA, data, current)
                self.assertTrue(dialog.focus_field(diag.GRAPH))
                self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), caption)
                dialog.controls[diag.DIAGNOSTICS][1].setChecked(True)
                dialog.controls[diag.ASSUMPTIONS][1].setChecked(True)
                self.pick(dialog, diag.TEST_SET, diag.VARIANCE_TEST)
                self.pick(dialog, diag.GRAPH, diag.GRAPH_QQ)
                dialog.controls[diag.QQ_LINE][1].setChecked(False)
                dialog.anova.linked_plots[diag.GRAPH_RESIDUALS].setChecked(True)
                dialog.remember_defaults[defaults.ANOVA_DIAGNOSTICS].setChecked(True)
                dialog.accept()
                self.assertIsNotNone(dialog.result)
                saved = load_preferences(self.path)[defaults.ANOVA_DIAGNOSTICS]
                self.assertNotIn("Factors", saved)
                self.assertNotIn("Response", saved)
                self.assertEqual(saved[diag.LINKED_PLOTS], [diag.GRAPH_RESIDUALS])

                new = self.dialog(defaults.ANOVA, data)
                self.assertEqual(new.controls[diag.GRAPH][1].currentData(), diag.GRAPH_QQ)
                self.assertFalse(new.controls[diag.QQ_LINE][1].isChecked())
                self.assertTrue(new.anova.linked_plots[diag.GRAPH_RESIDUALS].isChecked())
                old = self.dialog(defaults.ANOVA, data, current)
                self.assertEqual(old.controls[diag.GRAPH][1].currentData(), diag.GRAPH_NONE)
                self.assertFalse(old.controls[diag.DIAGNOSTICS][1].isChecked())

    def test_preferences_write_error_keeps_the_dialog_and_focusses_the_checkbox(self):
        defaults = self.defaults
        dialog = self.dialog(defaults.HIERARCHICAL)
        box = dialog.remember_defaults[defaults.HIERARCHY_OUTPUT]
        box.setChecked(True)
        with mock.patch("trama_qt.analysis_dialog.save_preferences", side_effect=OSError("read-only directory")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, defaults.HIERARCHY_OUTPUT)
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Output")
        self.assertIn("read-only directory", dialog.banner.text())
        self.assertEqual(load_preferences(self.path), {"language": "it"})

    def test_qq_axes_are_offered_for_a_linked_qq_and_saved_in_diagnostic_defaults(self):
        defaults = self.defaults
        data = pd.DataFrame({"Value": [1., 2., 4., 6., 3., 4., 9., 10.],
                             "Treatment": ["A"] * 4 + ["B"] * 4, "Visit": ["1", "1", "2", "2"] * 2})
        current = {"Response": "Value", "Factors": ["Treatment", "Visit"], "Interaction order": 2}
        set_language("it")
        dialog = self.dialog(defaults.ANOVA, data, current)
        self.assertIn(diag.QQ_SCALE, dialog.hidden)
        dialog.controls[diag.DIAGNOSTICS][1].setChecked(True)
        dialog.anova.linked_plots[diag.GRAPH_QQ].setChecked(True)
        self.assertNotIn(diag.QQ_SCALE, dialog.hidden)
        self.pick(dialog, diag.QQ_SCALE, diag.QQ_RESPONSE)
        self.assertEqual(dialog.controls[diag.QQ_SCALE][1].currentText(), "Unità della risposta")
        dialog.controls[diag.QQ_LINE][1].setChecked(False)
        dialog.remember_defaults[defaults.ANOVA_DIAGNOSTICS].setChecked(True)
        dialog.accept()
        options = dialog.result[1]
        self.assertEqual(options[diag.QQ_SCALE], diag.QQ_RESPONSE)
        self.assertFalse(options[diag.QQ_LINE])
        self.assertEqual(load_preferences(self.path)[defaults.ANOVA_DIAGNOSTICS][diag.QQ_SCALE], diag.QQ_RESPONSE)

    def test_inactive_anova_assumption_tests_ignore_invalid_alpha_text(self):
        data = pd.DataFrame({"Value": [1., 2., 4., 6., 3., 4., 9., 10.],
                             "Treatment": ["A"] * 4 + ["B"] * 4, "Visit": ["1", "1", "2", "2"] * 2})
        current = {"Response": "Value", "Factors": ["Treatment", "Visit"], "Interaction order": 2}
        dialog = self.dialog(self.defaults.ANOVA, data, current)
        assumption_tests = dialog.controls[diag.ASSUMPTIONS][1]
        alpha = dialog.controls[diag.ALPHA][1]
        assumption_tests.setChecked(True)
        self.assertNotIn(diag.ALPHA, dialog.hidden)
        alpha.setText("invalid")
        dialog.accept()
        self.assertEqual(dialog.error_field, diag.ALPHA)
        assumption_tests.setChecked(False)
        self.assertIn(diag.ALPHA, dialog.hidden)
        self.assertNotIn(diag.ALPHA, dialog.options())
        assumption_tests.setChecked(True)
        self.assertEqual(alpha.text(), "invalid")
        assumption_tests.setChecked(False)
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.assertNotIn(diag.ALPHA, dialog.result[1])

        reopened = self.dialog(self.defaults.ANOVA, data, {**current, diag.ALPHA: .1})
        self.assertIn(diag.ALPHA, reopened.hidden)
        self.assertEqual(reopened.options()[diag.ALPHA], .1)
        reopened.controls[diag.ASSUMPTIONS][1].setChecked(True)
        self.assertEqual(reopened.controls[diag.ALPHA][1].text(), "0.1")
