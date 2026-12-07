"""Qt UI tests for Formula Dependencies inspector in Classica Qt (offscreen)."""
import gc
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd

try:
    from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMenu
except ImportError:
    QApplication = None

from analisi.data import Dataset
from analisi.i18n import active_language, set_language
from trama_qt import theme
from trama_qt.classic_bar import MENUS
from trama_qt.shortcuts_dialog import ShortcutsDialog
from trama_qt.window import MainWindow


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtFormulaDependenciesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light")
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window.resize(1024, 768)
        self.window.show()
        self.addCleanup(self._close_window)
        self.app.processEvents()

    def _close_window(self):
        if getattr(self.window, "formula_dependencies", None) is not None:
            self.window.formula_dependencies.close()
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _load_pack_sheet(self):
        df = pd.DataFrame({
            "ID": ["r1", "r2", "r3"],
            "Dose mg": [1, 2, 4],
            "Sito": ["Centro A", "Centro B", "Centro A"],
            "Controllo": [10, 11, 12],
        })
        formulas = {
            "Aggiustata": '=2*COL("Dose mg")',
            "Log": '=LN(COL("Aggiustata"))',
            "Centrata": '=COL("Log")-MEAN(COL("Log"))',
            "Indice": '=COL("Aggiustata")+COL("Centrata")',
            "Etichetta": '=CONCATENATE(COL("Sito")," | ",COL("ID"))',
        }
        title = "Misure"
        self.window.project.add_tables({title: df})
        for name, expr in formulas.items():
            self.window.project.set_formula(title, name, expr)
        self.window.project.history.clear()
        self.window.project.dirty = False
        self.window.show_sheet("data", title)
        self.app.processEvents()
        return title

    def test_menu_shortcuts_f1_header_menu_and_editor_entry(self):
        # Regression check: fails on base 723a86c7de9a4e54a5dd9f59287d07cf587a262e
        self.assertIn("formula_dependencies", dict(MENUS)["Insert"])
        self.assertIn("formula_dependencies", self.window.actions)
        action = self.window.actions["formula_dependencies"]
        self.assertEqual(action.shortcut().toString(), "Ctrl+Shift+D")

        shortcuts = ShortcutsDialog(self.window)
        self.addCleanup(shortcuts.deleteLater)
        found_in_f1 = []
        for i in range(shortcuts.tree.topLevelItemCount()):
            head = shortcuts.tree.topLevelItem(i)
            for j in range(head.childCount()):
                row = head.child(j)
                if "Ctrl+Shift+D" in row.text(1):
                    found_in_f1.append((row.text(0), row.text(1)))
        self.assertTrue(found_in_f1, "Formula dependencies shortcut missing from F1 dialog")

        title = self._load_pack_sheet()
        # Header context menu triggers open_formula_dependencies for clicked column.
        header = self.window.sheet.horizontalHeader()
        col_idx = self.window.project.tables[title].columns.index("Indice")
        pos = QPoint(header.sectionViewportPosition(col_idx) + 5, 5)
        captured_actions = []

        def trigger_menu():
            menu = self.app.activePopupWidget()
            if isinstance(menu, QMenu):
                captured_actions.extend(a.text() for a in menu.actions() if not a.isSeparator())
                target = next((act for act in menu.actions() if "Dipendenze formula" in act.text()), None)
                menu.close()
                if target is not None:
                    target.trigger()

        QTimer.singleShot(0, trigger_menu)
        self.window.sheet._heading_menu(pos, header)
        self.app.processEvents()
        self.assertTrue(any("Dipendenze formula" in text for text in captured_actions))
        panel = self.window.formula_dependencies
        self.assertIsNotNone(panel)
        self.assertTrue(panel.isVisible())
        self.assertEqual(panel._current_column, "Indice")
        self.assertLessEqual(panel.width(), 1024)
        self.assertLessEqual(panel.height(), 768)

        # FormulaEditor button opens/focuses inspector on the edited column.
        panel.close()
        self.app.processEvents()
        self.window.edit_formula("Aggiustata")
        self.app.processEvents()
        editor = self.window.formula_editor
        self.assertIsNotNone(editor)
        self.assertTrue(hasattr(editor, "dependencies_button"))
        editor.dependencies_button.click()
        self.app.processEvents()
        self.assertTrue(panel.isVisible())
        self.assertEqual(panel._current_column, "Aggiustata")

    def test_bidirectional_navigation_search_back_copy_and_keyboard(self):
        title = self._load_pack_sheet()
        ds = self.window.project.tables[title]
        indice_col = ds.columns.index("Indice")
        self.window.sheet.setCurrentIndex(self.window.sheet.model().index(1, indice_col))
        self.window.actions["formula_dependencies"].trigger()
        self.app.processEvents()

        panel = self.window.formula_dependencies
        self.assertEqual(panel.formula_box.toPlainText(), ds.formulas["Indice"])
        self.assertEqual([panel.uses_tree.topLevelItem(i).text(2) for i in range(panel.uses_tree.topLevelItemCount())],
                         ["Aggiustata", "Centrata", "Dose mg", "Log"])
        self.assertEqual(panel.used_by_tree.topLevelItemCount(), 0)
        self.assertFalse(panel.back_button.isEnabled())

        # Search on original names filters both directions without altering structure/paths.
        panel.search.setText("dose")
        self.app.processEvents()
        self.assertEqual(panel.uses_tree.topLevelItemCount(), 1)
        item = panel.uses_tree.topLevelItem(0)
        self.assertEqual(item.text(2), "Dose mg")
        self.assertEqual(item.text(3), "Indice → Aggiustata → Dose mg")
        panel.search.clear()
        self.app.processEvents()

        # Enter key in uses_tree navigates to Dose mg (selects & scrolls column into view).
        dose_item = panel.uses_tree.topLevelItem(2)  # Dose mg
        panel.uses_tree.setCurrentItem(dose_item)
        panel.uses_tree.setFocus()
        QTest.keyClick(panel.uses_tree, Qt.Key.Key_Return)
        self.app.processEvents()

        self.assertEqual(panel._current_column, "Dose mg")
        self.assertEqual(self.window.sheet.currentIndex().column(), ds.columns.index("Dose mg"))
        self.assertTrue(panel.back_button.isEnabled())
        self.assertEqual(panel.uses_tree.topLevelItemCount(), 0)
        self.assertEqual([panel.used_by_tree.topLevelItem(i).text(2)
                          for i in range(panel.used_by_tree.topLevelItemCount())],
                         ["Aggiustata", "Log", "Indice", "Centrata"])

        # Copy list produces 4-field TSV without evaluating formulas.
        with patch("analisi.data.formula", side_effect=AssertionError("Must not evaluate")):
            panel.copy_button.click()
            self.app.processEvents()
        tsv = QGuiApplication.clipboard().text()
        lines = tsv.splitlines()
        self.assertEqual(len(lines), 5)
        for line in lines:
            self.assertEqual(len(line.split("\t")), 4)

        # Back to starting column restores Indice and its row selection.
        panel.back_button.click()
        self.app.processEvents()
        self.assertEqual(panel._current_column, "Indice")
        self.assertEqual(self.window.sheet.currentIndex().column(), indice_col)
        self.assertEqual(self.window.sheet.currentIndex().row(), 1)

        # Escape closes the panel.
        QTest.keyClick(panel, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(panel.isVisible())

    def test_far_column_navigation_in_wide_sheet(self):
        # 210 columns so navigation to column 205 must scroll viewport horizontally.
        data = {f"Col_{i:03d}": [float(i), float(i + 1)] for i in range(206)}
        title = "Largo"
        self.window.project.add_tables({title: pd.DataFrame(data)})
        self.window.project.set_formula(title, "Target", '=COL("Col_205") + COL("Col_000")')
        self.window.show_sheet("data", title)
        self.app.processEvents()

        self.window.open_formula_dependencies(column_name="Target")
        self.app.processEvents()
        panel = self.window.formula_dependencies
        item = panel.uses_tree.topLevelItem(1)
        self.assertEqual(item.text(2), "Col_205")
        panel.uses_tree.itemDoubleClicked.emit(item, 0)
        self.app.processEvents()

        self.assertEqual(self.window.sheet.currentIndex().column(), 205)
        rect = self.window.sheet.visualRect(self.window.sheet.currentIndex())
        self.assertTrue(self.window.sheet.viewport().rect().intersects(rect))

    def test_updates_on_rename_move_delete_replace_undo_redo_and_closed_panel_zero_scans(self):
        title = self._load_pack_sheet()
        self.window.open_formula_dependencies(column_name="Indice")
        self.app.processEvents()
        panel = self.window.formula_dependencies

        # Rename Dose mg -> Dose in mg, then Undo and Redo.
        self.window.project.rename_column(title, 1, "Dose in mg")
        self.window.reshow()
        self.app.processEvents()
        self.assertIn("Dose in mg", [panel.uses_tree.topLevelItem(i).text(2)
                                     for i in range(panel.uses_tree.topLevelItemCount())])

        self.window.undo()
        self.app.processEvents()
        self.assertIn("Dose mg", [panel.uses_tree.topLevelItem(i).text(2)
                                  for i in range(panel.uses_tree.topLevelItemCount())])

        self.window.undo(redo=True)
        self.app.processEvents()
        self.assertIn("Dose in mg", [panel.uses_tree.topLevelItem(i).text(2)
                                     for i in range(panel.uses_tree.topLevelItemCount())])

        # Move / reorder columns (e.g. swap Aggiustata and Centrata in column_order).
        ds = self.window.project.tables[title]
        order = list(ds.columns)
        a_idx, c_idx = order.index("Aggiustata"), order.index("Centrata")
        order[a_idx], order[c_idx] = order[c_idx], order[a_idx]
        self.window.project.edit(title, "Reorder", lambda t: setattr(t, "column_order", tuple(order)))
        self.window.reshow()
        self.app.processEvents()
        self.assertEqual([panel.uses_tree.topLevelItem(i).text(2)
                          for i in range(panel.uses_tree.topLevelItemCount())[:2]],
                         ["Centrata", "Aggiustata"])

        # Replace formula.
        self.window.project.set_formula(title, "Indice", '=COL("Centrata") * 2')
        self.window.reshow()
        self.app.processEvents()
        self.assertEqual([panel.uses_tree.topLevelItem(i).text(2)
                          for i in range(panel.uses_tree.topLevelItemCount())],
                         ["Centrata", "Log", "Aggiustata", "Dose in mg"])

        # Delete an unreferenced source column (Controllo at index 3) and freeze a formula column.
        self.window.project.delete_columns(title, [3])
        self.window.reshow()
        self.app.processEvents()
        self.assertNotIn("Controllo", self.window.project.tables[title].columns)

        # Freeze Indice -> Indice becomes a source column with zero "Uses".
        indice_idx = self.window.project.tables[title].columns.index("Indice")
        self.window.freeze_worksheet_formula(indice_idx)
        self.app.processEvents()
        self.assertEqual(panel.uses_tree.topLevelItemCount(), 0)

        # Undo freeze restores Indice as a formula with its dependencies.
        self.window.undo()
        self.app.processEvents()
        self.assertEqual([panel.uses_tree.topLevelItem(i).text(2)
                          for i in range(panel.uses_tree.topLevelItemCount())],
                         ["Centrata", "Log", "Aggiustata", "Dose in mg"])

        # Stored unresolved reference displays diagnostic banner with path & intervention target.
        ds = self.window.project.tables[title]
        ds.formulas["Rotta"] = '=COL("ColonnaAssente")'
        if ds.column_order is not None:
            ds.column_order = (*ds.column_order, "Rotta")
        self.window.reshow()
        self.app.processEvents()
        self.assertTrue(panel.navigate_to_column("Rotta"))
        self.app.processEvents()
        self.assertTrue(panel.diagnostic_banner.isVisible())
        self.assertIn("ColonnaAssente", panel.diagnostic_banner.text())
        self.assertIn("Rotta", panel.diagnostic_banner.text())

        # Closed panel causes ZERO dependency scans on edits/recalc.
        ds.formulas.pop("Rotta", None)
        if ds.column_order is not None:
            ds.column_order = tuple(c for c in ds.column_order if c != "Rotta")
        panel.close()
        self.app.processEvents()
        with patch.object(panel, "sync_from_window") as spy_sync, \
                patch("analisi.formula_dependencies.SheetDependencyGraph.from_dataset") as spy_build:
            self.window.edit_cell(title, 0, 0, "99")
            self.window.project.set_formula(title, "Etichetta", '=COL("Sito")')
            self.window.reshow()
            self.app.processEvents()
        spy_sync.assert_not_called()
        spy_build.assert_not_called()

    def test_empty_sheet_multi_project_isolation_and_close_releases_project(self):
        # Empty-formula sheet shows explicit brief message.
        self.window.project.add_tables({"SenzaFormule": pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]})})
        self.window.show_sheet("data", "SenzaFormule")
        self.app.processEvents()
        self.window.open_formula_dependencies(column=0)
        self.app.processEvents()
        panel = self.window.formula_dependencies
        self.assertTrue(panel.empty_sheet_banner.isVisible())

        # Second project with same sheet & column names stays completely isolated.
        self.window.new_project()
        self.app.processEvents()
        self.window.project.add_tables({"SenzaFormule": pd.DataFrame({"A": [10.0, 20.0], "B": [30.0, 40.0]})})
        self.window.project.set_formula("SenzaFormule", "B_calc", "=A * 5")
        self.window.show_sheet("data", "SenzaFormule")
        self.app.processEvents()
        self.assertFalse(panel.empty_sheet_banner.isVisible())
        self.assertEqual([panel.used_by_tree.topLevelItem(i).text(2)
                          for i in range(panel.used_by_tree.topLevelItemCount())], ["B_calc"])

        # Closing project with active panel releases closed project (weakref -> None).
        closed_proj_ref = weakref.ref(self.window.project)
        self.window.project.dirty = False
        self.window.close_project()
        self.app.processEvents()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        gc.collect()
        self.assertIsNone(closed_proj_ref())
        self.assertTrue(panel.empty_sheet_banner.isVisible())

    def test_draft_preview_cycle_and_missing_do_not_modify_project_and_support_en_dark(self):
        with TemporaryDirectory() as tmp:
            project_path = Path(tmp) / "test.alab"
            title = self._load_pack_sheet()
            self.window.project.save(project_path)
            saved_before = project_path.read_bytes()
            self.window.project.dirty = False
            self.window.project.history.clear()

            self.window.open_formula_dependencies(column_name="Aggiustata")
            self.window.edit_formula("Aggiustata")
            self.app.processEvents()
            panel = self.window.formula_dependencies
            editor = self.window.formula_editor

            # Draft 1: cycle Aggiustata -> Centrata -> Log -> Aggiustata
            editor.expression.setPlainText('=COL("Centrata")')
            self.app.processEvents()
            self.assertTrue(panel.draft_container.isVisible())
            self.assertTrue(panel.draft_box.isVisible())
            self.assertIn("Aggiustata → Centrata → Log → Aggiustata", panel.draft_status.text())
            # Confirmed dependencies of Aggiustata remain untouched.
            self.assertEqual([panel.uses_tree.topLevelItem(i).text(2)
                              for i in range(panel.uses_tree.topLevelItemCount())], ["Dose mg"])

            # Draft 2: missing reference
            editor.expression.setPlainText('=COL("Colonna ignota")')
            self.app.processEvents()
            self.assertIn("Colonna ignota", panel.draft_status.text())

            # Test EN + Dark mode + 1600x1000 while draft & panel are open.
            self.window.resize(1600, 1000)
            set_language("en")
            theme.set_mode("dark")
            panel.sync_from_window()
            self.app.processEvents()
            self.assertIn("Unconfirmed draft", panel.draft_heading.text())
            self.assertIn("Missing columns in draft", panel.draft_status.text())

            # Cancel draft -> no dirty flag, no undo history, saved .alab unchanged.
            editor.cancelled.emit()
            self.app.processEvents()
            self.assertIsNone(self.window.formula_editor)
            self.assertFalse(panel.draft_container.isVisible())
            self.assertFalse(self.window.project.dirty)
            self.assertFalse(self.window.project.history.can_apply(redo=False))
            self.assertEqual(project_path.read_bytes(), saved_before)


if __name__ == "__main__":
    unittest.main()
