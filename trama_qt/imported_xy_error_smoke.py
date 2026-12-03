"""Verify linked error bars on the real Classica Qt graph and editor."""

from copy import deepcopy
from pathlib import Path

from matplotlib.colors import to_hex
from pandas.testing import assert_frame_equal
from PySide6.QtCore import QPoint, QRect, QTimer, Qt
from PySide6.QtTest import QTest

from analisi.legacy_xy_intervals import LOWER, UPPER

from .graph_format import GraphFormatDialog, INHERIT_ERROR_DIRECTION
from .shortcuts_dialog import ShortcutsDialog


def check_imported_xy_errors(smoke, window):
    source = Path(__file__).resolve().parents[1] / "tests" / "data" / "xy-error-bars" / "replicates.pzf"
    window.open_path(source)
    window.open_sheet(("graph", 0))
    smoke.wait()
    run, = window.project.runs
    table = "Saved XY coordinates"
    initial = run.result.tables[table].copy()
    original_options = deepcopy(run.options)
    history = window.project.history.position

    def open_editor(apply):
        opened = []

        def verify():
            dialog = smoke.app.activeModalWidget()
            if not isinstance(dialog, GraphFormatDialog):
                smoke.problem("Format Graph did not open")
                if dialog is not None:
                    dialog.reject()
                return
            opened.append(True)
            try:
                dialog.tabs.setCurrentIndex(dialog.imported_error_tab_index)
                dialog.imported_error_series.setCurrentText("A")
                measure = dialog.imported_error_measure
                dialog.imported_error_color.setText("#26728a")
                dialog.imported_error_width.setValue(2)
                dialog.imported_error_caps.setValue(4)
                row = dialog.imported_error_row
                direction = dialog.imported_error_point_direction
                smoke.expect(measure.value() == "sd", "series A did not start with the saved SD")
                measure.set("range")
                row.setValue(3)
                smoke.expect(direction.value() == UPPER, "the imported point direction was lost")
                direction.set(INHERIT_ERROR_DIRECTION)
                row.setValue(1)
                row.setFocus()
                QTest.keyClick(row, Qt.Key.Key_Tab)
                smoke.expect(dialog.focusWidget() is direction, "Tab did not enter the point direction")
                direction.set(LOWER)
                smoke.expect(run.options == original_options, "preview changed the confirmed graph")
                bars = next(item for item in dialog.imported_error_preview.figure.axes[0].containers
                            if item.get_label() == "A")
                whiskers = bars.lines[2][0].get_segments()
                smoke.expect(whiskers[0][:, 1].tolist() == [2, 5] and whiskers[2][:, 1].tolist() == [10, 17],
                             "the asymmetric preview did not respect point directions")
                smoke.expect([cap.get_xdata().tolist() for cap in bars.lines[1]] == [[1, 2, 3], [2, 3]],
                             "the preview drew a cap on an invisible side")
                smoke.expect(to_hex(bars.lines[2][0].get_colors()[0]) == "#26728a"
                             and bars.lines[2][0].get_linewidths().tolist() == [2],
                             "the preview did not show the chosen appearance")
                if apply:
                    def check_shortcuts():
                        shortcuts = smoke.app.activeModalWidget()
                        smoke.expect(isinstance(shortcuts, ShortcutsDialog), "F1 did not open shortcuts")
                        if isinstance(shortcuts, ShortcutsDialog):
                            smoke.shot(shortcuts, "xy-error-shortcuts")
                            QTest.keyClick(shortcuts, Qt.Key.Key_Escape)

                    QTimer.singleShot(100, check_shortcuts)
                    QTest.keyClick(direction, Qt.Key.Key_F1)
                    smoke.shot(dialog, "xy-error-preview")
                    if smoke.screen_rect(dialog).height() >= 700:
                        canvas = dialog.imported_error_preview
                        viewport = dialog.tabs.currentWidget().viewport()
                        area = QRect(canvas.mapTo(viewport, QPoint()), canvas.size())
                        smoke.expect(viewport.rect().contains(area), "the preview was clipped")
                    QTest.keyClick(direction, Qt.Key.Key_Return)
                else:
                    QTest.keyClick(direction, Qt.Key.Key_Escape)
            except Exception as error:
                smoke.problem(f"error-bar editor: {error}")
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(140, verify)
        window.actions["format_graph"].trigger()
        smoke.expect(bool(opened), "the format action did not open the editor")

    open_editor(False)
    assert_frame_equal(run.result.tables[table], initial)
    smoke.expect(window.project.history.position == history, "Escape recorded an edit")
    open_editor(True)
    expected = initial.copy()
    expected.loc[expected["Series"].eq("A"), "Y minus"] = 3.
    expected.loc[expected["Series"].eq("A"), "Y plus"] = [0., 4., 4.]
    assert_frame_equal(run.result.tables[table], expected)
    smoke.expect(window.project.history.position == history + 1, "Enter did not record exactly one step")
    window.undo()
    smoke.wait()
    assert_frame_equal(run.result.tables[table], initial)
    window.undo(redo=True)
    smoke.wait()
    saved = smoke.folder / f"{smoke.language}-replicates.alab"
    window.project.save(saved)
    window.project.dirty = False
    window.close_project()
    window.open_path(saved)
    window.open_sheet(("graph", 0))
    smoke.wait()
    restored = window.project.runs[0].result
    assert_frame_equal(restored.tables[table], expected)
    bars = next(item for item in restored.figure.axes[0].containers if item.get_label() == "A")
    smoke.expect(to_hex(bars.lines[2][0].get_colors()[0]) == "#26728a"
                 and [cap.get_markersize() for cap in bars.lines[1]] == [8, 8],
                 "the selected error bar appearance did not survive reopening")
    smoke.shot(window, "xy-error-reopened")
