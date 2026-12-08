"""Desktop smoke for a multi-series curve with independently missing observations."""
import traceback

import numpy as np
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from analisi import curve_pipeline as cp
from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog


def check_curve_pipeline(probe, window):
    folder, language = probe.folder, probe.language
    errors, helped = [], []
    source = folder / f"{language}-signals.csv"
    source.write_text("Time,A,B\n3,9,9\n0,0,0\n4,16,12\n1,1,3\n2,4,\n", encoding="utf-8")
    window.open_path(source)
    probe.wait()

    def close_help():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, ShortcutsDialog):
            helped.append(True)
            dialog.reject()

    def configure():
        dialog = QApplication.activeModalWidget()
        try:
            assert isinstance(dialog, AnalysisDialog) and dialog.method == cp.CURVE_METHOD
            dialog.activateWindow()
            QTest.qWait(80)
            for field, value in (("X", "Time"), ("Method", cp.PIPELINE), (cp.OPERATION, cp.FIRST)):
                control = dialog.controls[field][1]
                control.setCurrentIndex(control.findData(value))
            columns = dialog.controls[cp.Y_COLUMNS][1]
            for i in range(columns.count()):
                item = columns.item(i)
                item.setCheckState(Qt.CheckState.Checked if item.text() in ("A", "B") else Qt.CheckState.Unchecked)
            size = dialog.frameGeometry()
            bounds = dialog.screen().availableGeometry()
            assert size.width() <= bounds.width() and size.height() <= bounds.height(), (size, bounds)
            columns.setFocus()
            QTest.keyClick(columns, Qt.Key.Key_Tab)
            assert dialog.focusWidget() is not columns
            QTimer.singleShot(100, close_help)
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            QTest.qWait(150)
            assert helped == [True]
            probe.shot(dialog, "curve-series-dialog")
            dialog.run_button.setFocus()
            QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
            assert dialog.result is not None, dialog.banner.text()
        except Exception:
            errors.append(traceback.format_exc())
            if isinstance(dialog, QDialog):
                dialog.reject()

    QTimer.singleShot(0, configure)
    window.analyze(method=cp.CURVE_METHOD, only=cp.CURVE_METHOD)
    probe.wait()
    assert not errors, errors
    record, = window.project.runs
    table = record.result.tables[cp.CURVE]
    assert list(table["Series"]) == ["A", "A", "A", "A", "B", "B"]
    np.testing.assert_array_equal(table["Value"], [1, 3, 5, 7, 3, 3])
    np.testing.assert_array_equal(record.result.figure.axes[0].lines[1].get_ydata(), [3, np.nan, 3])
    window.open_sheet(("graph", 0))
    probe.wait()
    probe.shot(window, "curve-series-graph")
    xy_name = cp.xy_table_name("B")
    window.open_sheet(("result", 0))
    window.result_tabs.setCurrentIndex(list(record.result.tables).index(xy_name))
    assert window.actions["analyze_result"].isEnabled()
    xy_frame = record.result.tables[xy_name]
    np.testing.assert_array_equal(xy_frame["Time"], [.5, 2., 3.5])
    np.testing.assert_array_equal(xy_frame["B"], [3., np.nan, 3.])
    probe.shot(window, "curve-series-xy")

    def configure_link():
        dialog = QApplication.activeModalWidget()
        try:
            assert isinstance(dialog, AnalysisDialog)
            dialog.query.setText(cp.CURVE_METHOD)
            match = dialog.methods.topLevelItem(0).child(0)
            dialog.methods.setCurrentItem(match)
            assert dialog.method == cp.CURVE_METHOD
            method = dialog.controls["Method"][1]
            method.setCurrentIndex(method.findData(cp.PIPELINE))
            assert list(dialog.data.columns) == ["Time", "B"]
            assert dialog.options()["Y"] == "B"
            dialog.run_button.setFocus()
            QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
            assert dialog.result is not None, dialog.banner.text()
        except Exception:
            errors.append(traceback.format_exc())
            if isinstance(dialog, QDialog):
                dialog.reject()

    QTimer.singleShot(0, configure_link)
    window.actions["analyze_result"].trigger()
    probe.wait()
    assert not errors, errors
    linked = window.project.runs[1]
    assert linked.source.analysis_id == record.uid and linked.source.table == xy_name
    assert list(linked.result.tables[cp.CURVE]["Block"]) == [1, 2]
    window.open_sheet(("result", 1))
    window.actions["source_analysis"].trigger()
    assert window.result_tabs.tabText(window.result_tabs.currentIndex()) == xy_name
    window.actions["use_result"].trigger()
    copy_title = window.selected[1]
    assert window.project.tables[copy_title].table_format == "xy"

    sheet = record.title
    window.show_sheet("data", sheet)
    window.edit_cell(sheet, 0, 2, "6")
    probe.wait()
    np.testing.assert_array_equal(linked.result.tables[cp.CURVE]["Value"], [3., 6.])
    np.testing.assert_array_equal(window.project.tables[copy_title].frame()["B"], [3., np.nan, 3.])
    window.undo()
    probe.wait()
    assert window.project.runs[0].result.tables[cp.CURVE].equals(table)
    assert list(linked.result.tables[cp.CURVE]["Value"]) == [3., 3.]
    path = folder / f"{language}-curves.alab"
    window.project.save(path)
    assert window.close_project()
    window.open_path(path)
    probe.wait()
    window.open_sheet(("result", 1))
    probe.wait()
    reopened, linked = window.project.runs
    assert reopened.result is not None and linked.result is not None, (reopened.calculation_error, errors)
    assert reopened.options[cp.Y_COLUMNS] == ["A", "B"]
    assert reopened.result.tables[cp.CURVE].equals(table)
    assert linked.source.analysis_id == reopened.uid and linked.source.table == xy_name
    assert list(linked.result.tables[cp.CURVE]["Block"]) == [1, 2]
    window.show_sheet("data", sheet)
    window.edit_cell(sheet, 0, 2, "6")
    probe.wait()
    np.testing.assert_array_equal(linked.result.tables[cp.CURVE]["Value"], [3., 6.])
    np.testing.assert_array_equal(window.project.tables[copy_title].frame()["B"], [3., np.nan, 3.])
    assert not errors, errors
    window.open_sheet(("result", 1))
    probe.shot(window, "curve-series-reopened")
