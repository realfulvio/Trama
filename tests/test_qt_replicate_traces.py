"""Qt tests for XY traces per replicate: menu, dialog, banner, window flow, missing subcolumn and the smoke suite."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QPushButton  # noqa: E402

from analisi import replicate_traces as engine  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from analisi.table_templates import XY_FORMATS, _blank_xy, table_frame  # noqa: E402
from trama_qt import theme  # noqa: E402
from trama_qt.analysis_dialog import AnalysisDialog  # noqa: E402
from trama_qt.classic_bar import MENUS  # noqa: E402
from trama_qt.replicate_traces_smoke import build_sheet, drawn_trajectories, expected_trajectories  # noqa: E402
from trama_qt.window import MainWindow  # noqa: E402


class ReplicateTracesQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["replicate-traces", "-platform", "offscreen"])

    def setUp(self):
        set_language("it")
        theme.apply(self.app, dark=False)
        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.project.dirty = False
        self.window.close()
        self.app.processEvents()
        set_language("en")

    def wait(self):
        end = time.monotonic() + 60
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()

    def graph(self):
        title = build_sheet(self.window, self.app)

        def accept(dialog):
            if dialog.method != engine.METHOD:
                dialog.method = engine.METHOD
                dialog.configure_fields()
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", accept):
            self.window.new_graph()
        self.wait()
        return title, len(self.window.project.runs) - 1

    def test_menu_and_action(self):
        self.assertIn("replicate_traces", dict(MENUS)["Insert"])
        action = self.window.actions["replicate_traces"]
        self.assertEqual(action.text(), "Tracciati XY per replica…")

    def test_dialog_fits_and_confirms_with_enter(self):
        title = build_sheet(self.window, self.app)
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(engine.METHOD, {}))
        dialog.show()
        self.app.processEvents()
        editor = dialog.replicate_traces
        self.assertIsNotNone(editor)
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)
        self.assertTrue(editor.banner.isHidden())
        self.assertEqual(editor.replicates.count(), 4)
        default = [button for button in dialog.findChildren(QPushButton) if button.isDefault()]
        self.assertEqual(len(default), 1)
        self.assertEqual(default[0].text(), "Esegui analisi")
        dialog.tabs.setCurrentIndex(1)
        self.app.processEvents()
        page = dialog.tabs.currentWidget()
        self.assertLessEqual(page.minimumSizeHint().width(), page.width())
        dialog.reject()

    def test_summary_sheet_explains_why(self):
        template = _blank_xy(XY_FORMATS["Precalculated mean, SD and N"], 1, 1, True)
        title, = self.window.project.add_tables({"Medie": table_frame(template, False)})
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(engine.METHOD, {}))
        dialog.show()
        self.app.processEvents()
        banner = dialog.replicate_traces.banner
        self.assertFalse(banner.isHidden())
        self.assertEqual(banner.objectName(), "infoBanner")
        self.assertIn("DS", banner.text())
        dialog.reject()

    def test_exclusion_undo_redo_follow_the_worksheet(self):
        title, index = self.graph()
        dataset = self.window.project.tables[title]
        figure = lambda: self.window.project.runs[index].result.figure  # noqa: E731
        self.assertEqual(drawn_trajectories(figure(), dataset), expected_trajectories(dataset))
        before = drawn_trajectories(figure(), dataset)
        self.window.show_sheet("data", title)
        self.window.sheet.select_block(0, 2, 0, 2)
        self.window.toggle_exclusion()
        self.wait()
        after = drawn_trajectories(figure(), dataset)
        self.assertEqual(after, expected_trajectories(dataset))
        self.assertEqual(after["trajectories"][0]["runs"][0], [["R2", 1, 3]])
        self.window.undo()
        self.wait()
        self.assertEqual(drawn_trajectories(figure(), dataset), before)
        self.window.undo(redo=True)
        self.wait()
        self.assertEqual(drawn_trajectories(figure(), dataset), after)

    def test_deleted_subcolumn_is_reported_missing_and_undo_brings_it_back(self):
        title, index = self.graph()
        columns = [str(column) for column in self.window.project.tables[title].raw.columns]
        column = next(i for i, name in enumerate(columns) if name.startswith("Control") and name.endswith("[2]"))
        self.window.show_sheet("data", title)
        self.window.sheet.select_block(0, column, 0, column)
        self.window.delete_columns()
        self.wait()
        run = self.window.project.runs[index]
        self.assertIsNone(run.calculation_error)
        self.assertEqual(len(engine.trace_artists(run.result.figure)), 3)
        self.assertEqual(len(run.result.notices), 1)
        self.assertIn(columns[column], run.result.notices[0])
        self.window.undo()
        self.wait()
        run = self.window.project.runs[index]
        self.assertEqual(len(engine.trace_artists(run.result.figure)), 4)
        self.assertEqual(run.result.notices, ())

    def test_log_axis_from_format_moves_the_breaks_and_linear_restores_them(self):
        title, index = self.graph()
        project = self.window.project
        run = project.runs[index]
        dataset = project.tables[title]
        linear = drawn_trajectories(run.result.figure, dataset)
        style = dict(run.style or {}, xscale="log")
        project.apply_format(run, style)
        figure = project.runs[index].result.figure
        self.assertEqual(figure.axes[0].get_xscale(), "log")
        logged = drawn_trajectories(figure, dataset)
        # X = 0 (R1) cannot be drawn on a log axis: every trace loses R1 and the sheet follows the drawing.
        self.assertTrue(all(run_[0][0] != "R1" for item in logged["trajectories"] for run_ in item["runs"][:1]))
        self.assertNotIn("R1", set(project.runs[index].result.tables[engine.SHEET][engine.ROW_TITLE]))
        project.apply_format(project.runs[index], dict(style, xscale="linear"))
        self.assertEqual(project.runs[index].result.figure.axes[0].get_xscale(), "linear")
        self.assertEqual(drawn_trajectories(project.runs[index].result.figure, dataset), linear)

    def test_series_style_follows_the_subcolumn_through_recalculation(self):
        title, index = self.graph()
        project = self.window.project
        run = project.runs[index]
        gid = engine.trace_artists(run.result.figure)[1].get_gid()
        project.apply_format(run, dict(run.style or {}, series={gid: {"color": "#aa0000", "marker": "D"}}))
        self.window.show_sheet("data", title)
        self.window.sheet.select_block(0, 2, 0, 2)
        self.window.toggle_exclusion()
        self.wait()
        artist = engine.trace_artists(project.runs[index].result.figure)[1]
        self.assertEqual(artist.get_gid(), gid)
        self.assertEqual(artist.get_color(), "#aa0000")
        self.assertEqual(artist.get_marker(), "D")

    def test_subcolumn_title_edit_updates_the_legend_and_is_undoable(self):
        from trama_qt.worksheet_titles import TableFormatDialog

        title, index = self.graph()
        project = self.window.project
        dataset = project.tables[title]
        frame_before = dataset.raw.copy(deep=True)

        def labels():
            return [artist.get_label() for artist in engine.trace_artists(project.runs[index].result.figure)]

        before = labels()
        self.window.show_sheet("data", title)

        def rename(dialog):
            titles = dialog.subcolumns.model()
            self.assertTrue(titles.setData(titles.index(0, 0), "Misura rivista"))
            return QDialog.DialogCode.Accepted

        with mock.patch.object(TableFormatDialog, "exec", rename):
            self.window.format_data_table(tab=2)
        self.wait()
        after = [label.replace("Y1", "Misura rivista") for label in before]
        self.assertNotEqual(before, after)
        self.assertEqual(labels(), after)
        self.window.undo()
        self.wait()
        self.assertEqual(labels(), before)
        self.window.undo(redo=True)
        self.wait()
        self.assertEqual(labels(), after)
        self.assertTrue(dataset.raw.equals(frame_before))

    def test_smoke_suite(self):
        from trama_qt.replicate_traces_smoke import run

        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(run(folder), "PASS")
            self.assertTrue((Path(folder) / "risultato.json").exists())
        set_language("it")


if __name__ == "__main__":
    unittest.main()
