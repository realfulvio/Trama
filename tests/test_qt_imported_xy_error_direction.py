"""Edit error-bar directions on a recovered XY graph through the Qt dialog."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from analisi.legacy_project_metadata import XML_ERROR_BARS
from analisi.legacy_xy_intervals import BOTH, LOWER, UPPER
from tests import test_qt_shell as shell
from tests.test_legacy_xml_error_bars import template


def intervals(run):
    points = run.result.tables["Saved XY coordinates"]
    return {(series, x): (lo > 0, hi > 0) for series, x, lo, hi in
            points[["Series", "X", "Y minus", "Y plus"]].itertuples(index=False, name=None)}


@unittest.skipIf(shell.QApplication is None, "PySide6 is not available")
class QtImportedXYErrorDirectionTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    wait = shell.QtShellTests.wait
    reopen = shell.QtShellTests.reopen

    def test_preview_cancel_apply_undo_and_reopen_preserve_saved_point_directions(self):
        from PySide6.QtWidgets import QDialog
        from trama_qt.graph_format import GraphFormatDialog

        path = self.folder / "replicates.pzf"
        path.write_bytes(template(binary=True, directions=((BOTH, UPPER), (UPPER, BOTH))))
        window = self.window
        window.open_path(path)
        self.wait()
        window.open_sheet(("graph", 0))
        self.wait()
        run, = window.project.runs
        previous = deepcopy(run.options)
        previous_position = window.project.history.position

        before = intervals(run)
        expected = {**before, ("A", 1): (True, False), ("A", 2): (True, False)}
        self.assertEqual(expected["A", 3], (False, True))

        def change(dialog):
            self.assertEqual(dialog.imported_error_series.count(), 2)
            dialog.tabs.setCurrentIndex(dialog.imported_error_tab_index)
            a = dialog.imported_error_series.findText("A")
            b = dialog.imported_error_series.findText("B")
            dialog.imported_error_series.setCurrentIndex(a)
            self.assertEqual(dialog.imported_error_direction.value(), BOTH)
            dialog.imported_error_direction.set(LOWER)
            dialog.imported_error_series.setCurrentIndex(b)
            self.assertEqual(dialog.imported_error_direction.value(), UPPER)
            dialog.imported_error_series.setCurrentIndex(a)
            self.assertEqual(dialog.imported_error_direction.value(), LOWER)
            self.assertTrue(dialog.preview())

            def first_segment(figure):
                series = next(container for container in figure.axes[0].containers if container.get_label() == "A")
                return series.lines[2][0].get_segments()[0]

            old_segment = first_segment(run.result.figure)
            preview_segment = first_segment(dialog.imported_error_preview.figure)
            self.assertLess(preview_segment[-1, 1], old_segment[-1, 1])
            self.assertEqual(run.options, previous)

        def cancel(dialog):
            change(dialog)
            dialog.reject()
            return QDialog.DialogCode.Rejected

        def apply(dialog):
            change(dialog)
            dialog.accept()
            return QDialog.result(dialog)

        with patch.object(GraphFormatDialog, "exec", cancel):
            self.assertTrue(window.actions["format_graph"].isEnabled())
            window.format_graph()
        self.assertEqual(intervals(run), before)
        self.assertEqual(window.project.history.position, previous_position)
        with patch.object(GraphFormatDialog, "exec", apply):
            window.format_graph()
        self.assertEqual(intervals(run), expected)
        self.assertEqual(window.project.history.position, previous_position + 1)
        self.assertEqual([item["changes"] for item in run.options[XML_ERROR_BARS]["series"]],
                         [item["changes"] for item in previous[XML_ERROR_BARS]["series"]])

        window.undo()
        self.wait()
        self.assertEqual(intervals(run), before)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(intervals(run), expected)

        window.project.move_rows(run.title, 2, 3, 0)
        job = window.project.plan_refresh([run])
        self.assertEqual(window.project.apply_refresh(job, window.project.run_refresh(job)), [])
        self.assertEqual(intervals(run), expected)
        saved = self.folder / "directions.alab"
        window.project.save(saved)
        self.reopen(saved)
        window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(intervals(window.project.runs[0]), expected)

    def test_edit_and_remove_exceptions_by_source_row(self):
        from PySide6.QtWidgets import QDialog
        from trama_qt.graph_format import GraphFormatDialog, INHERIT_ERROR_DIRECTION

        path = self.folder / "replicates.pzf"
        path.write_bytes(template(binary=True, directions=((BOTH, UPPER), (UPPER, BOTH))))
        window = self.window
        window.open_path(path)
        self.wait()
        window.open_sheet(("graph", 0))
        self.wait()
        run, = window.project.runs
        before = intervals(run)
        previous = deepcopy(run.options)
        history = window.project.history.position
        expected = {**before, ("A", 1): (True, False), ("A", 3): (True, True)}

        def edit(dialog):
            dialog.tabs.setCurrentIndex(dialog.imported_error_tab_index)
            series, row = dialog.imported_error_series, dialog.imported_error_row
            direction = dialog.imported_error_point_direction
            a, b = series.findText("A"), series.findText("B")
            series.setCurrentIndex(a)
            row.setValue(3)
            self.assertEqual(direction.value(), UPPER)
            direction.set(INHERIT_ERROR_DIRECTION)
            row.setValue(1)
            self.assertEqual(direction.value(), INHERIT_ERROR_DIRECTION)
            direction.set(LOWER)
            series.setCurrentIndex(b)
            self.assertEqual(direction.value(), INHERIT_ERROR_DIRECTION)
            series.setCurrentIndex(a)
            self.assertEqual(direction.value(), LOWER)
            preview = next(series for series in dialog.imported_error_preview.figure.axes[0].containers
                           if series.get_label() == "A")
            first_segment = preview.lines[2][0].get_segments()[0]
            self.assertAlmostEqual(first_segment[-1, 1], preview.lines[0].get_ydata()[0])
            self.assertLess(first_segment[0, 1], first_segment[-1, 1])
            self.assertEqual(run.options, previous)

        def cancel(dialog):
            edit(dialog)
            dialog.reject()
            return QDialog.DialogCode.Rejected

        def apply(dialog):
            edit(dialog)
            dialog.accept()
            return QDialog.result(dialog)

        with patch.object(GraphFormatDialog, "exec", cancel):
            window.format_graph()
        self.assertEqual(intervals(run), before)
        self.assertEqual(window.project.history.position, history)
        with patch.object(GraphFormatDialog, "exec", apply):
            window.format_graph()
        self.assertEqual(intervals(run), expected)
        self.assertEqual(window.project.history.position, history + 1)
        series = {item["label"]: item for item in run.options[XML_ERROR_BARS]["series"]}
        self.assertEqual(series["A"]["changes"], [["base:1", LOWER]])
        self.assertEqual(series["B"], next(item for item in previous[XML_ERROR_BARS]["series"] if item["label"] == "B"))

        window.undo()
        self.wait()
        self.assertEqual(intervals(run), before)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(intervals(run), expected)

        window.project.move_rows(run.title, 0, 1, 3)
        job = window.project.plan_refresh([run])
        self.assertEqual(window.project.apply_refresh(job, window.project.run_refresh(job)), [])
        self.assertEqual(intervals(run), expected)
        saved = self.folder / "point-directions.alab"
        window.project.save(saved)
        self.reopen(saved)
        window.open_sheet(("graph", 0))
        self.wait()
        run, = window.project.runs
        self.assertEqual(intervals(run), expected)

        def check_moved_row(dialog):
            dialog.imported_error_series.setCurrentText("A")
            dialog.imported_error_row.setValue(3)
            self.assertEqual(dialog.imported_error_point_direction.value(), LOWER)
            dialog.reject()
            return QDialog.DialogCode.Rejected

        with patch.object(GraphFormatDialog, "exec", check_moved_row):
            window.format_graph()
