"""Edit error bars on a recovered XY graph through the Qt dialog."""

import unittest
from copy import deepcopy
from math import sqrt
from unittest.mock import patch
from xml.etree import ElementTree

from pandas.testing import assert_frame_equal

from analisi.legacy_project_metadata import XML_ERROR_BARS
from analisi.legacy_xy_intervals import BOTH, LOWER, UPPER
from tests import test_qt_shell as shell
from tests.test_legacy_xml_error_bars import template
from tests.test_legacy_zip_sparse_xy import _write as write_zip_project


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

    def test_change_the_measure_for_one_series(self):
        from PySide6.QtWidgets import QDialog
        from trama_qt.graph_format import GraphFormatDialog

        source = self.folder / "asymmetric.pzf"
        source.write_bytes(template(binary=True, replicates=3, measures=(1, 2),
                                    directions=((BOTH, UPPER), (UPPER, BOTH))))
        window = self.window
        window.open_path(source)
        self.wait()
        window.open_sheet(("graph", 0))
        self.wait()
        run, = window.project.runs
        before = deepcopy(run.options)
        points = run.result.tables["Saved XY coordinates"].copy()
        position = window.project.history.position

        def segment(dialog):
            bars = next(item for item in dialog.imported_error_preview.figure.axes[0].containers
                        if item.get_label() == "A")
            return bars.lines[2][0].get_segments()[0][:, 1]

        def edit(dialog):
            dialog.tabs.setCurrentIndex(dialog.imported_error_tab_index)
            series, measure = dialog.imported_error_series, dialog.imported_error_measure
            series.setCurrentText("A")
            self.assertEqual(measure.value(), "sd")
            measure.set("sem")
            self.assertAlmostEqual(segment(dialog)[1] - 5, sqrt(13) / sqrt(3))
            measure.set("ci95")
            self.assertAlmostEqual(segment(dialog)[1] - 5, 4.3026527297 * sqrt(13 / 3), places=8)
            measure.set("range")
            self.assertEqual(segment(dialog).tolist(), [2, 9])
            dialog.imported_error_caps.setValue(3)
            preview = next(item for item in dialog.imported_error_preview.figure.axes[0].containers
                           if item.get_label() == "A")
            self.assertEqual([cap.get_xdata().tolist() for cap in preview.lines[1]], [[1, 2], [1, 2, 3]])
            series.setCurrentText("B")
            self.assertEqual(measure.value(), "sem")
            series.setCurrentText("A")
            self.assertEqual(measure.value(), "range")
            self.assertEqual(run.options, before)

        def apply(dialog):
            edit(dialog)
            dialog.accept()
            return QDialog.result(dialog)

        def cancel(dialog):
            edit(dialog)
            dialog.reject()
            return QDialog.DialogCode.Rejected

        with patch.object(GraphFormatDialog, "exec", cancel):
            window.format_graph()
        self.assertEqual(window.project.history.position, position)
        assert_frame_equal(run.result.tables["Saved XY coordinates"], points)
        with patch.object(GraphFormatDialog, "exec", apply):
            window.format_graph()
        self.assertEqual(window.project.history.position, position + 1)

        expected = points.copy()
        expected.loc[expected["Series"].eq("A"), "Y minus"] = [3., 3., 0.]
        expected.loc[expected["Series"].eq("A"), "Y plus"] = 4.
        assert_frame_equal(run.result.tables["Saved XY coordinates"], expected)
        window.undo()
        self.wait()
        self.assertEqual(run.options, before)
        assert_frame_equal(run.result.tables["Saved XY coordinates"], points)
        window.undo(redo=True)
        self.wait()
        saved = self.folder / "asymmetric.alab"
        window.project.save(saved)
        self.reopen(saved)
        window.open_sheet(("graph", 0))
        self.wait()
        assert_frame_equal(window.project.runs[0].result.tables["Saved XY coordinates"], expected)

    def test_edit_zip_replicates_updates_the_linked_panel(self):
        from PySide6.QtWidgets import QDialog
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT, SAVED_XY
        from analisi.legacy_zip_xy import ZIP_SPARSE_XY
        from trama_qt.graph_format import GraphFormatDialog

        source = self.folder / "linked-replicates.pzt"
        write_zip_project(source, intervals={205: (4, 2, 1), 206: (2, 0, 2)}, layout_link=9,
                          second_source=True, detail_intervals={215: (4, 0, 2), 216: (3, 1, 2)},
                          extended_page=True)
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        graph = next(run for run in project.runs if run.method == SAVED_XY and run.title == "Signals")
        layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
        self.assertEqual([item["label"] for item in graph.options[ZIP_SPARSE_XY]["series"]], ["B", "A"])
        window.open_sheet(("saved-layout", project.runs.index(layout)))
        self.wait()

        def segment(axes):
            series = axes.containers[1]
            return series.lines[2][0].get_segments()[0][:, 1].tolist()

        before = segment(layout.result.figure.axes[0])
        self.assertEqual(before, [2, 9])
        independent = layout.result.figure.axes[1].containers[1].lines[2][0].get_segments()[0].tolist()
        window.open_sheet(("graph", project.runs.index(graph)))
        self.wait()

        def apply(dialog):
            dialog.tabs.setCurrentIndex(dialog.imported_error_tab_index)
            dialog.imported_error_series.setCurrentText("A")
            self.assertEqual(dialog.imported_error_measure.value(), "range")
            dialog.imported_error_measure.set("sem")
            dialog.imported_error_point_direction.set(LOWER)
            self.assertEqual(segment(layout.result.figure.axes[0]), before)
            expected = segment(dialog.imported_error_preview.figure.axes[0])
            self.assertAlmostEqual(expected[0], 5 - sqrt(13 / 3))
            self.assertEqual(expected[1], 5)
            dialog.accept()
            return QDialog.result(dialog)

        with patch.object(GraphFormatDialog, "exec", apply):
            window.format_graph()
        self.wait()
        expected = segment(graph.result.figure.axes[0])
        self.assertEqual(segment(layout.result.figure.axes[0]), expected)
        self.assertEqual(layout.result.figure.axes[1].containers[1].lines[2][0].get_segments()[0].tolist(), independent)
        window.undo()
        self.wait()
        self.assertEqual(segment(layout.result.figure.axes[0]), before)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(segment(layout.result.figure.axes[0]), expected)

        saved = self.folder / "linked-replicates.alab"
        project.save(saved)
        self.reopen(saved)
        index = next(i for i, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT)
        window.open_sheet(("saved-layout", index))
        self.wait()
        self.assertEqual(segment(window.project.runs[index].result.figure.axes[0]), expected)

    def test_zip_appearance_exports_follow_live_panel_and_preserve_picture(self):
        from ctypes import byref, c_uint
        from PySide6.QtWidgets import QDialog, QFileDialog
        import pypdfium2
        import pypdfium2.raw as pdf
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT, SAVED_XY
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.graph_format import GraphFormatDialog

        source = self.folder / "figure-copy.pzt"
        write_zip_project(source, intervals={205: (4, 2, 1), 206: (2, 0, 2)}, layout_link=9,
                          second_source=True, detail_intervals={215: (4, 0, 2), 216: (3, 1, 2)},
                          extended_page=True)
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        graph = next(run for run in project.runs if run.method == SAVED_XY and run.title == "Signals")
        layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
        graph_ref = ("graph", project.runs.index(graph))
        layout_ref = ("saved-layout", project.runs.index(layout))
        window.open_sheet(graph_ref)
        self.wait()
        original_coordinates = graph.result.tables["Saved XY coordinates"].copy()
        self.assertTrue(project.put_imported_layout_panel(layout, 1, graph, graph.result.figure,
                                                        picture=True, occupied=True))
        picture = deepcopy(layout.options[ZIP_LAYOUT]["panels"][1]["picture"])
        self.assertEqual(project.layout_panel_graphs(layout), {"1": graph})

        def svg(name):
            window.open_sheet(layout_ref)
            self.wait()
            path = self.folder / (name + ".svg")
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "SVG (*.svg)")):
                window.export()
            page = ElementTree.parse(path).getroot()
            namespace = "{http://www.w3.org/2000/svg}"
            images = [image.get("{http://www.w3.org/1999/xlink}href") for image in page.iter(namespace + "image")]
            self.assertEqual(len(images), 1)
            return images[0], path.read_text(encoding="utf-8")

        original_image, original_svg = svg("before")
        window.open_sheet(graph_ref)
        self.wait()

        def apply(dialog):
            dialog.tabs.setCurrentIndex(dialog.imported_error_tab_index)
            dialog.imported_error_series.setCurrentText("A")
            dialog.imported_error_color.setText("invalid color")
            self.assertFalse(dialog.preview())
            dialog.imported_error_color.setText("#234567")
            dialog.imported_error_caps.setValue(4)
            dialog.imported_error_width.setValue(2.5)
            self.assertTrue(dialog.preview())
            self.assertEqual(len(layout.result.figure.axes[0].containers[1].lines[1]), 0)
            dialog.accept()
            return QDialog.result(dialog)

        with patch.object(GraphFormatDialog, "exec", apply):
            window.format_graph()
        self.wait()
        assert_frame_equal(graph.result.tables["Saved XY coordinates"], original_coordinates)
        bars = layout.result.figure.axes[0].containers[1]
        self.assertEqual(bars.lines[2][0].get_linewidths().tolist(), [2.5])
        self.assertEqual([cap.get_markersize() for cap in bars.lines[1]], [8, 8])
        self.assertEqual([cap.get_xdata().tolist() for cap in bars.lines[1]], [[1, 2, 3], [1, 2]])
        after_image, after_svg = svg("after")
        self.assertEqual(after_image, original_image)
        self.assertEqual(layout.options[ZIP_LAYOUT]["panels"][1]["picture"], picture)
        self.assertNotIn("#234567", original_svg)
        self.assertIn("stroke: #234567; stroke-width: 2.5", after_svg)

        path = self.folder / "after.pdf"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "PDF (*.pdf)")):
            window.export()
        with pypdfium2.PdfDocument(path) as document:
            self.assertEqual(len(document), 1)
            page = document[0]
            try:
                objects = list(page.get_objects(max_depth=8))
                self.assertEqual(sum(item.type == pdf.FPDF_PAGEOBJ_IMAGE for item in objects), 1)
                strokes = set()
                for item in objects:
                    if item.type != pdf.FPDF_PAGEOBJ_PATH:
                        continue
                    rgba = [c_uint() for _ in range(4)]
                    if pdf.FPDFPageObj_GetStrokeColor(item.raw, *(byref(channel) for channel in rgba)):
                        strokes.add(tuple(channel.value for channel in rgba))
                self.assertIn((0x23, 0x45, 0x67, 255), strokes)
            finally:
                page.close()

        saved = self.folder / "figure-copy.alab"
        project.save(saved)
        self.reopen(saved)
        layout_index = next(i for i, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT)
        window.open_sheet(("saved-layout", layout_index))
        self.wait()
        restored = window.project.runs[layout_index]
        self.assertEqual(restored.options[ZIP_LAYOUT]["panels"][1]["picture"], picture)
        bars = restored.result.figure.axes[0].containers[1]
        self.assertEqual(bars.lines[2][0].get_linewidths().tolist(), [2.5])
