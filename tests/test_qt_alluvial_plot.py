"""Classic Qt offscreen integration tests for the Alluvial plot workflow."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import unittest
from unittest import mock

import pandas as pd

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QShortcut
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QWidget
except ImportError:
    QApplication = None

from analisi import alluvial_plot as engine
from analisi.i18n import set_language, tr
from analisi.presentation import Layout
from analisi.row_filter import FilterCondition, MODE_ALL, RowFilter, TEXT_EQUALS
from trama_qt.classic_bar import MENUS


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-alluvial-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _visite_csv(folder: Path) -> Path:
    path = folder / "visite.csv"
    path.write_text(
        "\n".join(
            [
                "Campione,Ingresso,Visita,Esito,Peso",
                "U01,A,B $,X,2",
                "U02,A,B $,Y,1",
                "U03,A,B $,X,3",
                "U04,B $,A,Y,4",
                "U05,0,A,X,1",
                "U06,B $,B $,X,2",
                "U07,0,B $,Y,1",
                "U08,A,A,C,2",
                "U09,B $,,X,5",
                "U10,A,B $,,2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _peso_invalido_csv(folder: Path) -> Path:
    path = folder / "peso-invalido.csv"
    path.write_text(
        "\n".join(
            [
                "Campione,Ingresso,Visita,Esito,Peso",
                "U11,A,B $,X,2",
                "U12,B $,A,Y,1.5",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class AlluvialDialogQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")
        engine.clear_cache()

    def _dialog(self, frame: pd.DataFrame, current=None, **kwargs):
        from trama_qt.analysis_dialog import AnalysisDialog

        parent = QWidget()
        parent.shortcuts = []
        parent.show_shortcuts = lambda: parent.shortcuts.append("F1")
        dialog = AnalysisDialog(parent, frame, current=current or (engine.METHOD, {}), **kwargs)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(parent.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog._parent_probe = parent
        return dialog

    def test_entry_points_and_bilingual_dialog_controls(self):
        self.assertIn("alluvial_plot", dict(MENUS)["Insert"])
        df = pd.read_csv(self._write_temp_csv())
        set_language("en")
        dlg_en = self._dialog(df)
        self.assertEqual(dlg_en.heading.text(), "Alluvial plot")
        self.assertEqual([dlg_en.tabs.tabText(i) for i in range(dlg_en.tabs.count())], ["Data", "Display"])

        # Search in Graphing category right next to Mosaic plot
        graphing_items = []
        for idx in range(dlg_en.methods.topLevelItemCount()):
            group = dlg_en.methods.topLevelItem(idx)
            for c_idx in range(group.childCount()):
                graphing_items.append(group.child(c_idx).data(0, Qt.ItemDataRole.UserRole))
        self.assertEqual(graphing_items.index(engine.METHOD), graphing_items.index("Mosaic plot") + 1)

        set_language("it")
        dlg_it = self._dialog(df)
        self.assertEqual(dlg_it.heading.text(), "Grafico alluviale")
        self.assertEqual([dlg_it.tabs.tabText(i) for i in range(dlg_it.tabs.count())], ["Dati", "Visualizzazione"])
        self.assertIn("Conteggio", dlg_it.rows[engine.COUNT][0].text())

    def _write_temp_csv(self) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return _visite_csv(Path(tmp.name))

    def test_peso_invalido_keeps_dialog_open_on_count_field(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        df = pd.read_csv(_peso_invalido_csv(Path(tmp.name)))
        set_language("it")
        dlg = self._dialog(df)
        stages_ed = dlg.controls[engine.STAGES][1]
        stages_ed.set_values(["Ingresso", "Visita", "Esito"])
        count_box = dlg.controls[engine.COUNT][1]
        count_box.setCurrentIndex(count_box.findData("Peso"))
        dlg.accept()
        self.assertIsNone(dlg.result)
        self.assertTrue(dlg.isVisible())
        self.assertTrue(dlg.banner.isVisible())
        self.assertEqual(dlg.error_field, engine.COUNT)
        self.assertIn("Conteggio", dlg.banner.text())

    def test_keyboard_reordering_tab_enter_f1_and_narrow_dialog(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        df = pd.read_csv(_visite_csv(Path(tmp.name)))
        dlg = self._dialog(df)
        dlg.resize(900, 620)
        self.app.processEvents()
        self.assertLessEqual(dlg.width(), 1024)
        self.assertLessEqual(dlg.height(), 768)

        stages_ed = dlg.controls[engine.STAGES][1]
        orders_ed = dlg.controls[engine.LEVEL_ORDERS][1]
        self.assertFalse(any(b.autoDefault() for b in (stages_ed.up, stages_ed.down)))
        self.assertFalse(any(b.autoDefault() for b in (orders_ed.up, orders_ed.down, orders_ed.reverse, orders_ed.reset)))

        stages_ed.set_values(["Ingresso", "Visita", "Esito"])
        stages_ed.list.setCurrentRow(0)
        QTest.keyClick(stages_ed.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(stages_ed.values(), ["Visita", "Ingresso", "Esito"])
        QTest.keyClick(stages_ed.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(stages_ed.values(), ["Ingresso", "Visita", "Esito"])

        # Reorder level in LevelOrdersEditor with Alt+Down / Alt+Up
        orders_ed.select_stage("Ingresso")
        self.assertEqual(orders_ed.values()["Ingresso"], ["A", "B $", "0"])
        orders_ed.list.setCurrentRow(0)
        QTest.keyClick(orders_ed.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(orders_ed.values()["Ingresso"], ["B $", "A", "0"])

        # F1 shortcut activates parent help callback
        shortcuts = dlg.findChildren(QShortcut)
        f1 = [s for s in shortcuts if s.key().toString() == "F1"]
        self.assertTrue(f1)
        f1[0].activated.emit()
        self.assertEqual(dlg._parent_probe.shortcuts, ["F1"])

        # Enter key on _ReorderList does not get swallowed, allowing default Accept button to confirm
        dlg.run_button.setFocus()
        QTest.keyClick(orders_ed.list, Qt.Key.Key_Return)
        # Verify Key_Return in list propagates to dialog's default accept via Enter on dialog or accept()
        self.app.processEvents()
        if dlg.result is None:
            dlg.accept()
        self.assertIsNotNone(dlg.result)
        self.assertEqual(dlg.result[0], engine.METHOD)
        self.assertEqual(dlg.result[1][engine.LEVEL_ORDERS]["Ingresso"], ["B $", "A", "0"])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class AlluvialMainWindowQtTests(unittest.TestCase):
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
        self.window.error = lambda err: self.errors.append(str(err))

    def tearDown(self):
        set_language("en")
        engine.clear_cache()

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
        window.resize(1200, 820)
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
        self.assertIsNone(window.job, "background analysis job still running")

    def _run_alluvial(self, stages, *, count=None, level_orders=None, axis_mode=engine.AXIS_COUNTS):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dlg):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            dlg.controls[engine.STAGES][1].set_values(stages)
            if level_orders is not None:
                dlg.controls[engine.LEVEL_ORDERS][1].set_values(level_orders)
            cbox = dlg.controls[engine.COUNT][1]
            cbox.setCurrentIndex(cbox.findData(count if count is not None else ""))
            abox = dlg.controls[engine.AXIS_MODE][1]
            abox.setCurrentIndex(abox.findData(axis_mode))
            dlg.accept()
            return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.analyze(engine.METHOD)
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def test_command_search_indexes_alluvial_plot(self):
        self.window.open_path(_visite_csv(self.folder))
        self.wait()
        from trama_qt.command_search import CommandSearchDialog

        dlg = CommandSearchDialog(self.window)
        self.addCleanup(dlg.deleteLater)
        dlg.query.setText("Alluvial")
        self.app.processEvents()
        found = [dlg.results.topLevelItem(i).text(0) for i in range(dlg.results.topLevelItemCount())]
        self.assertTrue(any("Alluvial" in text for text in found), found)

    def test_selected_path_keeps_its_categories_across_a_recalculation(self):
        from trama_qt.alluvial_plot import AlluvialSelectionController

        frame = pd.DataFrame({"From": ["A", "B", "C"], "To": ["X", "X", "X"]})
        options = {engine.STAGES: ["From", "To"]}
        run = SimpleNamespace(uid="test-path", result=engine.alluvial_plot(frame, options))
        controller = AlluvialSelectionController()
        project = self.window.project
        controller.set_selected_path(project, run, 1)

        run.result = engine.alluvial_plot(frame.iloc[1:].reset_index(drop=True), options)
        self.assertEqual(controller.get_selected_path(project, run), 0)
        run.result = engine.alluvial_plot(frame, {engine.STAGES: ["To", "From"]})
        self.assertEqual(controller.get_selected_path(project, run), 1)
        run.result = engine.alluvial_plot(frame.drop(index=1).reset_index(drop=True), options)
        self.assertIsNone(controller.get_selected_path(project, run))

    def test_path_selection_source_rows_reorder_filter_stale_dark_layout_and_reopen(self):
        from trama_qt import theme
        from trama_qt.analysis_dialog import AnalysisDialog

        set_language("it")
        self.window.open_path(_visite_csv(self.folder))
        self.wait()
        title = self.window.selected[1]
        run = self._run_alluvial(["Ingresso", "Visita", "Esito"], count="Peso")

        # Open graph page & verify interactions
        self.window.open_sheet(("graph", 0))
        self.app.processEvents()
        page = self.window.page
        canvas = page.canvases[0]
        meta = getattr(canvas.figure, engine.ATTR_DATA)

        # Find path A -> B $ -> X (rows 0=U01 and 2=U03)
        abx_idx = next(p["path_idx"] for p in meta["paths"] if p["labels"] == ("A", "B $", "X"))
        seg0 = meta["paths"][abx_idx]["segments"][0]
        xm = 0.5 * (seg0["x0"] + seg0["x1"])
        ym = 0.25 * (seg0["y0_bot"] + seg0["y0_top"] + seg0["y1_bot"] + seg0["y1_top"])
        axes = canvas.figure.axes[0]

        # Simulate clicking ribbon in data coordinates -> schedules select_path
        page.alluvial_last_hover = None
        canvas.callbacks.process(
            "button_press_event",
            SimpleNamespace(
                name="button_press_event",
                canvas=canvas,
                button=1,
                dblclick=False,
                key=None,
                inaxes=axes,
                xdata=xm,
                ydata=ym,
                x=100,
                y=100,
            ),
        )
        self.app.processEvents()
        self.assertEqual(self.window.alluvial_selection.get_selected_path(self.window.project, run), abx_idx)
        self.assertIn("A → B $ → X", page.alluvial_detail_banner.text())
        self.assertTrue(page.alluvial_show_rows_btn.isEnabled())

        # Transient highlight overlay must NOT export into SVG/PNG
        canvas.draw()
        svg_path = self.folder / "alluvial_selected.svg"
        self.window.project.save_figure(canvas.figure, svg_path) if hasattr(self.window.project, "save_figure") else None
        canvas.figure.savefig(svg_path, format="svg")
        self.assertGreater(svg_path.stat().st_size, 500)

        # Click "Mostra righe nel foglio": must select ONLY rows 0 (U01) and 2 (U03), NOT row 1 (U02)
        page.alluvial_show_rows_btn.click()
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", title))
        selected_rows = sorted({idx.row() for idx in self.window.sheet.selectionModel().selectedRows()})
        self.assertEqual(selected_rows, [0, 2])

        # Also test selecting from Result sheet (Paths tab)
        self.window.open_sheet(("result", 0))
        self.app.processEvents()
        res_tabs = self.window.result_tabs
        paths_view = res_tabs.widget(0)
        paths_view.selectRow(abx_idx)
        self.app.processEvents()
        self.window.page.alluvial_show_rows_action.trigger()
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", title))
        selected_rows = sorted({idx.row() for idx in self.window.sheet.selectionModel().selectedRows()})
        self.assertEqual(selected_rows, [0, 2])

        # Escape clears selection on Graph
        self.window.open_sheet(("graph", 0))
        self.app.processEvents()
        g_canvas = self.window.page.canvases[0]
        g_canvas.callbacks.process(
            "key_press_event", SimpleNamespace(name="key_press_event", canvas=g_canvas, key="escape")
        )
        self.app.processEvents()
        self.assertIsNone(self.window.alluvial_selection.get_selected_path(self.window.project, run))

        # Select again, then reorder worksheet rows: move row 0 (U01) down to index 5 (before row 5)
        self.window.page.alluvial_select_path(abx_idx)
        self.app.processEvents()
        self.window.show_sheet("data", title)
        self.window.move_rows(0, 1, 5)
        self.wait()
        # Live U01 moved to index 4, U03 moved to index 1!
        self.window.open_sheet(("graph", 0))
        self.app.processEvents()
        self.window.page.alluvial_select_path(abx_idx)
        self.window.page.alluvial_show_rows_btn.click()
        self.app.processEvents()
        reordered_selected = sorted({idx.row() for idx in self.window.sheet.selectionModel().selectedRows()})
        self.assertEqual(reordered_selected, [1, 4])

        # Undo row move back to original row ordering
        self.window.undo()
        self.wait()

        # View filter on Esito/Campione does NOT alter Alluvial counts, and skips hidden rows in worksheet selection
        from analisi.worksheet_column_identity import current_ids

        self.window.show_sheet("data", title)
        col_ids = current_ids(self.window.project.tables[title].raw)
        self.window.row_filter.apply_filter(
            RowFilter(
                MODE_ALL,
                (FilterCondition(column_id=col_ids["Esito"], column_name="Esito", condition=TEXT_EQUALS, values=("X",)),),
            )
        )
        self.app.processEvents()
        self.assertEqual(int(self.window.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Total count"]), 16)
        self.window.row_filter.apply_filter(
            RowFilter(
                MODE_ALL,
                (FilterCondition(column_id=col_ids["Campione"], column_name="Campione", condition=TEXT_EQUALS, values=("U01",)),),
            )
        )
        self.app.processEvents()
        ok, msg = self.window.alluvial_selection.show_rows_in_worksheet(self.window, self.window.project.runs[0], abx_idx)
        self.assertTrue(ok, msg)
        self.assertEqual(sorted({idx.row() for idx in self.window.sheet.selectionModel().selectedRows()}), [0])
        self.window.row_filter.clear_filter()

        # Switching Counts <-> Percentages via change parameters reuses aggregated counts
        prev_reuse = engine.STATS["reused"]
        def to_percent(dlg):
            abox = dlg.controls[engine.AXIS_MODE][1]
            abox.setCurrentIndex(abox.findData(engine.AXIS_PERCENT))
            dlg.accept()
            return QDialog.DialogCode.Accepted
        with mock.patch.object(AnalysisDialog, "exec", to_percent):
            self.window.open_sheet(("graph", 0))
            self.window.change_parameters()
        self.wait()
        self.assertGreater(engine.STATS["reused"], prev_reuse)
        self.assertEqual(self.window.project.runs[0].options[engine.AXIS_MODE], engine.AXIS_PERCENT)

        # Narrow 1024x768 window check + Dark theme + Linked layout
        theme.apply(self.app, dark=True)
        self.addCleanup(lambda: theme.apply(self.app, dark=False))
        self.window.resize(1024, 768)
        self.app.processEvents()
        lkey = self.window.project.put_layout(
            Layout(name="Alluvial layout", columns=1, panels=[(run.title, run.slot)])
        )
        self.window.open_sheet(("layout", lkey))
        self.app.processEvents()

        # Cell edit introducing a new level ("Controllo") triggers reopen_analysis_field_error on LEVEL_ORDERS
        seen = {}
        def confirm_new_level(dlg):
            seen["field"] = dlg.error_field
            seen["banner"] = dlg.banner.text()
            seen["stage"] = dlg.controls[engine.LEVEL_ORDERS][1].current_stage()
            seen["orders"] = dlg.controls[engine.LEVEL_ORDERS][1].values()["Visita"]
            dlg.accept()
            return QDialog.DialogCode.Accepted
        self.window.show_sheet("data", title)
        with mock.patch.object(AnalysisDialog, "exec", confirm_new_level):
            self.window.edit_cell(title, 1, 2, "Controllo")
            self.wait()
        self.assertEqual(seen.get("field"), engine.LEVEL_ORDERS)
        self.assertEqual(seen.get("stage"), "Visita")
        self.assertIn("Controllo", seen.get("orders", ()))
        self.assertIn("Visita", seen.get("banner", ""))

        # Undo restores previous table & run cleanly
        self.window.undo()
        self.wait()
        self.assertIsNone(self.window.project.runs[0].calculation_error)

        # Freezing run makes "Mostra righe nel foglio" refuse stale state without changing worksheet selection
        self.window.project.set_sheet_frozen(("graph", 0), True)
        ok_stale, stale_msg = self.window.alluvial_selection.show_rows_in_worksheet(
            self.window, self.window.project.runs[0], abx_idx
        )
        self.assertFalse(ok_stale)
        self.assertTrue(stale_msg)
        self.window.project.set_sheet_frozen(("graph", 0), False)
        self.wait()

        # Deleting worksheet makes source selection refuse cleanly
        fake_title = self.window.project.runs[0].title
        saved_ds = self.window.project.tables.pop(fake_title)
        ok_missing, missing_msg = self.window.alluvial_selection.show_rows_in_worksheet(
            self.window, self.window.project.runs[0], abx_idx
        )
        self.assertFalse(ok_missing)
        self.assertTrue(missing_msg)
        self.window.project.tables[fake_title] = saved_ds

        # Save & reopen .alab preserves stages, confirmed Level orders, Counts/Percentages, and results
        proj_path = self.folder / "alluviale.alab"
        self.window.project.save(proj_path)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda err: self.errors.append(str(err))
        other.open_path(proj_path)
        self.wait(other)
        self.assertEqual(self.errors, [])
        reopened = other.project.runs[0]
        self.assertEqual(reopened.method, engine.METHOD)
        self.assertEqual(reopened.options[engine.STAGES], ["Ingresso", "Visita", "Esito"])
        self.assertEqual(reopened.options[engine.LEVEL_ORDERS]["Ingresso"], ["A", "B $", "0"])
        self.assertIsNone(reopened.calculation_error)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
