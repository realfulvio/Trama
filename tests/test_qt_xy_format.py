"""Existing XY tables: edit the draft, keep the source safe, then recalculate once."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd
from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.data import load_project
from analisi.i18n import active_language, set_language
from analisi.xy_series import xy_series
from trama_qt.window import MainWindow


class XYFormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["xy-format", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.window = MainWindow()
        self.project = self.window.project
        self.addCleanup(self.close)

    def close(self):
        self.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def table(self, x):
        frame = pd.DataFrame({"X": x, "A": [2, 4, 6], "B": [10, 20, 30]})
        frame.attrs["table_format"] = "xy"
        self.title, = self.project.add_tables({"Measurements": frame})
        self.window.show_sheet("data", self.title)
        self.data = self.project.tables[self.title]
        return self.data

    def change(self, task):
        errors = []

        def run():
            dialog = self.app.activeModalWidget()
            try:
                task(dialog)
                self.assertFalse(dialog.isVisible(), dialog.problem.text())
            except Exception as error:
                errors.append(error)
                dialog.reject()

        QTimer.singleShot(0, run)
        self.window.actions["format_data_table"].trigger()
        self.app.processEvents()
        if errors:
            raise errors[0]

    def reopen(self):
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "format.alab"
            self.project.save(filename)
            return load_project(filename)[self.title]

    def test_xy_conversion_with_titles_formula_and_horizontal_error(self):
        data = self.table([1, 2, 3])
        data.set_formula("Twice", 'COL("A") * 2')
        data.excluded = {(1, 2)}
        self.window.sheet.model().reload()
        original = data.frame()

        def apply(d):
            d.xy.y.setCurrentIndex(1)
            d.replicate_count.setValue(3)
            d.x_error.setChecked(True)
            d.tabs.setCurrentIndex(2)
            self.assertEqual(len(d.subrows), 3)
            d.subcolumns.model().setData(d.subcolumns.model().index(2, 0), "Last")
            d.tabs.setCurrentIndex(0)
            self.assertEqual(d.preview.horizontalHeaderItem(4).text(), "A\nLast")
            d.accept()

        self.change(apply)
        self.assertEqual(data.table_format, "XY with replicates")
        self.assertEqual(data.raw.columns.tolist(), ["X", "X [Error]", "A [1]", "A [2]", "A [3]",
                                                     "B [1]", "B [2]", "B [3]"])
        self.assertTrue(data.raw["B [2]"].isna().all())
        self.assertEqual(data.excluded, {(1, 5)})
        self.assertEqual(data.frame()["Twice"].tolist(), [4, 8, 12])
        self.assertEqual(data.frame().attrs["column_ids"]["A [1]"], original.attrs["column_ids"]["A"])
        self.assertEqual(self.reopen().worksheet_titles.common, {"3": "Last"})
        self.window.undo()
        self.assertEqual(data.table_format, "xy")
        pd.testing.assert_frame_equal(data.frame(), original)
        self.window.undo(redo=True)
        self.assertEqual(data.table_format, "XY with replicates")

        def single(d):
            d.xy.y.setCurrentIndex(0)
            d.x_error.setChecked(False)
            d.accept()

        self.change(single)
        pd.testing.assert_frame_equal(data.frame(), original)

    def test_summary_fields_protect_data_and_allow_empty_removal(self):
        data = self.table([0, 1, 2])

        def summary(d):
            d.xy.y.setCurrentIndex(2)
            d.xy.summary.setCurrentIndex(1)
            self.assertIn("SEM", d.preview.horizontalHeaderItem(2).text())
            d.accept()

        self.change(summary)
        self.assertEqual(self.reopen().raw.columns.tolist(),
                         ["X", "A [Mean]", "A [SEM]", "A [N]", "B [Mean]", "B [SEM]", "B [N]"])
        self.project.edit_cell(self.title, 0, 2, "0.5")
        before = data.raw

        def blocked(d):
            d.xy.y.setCurrentIndex(0)
            d.accept()
            self.assertTrue(d.isVisible())
            self.assertIn("A [SEM]", d.problem.text())
            d.reject()

        self.change(blocked)
        self.assertIs(data.raw, before)

    def test_generate_series_confirm_preview_grow_and_return_to_manual(self):
        data = self.table([9, 8, 7])

        def generate(d):
            d.xy.mode.setCurrentIndex(1)
            d.xy.start.setText("0,5")
            d.xy.step.setText("-0.2")
            self.assertEqual(float(d.preview.item(2, 0).text()), 0.1)
            d.accept()
            self.assertTrue(d.isVisible())
            self.assertEqual(data.raw["X"].tolist(), [9, 8, 7])
            d.xy.confirm.setChecked(True)
            QTest.keyClick(d.xy.step, Qt.Key.Key_Return)

        self.change(generate)
        self.assertEqual(data.raw["X"].tolist(), [0.5, 0.3, 0.1])
        self.assertEqual(self.reopen().locked_columns, (0,))
        self.assertFalse(self.window.sheet.model().index(1, 0).flags() & Qt.ItemFlag.ItemIsEditable)
        self.project.insert_rows(self.title, 1)
        self.assertEqual(data.raw["X"].tolist(), [0.5, 0.3, 0.1, -0.1])

        def manual(d):
            self.assertEqual(d.xy.mode.currentData(), "series")
            d.xy.mode.setCurrentIndex(0)
            d.accept()

        self.change(manual)
        self.assertFalse(data.locked_columns)
        self.assertEqual(data.raw["X"].tolist(), [0.5, 0.3, 0.1, -0.1])

    def test_dates_source_text_and_numeric_analysis_even_after_exclusion(self):
        raw = ["28/02/2024", "2024-02-29", "01/03/2024"]
        data = self.table(raw)

        def dates(d):
            d.xy.mode.setCurrentIndex(d.xy.mode.findData("dates"))
            d.accept()

        self.change(dates)
        self.assertEqual(self.window.sheet.model().frame["X"].tolist(), raw)
        restored = self.reopen()
        self.assertEqual(restored.raw["X"].tolist(), raw)
        frame = restored.frame(mask_excluded=True)
        self.assertEqual(frame["X"].tolist(), [0, 1, 2])
        result = xy_series(frame, {"X": "X", "Y columns": ["A"]})
        self.assertEqual(list(result.figure.axes[0].lines[0].get_xdata()), [0, 1, 2])
        data.excluded = {(0, 0)}
        self.assertEqual(data.frame(True)["X"].iloc[1:].tolist(), [1, 2])

        def custom(d):
            d.xy.origin.setCurrentIndex(1)
            d.xy.date.setDate(QDate(2024, 2, 29))
            d.xy.units.setCurrentIndex(d.xy.units.findData("hours"))
            d.accept()

        self.change(custom)
        self.assertEqual(self.reopen().frame()["X"].tolist(), [-24, 0, 24])
        with self.assertRaisesRegex(ValueError, "2"):
            self.project.edit_cell(self.title, 1, 0, "31/02/2024")
        self.assertEqual(data.raw["X"].tolist(), raw)
        self.window.undo()
        self.assertEqual(data.frame()["X"].tolist(), [0, 1, 2])

    def test_elapsed_time_over_a_day_and_missing(self):
        data = self.table(["00:30:15", None, "25:01:00"])

        def elapsed(d):
            d.xy.mode.setCurrentIndex(d.xy.mode.findData("elapsed"))
            d.accept()

        self.change(elapsed)
        x = self.reopen().frame()["X"]
        self.assertEqual(x.iloc[0], 30.25)
        self.assertTrue(pd.isna(x.iloc[1]))
        self.assertEqual(x.iloc[2], 1501)

    def test_numeric_to_date_requires_confirmation_and_preserves_input_on_cancel(self):
        data = self.table([1, 2, 3])

        def check(d):
            d.xy.mode.setCurrentIndex(d.xy.mode.findData("dates"))
            d.accept()
            self.assertTrue(d.problem.isVisible())
            d.xy.confirm.click()
            d.xy.mode.setCurrentIndex(1)
            self.assertFalse(d.xy.confirm.isChecked())
            d.reject()

        self.change(check)
        self.assertEqual(data.raw["X"].tolist(), [1, 2, 3])
        self.assertNotIn("xy_axis", data.raw.attrs)

        def clear(d):
            d.xy.mode.setCurrentIndex(d.xy.mode.findData("dates"))
            d.xy.confirm.click()
            d.accept()

        self.change(clear)
        self.assertTrue(data.raw["X"].isna().all())
        with self.assertRaisesRegex(ValueError, "first row"):
            self.project.edit_cell(self.title, 1, 0, "29/02/2024")
        self.project.paste(self.title, 0, 0, [["29/02/2024"], ["01/03/2024"]])
        self.assertEqual(self.reopen().frame()["X"].iloc[:2].tolist(), [0, 1])
        self.project.rename_column(self.title, 0, "Visit")
        self.assertEqual(self.reopen().frame()["Visit"].iloc[:2].tolist(), [0, 1])
        self.project.delete_columns(self.title, [0])
        self.assertNotIn("xy_axis", self.reopen().raw.attrs)

    def test_paste_into_generated_x_is_atomic_and_y_extends_series(self):
        data = self.table([None, None, None])

        def generate(d):
            d.xy.mode.setCurrentIndex(1)
            d.xy.step.setText("1/0")
            d.accept()
            self.assertTrue(d.problem.isVisible())
            d.xy.step.setText("1/4")
            d.accept()

        self.change(generate)
        with self.assertRaisesRegex(ValueError, "manual"):
            self.project.paste(self.title, 1, 0, [["-1", "25"]])
        self.assertEqual(data.raw["A"].tolist(), [2, 4, 6])
        self.project.paste(self.title, 3, 1, [["8", "40"]])
        self.assertEqual(self.reopen().raw["X"].tolist(), [0, 0.25, 0.5, 0.75])
        self.project.move_rows(self.title, 2, 3, 0)
        self.assertEqual(data.raw["X"].tolist(), [0, 0.25, 0.5, 0.75])
        self.assertEqual(data.raw["A"].tolist(), [6, 2, 4, 8])

    def test_fill_series_and_generated_x_agree_after_5000_rows(self):
        from analisi.numeric_series import ARITHMETIC, plan_numeric_series
        from analisi.xy_axis import series_values
        data = self.table([1, 2, 3])
        for start, step in [("0.5", "-0.2"), ("-0,3", "0,1"), ("0", "0.001")]:
            with self.subTest(start=start, step=step):
                spec = {"mode": "series", "start": start, "step": step}
                plan = plan_numeric_series(data, 0, 0, mode=ARITHMETIC, start_text=start,
                                           step_text=step, count=5001)
                expected = series_values(spec, 5001)
                self.assertEqual(plan.values.tobytes(), expected.tobytes())
                self.assertEqual(plan.preview_first, tuple(expected[:3]))
                self.assertEqual(plan.preview_last, tuple(expected[-2:]))

    def test_preview_stays_exact_across_series_size_threshold(self):
        from analisi.xy_axis import series_values
        spec = {"mode": "series", "start": "0.5", "step": "-0.2"}
        self.assertEqual(series_values(spec, 5001)[:4].tolist(), series_values(spec, 4).tolist())

    def test_each_summary_layout_is_reversible_and_retains_series_identity(self):
        data = self.table([1, 2, 3])
        before = data.frame().attrs["column_ids"]
        for option in range(8):
            def convert(d):
                d.xy.y.setCurrentIndex(2)
                d.xy.summary.setCurrentIndex(option)
                d.accept()

            self.change(convert)
            saved = self.reopen()
            self.assertEqual(saved.table_format, "XY with precomputed error")
            self.assertEqual(saved.frame().attrs["column_ids"][saved.columns[1]], before["A"])

        def reset(d):
            d.xy.y.setCurrentIndex(0)
            d.accept()

        self.change(reset)
        self.assertEqual(data.columns, ("X", "A", "B"))
        self.assertEqual(data.frame().attrs["column_ids"], before)

    def test_dates_are_numeric_for_formulas_but_editable_as_original_text(self):
        data = self.table(["01/03/2024", "02/03/2024", "04/03/2024"])

        def enable(d):
            d.xy.mode.setCurrentIndex(d.xy.mode.findData("dates"))
            d.accept()

        self.change(enable)
        data.set_formula("Hours", 'COL("X") * 24')
        self.window.sheet.model().reload()
        self.assertEqual(self.window.sheet.model().frame["X"].iloc[1], "02/03/2024")
        self.assertEqual(data.frame()["Hours"].tolist(), [0, 24, 72])
        self.project.edit_cell(self.title, 0, 0, "29/02/2024")
        self.assertEqual(self.reopen().frame()["Hours"].tolist(), [0, 48, 96])

    def test_all_y_and_x_changes_roll_back_on_column_collision(self):
        data = self.table([1, 2, 3])
        data.set_formula("B [2]", 'COL("A") + 1')
        self.window.sheet.model().reload()
        before = data.frame()

        def apply(d):
            d.xy.mode.setCurrentIndex(1)
            d.xy.confirm.click()
            d.xy.y.setCurrentIndex(1)
            d.accept()
            self.assertTrue(d.problem.isVisible())
            d.reject()

        self.change(apply)
        pd.testing.assert_frame_equal(data.frame(), before)

    def test_existing_xy_recipe_follows_first_replicate_and_undo(self):
        from analisi.xy_series import XY_METHOD
        from trama_qt.xy_structure import replicates
        data = self.table([1, 2, 3])
        options = {"X": "X", "Y columns": ["A", "B"], "Series style": {"A": "Points", "B": "Line"}}
        run = self.project.candidate(self.title, XY_METHOD, options)
        self.project.add_result(run, xy_series(data.frame(), options))
        changed = self.project.set_worksheet_xy_structure(self.title, None, data.worksheet_titles,
                                                         y_layout=replicates(2))
        self.assertEqual(changed, [run])
        self.assertEqual(run.options["Y columns"], ["A [1]", "B [1]"])
        self.assertEqual(run.options["Series style"], {"A [1]": "Points", "B [1]": "Line"})
        xy_series(data.frame(True), run.options)
        self.assertEqual(self.reopen().analyses[0][1], run.options)
        self.project.undo()
        self.assertEqual(run.options, options)
        self.project.undo(redo=True)
        self.assertEqual(run.options["Y columns"], ["A [1]", "B [1]"])

    def test_automatic_width_keeps_original_decimal_visible_after_conversion(self):
        data = self.table([1, 2, 3])
        data.raw["A"] = [3.141592653589793, 0.1, 0.1234]
        self.window.sheet.model().reload()

        def replicates(d):
            d.xy.y.setCurrentIndex(1)
            d.accept()

        self.change(replicates)
        view = self.window.sheet
        value = view.model().index(0, 1).data()
        self.assertEqual(value, "3.141592653589793")
        self.assertGreaterEqual(view.columnWidth(1), view.fontMetrics().horizontalAdvance(value) + 10)
