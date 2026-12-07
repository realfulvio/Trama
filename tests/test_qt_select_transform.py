"""Edit native and saved Select and Transform recipes on Qt."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import pandas as pd

from analisi.i18n import active_language, set_language
from analisi.select_transform import CALCULATED, FILTERS, SELECT_TRANSFORM, select_transform

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class SelectTransformDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["select-transform-test", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.frame = pd.DataFrame({"Group $": ["A", "B", "A"], "Value": [1., 2., 4.], "Limit": [2., 2., 2.]})

    def dialog(self, saved=None, **error):
        from trama_qt.analysis_dialog import AnalysisDialog

        dialog = AnalysisDialog(None, self.frame, current=(SELECT_TRANSFORM, saved or {}),
                                only=SELECT_TRANSFORM, **error)
        dialog.show()
        self.app.processEvents()
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        return dialog

    def test_edit_restore_and_cancel_preserve_literal_columns_and_rule_order(self):
        recipe = {
            "Variables": ["Limit", "Group $"],
            "First row": "2",
            "Last row": "",
            FILTERS: [{"column": "Value", "operator": ">=", "target": "Number", "value": "2"}],
            CALCULATED: [{"name": "AA $", "expression": "Value + 1"},
                         {"name": "BB", "expression": '2 * COL("AA $")'}],
        }
        original = deepcopy(recipe)
        dialog = self.dialog(recipe)
        self.assertEqual(dialog.options(), recipe)
        self.assertIn("Filtri delle righe", [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())])
        columns = dialog.controls["Variables"][1]
        columns.list.setCurrentRow(1)
        columns.move(-1)
        self.assertEqual(dialog.options()["Variables"], ["Group $", "Limit"])
        conditions = dialog.controls[FILTERS][1]
        conditions.value.setText("3,5")
        self.assertEqual(dialog.options()[FILTERS][0]["value"], "3,5")
        formulas = dialog.controls[CALCULATED][1]
        formulas.list.setCurrentRow(1)
        formulas.up.click()
        self.assertEqual([rule["name"] for rule in dialog.options()[CALCULATED]], ["BB", "AA $"])
        formulas.remove_button.click()
        self.assertEqual(dialog.options()[CALCULATED], recipe[CALCULATED][:1])
        dialog.reject()
        self.assertEqual(recipe, original)

    def test_new_recipe_validation_focus_and_correction(self):
        dialog = self.dialog()
        conditions = dialog.controls[FILTERS][1]
        formulas = dialog.controls[CALCULATED][1]
        conditions.add_button.click()
        conditions.column.setCurrentIndex(conditions.column.findData("Value"))
        conditions.value.setText("wrong")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("numero finito", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), conditions.value)
        conditions.value.setText("1,5")
        self.assertTrue(dialog.banner.isHidden())
        formulas.add_button.click()
        formulas.name.setText("Ricalcolo")
        formulas.expression.setPlainText('COL("missing")')
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIs(dialog.focusWidget(), formulas.expression)
        formulas.expression.setPlainText("WITH_SEED(1, GAUSS(Value, 0))")
        dialog.accept()
        method, options = dialog.result
        self.assertEqual(method, SELECT_TRANSFORM)
        self.assertEqual(options[FILTERS], [{"column": "Value", "operator": "=", "target": "Number", "value": "1,5"}])
        self.assertEqual(options[CALCULATED], [{"name": "Ricalcolo", "expression": "WITH_SEED(1, GAUSS(Value, 0))"}])

    def test_filter_target_controls_and_worker_error_restore(self):
        recipe = {FILTERS: [{"column": "Group $", "operator": "Is not missing", "target": "Text", "value": "old"}]}
        dialog = self.dialog(recipe, error="Condition 1: choose an existing variable.", error_field=FILTERS)
        conditions = dialog.controls[FILTERS][1]
        self.assertIs(dialog.focusWidget(), conditions.column)
        self.assertFalse(conditions.target.isEnabled())
        conditions.operator.setCurrentIndex(conditions.operator.findData("="))
        conditions.target.setCurrentIndex(conditions.target.findData("Column"))
        self.assertTrue(conditions.target.isEnabled())
        conditions.other_column.setCurrentIndex(conditions.other_column.findData("Group $"))
        value, = dialog.options()[FILTERS]
        self.assertEqual(value["value"], "Group $")
        self.assertEqual(value["target"], "Column")
        dialog.accept()
        self.assertIsNotNone(dialog.result)

    def test_recipe_validation_does_not_evaluate_statistics_on_a_fake_empty_table(self):
        recipe = {CALCULATED: [{"name": "Weight", "expression": "1 / COUNT(Value)"}]}
        dialog = self.dialog(recipe)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_edit_category_membership_keeps_hidden_checked_labels_and_cancel(self):
        from PySide6.QtCore import Qt
        from trama_qt.category_filter_dialog import CategoryFilterDialog

        self.frame["Group $"] = [" Café", "Café", "0"]
        filters = [{"column": "Group $", "operator": "=", "target": "Categories", "value": ["0"]}]
        dialog = self.dialog({FILTERS: filters})
        editor = dialog.controls[FILTERS][1]
        self.assertEqual(editor.target.currentText(), "Categorie")

        def select_levels(chooser):
            self.assertEqual(chooser.windowTitle(), "Seleziona categorie")
            self.assertEqual(chooser.values(), ["0"])
            chooser.search.setText("café")
            self.assertEqual(chooser.proxy.rowCount(), 2)
            matching, = [chooser.proxy.index(row, 0) for row in range(chooser.proxy.rowCount())
                         if chooser.proxy.index(row, 0).data() == "Café"]
            self.assertTrue(chooser.proxy.setData(matching, Qt.CheckState.Checked.value, Qt.ItemDataRole.CheckStateRole))
            self.assertEqual(chooser.values(), ["0", "Café"])
            chooser.accept()
            return chooser.result()

        with patch.object(CategoryFilterDialog, "exec", select_levels):
            editor.category_button.click()
        self.assertEqual(dialog.options()[FILTERS][0]["value"], ["0", "Café"])
        with patch.object(CategoryFilterDialog, "exec", return_value=CategoryFilterDialog.DialogCode.Rejected):
            editor.category_button.click()
        self.assertEqual(dialog.options()[FILTERS][0]["value"], ["0", "Café"])
        self.assertEqual(filters[0]["value"], ["0"])

        dialog.accept()
        actual = select_transform(self.frame, dialog.result[1]).tables["Selected data"]
        self.assertEqual(actual["Group $"].tolist(), ["Café", "0"])

    def test_imported_coefficient_operations_open_as_editable_formulas(self):
        from analisi.legacy_recipes import restore_recipe
        from tests.test_legacy_recipes import source

        columns = {str(index): [name] for index, name in enumerate(self.frame.columns)}
        self.frame.attrs["legacy_y"] = list(columns)
        transform = {"title": "Converted", "enabled": True, "definition": "-2.5 * B", "parameter": -2.5}
        content = {
            "rowFilters": {"range": {"from": -1, "to": -1}, "variableValue": [], "variableVariable": []},
            "transforms": [
                {"title": "Group $", "enabled": True, "definition": "A", "parameter": "undefined"},
                transform,
                {"title": "Quotient", "enabled": True, "definition": "2.5 / B", "parameter": 2.5},
            ],
        }
        args = source("SELECT_TRANSFORM", "0.0.2", content, self.frame, columns)
        _, method, options = restore_recipe(*args)
        self.assertEqual(method, SELECT_TRANSFORM)
        self.assertEqual(select_transform(self.frame, options).tables["Selected data"]["Converted"].tolist(),
                         [-2.5, -5., -10.])

        dialog = self.dialog(options)
        formulas = dialog.controls[CALCULATED][1]
        self.assertEqual(formulas.expression.toPlainText(), options[CALCULATED][0]["expression"])
        formulas.expression.setPlainText('0.5 * COL("Value")')
        dialog.accept()
        actual = select_transform(self.frame, dialog.result[1]).tables["Selected data"]
        self.assertEqual(actual["Converted"].tolist(), [0.5, 1., 2.])
        self.assertEqual(actual["Quotient"].tolist(), [2.5, 1.25, 0.625])

        for definition, parameter in [("2.5 * B", 0), ("2.5 * B", "2.5"), ("1 * B", True),
                                      ("1 * B", 10 ** 400), ("inf * B", float("inf")),
                                      ("-2.5 * A", -2.5), ("-2.5 * K", -2.5),
                                      ("-2.5 * B + C", -2.5)]:
            with self.subTest(definition=definition, parameter=parameter):
                transform.update(definition=definition, parameter=parameter)
                self.assertIsNone(restore_recipe(*args))
        transform.update(definition="0 * B", parameter=0)
        _, _, options = restore_recipe(*args)
        self.assertEqual(select_transform(self.frame, options).tables["Selected data"]["Converted"].tolist(),
                         [0., 0., 0.])

    def test_quick_transformation_stores_editable_formulas_for_multiple_columns(self):
        from PySide6.QtCore import Qt
        from trama_qt.classic_bar import MENUS
        from trama_qt.column_transforms import ColumnTransformsDialog

        self.assertIn("select_transform", dict(MENUS)["Analyze"])
        quoted = 'Dose "net"'
        self.frame[quoted] = [3., 4., 5.]
        self.frame["Value [convertita]"] = ["a", "b", "c"]
        filters = [{"column": "Value", "operator": ">=", "target": "Number", "value": "2"}]
        dialog = self.dialog({FILTERS: filters})
        formulas = dialog.controls[CALCULATED][1]

        def use_conversion(chooser):
            self.assertEqual(chooser.windowTitle(), "Trasformazione rapida delle colonne")
            for index in range(chooser.columns.count()):
                item = chooser.columns.item(index)
                self.assertNotIn(item.text(), ("Group $", "Value [convertita]"))
                if item.text() in ("Value", quoted):
                    item.setCheckState(Qt.CheckState.Checked)
            chooser.operation.setCurrentIndex(3)
            chooser.scale.setText("2,5")
            chooser.offset.setText("-0,5")
            chooser.accept()
            return chooser.result()

        with patch.object(ColumnTransformsDialog, "exec", use_conversion):
            formulas.presets.click()
        options = dialog.options()
        self.assertEqual(options[FILTERS], filters)
        first, second = options[CALCULATED]
        self.assertEqual(first["name"], "Value [convertita] 2")
        self.assertEqual(second["name"], quoted + " [convertita]")
        self.assertEqual(formulas.expression.toPlainText(), first["expression"])
        shown = select_transform(self.frame, options).tables["Selected data"]
        self.assertEqual(shown[first["name"]].tolist(), [4.5, 9.5])
        self.assertEqual(shown[second["name"]].tolist(), [9.5, 12.0])
        self.assertEqual(self.dialog(options).options(), options)

    def test_quick_statistical_transformations_use_editable_formulas(self):
        from PySide6.QtCore import Qt
        from trama_qt.column_transforms import ColumnTransformsDialog

        frame = pd.DataFrame({"p": [.05, .5, .5, .95]})
        for label, expected in (
            ("Logit", [-2.94443897916644, 0., 0., 2.94443897916644]),
            ("Probit (coda destra)", [6.64485362695147, 5., 5., 3.35514637304853]),
            ("Ranghi (media nei pareggi)", [1., 2.5, 2.5, 4.]),
            ("Standardizza (punteggi z)", [-1.22474487139159, 0., 0., 1.22474487139159]),
        ):
            with self.subTest(label=label):
                chooser = ColumnTransformsDialog(None, ["p"], [], 1)
                self.addCleanup(chooser.reject)
                chooser.show()
                index = chooser.operation.findText(label)
                self.assertGreaterEqual(index, 0)
                chooser.operation.setCurrentIndex(index)
                self.assertFalse(chooser.scale.isVisible())
                self.assertFalse(chooser.offset.isVisible())
                chooser.columns.item(0).setCheckState(Qt.CheckState.Checked)
                chooser.accept()
                record, = chooser.records
                self.assertIn('COL("p")', record["expression"])
                output = select_transform(frame, {CALCULATED: chooser.records}).tables["Selected data"]
                for actual, value in zip(output[record["name"]], expected, strict=True):
                    self.assertAlmostEqual(actual, value, places=13)

    def test_quick_transformation_rejects_invalid_input_and_respects_the_recipe_limit(self):
        from PySide6.QtCore import Qt
        from trama_qt.column_transforms import ColumnTransformsDialog

        chooser = ColumnTransformsDialog(None, ["Value", "Limit"], [], 1)
        self.addCleanup(chooser.reject)
        chooser.show()
        chooser.accept()
        self.assertTrue(chooser.error.isVisible())
        self.assertEqual(chooser.records, [])
        for index in (0, 1):
            chooser.columns.item(index).setCheckState(Qt.CheckState.Checked)
        chooser.accept()
        self.assertIn("troppe variabili", chooser.error.text())
        chooser.columns.item(1).setCheckState(Qt.CheckState.Unchecked)
        chooser.operation.setCurrentIndex(3)
        chooser.scale.setText("1e400")
        chooser.accept()
        self.assertEqual(chooser.records, [])
        self.assertIs(chooser.focusWidget(), chooser.scale)
        chooser.operation.setCurrentIndex(2)
        chooser.accept()
        self.assertEqual(chooser.records, [{"name": "Value [inv]", "expression": '1 / COL("Value")'}])
