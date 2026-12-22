"""Desktop number formatting and column sizing in the Classic Qt interface."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from analisi.data import Dataset, load_project, project_document, save_project
from analisi.worksheet_number_format import format_number, validated_spec
from tests import test_qt_worksheet_number_format as base


def adaptive(digits=2, threshold=7, expand=True):
    return dict(mode="adaptive", digits=digits, threshold=threshold, expand=expand)


class AdaptiveDecimalTests(unittest.TestCase):
    def test_padding_and_threshold_preserve_all_meaningful_digits(self):
        for value, expected in ((1234567.5, "1234567.50"), (10000000, "1.00e+07"),
                                (-12345678, "-1.2345678e+07"), (9007199254740993, "9.007199254740993e+15"),
                                (0.12345678901234568, "0.12345678901234568"), (-0.0, "0.00"),
                                (0.000125, "0.000125"), (float("inf"), None), (pd.NA, None), (True, None)):
            with self.subTest(value=value):
                self.assertEqual(format_number(value, adaptive()), expected)
        self.assertEqual(format_number(1.002, adaptive(threshold=0), decimal_mark=","), "1,002e+00")
        self.assertEqual(format_number(0.0, adaptive(threshold=0)), "0.00e+00")
        self.assertEqual(format_number(1.0, adaptive(0)), "1")
        self.assertEqual(format_number(2.125, adaptive(expand=False)), "2.12")
        self.assertEqual(format_number(-0.0001, adaptive(expand=False)), "0.00")
        self.assertEqual(format_number(1.239e10, adaptive(expand=False)), "1.24e+10")

    def test_bad_options_are_refused(self):
        for bad in (adaptive(-1), adaptive(13), adaptive(threshold=-1), adaptive(threshold=True),
                    adaptive(threshold=123), adaptive(expand=1), dict(mode="adaptive", digits=2)):
            with self.assertRaises(ValueError):
                validated_spec(bad)

    def test_project_keeps_old_formats_separate_for_earlier_readers(self):
        data = Dataset(pd.DataFrame({"X": [1.0, 2.0], "Y": [3.0, 4.5]}),
                       analyses=[("Linear regression", {"X": "X", "Y": "Y"})])
        fixed = dict(mode="fixed", digits=3)
        data.set_number_format(["X"], fixed)
        data.set_number_format(["Y"], adaptive())
        data.set_result_number_format(0, "Data", [1], adaptive(4, 0))
        data.set_result_number_format(0, "Data", [2], fixed)
        table = project_document({"Study": data})["tables"][0]
        self.assertEqual(table["number_formats"], {"X": fixed})
        self.assertEqual(table["result_number_formats"], {0: {"Data": [[2, fixed]]}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decimals.alab"
            save_project(path, {"Study": data})
            read = load_project(path)["Study"]
        self.assertEqual(read.number_formats, data.number_formats)
        self.assertEqual(read.result_number_formats, data.result_number_formats)
        pd.testing.assert_frame_equal(data.raw, read.raw, check_dtype=False)


@unittest.skipIf(base.QApplication is None, "PySide6 is not available")
class QtDecimalColumnsTests(unittest.TestCase):
    setUpClass = classmethod(base.QtNumberFormatTests.setUpClass.__func__)
    setUp = base.QtNumberFormatTests.setUp
    _close = base.QtNumberFormatTests._close
    select = base.QtNumberFormatTests.select

    def open_data(self):
        w = self.window
        title, = w.project.add_tables({"Measurements": base.FIXTURE.copy()})
        w.show_sheet("data", title)
        self.select(w.sheet, 0, 1, 3, 2, current=(1, 1))
        return w.project.tables[title]

    def test_direct_decimal_command_uses_the_same_preview_without_touching_values(self):
        from trama_qt.worksheet_number_format import NumberFormatDialog
        w = self.window
        data = self.open_data()
        original = data.raw.copy()
        menu = w.command_menus["Change"].actions()
        from trama_qt.classic_bar import command_submenu
        for key in ("number_format", "decimal_format"):
            self.assertIn(w.actions[key], menu)
        zoom = command_submenu(w, "Change", "qt.menu_zoom")
        for key in ("sheet_zoom_in", "sheet_zoom_out"):
            self.assertIn(w.actions[key], zoom.actions())
        action = w.actions["decimal_format"]
        self.assertIn(action, w.toolbar.buttons["number_format"].menu().actions())

        def direct(d):
            self.assertEqual(d.draft.mode, "adaptive")
            self.assertTrue(d.mode_buttons["automatic"].isHidden())
            self.assertEqual(d.digits.value(), 0)
            self.assertTrue(d.expand.isChecked())
            self.assertEqual(d.threshold.value(), 7)
            d.digits.setValue(4)
            self.assertEqual(d.shown.text(), "1.23456789012345")
            d.confirm()
            return d.result()

        with patch.object(NumberFormatDialog, "exec", direct):
            action.trigger()
        self.assertEqual(data.number_formats, {"Dose": adaptive(4), "Risposta": adaptive(4)})
        pd.testing.assert_frame_equal(data.raw, original)

        def reopen(d):
            self.assertEqual(d.digits.value(), 4)
            d.always.click()
            d.reject()
            return d.result()

        with patch.object(NumberFormatDialog, "exec", reopen):
            action.trigger()
        self.assertEqual(data.number_formats["Dose"], adaptive(4))
        w.undo()
        self.assertEqual(data.number_formats, {})

    def test_adaptive_preview_applies_once_and_undo_restores_data(self):
        from trama_qt.worksheet_number_format import NumberFormatDialog
        w = self.window
        data = self.open_data()
        self.assertIn("number_format", w.toolbar.buttons)

        def edit(dialog):
            dialog.mode_buttons["adaptive"].click()
            self.assertTrue(dialog.expand.isChecked())
            self.assertEqual(dialog.threshold.value(), 7)
            dialog.digits.setValue(2)
            self.assertEqual(dialog.shown.text(), "1.23456789012345")
            dialog.always.click()
            self.assertFalse(dialog.threshold.isEnabled())
            dialog.expand.click()
            self.assertEqual(dialog.shown.text(), "1.23e+00")
            dialog.expand.click()
            self.assertEqual(data.number_formats, {})
            dialog.confirm()
            return dialog.result()

        with patch.object(NumberFormatDialog, "exec", edit):
            w.change_number_format()
        self.assertEqual(data.number_formats, {"Dose": adaptive(2, 0), "Risposta": adaptive(2, 0)})
        self.assertEqual(w.sheet.model().index(1, 1).data(), "1.23456789012345e+00")
        self.assertEqual(w.sheet.model().index(1, 1).data(base.Qt.ItemDataRole.EditRole), "1.23456789012345")
        w.undo()
        self.assertEqual(data.number_formats, {})
        w.undo(redo=True)
        self.assertEqual(data.number_formats["Dose"], adaptive(2, 0))

    def test_expanding_the_dialog_near_the_taskbar_keeps_its_frame_visible(self):
        from analisi.worksheet_number_format import FormatColumn, FormatTarget
        from trama_qt.worksheet_number_format import NumberFormatDialog
        target = FormatTarget([FormatColumn(0, "Signal")], [], {"mode": "automatic"}, 1.23, False, False)
        dialog = NumberFormatDialog(self.window, target)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        bounds = dialog.screen().availableGeometry()
        dialog.move(bounds.x() + 10, bounds.bottom() - dialog.frameGeometry().height() - 3)
        self.app.processEvents()
        self.assertTrue(bounds.contains(dialog.frameGeometry()))
        dialog.mode_buttons["adaptive"].click()
        self.app.processEvents()
        self.assertTrue(bounds.contains(dialog.frameGeometry()), str(dialog.frameGeometry()))

    def test_existing_settings_survive_reopening_the_dialog_and_cancel(self):
        from trama_qt.worksheet_number_format import NumberFormatDialog
        data = self.open_data()
        previous = adaptive(5, 3, False)
        data.set_number_format(["Dose"], previous)
        self.window.sheet.model().refresh_formats()

        def cancel(dialog):
            self.assertTrue(dialog.mode_buttons["adaptive"].isChecked())
            self.assertEqual(dialog.digits.value(), 5)
            self.assertFalse(dialog.expand.isChecked())
            self.assertEqual(dialog.threshold.value(), 3)
            dialog.threshold.setValue(1)
            dialog.always.click()
            dialog.reject()
            return dialog.result()

        with patch.object(NumberFormatDialog, "exec", cancel):
            self.window.change_number_format()
        self.assertEqual(data.number_formats, {"Dose": previous})

    def test_change_buttons_remain_visible_in_a_narrow_worksheet(self):
        self.open_data()
        for width in (1000, 1600, 1000):
            self.window.resize(width, 680)
            self.app.processEvents()
            for name in ("cell_background", "number_format", "column_width"):
                self.assertTrue(self.window.toolbar.buttons[name].isVisible(), (name, width))

    def test_column_width_action_changes_selected_columns_only(self):
        w = self.window
        self.open_data()
        self.assertIn("column_width", w.actions)
        from trama_qt.column_width import ColumnWidthDialog
        self.assertIn(w.actions["column_width"], w.command_menus["Change"].actions())
        view = w.sheet
        widths = lambda: [view.columnWidth(i) for i in range(4)]
        before = widths()
        dirty = w.project.dirty
        with patch.object(ColumnWidthDialog, "exec", lambda d: d.reject() or d.result()):
            w.change_column_width()
        self.assertEqual(widths(), before)

        def edit(dialog):
            dialog.width_field.setValue(173)
            dialog.accept()
            return dialog.result()

        with patch.object(ColumnWidthDialog, "exec", edit):
            w.change_column_width()
        self.assertEqual(widths(), [before[0], 173, 173, before[3]])
        self.assertEqual(w.project.dirty, dirty)
        with patch.object(ColumnWidthDialog, "exec", edit):
            w.change_column_width(column=3)
        self.assertEqual(widths(), [before[0], 173, 173, 173])
