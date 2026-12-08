"""Verify that Classica Qt edits and runs a two-axis transformation."""
import unittest

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from analisi import xy_summary as summary
from analisi import xy_transform as xy
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language, ui
from analisi.workbench import analyse
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.classic_bar import MENUS


class XYTransformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["xy-transform-test", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.frame = pd.DataFrame({
            "Dose": [0.1, 1, 0, np.nan, -2],
            "Control [1]": [2, np.nan, 0, 4, 8],
            "Control [2]": [3, 5, 6, 8, 10],
            "Aux": ["a", "b", "c", "d", "e"],
        })

    def test_custom_formula_can_use_transformed_x_and_series_coefficients(self):
        source = pd.DataFrame({"Dose": [2., 4., np.nan], "A": [1., 3., 7.], "B": [10., 20., 30.]})
        recipe = {
            "X": "Dose", "X transformation": "Custom formula", "X formula": "X^2",
            "Y transformation": "Custom formula", "Y formula": "=IF(Y > 0, K * Y + X, 0)",
            "Y columns": ["A", "B"], "Separate Y coefficients": True,
            "Y coefficients by series": {"A": 2., "B": 3.},
        }
        dialog = AnalysisDialog(None, source, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        data = analyse(method, source, options).tables[xy.TRANSFORMED]
        np.testing.assert_array_equal(data["Dose"], [4, 16, np.nan])
        np.testing.assert_array_equal(data["A"], [6, 22, np.nan])
        np.testing.assert_array_equal(data["B"], [34, 76, np.nan])

    def test_summary_ci_transforms_the_mean_and_t_interval_not_the_sd(self):
        from scipy.stats import t

        source = pd.DataFrame({"Dose": [1., 2.], "A [Mean]": [10., 20.],
                               "A [SD]": [2., 3.], "A [N]": [9., np.nan]})
        source.attrs["table_format"] = "XY with precomputed error"
        recipe = {
            "X": "Dose", "Y transformation": "Log10", "Y columns": ["A [Mean]"],
            "Y uncertainty": "Transform interval limits",
        }
        dialog = AnalysisDialog(None, source, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        data = analyse(method, source, options).tables[xy.TRANSFORMED]
        half_width = t.ppf(.975, 8) * 2 / 3
        np.testing.assert_allclose(data["A [Lower]"], [np.log10(10 - half_width), np.nan])
        np.testing.assert_allclose(data["A [Upper]"], [np.log10(10 + half_width), np.nan])
        np.testing.assert_allclose(data["A [Mean]"], np.log10([10., 20.]))
        self.assertNotIn("A [SD]", data)
        self.assertEqual(data["A [N]"].iloc[0], 9.)

    def test_custom_x_can_depend_on_each_series_mean(self):
        source = pd.DataFrame({"Dose": [2., 4.], "A [1]": [2., 8.], "A [2]": [6., np.nan],
                               "B": [10., 4.], "Label": ["a", "b"]})
        options = {
            "X": "Dose", xy.X_OPERATION: xy.CUSTOM, xy.X_FORMULA: "X=Y/X",
            xy.Y_OPERATION: xy.CUSTOM, xy.Y_FORMULA: "Y-X",
            xy.Y_COLUMNS: ["A [1]", "A [2]", "B"], xy.REPLICATES: xy.MEANS,
        }
        data = analyse(xy.METHOD, source, options).tables[xy.TRANSFORMED]
        np.testing.assert_array_equal(data["Dose"], [2., 2., 5., 1.])
        np.testing.assert_array_equal(data["A"], [2., 6., np.nan, np.nan])
        np.testing.assert_array_equal(data["B"], [np.nan, np.nan, 5., 3.])
        self.assertEqual(data["Label"].tolist(), ["a", "b", "a", "b"])

    def test_summary_affine_reverses_asymmetric_errors_and_scales_sem(self):
        source = pd.DataFrame({"X": [2., 4., 1.], "A [Mean]": [1., 2., 3.], "A [SEM]": [.2, -.3, 0.],
                               "A [N]": [4, 5, 6], "B [Center]": [10., 20., 30.],
                               "B [Minus]": [1., 2., 3.], "B [Plus]": [4., 5., 6.]})
        recipe = {
            "X": "X", xy.Y_OPERATION: xy.CUSTOM, xy.Y_FORMULA: "10-X*Y",
            xy.Y_COLUMNS: ["A [Mean]", "B [Center]"], summary.UNCERTAINTY: summary.EXACT,
        }
        tables = analyse(xy.METHOD, source, recipe).tables
        data = tables[xy.TRANSFORMED]
        np.testing.assert_allclose(data["A [SEM]"], [.4, np.nan, 0.])
        np.testing.assert_array_equal(data["A [N]"], [4, 5, 6])
        np.testing.assert_array_equal(data["B [Center]"], [-10, -70, -20])
        np.testing.assert_array_equal(data["B [Minus]"], [8, 20, 6])
        np.testing.assert_array_equal(data["B [Plus]"], [2, 8, 3])
        self.assertEqual(tables["Notes"].loc["Rows without transformed Y uncertainty", "Value"], 1)

    def test_summary_undefined_interval_and_untouched_columns(self):
        source = pd.DataFrame({"X": [1., 2.], "A [Center]": [1., 4.], "A [Lower]": [-1., 2.],
                               "A [Upper]": [2., 8.], "B [Mean]": [2., 3.], "B [SD]": [.3, .4]})
        recipe = {"X": "X", xy.Y_OPERATION: "Reciprocal", xy.Y_COLUMNS: ["A [Center]"],
                  summary.UNCERTAINTY: summary.LIMITS}
        data = analyse(xy.METHOD, source, recipe).tables[xy.TRANSFORMED]
        np.testing.assert_array_equal(data["A [Center]"], [1., .25])
        np.testing.assert_array_equal(data["A [Lower]"], [np.nan, .125])
        np.testing.assert_array_equal(data["A [Upper]"], [np.nan, .5])
        pd.testing.assert_frame_equal(data[["B [Mean]", "B [SD]"]], source[["B [Mean]", "B [SD]"]])

    def test_custom_formula_validation_focuses_its_editor(self):
        options = {"X": "Dose", xy.X_OPERATION: xy.CUSTOM, xy.X_FORMULA: "Colonna + X"}
        dialog = AnalysisDialog(None, self.frame, current=(xy.METHOD, options), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("Usa solo X, Y e K", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), dialog.controls[xy.X_FORMULA][1])
        dialog.controls[xy.X_FORMULA][1].setText("X=SQRT(X)")
        self.assertTrue(dialog.banner.isHidden())
        self.assertIn(xy.X_PARAMETER, dialog.hidden)
        self.assertIn(xy.Y_COLUMNS, dialog.hidden)
        dialog.controls[xy.X_FORMULA][1].setText("K*(X+Y)")
        self.assertNotIn(xy.X_PARAMETER, dialog.hidden)
        self.assertNotIn(xy.Y_COLUMNS, dialog.hidden)
        dialog.controls[xy.X_FORMULA][1].setText("X=SQRT(X)")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

    def test_edit_recipe_handles_axes_and_missing_replicates_independently(self):
        recipe = {
            "X": "Dose", xy.Y_COLUMNS: ["Control [1]", "Control [2]"],
            xy.X_OPERATION: "Natural log", xy.Y_OPERATION: "Multiply by", xy.Y_PARAMETER: 1.5,
        }
        dialog = AnalysisDialog(None, self.frame, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        self.assertIn("xy_transform", dict(MENUS)["Analyze"])
        self.assertIn("Trasforma valori XY", dialog.windowTitle() + " " + ui(dialog.method))
        self.assertIn(xy.X_PARAMETER, dialog.hidden)
        self.assertNotIn(xy.Y_PARAMETER, dialog.hidden)
        dialog.controls[xy.Y_PARAMETER][1].setText("2,5")
        dialog.accept()
        method, options = dialog.result
        self.assertEqual(options[xy.Y_PARAMETER], 2.5)
        self.assertNotIn(xy.X_PARAMETER, options)
        output = analyse(method, self.frame, options).tables[xy.TRANSFORMED]
        np.testing.assert_allclose(output["Dose"], [np.log(.1), 0, np.nan, np.nan, np.nan])
        np.testing.assert_allclose(output["Control [1]"], [5, np.nan, 0, 10, 20])
        np.testing.assert_allclose(output["Control [2]"], [7.5, 12.5, 15, 20, 25])
        pd.testing.assert_series_equal(output["Aux"], self.frame["Aux"])
        self.assertEqual(self.frame.iloc[0, 1], 2)

    def test_parameter_validation_and_y_column_visibility(self):
        recipe = {"X": "Dose", xy.X_OPERATION: "Round to decimal places", xy.X_PARAMETER: 1.5}
        dialog = AnalysisDialog(None, self.frame, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        self.assertIn(xy.Y_COLUMNS, dialog.hidden)
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("numero intero", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), dialog.controls[xy.X_PARAMETER][1])
        y = dialog.controls[xy.Y_OPERATION][1]
        y.setCurrentIndex(y.findData("Reciprocal"))
        self.assertNotIn(xy.Y_COLUMNS, dialog.hidden)
        columns = dialog.controls[xy.Y_COLUMNS][1]
        for row in range(columns.count()):
            item = columns.item(row)
            item.setCheckState(Qt.CheckState.Checked if item.text() == "Control [1]" else Qt.CheckState.Unchecked)
        dialog.controls[xy.X_PARAMETER][1].setText("0")
        dialog.accept()
        method, options = dialog.result
        result = analyse(method, self.frame, options).tables[xy.TRANSFORMED]
        np.testing.assert_allclose(result["Control [1]"], [.5, np.nan, np.nan, .25, .125])
        pd.testing.assert_series_equal(result["Control [2]"], self.frame["Control [2]"])

    def test_logit_and_probit_keep_invalid_probabilities_blank(self):
        source = pd.DataFrame({"Probability": [.025, .5, .975, 0, 1, -1, np.nan],
                               "Response": [.975, .5, .025, 0, 1, 2, np.nan]})
        recipe = {
            "X": "Probability", xy.Y_COLUMNS: ["Response"],
            xy.X_OPERATION: "Logit", xy.Y_OPERATION: "Probit (offset 5)",
        }
        dialog = AnalysisDialog(None, source, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][xy.Y_OPERATION], recipe[xy.Y_OPERATION])
        tables = analyse(dialog.result[0], source, dialog.result[1]).tables
        data = tables[xy.TRANSFORMED]
        np.testing.assert_allclose(data["Probability"], [-3.6635616461296463, 0, 3.6635616461296454, *[np.nan] * 4])
        np.testing.assert_allclose(data["Response"], [6.95996398454005, 5, 3.04003601545995, *[np.nan] * 4])
        self.assertEqual(tables["Notes"].loc["Undefined transformed Y values", "Value"], 3)

    def test_series_coefficients_survive_edit_and_apply_to_the_replicate_means(self):
        source = pd.DataFrame({"Dose": [0., 1.], "A [1]": [2., np.nan],
                               "A [2]": [4., 8.], "B": [10., 20.]})
        recipe = {
            "X": "Dose", xy.Y_COLUMNS: ["A [1]", "A [2]", "B"],
            xy.Y_OPERATION: "Multiply by", xy.REPLICATES: xy.MEANS,
            "Separate Y coefficients": True,
            "Y coefficients by series": {"A [1]": 2., "A [2]": 2., "B": -1.},
        }
        dialog = AnalysisDialog(None, source, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        self.assertIn(xy.Y_PARAMETER, dialog.hidden)
        table = dialog.controls["Y coefficients by series"][1]
        self.assertEqual(table.rowCount(), 2)
        table.item(1, 1).setText("-1,5")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        self.assertEqual(options["Y coefficients by series"], {"A [1]": 2., "A [2]": 2., "B": -1.5})
        data = analyse(method, source, options).tables[xy.TRANSFORMED]
        np.testing.assert_array_equal(data[["A", "B"]], [[6., -15.], [16., -30.]])

    def test_gaussian_noise_repeats_by_column_and_preserves_blanks(self):
        source = self.frame.rename(columns={"Control [2]": "Treated"})
        recipe = {
            "X": "Dose", xy.X_OPERATION: xy.GAUSSIAN_NOISE, xy.X_PARAMETER: 0.,
            xy.Y_OPERATION: xy.GAUSSIAN_NOISE, xy.Y_PARAMETER: .2,
            xy.Y_COLUMNS: ["Control [1]", "Treated"], xy.SEED: 743,
        }
        dialog = AnalysisDialog(None, source, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        self.assertNotIn(xy.SEED, dialog.hidden)
        self.assertEqual(dialog.rows[xy.Y_PARAMETER][0].text(), ui("Noise standard deviation"))
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        tables = analyse(method, source, options).tables
        first = tables[xy.TRANSFORMED]
        self.assertEqual(tables["Notes"].loc[xy.SEED, "Value"], 743)
        pd.testing.assert_series_equal(first["Dose"], source["Dose"])
        self.assertTrue(np.isnan(first["Control [1]"].iloc[1]))
        reversed_options = {**options, xy.Y_COLUMNS: options[xy.Y_COLUMNS][::-1]}
        pd.testing.assert_frame_equal(first, analyse(method, source, reversed_options).tables[xy.TRANSFORMED])
        changed = analyse(method, source, {**options, xy.SEED: 744}).tables[xy.TRANSFORMED]
        self.assertNotEqual(first["Treated"].iloc[0], changed["Treated"].iloc[0])
        for field, value in ((xy.Y_PARAMETER, -.1), (xy.SEED, 1.5), (xy.SEED, 2**32)):
            with self.subTest(field=field, value=value), self.assertRaises(FieldError):
                analyse(method, source, {**options, field: value})

    def test_rank_and_zscore_transform_selected_row_means(self):
        source = pd.DataFrame({"Dose": [2., 1., 2., np.nan, 3.],
                               "A [1]": [1., 2., 0., np.nan, 0.],
                               "A [2]": [3., 1., 2., 1., 4.],
                               "B": [3., 3., 3., 3., 3.]})
        recipe = {
            "X": "Dose", xy.X_OPERATION: xy.RANK, xy.Y_OPERATION: xy.ZSCORE,
            xy.Y_COLUMNS: ["A [1]", "A [2]", "B"], xy.REPLICATES: xy.MEANS,
        }
        result = analyse(xy.METHOD, source, recipe).tables[xy.TRANSFORMED]
        np.testing.assert_array_equal(result["Dose"], [2.5, 1, 2.5, np.nan, 4])
        np.testing.assert_allclose(result["A"], np.array([.5, 0., -.5, -.5, .5]) / .5)
        self.assertTrue(result["B"].isna().all())

    def test_y_over_x_uses_transformed_x_for_every_selected_replicate(self):
        recipe = {
            "X": "Dose", xy.X_OPERATION: "Multiply by", xy.X_PARAMETER: 2.0,
            xy.Y_OPERATION: "Y / X", xy.Y_COLUMNS: ["Control [1]", "Control [2]"],
        }
        dialog = AnalysisDialog(None, self.frame, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        self.assertIn(xy.Y_PARAMETER, dialog.hidden)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        tables = analyse(method, self.frame, options).tables
        output = tables[xy.TRANSFORMED]
        np.testing.assert_allclose(output["Dose"], [.2, 2, 0, np.nan, -4])
        np.testing.assert_allclose(output["Control [1]"], [10, np.nan, np.nan, np.nan, -2])
        np.testing.assert_allclose(output["Control [2]"], [15, 2.5, np.nan, np.nan, -2.5])
        self.assertEqual(tables["Notes"].loc["Undefined transformed Y values", "Value"], 2)
        pd.testing.assert_series_equal(output["Aux"], self.frame["Aux"])

    def test_average_selected_replicates_before_transforming_them(self):
        source = pd.DataFrame({"Dose": [1., 2., 3., 4.], "A [1]": [1., 2., np.nan, 4.],
                               "A [2]": [3., np.nan, np.nan, 6.], "Untouched": [7, 8, 9, 10]})
        recipe = {
            "X": "Dose", xy.X_OPERATION: "Add a constant", xy.X_PARAMETER: 3.0,
            xy.Y_OPERATION: "Y / X", xy.Y_COLUMNS: ["A [1]", "A [2]"], xy.REPLICATES: xy.MEANS,
        }
        dialog = AnalysisDialog(None, source, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][xy.REPLICATES], xy.MEANS)
        method, options = dialog.result
        result = analyse(method, source, options).tables[xy.TRANSFORMED]
        self.assertEqual(list(result), ["Dose", "A", "Untouched"])
        np.testing.assert_allclose(result["A"], [.5, .4, np.nan, 5 / 7])
        self.assertEqual(result.attrs["worksheet_roles"], {"x": ["Dose"], "y": [["A"]]})
        pd.testing.assert_series_equal(source["Untouched"], result["Untouched"])

    def test_pair_operations_keep_the_requested_operand_order(self):
        source = pd.DataFrame({"Dose": [2., 4.], "Response": [8., 2.]})
        expected = {
            "X + Y": [10, 6],
            "X − Y": [-6, 2],
            "Y − X": [6, -2],
            "X × Y": [16, 8],
            "X / Y": [.25, 2],
            "Y / X": [4, .5],
        }
        for operation, response in expected.items():
            with self.subTest(operation=operation):
                options = {"X": "Dose", xy.Y_OPERATION: operation, xy.Y_COLUMNS: ["Response"]}
                data = analyse(xy.METHOD, source, options).tables[xy.TRANSFORMED]
                np.testing.assert_array_equal(data["Response"], response)
                pd.testing.assert_series_equal(data["Dose"], source["Dose"])

    def test_x_with_y_means_stacks_disjoint_series_without_losing_replicates(self):
        source = pd.DataFrame({"Dose": [2., 4.], "A [1]": [1., 5.], "A [2]": [3., np.nan],
                               "B": [8., 2.], "Label": ["First", "Second"]})
        recipe = {
            "X": "Dose", xy.X_OPERATION: "X − Y", xy.Y_COLUMNS: ["A [1]", "A [2]", "B"],
        }
        dialog = AnalysisDialog(None, source, current=(xy.METHOD, recipe), only=xy.METHOD)
        self.addCleanup(dialog.deleteLater)
        self.assertNotIn(xy.Y_COLUMNS, dialog.hidden)
        self.assertIn(xy.X_PARAMETER, dialog.hidden)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        data = analyse(method, source, options).tables[xy.TRANSFORMED]
        np.testing.assert_array_equal(data["Dose"], [0, -1, -6, 2])
        np.testing.assert_array_equal(data["A [1]"], [1, 5, np.nan, np.nan])
        np.testing.assert_array_equal(data["A [2]"], [3, np.nan, np.nan, np.nan])
        np.testing.assert_array_equal(data["B"], [np.nan, np.nan, 8, 2])
        self.assertEqual(data["Label"].tolist(), ["First", "Second", "First", "Second"])
        self.assertEqual(data.attrs["worksheet_roles"], {"x": ["Dose"], "y": [["A [1]", "A [2]"], ["B"]]})
