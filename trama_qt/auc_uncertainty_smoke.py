"""Verify the area recipe from the Classic Qt desktop."""
from math import isclose, sqrt
import traceback

from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from analisi import auc_uncertainty as auc
from analisi.i18n import ui

from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog


def check_auc_uncertainty(smoke, window):
    source = smoke.folder / f"{smoke.language}-area-signals.csv"
    source.write_text("Time,Mean,SD,Count,A,B\n0,2,1.4142135623730951,2,1,3\n"
                      "1,4,1.4142135623730951,2,3,5\n3,6,1.4142135623730951,2,5,7\n", encoding="utf-8")
    window.open_path(source)
    smoke.wait()
    mode = auc.REPLICATES if smoke.language == "it" else auc.MEAN_SD
    errors = []
    helped = False

    def close_help():
        nonlocal helped
        dialog = smoke.app.activeModalWidget()
        if isinstance(dialog, ShortcutsDialog):
            helped = True
            dialog.reject()

    def choose(dialog, field, value):
        control = dialog.controls[field][1]
        index = control.findData(value)
        assert index >= 0, (field, value)
        control.setCurrentIndex(index)
        return control

    def configure():
        dialog = smoke.app.activeModalWidget()
        try:
            assert isinstance(dialog, AnalysisDialog) and dialog.method == auc.METHOD
            dialog.activateWindow()
            QTest.qWait(80)
            choose(dialog, auc.INPUT, mode)
            choose(dialog, "X", "Time")
            if mode == auc.REPLICATES:
                focus = dialog.controls[auc.REPLICATE_COLUMNS][1]
                for i in range(focus.count()):
                    item = focus.item(i)
                    checked = item.text() in ("A", "B")
                    item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            else:
                choose(dialog, "Y", "Mean")
                choose(dialog, auc.SD, "SD")
                focus = choose(dialog, auc.SIZE, "Count")
            focus.setFocus()
            QTest.keyClick(focus, Qt.Key.Key_Tab)
            assert dialog.focusWidget() is not focus
            QTimer.singleShot(100, close_help)
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            QTest.qWait(150)
            assert helped
            smoke.shot(dialog, "area-uncertainty-dialog")
            dialog.run_button.setFocus()
            QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
            assert dialog.result is not None, dialog.banner.text()
        except Exception:
            errors.append(traceback.format_exc())
            if isinstance(dialog, QDialog):
                dialog.reject()

    def uncertainty_report():
        run, = window.project.runs
        assert run.result is not None, run.calculation_error
        return run.result.tables[auc.UNCERTAINTY]["Value"]

    def show_uncertainty():
        window.open_sheet(("result", 0))
        smoke.wait()
        index = list(window.project.runs[0].result.tables).index(auc.UNCERTAINTY)
        window.result_tabs.setCurrentIndex(index)
        assert window.result_tabs.tabText(index) == ui(auc.UNCERTAINTY)

    QTimer.singleShot(0, configure)
    window.analyze(method=auc.METHOD, only=auc.METHOD)
    smoke.wait()
    assert not errors, errors
    run, = window.project.runs
    before = uncertainty_report()
    assert before["Net area"] == 13.
    assert isclose(before["Net area standard error"], sqrt(3.5), rel_tol=1e-14)
    assert isclose(before["Net area lower limit"], 9.333243139717409, rel_tol=1e-14)
    assert isclose(before["Net area upper limit"], 16.66675686028259, rel_tol=1e-14)
    show_uncertainty()
    smoke.shot(window, "area-uncertainty-result")
    window.open_sheet(("graph", 0))
    smoke.wait()
    smoke.shot(window, "area-uncertainty-graph")
    window.show_sheet("data", run.title)
    column, value = (5, "7") if mode == auc.REPLICATES else (1, "5")
    window.edit_cell(run.title, 1, column, value)
    smoke.wait()
    assert uncertainty_report()["Net area"] == 14.5
    window.undo()
    smoke.wait()
    assert uncertainty_report().equals(before)
    path = smoke.folder / f"{smoke.language}-area-uncertainty.alab"
    window.project.save(path)
    assert window.close_project()
    window.open_path(path)
    smoke.wait()
    show_uncertainty()
    assert window.project.runs[0].options[auc.INPUT] == mode
    assert uncertainty_report().equals(before)
    smoke.shot(window, "area-uncertainty-reopened")
