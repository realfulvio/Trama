"""Page's test in the Qt window, offscreen.

The dialog, the confirmed condition order, validation, a data edit, undo and redo,
exclusion, a missing column and a project round trip. Skipped when PySide6 is not available.
"""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

import pandas as pd

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QWidget
except ImportError:
    QApplication = None

from analisi import page_ordered as page
from analisi.i18n import set_language

CSV = Path(__file__).resolve().parent / "data" / "page_ordered" / "senza-pareggi.csv"
ORDER = ["V1", "V2", "V3"]


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, **values):
    from trama_qt.page_ordered_dialog import ConditionOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, ConditionOrder):
            control.set_values(value)
        else:
            position = control.findData(value if value is not None else "")
            assert position >= 0, (name, value)
            control.setCurrentIndex(position)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, frame=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = pd.read_csv(CSV) if frame is None else frame
        parent = QWidget()
        parent.shortcuts = []
        parent.show_shortcuts = lambda: parent.shortcuts.append("F1")
        dialog = AnalysisDialog(parent, frame, current=current or (page.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(parent.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog._parent_probe = parent
        return dialog

    def test_menu_captions_and_the_proposed_order(self):
        dialog = self.dialog()
        dialog.query.setText("ordered repeated")
        found = [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        self.assertEqual(found, [page.METHOD])
        self.assertEqual(dialog.heading.text(), page.METHOD)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Test"])
        self.assertEqual(dialog.controls[page.CONDITIONS][1].values(), ORDER)
        self.assertNotIn("Soggetto", dialog.controls[page.CONDITIONS][1].values())
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Test di Page per misure ripetute ordinate")
        self.assertEqual(dialog.rows[page.CONDITIONS][0].text(), "Condizioni")
        self.assertEqual(dialog.rows[page.P_METHOD][0].text(), "Metodo del valore p")
        self.assertEqual(dialog.controls[page.P_METHOD][1].currentText(), "Automatico")
        self.assertEqual(dialog.controls[page.CONDITIONS][1].up.text(), "Su")
        self.assertEqual(dialog.controls[page.CONDITIONS][1].reverse.text(), "Inverti")

    def test_keyboard_moves_a_condition_and_enter_confirms(self):
        dialog = self.dialog()
        order = dialog.controls[page.CONDITIONS][1]
        self.assertFalse(any(button.autoDefault() for button in (order.up, order.down, order.reverse)))
        order.list.setCurrentRow(0)
        QTest.keyClick(order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(order.values(), ["V2", "V1", "V3"])
        order.reverse_order()
        self.assertEqual(order.values(), ["V3", "V1", "V2"])
        fill(dialog, **{page.CONDITIONS: ORDER, page.P_METHOD: page.EXACT})
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][page.CONDITIONS], ORDER)
        self.assertEqual(dialog.result[1][page.P_METHOD], page.EXACT)
        fresh = self.dialog()
        fresh.activateWindow()
        self.app.processEvents()
        QTest.keyClick(fresh.focusWidget() or fresh, Qt.Key.Key_F1)
        self.assertEqual(fresh._parent_probe.shortcuts, ["F1"])
        focused = fresh.controls[page.P_METHOD][1]
        focused.setFocus()
        QTest.keyClick(focused, Qt.Key.Key_Tab)
        self.assertFalse(focused.hasFocus())
        QTest.keyClick(fresh, Qt.Key.Key_Escape)
        self.assertIsNone(fresh.result)

    def test_a_short_selection_keeps_the_dialog_open_until_it_is_repaired(self):
        dialog = self.dialog()
        fill(dialog, **{page.CONDITIONS: ["V1", "V2"]})
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertEqual(dialog.error_field, page.CONDITIONS)
        self.assertEqual(dialog.banner.objectName(), "errorBanner")
        fill(dialog, **{page.CONDITIONS: ORDER})
        self.assertFalse(dialog.banner.isVisible())
        self.assertIsNone(dialog.error_field)

    def test_a_missing_column_is_named_and_long_names_stay_intact(self):
        dialog = self.dialog(current=(page.METHOD, {page.CONDITIONS: ["V1", "V2", "Gone"], page.P_METHOD: page.EXACT}))
        self.assertIn("Gone", dialog.controls[page.CONDITIONS][1].values())
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("Gone", dialog.banner.text())
        self.assertEqual(dialog.error_field, page.CONDITIONS)
        long = "baseline measurement before the first treatment visit"
        middle = "middle visit with a long condition name"
        final = "final visit after treatment and follow-up"
        frame = pd.DataFrame({long: [1.0, 2, 3, 4], middle: [2.0, 3, 4, 5], final: [3.0, 4, 6, 7]})
        wide = self.dialog(frame)
        order = wide.controls[page.CONDITIONS][1]
        self.assertEqual(order.values(), [long, middle, final])
        self.assertEqual(order.list.item(0).text(), long)
        wide.accept()
        self.assertEqual(wide.result[1][page.CONDITIONS], [long, middle, final])

    def test_there_is_no_monte_carlo_and_the_dialog_fits(self):
        from trama_qt import theme
        dialog = self.dialog()
        labels = [dialog.rows[name][0].text() for name in dialog.rows]
        self.assertNotIn("Seed", labels)
        self.assertNotIn("Permutations", labels)
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog().minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language, hint))
                    self.assertLessEqual(hint.height(), 768, (dark, language, hint))
        finally:
            theme.apply(self.app)
            set_language("en")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))

    def tearDown(self):
        set_language("en")

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
        window.show()
        self.app.processEvents()

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()
        self.addCleanup(close)
        return window

    def wait(self, window=None, timeout=60):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            if dialog.method != page.METHOD:
                dialog.method = page.METHOD
                dialog.configure_fields()
            fill(dialog, **values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self):
        self.window.open_path(CSV)
        self.wait()
        self.title = self.window.selected[1]
        self.through_dialog(lambda: self.window.analyze(page.METHOD), {
            page.CONDITIONS: ORDER, page.P_METHOD: page.EXACT,
        })
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def test_edit_undo_redo_exclusion_and_reopen(self):
        window = self.window
        run = self.first_run()
        self.assertEqual(float(run.result.tables[page.TEST].iloc[0]["L"]), 53.0)
        self.assertIsNone(run.result.figure)
        window.show_sheet("data", self.title)
        self.assertTrue(window.edit_cell(self.title, 0, 1, "9"))
        self.wait()
        edited = float(window.project.runs[0].result.tables[page.TEST].iloc[0]["L"])
        self.assertNotEqual(edited, 53.0)
        window.undo()
        self.wait()
        self.assertEqual(float(window.project.runs[0].result.tables[page.TEST].iloc[0]["L"]), 53.0)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(float(window.project.runs[0].result.tables[page.TEST].iloc[0]["L"]), edited)
        window.undo()
        self.wait()
        affected = window.project.toggle_exclusion(self.title, [(0, 2)])
        window.refresh_runs(affected)
        self.wait()
        excluded = window.project.runs[0].result.tables[page.TEST].iloc[0]
        self.assertEqual(int(excluded["N"]), 3)
        self.assertNotEqual(float(excluded["L"]), 53.0)
        window.undo()
        self.wait()
        self.assertEqual(int(window.project.runs[0].result.tables[page.TEST].iloc[0]["N"]), 4)
        self.assertEqual(float(window.project.runs[0].result.tables[page.TEST].iloc[0]["L"]), 53.0)
        project = self.folder / "page.alab"
        window.project.save(project)
        raw = project.read_bytes()
        if raw[:1] == b"PK":
            import zipfile
            with zipfile.ZipFile(project) as archive:
                raw = archive.read("project.json")
        stored = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(stored[0], page.METHOD)
        self.assertEqual(stored[1][page.CONDITIONS], ORDER)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNone(reopened.calculation_error, reopened.calculation_error)
        self.assertEqual(float(reopened.result.tables[page.TEST].iloc[0]["p"]),
                         float(run.result.tables[page.TEST].iloc[0]["p"]))
        self.assertEqual(self.errors, [])

    def test_renaming_a_condition_is_a_recipe_error(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        window = self.window
        self.first_run()
        window.show_sheet("data", self.title)
        affected = window.project.rename_column(self.title, 3, "Visit three")
        window.refresh_runs(affected)
        self.wait()
        run = window.project.runs[0]
        self.assertIn("V3", run.calculation_error)
        window.show_sheet("result", 0)
        seen = {}

        def exec_(dialog):
            dialog.accept()
            seen["field"] = dialog.error_field
            seen["text"] = dialog.banner.text()
            seen["result"] = dialog.result
            return QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            window.change_parameters()
        self.assertIsNone(seen["result"])
        self.assertEqual(seen["field"], page.CONDITIONS)
        self.assertIn("V3", seen["text"])


if __name__ == "__main__":
    unittest.main()
