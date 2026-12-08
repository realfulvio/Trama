"""Verify multiseries area through the native XY worksheet and the Classic Qt dialog."""
import math
import traceback

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from analisi import auc_peaks, auc_uncertainty as auc
from analisi.i18n import ui

from .analysis_dialog import AnalysisDialog
from .project import Project
from .shortcuts_dialog import ShortcutsDialog


def _source_sheet(path):
    columns = [
        ("Time", [5., 0., 1., 2., 3.]), ("Time [Error]", [.1] * 5),
        ("Treated [1]", [-6., 1., 3., np.nan, -4.]), ("Treated [2]", [-4., 3., 5., np.nan, -2.]),
        ("Control [Mean]", [2.] * 5), ("Control [SEM]", [.5] * 5), ("Control [N]", [9] * 5),
        ("Dose [Mean]", [3.] * 5), ("Dose [SD]", [1.] * 5), ("Dose [N]", [4] * 5),
    ]
    frame = pd.DataFrame(dict(columns))
    names = list(frame)
    frame.attrs.update(table_format="xy", worksheet_roles={"x": names[:2],
                       "y": [names[2:4], names[4:7], names[7:]]})
    project = Project()
    project.add_tables({"Signals": frame})
    project.save(path)


def check_auc_worksheet(smoke, window):
    source = smoke.folder / f"{smoke.language}-area-signals.alab"
    _source_sheet(source)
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

    def configure():
        dialog = smoke.app.activeModalWidget()
        try:
            assert isinstance(dialog, AnalysisDialog) and dialog.method == auc.METHOD
            dialog.activateWindow()
            QTest.qWait(80)
            for name, value in ((auc.INPUT, auc.WORKSHEET), (auc_peaks.PEAKS, auc_peaks.BOTH)):
                control = dialog.controls[name][1]
                index = control.findData(value)
                assert index >= 0, (name, value)
                control.setCurrentIndex(index)
            assert dialog.controls["X"][1].currentData() == "Time"
            series = dialog.controls[auc.SERIES_COLUMNS][1]
            assert [series.item(i).text() for i in range(series.count())] == ["Treated", "Control", "Dose"]
            for i in range(series.count()):
                series.item(i).setCheckState(Qt.CheckState.Checked)
            series.setFocus()
            QTest.keyClick(series, Qt.Key.Key_Tab)
            assert dialog.focusWidget() is not series
            QTimer.singleShot(100, close_help)
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            QTest.qWait(150)
            assert helped
            smoke.shot(dialog, "area-series-dialog")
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

    def show_uncertainty():
        window.open_sheet(("result", 0))
        smoke.wait()
        tabs = window.result_tabs
        index = list(result().tables).index(auc.UNCERTAINTY)
        tabs.setCurrentIndex(index)
        assert tabs.tabText(index) == ui(auc.UNCERTAINTY)

    QTimer.singleShot(0, configure)
    window.analyze(method=auc.METHOD, only=auc.METHOD)
    smoke.wait()
    assert not errors, errors
    run, = window.project.runs
    areas = result().tables[auc.METHOD]
    assert areas["Series"].tolist() == ["Treated", "Control", "Dose"]
    assert areas["Net area"].tolist() == [-5., 10., 15.]
    interval = result().tables[auc.UNCERTAINTY]
    np.testing.assert_allclose(interval["Net area standard error"],
                               [math.sqrt(2.5), math.sqrt(1.375), math.sqrt(1.375)])
    peaks = result().tables["Peaks"]
    assert peaks.loc[peaks["Series"] == "Treated", "Signed area"].tolist() == [3., -8.]
    show_uncertainty()
    smoke.shot(window, "area-series-result")
    window.open_sheet(("graph", 0))
    smoke.wait()
    np.testing.assert_array_equal(result().figure.axes[0].lines[0].get_xdata(), [0., 1., np.nan, 3., 5.])
    smoke.shot(window, "area-series-graph")
    window.show_sheet("data", run.title)
    window.edit_cell(run.title, 2, 3, "9")
    smoke.wait()
    assert result().tables[auc.METHOD]["Net area"].tolist() == [-4., 10., 15.]
    window.undo()
    smoke.wait()
    assert result().tables[auc.METHOD].equals(areas)
    path = smoke.folder / f"{smoke.language}-area-series.alab"
    window.project.save(path)
    assert window.close_project()
    window.open_path(path)
    smoke.wait()
    show_uncertainty()
    assert window.project.runs[0].options[auc.SERIES_COLUMNS] == ["Treated [1]", "Control [Mean]", "Dose [Mean]"]
    assert result().tables[auc.UNCERTAINTY].equals(interval)
    smoke.shot(window, "area-series-reopened")
