"""Verify the automatic breakpoint through the packaged Classic Qt window."""

import traceback

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from .analysis_dialog import AnalysisDialog
from .project import Project
from .shortcuts_dialog import ShortcutsDialog


METHOD = "Nonlinear regression"
MODEL = "Segmental linear regression"


def check_segmental(smoke, window):
    samples = pd.DataFrame({"X": np.arange(20.), "Y": np.random.default_rng(2).normal(size=20)})
    project = Project()
    project.add_tables({"Samples": samples})
    source = smoke.folder / f"{smoke.language}-segmental-input.alab"
    project.save(source)
    window.open_path(source)
    smoke.wait()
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

    def configure():
        dialog = smoke.app.activeModalWidget()
        try:
            assert isinstance(dialog, AnalysisDialog) and dialog.method == METHOD
            dialog.activateWindow()
            QTest.qWait(80)
            choose(dialog, "Model", MODEL)
            choose(dialog, "X", "X")
            series = dialog.controls["Y columns"][1]
            for i in range(series.count()):
                item = series.item(i)
                item.setCheckState(Qt.CheckState.Checked if item.text() == "Y" else Qt.CheckState.Unchecked)
            series.setFocus()
            QTest.keyClick(series, Qt.Key.Key_Tab)
            assert dialog.focusWidget() is not series
            QTimer.singleShot(100, close_help)
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            QTest.qWait(150)
            assert helped
            smoke.shot(dialog, "segmental-dialog")
            series.setFocus()
            QTest.keyClick(series, Qt.Key.Key_Return)
            assert dialog.result is not None, dialog.banner.text()
        except Exception:
            errors.append(traceback.format_exc())
            if isinstance(dialog, QDialog):
                dialog.reject()

    def result():
        run, = window.project.runs
        assert run.result is not None, run.calculation_error
        return run.result

    def show_parameters():
        window.open_sheet(("result", 0))
        smoke.wait()
        window.result_tabs.setCurrentIndex(list(result().tables).index("Parameters: All"))

    QTimer.singleShot(0, configure)
    window.analyze(method=METHOD, only=METHOD)
    smoke.wait()
    assert not errors, errors
    record, = window.project.runs
    parameters = result().tables["Parameters: All"]
    np.testing.assert_allclose(parameters.at["X0", "Estimate"], 5., rtol=0, atol=1e-12)
    np.testing.assert_allclose(result().tables["Fit: All"].at["Residual SS", "Value"],
                               13.988045476082737, rtol=0, atol=1e-12)
    show_parameters()
    smoke.shot(window, "segmental-result")
    window.open_sheet(("graph", 0))
    smoke.wait()
    assert 5. in result().figure.axes[0].lines[0].get_xdata()
    smoke.shot(window, "segmental-graph")
    window.show_sheet("data", record.title)
    window.edit_cell(record.title, 5, 1, "9")
    smoke.wait()
    assert not result().tables["Parameters: All"].equals(parameters)
    window.undo()
    smoke.wait()
    assert result().tables["Parameters: All"].equals(parameters)
    path = smoke.folder / f"{smoke.language}-segmental.alab"
    window.project.save(path)
    assert window.close_project()
    window.open_path(path)
    smoke.wait()
    show_parameters()
    assert window.project.runs[0].options["Model"] == MODEL
    np.testing.assert_allclose(result().tables["Parameters: All"], parameters, rtol=0, atol=1e-13)
    smoke.shot(window, "segmental-reopened")
