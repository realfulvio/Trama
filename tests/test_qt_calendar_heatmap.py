"""Classic Qt GUI tests for the calendar heat map: menu, dialog, day reading, rows, exclusion, undo, export, .alab."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

import pandas as pd
from matplotlib.backend_bases import KeyEvent
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analisi import calendar_heatmap as engine  # noqa: E402
from analisi.data import load_tables  # noqa: E402
from analisi.i18n import set_language, tr  # noqa: E402
from analisi.layout_svg import export_layout_svg  # noqa: E402
from analisi.presentation import compose_layout  # noqa: E402
from analisi.row_filter import FilterCondition, MODE_ALL, RowFilter, TEXT_EQUALS  # noqa: E402
from analisi.worksheet_column_identity import current_ids  # noqa: E402
from trama_qt import theme  # noqa: E402
from trama_qt.analysis_dialog import AnalysisDialog  # noqa: E402
from trama_qt.command_search import CommandSearchDialog  # noqa: E402
from trama_qt.window import MainWindow, export_graph  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "calendar_heatmap"
SVG = "{http://www.w3.org/2000/svg}"
LEAP = dt.date(2024, 2, 29).toordinal()


def _accept(summary: str | None = None):
    def run(dlg: AnalysisDialog):
        if dlg.method != engine.METHOD:
            dlg.method = engine.METHOD
            dlg.configure_fields()
        if summary is not None:
            box = dlg.controls[engine.SUMMARY][1]
            box.setCurrentIndex(box.findData(summary))
        dlg.accept()
        return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected
    return run


class CalendarHeatmapQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        engine.clear_cache()
        set_language("en")
        theme.apply(self.app, dark=False)
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self):
        set_language("en")
        theme.apply(self.app, dark=False)
        self.tmp.cleanup()

    def _wait(self, win: MainWindow, timeout: float = 30.0):
        end = time.monotonic() + timeout
        while win.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertIsNone(win.job)

    def _close(self, win: MainWindow):
        win.project.dirty = False
        win.close()
        self.app.processEvents()

    def _window(self, size=(1024, 768)) -> MainWindow:
        win = MainWindow()
        win.resize(*size)
        win.show()
        win.project.add_tables(load_tables(DATA / "giorni.csv"))
        win.show_sheet("data", "giorni")
        win.update_actions()
        return win

    def _days(self, win: MainWindow, index: int = 0) -> pd.DataFrame:
        return win.project.runs[index].result.tables[engine.DAYS_SHEET].set_index("Date")

    def _key(self, canvas, key: str):
        canvas.callbacks.process("key_press_event", KeyEvent("key_press_event", canvas, key))
        self.app.processEvents()
        self.app.processEvents()

    def test_menu_dialog_defaults_and_validation_focus(self):
        win = self._window()
        from trama_qt.classic_bar import command_submenu
        graphs = command_submenu(win, "Insert", "qt.menu_graphs")
        insert = [a.text() for a in graphs.actions() if not a.isSeparator()]
        self.assertIn(tr("calendar_heatmap.menu"), insert)
        frame = win.project.tables["giorni"].frame()
        dlg = AnalysisDialog(win, frame, current=(engine.METHOD, {}))
        dlg.show()
        self.app.processEvents()
        self.assertLessEqual(dlg.width(), 1024)
        self.assertLessEqual(dlg.height(), 768)
        self.assertEqual(dlg.controls[engine.DATES][1].currentData(), "Data")
        self.assertEqual(dlg.controls[engine.VALUES][1].currentData(), "Valore")
        first = dlg.controls[engine.FIRST_DAY][1]
        last = dlg.controls[engine.LAST_DAY][1]
        self.assertEqual((first.text(), last.text()), ("2023-12-31", "2024-03-05"))
        self.assertTrue(first.placeholderText())

        # An ambiguous date is never reinterpreted: the dialog stays open on the field.
        first.setText("01/02/2024")
        dlg.accept()
        self.assertIsNone(dlg.result)
        self.assertEqual(dlg.error_field, engine.FIRST_DAY)
        # Six civil years are refused before drawing, on the last day.
        first.setText("2019-01-01")
        last.setText("2024-12-31")
        dlg.accept()
        self.assertIsNone(dlg.result)
        self.assertEqual(dlg.error_field, engine.LAST_DAY)
        self.assertIn("5", dlg.banner.text())
        dlg.reject()

        search = CommandSearchDialog(win)
        search.query.setText("Calendar")
        search.refresh()
        found = [search.results.topLevelItem(i).text(0) for i in range(search.results.topLevelItemCount())]
        self.assertTrue(any("Calendar heat map" in t for t in found), found)
        search.close()
        self._close(win)

        set_language("it")
        win_it = self._window()
        search = CommandSearchDialog(win_it)
        search.query.setText("calendario")
        search.refresh()
        found = [search.results.topLevelItem(i).text(0) for i in range(search.results.topLevelItemCount())]
        self.assertTrue(any("calendario" in t.lower() for t in found), found)
        search.close()
        self._close(win_it)

    def test_reading_rows_exclusion_undo_recalc_export_and_alab(self):
        win = self._window()
        with mock.patch.object(AnalysisDialog, "exec", _accept()):
            win.analyze(engine.METHOD)
        self._wait(win)
        run = win.project.runs[0]
        self.assertIsNone(run.calculation_error)
        self.assertEqual(self._days(win).loc["2024-02-29", "Sum"], 3)

        win.open_sheet(("graph", 0))
        self.app.processEvents()
        canvas = win.page.canvases[0]
        figure = canvas.figure
        meta = getattr(figure, engine.ATTR_DATA)

        # Keyboard: Home -> first day, Right -> one week later, Down/Up -> one day.
        canvas.setFocus()
        self._key(canvas, "home")
        self.assertEqual(win.page.calendar_day, meta["first"])
        self._key(canvas, "right")
        self.assertEqual(win.page.calendar_day, meta["first"] + 7)
        self._key(canvas, "down")
        self.assertEqual(win.page.calendar_day, meta["first"] + 8)
        self._key(canvas, "escape")
        self.assertIsNone(win.page.calendar_day)

        # Pointer: the centre of the 29 February cell reads that day.
        canvas.draw()
        axes = next(a for a in figure.axes if getattr(a, "_tramastat_calendar_year", None) == 2024)
        col, row = engine.cell_of(2024, LEAP)
        x, y = axes.transData.transform((col + 0.5, row + 0.5))
        event = mock.Mock(inaxes=axes, x=x, y=y, xdata=col + 0.5, ydata=row + 0.5)
        from trama_qt.calendar_heatmap import hit_day
        self.assertEqual(hit_day(meta, figure, event), LEAP)

        win.page.calendar_select(LEAP)
        self.app.processEvents()
        text = win.page.calendar_banner.text()
        for part in ("2024-02-29", "Sum = 3", "N = 2", "r1", "r2"):
            self.assertIn(part, text)
        self.assertEqual(canvas.accessibleDescription(), text)

        # The selection outline is not exported, vectors and text are kept.
        svg = self.tmp_dir / "calendar.svg"
        export_graph(figure, svg)
        root = ET.fromstring(svg.read_text(encoding="utf-8"))
        self.assertEqual(root.findall(f".//{SVG}image"), [])
        self.assertTrue(root.findall(f".//{SVG}text"))
        for ext in ("png", "pdf"):
            out = self.tmp_dir / f"calendar.{ext}"
            export_graph(figure, out)
            self.assertGreater(out.stat().st_size, 1000, ext)
        self.assertIsNone(run.style)

        # Enter on a day with two rows selects both rows in the worksheet.
        win.open_sheet(("graph", 0))
        self.app.processEvents()
        win.page.calendar_select(LEAP)
        self._key(win.page.canvases[0], "enter")
        self.assertEqual(sorted({i.row() for i in win.sheet.selectionModel().selectedRows()}), [0, 1])

        # A row filter keeps only r2: Show rows reaches only that row.
        dataset = win.project.tables["giorni"]
        ids = current_ids(dataset.raw)
        win.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(
            column_id=ids["ID"], column_name="ID", condition=TEXT_EQUALS, values=("r2",)),)))
        self.app.processEvents()
        win.open_sheet(("graph", 0))
        self.app.processEvents()
        win.page.calendar_show_rows_btn.click()
        self.app.processEvents()
        self.assertEqual(sorted({i.row() for i in win.sheet.selectionModel().selectedRows()}), [1])
        win.row_filter.clear_filter()
        self.app.processEvents()

        # Exclude r2's value: 29 Feb becomes 4 with N = 1; undo gives 3 / 2 back, redo 4 / 1.
        win.show_sheet("data", "giorni")
        cols = [str(c) for c in win.sheet.model().frame.columns]
        win.sheet.select_block(1, cols.index("Valore"), 1, cols.index("Valore"))
        win.toggle_exclusion()
        self._wait(win)
        days = self._days(win)
        self.assertEqual((days.loc["2024-02-29", "Sum"], days.loc["2024-02-29", "N"]), (4, 1))
        skipped = win.project.runs[0].result.tables[engine.SKIPPED_SHEET]
        self.assertIn(engine.EXCLUDED, skipped["Reason"].tolist())
        win.undo()
        self._wait(win)
        days = self._days(win)
        self.assertEqual((days.loc["2024-02-29", "Sum"], days.loc["2024-02-29", "N"]), (3, 2))
        win.undo(redo=True)
        self._wait(win)
        self.assertEqual(self._days(win).loc["2024-02-29", "N"], 1)
        win.undo()
        self._wait(win)

        # A recalculation with another daily value keeps the selected day.
        win.open_sheet(("graph", 0))
        self.app.processEvents()
        win.page.calendar_select(LEAP)
        with mock.patch.object(AnalysisDialog, "exec", _accept("Mean")):
            win.change_parameters()
        self._wait(win)
        win.open_sheet(("graph", 0))
        self.app.processEvents()
        self.assertEqual(win.page.calendar_day, LEAP)
        self.assertIn("Mean = 1.5", win.page.calendar_banner.text())

        # Layout: vector SVG and a PDF page.
        layout_svg = self.tmp_dir / "layout.svg"
        export_layout_svg("Calendar", 1, [win.project.runs[0].result.figure], layout_svg,
                          {"format": "svg", "svg_text": "text"})
        self.assertEqual(ET.fromstring(layout_svg.read_text(encoding="utf-8")).findall(f".//{SVG}image"), [])
        layout = compose_layout("Calendar", 1, [win.project.runs[0].result.figure])
        layout_pdf = self.tmp_dir / "layout.pdf"
        layout.savefig(layout_pdf)
        self.assertGreater(layout_pdf.stat().st_size, 1000)

        # .alab round trip: the recipe comes back and recalculates the same days.
        alab = self.tmp_dir / "calendar.alab"
        win.project.save(alab)
        self._close(win)
        win2 = MainWindow()
        win2.resize(1600, 1000)
        win2.show()
        win2.open_path(alab)
        self.app.processEvents()
        self._wait(win2)
        run2 = win2.project.runs[0]
        self.assertIsNone(run2.calculation_error)
        self.assertEqual(run2.options[engine.SUMMARY], "Mean")
        self.assertEqual(run2.options[engine.FIRST_DAY], "2023-12-31")
        win2.open_sheet(("graph", 0))
        self.app.processEvents()
        self._wait(win2)
        self.assertEqual(self._days(win2).loc["2024-02-29", "Mean"], 1.5)
        self.assertIsNotNone(getattr(win2.page.canvases[0].figure, engine.ATTR_DATA, None))
        self._close(win2)

    def test_result_table_copy_keeps_every_digit_and_reaches_rows(self):
        win = self._window()
        frame = pd.DataFrame({"Giorno": ["2024-05-01", "2024-05-01", "2024-05-02"],
                              "Misura": [0.1, 0.2, 1 / 3]})
        win.project.add_tables({"Precisione": frame})
        win.show_sheet("data", "Precisione")
        with mock.patch.object(AnalysisDialog, "exec", _accept()):
            win.analyze(engine.METHOD)
        self._wait(win)
        run = win.project.runs[0]
        self.assertIsNone(run.calculation_error)
        win.open_sheet(("result", 0))
        self.app.processEvents()
        keys = list(run.result.tables)
        win.result_tabs.setCurrentIndex(keys.index(engine.DAYS_SHEET))
        view = win.result_tabs.widget(keys.index(engine.DAYS_SHEET))
        columns = list(run.result.tables[engine.DAYS_SHEET].columns)
        view.setCurrentIndex(view.model().index(0, columns.index("Sum")))
        view.selectionModel().select(view.currentIndex(),
                                     view.selectionModel().SelectionFlag.ClearAndSelect)
        view.copy()
        self.assertEqual(QGuiApplication.clipboard().text().strip(), "0.30000000000000004")
        view.setCurrentIndex(view.model().index(1, columns.index("Sum")))
        view.selectionModel().select(view.currentIndex(),
                                     view.selectionModel().SelectionFlag.ClearAndSelect)
        view.copy()
        self.assertEqual(QGuiApplication.clipboard().text().strip(), repr(1 / 3))

        # The Days row reaches its two source rows.
        view.setCurrentIndex(view.model().index(0, 0))
        self.app.processEvents()
        win.page.calendar_show_rows_action.trigger()
        self.app.processEvents()
        self.assertEqual(sorted({i.row() for i in win.sheet.selectionModel().selectedRows()}), [0, 1])
        self._close(win)

    def test_dark_theme_italian_labels_and_no_valid_rows_error(self):
        set_language("it")
        theme.apply(self.app, dark=True)
        win = self._window((1600, 1000))
        with mock.patch.object(AnalysisDialog, "exec", _accept()):
            win.analyze(engine.METHOD)
        self._wait(win)
        win.open_sheet(("graph", 0))
        self.app.processEvents()
        figure = win.page.canvases[0].figure
        texts = {t.get_text() for a in figure.axes for t in a.get_xticklabels() + a.get_yticklabels()}
        self.assertIn("lun", {t.lower()[:3] for t in texts})
        win.page.calendar_select(LEAP)
        self.assertIn("Somma = 3", win.page.calendar_banner.text())
        self._close(win)

        win = MainWindow()
        win.project.add_tables({"Vuoto": pd.DataFrame({"D": ["x", None], "V": [1.0, 2.0]})})
        dlg = AnalysisDialog(win, win.project.tables["Vuoto"].frame(), current=(engine.METHOD, {}))
        dlg.show()
        dlg.accept()
        self.assertIsNone(dlg.result)
        self.assertTrue(dlg.banner.text())
        dlg.reject()
        self._close(win)

    def test_packaged_example_reopens_and_recalculates(self):
        example = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Mappa-calendario.alab"
        win = MainWindow()
        win.resize(1600, 1000)
        win.show()
        win.open_path(example)
        self.app.processEvents()
        self._wait(win)
        self.assertEqual(len(win.project.runs), 2)
        for index in range(2):
            win.open_sheet(("graph", index))
            self.app.processEvents()
            self._wait(win)
            self.assertIsNone(win.project.runs[index].calculation_error)
        self.assertEqual(self._days(win, 0).loc["2024-02-29", "Sum"], 3)
        meta = getattr(win.project.runs[1].result.figure, engine.ATTR_DATA)
        self.assertEqual(meta["scale"], "diverging")
        self.assertEqual(meta["years"], (2023, 2024))
        self._close(win)


if __name__ == "__main__":
    unittest.main()
