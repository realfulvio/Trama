"""Verify the automatic breakpoint through the packaged Classic Qt window."""

import traceback

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from analisi.i18n import ui
from analisi.parameter_intervals import BREAKPOINT_SET, LEVEL, METHOD as INTERVAL_METHOD, PROFILE

from .analysis_dialog import AnalysisDialog
from .project import Project
from .shortcuts_dialog import ShortcutsDialog


METHOD = "Nonlinear regression"
MODEL = "Segmental linear regression"


def check_segmental(smoke, window, *, profile=False):
    scenario = "breakpoint-ci" if profile else "segmental"
    result_name = f"{BREAKPOINT_SET}: All" if profile else "Parameters: All"
    samples = pd.DataFrame({"X": np.arange(20.), "Y": np.random.default_rng(2).normal(size=20)})
    project = Project()
    project.add_tables({"Samples": samples})
    source = smoke.folder / f"{smoke.language}-{scenario}-input.alab"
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
            focus = series
            if profile:
                choose(dialog, INTERVAL_METHOD, PROFILE)
                focus = dialog.controls[LEVEL][1]
                focus.setText("65")
                tab = next(i for i in range(dialog.tabs.count()) if dialog.tabs.widget(i).isAncestorOf(focus))
                dialog.tabs.setCurrentIndex(tab)
                assert focus.isVisible()
            focus.setFocus()
            QTest.keyClick(focus, Qt.Key.Key_Tab)
            assert dialog.focusWidget() is not focus
            QTimer.singleShot(100, close_help)
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            QTest.qWait(150)
            assert helped
            smoke.shot(dialog, f"{scenario}-dialog")
            focus.setFocus()
            QTest.keyClick(focus, Qt.Key.Key_Return)
            assert dialog.result is not None, dialog.banner.text()
        except Exception:
            errors.append(traceback.format_exc())
            if isinstance(dialog, QDialog):
                dialog.reject()

    def result():
        run, = window.project.runs
        assert run.result is not None, run.calculation_error
        return run.result

    def show_result():
        window.open_sheet(("result", 0))
        smoke.wait()
        index = list(result().tables).index(result_name)
        window.result_tabs.setCurrentIndex(index)
        if profile:
            assert window.result_tabs.tabText(index) == ui(BREAKPOINT_SET)

    QTimer.singleShot(0, configure)
    window.analyze(method=METHOD, only=METHOD)
    smoke.wait()
    assert not errors, errors
    record, = window.project.runs
    parameters = result().tables["Parameters: All"]
    np.testing.assert_allclose(parameters.at["X0", "Estimate"], 5., rtol=0, atol=1e-12)
    np.testing.assert_allclose(result().tables["Fit: All"].at["Residual SS", "Value"],
                               13.988045476082737, rtol=0, atol=1e-12)
    original = result().tables[result_name]
    if profile:
        # Independent constrained fits on the synthetic worksheet give these
        # five roots and an endpoint at the penultimate observed X.
        np.testing.assert_allclose(original[["Lower limit", "Upper limit"]].to_numpy(),
            [[3.539263476, 10.25675106], [15.929459727, 16.127286079], [17.760943745, 18.]],
            rtol=0, atol=1e-8)
        assert original["Contains estimate"].tolist() == [True, False, False]
        assert original["Upper status"].tolist() == ["Profile root", "Profile root", "Data bound"]
    show_result()
    smoke.shot(window, f"{scenario}-result")
    window.open_sheet(("graph", 0))
    smoke.wait()
    assert 5. in result().figure.axes[0].lines[0].get_xdata()
    smoke.shot(window, f"{scenario}-graph")
    window.show_sheet("data", record.title)
    window.edit_cell(record.title, 5, 1, "9")
    smoke.wait()
    assert not result().tables[result_name].equals(original)
    window.undo()
    smoke.wait()
    pd.testing.assert_frame_equal(result().tables[result_name], original, check_exact=True)
    path = smoke.folder / f"{smoke.language}-{scenario}.alab"
    window.project.save(path)
    assert window.close_project()
    window.open_path(path)
    smoke.wait()
    show_result()
    options = window.project.runs[0].options
    assert options["Model"] == MODEL
    if profile:
        assert options[INTERVAL_METHOD] == PROFILE and float(options[LEVEL]) == 65.
    pd.testing.assert_frame_equal(result().tables[result_name], original, atol=1e-12, rtol=0)
    smoke.shot(window, f"{scenario}-reopened")
