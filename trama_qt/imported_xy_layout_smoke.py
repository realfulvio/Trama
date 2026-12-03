"""Verify linked error bars and a frozen picture in the same imported layout."""

from math import sqrt
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from analisi.legacy_restore import SAVED_BINARY_LAYOUT, SAVED_XY
from analisi.legacy_xy_intervals import LOWER
from analisi.legacy_zip_layout import ZIP_LAYOUT

from .graph_format import GraphFormatDialog


def _interval(layout):
    series = layout.result.figure.axes[0].containers[1]
    return series.lines[2][0].get_segments()[0][:, 1].tolist()


def check_imported_xy_layout(smoke, window):
    source = Path(__file__).resolve().parents[1] / "tests" / "data" / "xy-error-bars" / "linked-replicates.pzt"
    window.open_path(source)
    smoke.wait()
    project = window.project
    graph = next(run for run in project.runs if run.method == SAVED_XY and run.title == "Signals")
    layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
    layout_ref = ("saved-layout", project.runs.index(layout))
    window.open_sheet(layout_ref)
    smoke.wait()
    original = _interval(layout)
    smoke.expect(original == [2, 9], "The imported min–max interval differs")

    window.open_sheet(("graph", project.runs.index(graph)))
    smoke.wait()
    smoke.expect(project.put_imported_layout_panel(layout, 1, graph, graph.result.figure,
                                                  picture=True, occupied=True),
                 "The embedded picture could not be placed")
    picture = layout.options[ZIP_LAYOUT]["panels"][1]["picture"]

    def apply():
        dialog = smoke.app.activeModalWidget()
        if not isinstance(dialog, GraphFormatDialog):
            smoke.problem("Format Graph did not open")
            if dialog is not None:
                dialog.reject()
            return
        try:
            dialog.tabs.setCurrentIndex(dialog.imported_error_tab_index)
            dialog.imported_error_series.setCurrentText("A")
            dialog.imported_error_measure.set("sem")
            dialog.imported_error_color.setText("#26728a")
            dialog.imported_error_width.setValue(2.5)
            dialog.imported_error_caps.setValue(4)
            dialog.imported_error_point_direction.set(LOWER)
            smoke.expect(_interval(layout) == original, "The preview changed the layout")
            smoke.shot(dialog, "zip-xy-error-editor")
            QTest.keyClick(dialog.imported_error_point_direction, Qt.Key.Key_Return)
        finally:
            if dialog.isVisible():
                dialog.reject()

    QTimer.singleShot(140, apply)
    window.actions["format_graph"].trigger()
    smoke.wait()
    result = _interval(layout)
    smoke.expect(abs(result[0] - (5 - sqrt(13 / 3))) < 1e-13 and result[1] == 5,
                 "The linked panel did not update to the lower SEM")
    smoke.expect(layout.options[ZIP_LAYOUT]["panels"][1]["picture"] == picture,
                 "The embedded copy changed")
    window.open_sheet(layout_ref)
    smoke.wait()
    smoke.shot(window, "zip-xy-layout")
    for extension, title in (("svg", "SVG"), ("pdf", "PDF")):
        destination = smoke.folder / f"{smoke.language}-zip-xy-layout.{extension}"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(destination), f"{title} (*.{extension})")):
            window.export()
        smoke.expect(destination.is_file() and destination.stat().st_size > 1000, f"{title} export was not written")
    exported_svg = smoke.folder / f"{smoke.language}-zip-xy-layout.svg"
    if exported_svg.exists():
        smoke.expect("stroke: #26728a; stroke-width: 2.5" in exported_svg.read_text(encoding="utf-8"),
                     "The layout SVG did not contain the chosen color and thickness")
    project.save(smoke.folder / f"{smoke.language}-zip-xy-layout.alab")
