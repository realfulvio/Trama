"""Jonckheere–Terpstra in the Qt window, offscreen.

The dialog, the confirmed group order, validation, a data edit, undo and redo, and a project round trip.
Skipped when PySide6 is not available.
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

from analisi import jonckheere_terpstra as jt
from analisi.i18n import set_language

CSV = Path(__file__).resolve().parent / "data" / "jonckheere_terpstra" / "dati.csv"
ORDER = ["Bassa", "Media", "Alta"]


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, **values):
    from trama_qt.jonckheere_terpstra_dialog import ColumnOrder, LevelOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, (ColumnOrder, LevelOrder)):
            if isinstance(control, LevelOrder):
                control.set_levels(value)
            else:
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
        dialog = AnalysisDialog(parent, frame, current=current or (jt.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(parent.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog._parent_probe = parent
        return dialog

    def test_menu_captions_and_the_proposed_order(self):
        dialog = self.dialog()
        dialog.query.setText("jonck")
        found = [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        self.assertEqual(found, [jt.METHOD])
        self.assertEqual(dialog.heading.text(), jt.METHOD)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Test"])
        self.assertEqual(dialog.controls[jt.GROUP_ORDER][1].values(), ["Alta", "Bassa", "Media"])
        self.assertNotIn(jt.RESPONSE, dialog.hidden)
        self.assertIn(jt.VARIABLES, dialog.hidden)
        self.assertNotIn(jt.GROUP_ORDER, dialog.hidden)
        self.assertIn(jt.SEED, dialog.hidden)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Test di Jonckheere–Terpstra")
        self.assertEqual(dialog.rows[jt.GROUP_ORDER][0].text(), "Ordine dei gruppi")
        self.assertEqual(dialog.rows[jt.P_METHOD][0].text(), "Metodo del valore p")
        self.assertEqual(dialog.controls[jt.ALTERNATIVE][1].currentText(), "Bilaterale")
        self.assertEqual(dialog.controls[jt.P_METHOD][1].currentText(), "Automatico")

    def test_keyboard_moves_a_level_and_enter_confirms(self):
        dialog = self.dialog()
        order = dialog.controls[jt.GROUP_ORDER][1]
        self.assertFalse(any(button.autoDefault() for button in (order.up, order.down, order.reverse, order.reset)))
        order.list.setCurrentRow(0)
        QTest.keyClick(order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(order.values(), ["Bassa", "Alta", "Media"])
        order.reverse_order()
        self.assertEqual(order.values(), ["Media", "Alta", "Bassa"])
        order.restore()
        self.assertEqual(order.values(), ["Alta", "Bassa", "Media"])
        fill(dialog, **{jt.GROUP_ORDER: ORDER})
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][jt.GROUP_ORDER], ORDER)
        self.assertNotIn(jt.SEED, dialog.result[1])
        fresh = self.dialog()
        fresh.activateWindow()
        self.app.processEvents()
        QTest.keyClick(fresh.focusWidget() or fresh, Qt.Key.Key_F1)
        self.assertEqual(fresh._parent_probe.shortcuts, ["F1"])
        focused = fresh.controls[jt.INPUT][1]
        focused.setFocus()
        QTest.keyClick(focused, Qt.Key.Key_Tab)
        self.assertFalse(focused.hasFocus())
        QTest.keyClick(fresh, Qt.Key.Key_Escape)
        self.assertIsNone(fresh.result)

    def test_a_short_order_keeps_the_dialog_open_on_the_field(self):
        dialog = self.dialog()
        fill(dialog, **{jt.GROUP_ORDER: ["Bassa", "Media"]})
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertEqual(dialog.error_field, jt.GROUP_ORDER)
        self.assertIn("order", dialog.banner.text().lower())
        fill(dialog, **{jt.GROUP_ORDER: ORDER})
        self.assertFalse(dialog.banner.isVisible())
        self.assertIsNone(dialog.error_field)

    def test_stale_levels_show_the_information_banner(self):
        dialog = self.dialog(current=(jt.METHOD, {
            jt.INPUT: jt.GROUPED, jt.RESPONSE: "Risposta", jt.GROUP: "Dose",
            jt.GROUP_ORDER: ["Bassa", "Media", "Alta", "Extra"],
        }))
        order = dialog.controls[jt.GROUP_ORDER][1]
        self.assertTrue(order.note.isVisible())
        self.assertEqual(order.note.objectName(), "infoBanner")
        self.assertIn("Extra", order.note.text())
        order.restore()
        self.assertFalse(order.note.isVisible())
        self.assertEqual(order.values(), ["Alta", "Bassa", "Media"])

    def test_monte_carlo_shows_the_seed_and_the_dialog_fits(self):
        from trama_qt import theme
        dialog = self.dialog()
        fill(dialog, **{jt.P_METHOD: jt.MONTE_CARLO})
        self.assertNotIn(jt.SEED, dialog.hidden)
        self.assertNotIn(jt.PERMUTATIONS, dialog.hidden)
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog().minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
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
            if dialog.method != jt.METHOD:
                dialog.method = jt.METHOD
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
        self.through_dialog(lambda: self.window.analyze(jt.METHOD), {
            jt.INPUT: jt.GROUPED, jt.RESPONSE: "Risposta", jt.GROUP: "Dose",
            jt.GROUP_ORDER: ORDER, jt.ALTERNATIVE: jt.TWO_SIDED, jt.P_METHOD: jt.EXACT,
        })
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def test_edit_undo_redo_and_reopen(self):
        window = self.window
        run = self.first_run()
        self.assertEqual(float(run.result.tables[jt.TEST_SHEET].iloc[0]["J"]), 25.5)
        self.assertIsNone(run.result.figure)
        window.show_sheet("data", self.title)
        window.edit_cell(self.title, 1, 1, "9")
        self.wait()
        edited = float(window.project.runs[0].result.tables[jt.TEST_SHEET].iloc[0]["J"])
        self.assertNotEqual(edited, 25.5)
        window.undo()
        self.wait()
        self.assertEqual(float(window.project.runs[0].result.tables[jt.TEST_SHEET].iloc[0]["J"]), 25.5)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(float(window.project.runs[0].result.tables[jt.TEST_SHEET].iloc[0]["J"]), edited)
        window.undo()
        self.wait()
        project = self.folder / "jonckheere.alab"
        window.project.save(project)
        raw = project.read_bytes()
        if raw[:1] == b"PK":
            import zipfile
            with zipfile.ZipFile(project) as archive:
                raw = archive.read("project.json")
        stored = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(stored[0], jt.METHOD)
        self.assertEqual(stored[1][jt.GROUP_ORDER], ORDER)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNone(reopened.calculation_error)
        self.assertEqual(float(reopened.result.tables[jt.TEST_SHEET].iloc[0]["p"]), float(run.result.tables[jt.TEST_SHEET].iloc[0]["p"]))
        self.assertEqual(self.errors, [])

    def test_dropping_a_level_reopens_the_dialog(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        window = self.window
        self.first_run()
        seen = {}

        def exec_(dialog):
            seen["field"] = dialog.error_field
            seen["text"] = dialog.banner.text()
            return QDialog.DialogCode.Rejected

        window.show_sheet("data", self.title)
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            window.edit_cell(self.title, 0, 0, "Media")
            self.wait()
            window.edit_cell(self.title, 3, 0, "Media")
            self.wait()
            window.edit_cell(self.title, 6, 0, "Media")
            self.wait()
        self.assertEqual(seen.get("field"), jt.GROUP_ORDER)
        self.assertTrue(seen.get("text"))
