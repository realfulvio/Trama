"""Exercise the four 0.120 workflows with the packaged Classica Qt application."""

from math import isclose
from pathlib import Path

import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest

from analisi import cox_outputs as cox, cox_ph_test as ph, ols_compare as ols
from analisi.axis_breaks import AXIS_BREAKS, segment_axes
from analisi.category_graphs import BARS, GROUPED_GRAPH
from analisi.i18n import tr, ui
from analisi.presentation import graph_series
from analisi.xy_series import XY_METHOD

from .analysis_dialog import AnalysisDialog
from .axis_breaks import AxisBreaksDialog
from .graph_format import GraphFormatDialog
from .shortcuts_dialog import ShortcutsDialog


FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "data"


def _calculate(smoke, window, title, method, options):
    frame = window.project.tables[title].frame(mask_excluded=True)
    run = window.project.candidate(title, method, options)
    window.calculate_candidate(run, frame, None)
    smoke.wait()
    assert run.result is not None, run.calculation_error
    return run


def _keyboard(smoke, dialog, control):
    dialog.activateWindow()
    control.setFocus()
    smoke.app.processEvents()
    QTest.keyClick(control, Qt.Key.Key_Tab)
    assert dialog.focusWidget() is not control, "Tab did not advance"

    def close_help():
        help_dialog = smoke.app.activeModalWidget()
        smoke.expect(isinstance(help_dialog, ShortcutsDialog), "F1 did not open keyboard shortcuts")
        if isinstance(help_dialog, ShortcutsDialog):
            help_dialog.reject()

    QTimer.singleShot(100, close_help)
    QTest.keyClick(dialog, Qt.Key.Key_F1)
    QTest.qWait(120)


def _statistics(smoke, window, title, method, recipe, checkbox, tab, name):
    frame = window.project.tables[title].frame(mask_excluded=True)
    dialog = AnalysisDialog(window, frame, current=(method, recipe), only=method)
    try:
        dialog.show()
        for index in range(dialog.tabs.count()):
            if dialog.tabs.tabText(index) == tab:
                dialog.tabs.setCurrentIndex(index)
                break
        else:
            raise AssertionError(f"Missing analysis tab: {tab}")
        control = dialog.controls[checkbox][1]
        assert control.isChecked() and control.isVisibleTo(dialog)
        _keyboard(smoke, dialog, control)
        smoke.shot(dialog, name)
        QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
        assert dialog.result is not None, "Enter did not confirm the analysis"
        return _calculate(smoke, window, title, *dialog.result)
    finally:
        dialog.close()
        dialog.deleteLater()


def check_release_120(smoke, window):
    window.project.add_tables({
        "A": pd.DataFrame({"X": [0, 2, 4], "Y": [2, 5, 6]}),
        "B": pd.DataFrame({"X": [1, 3, 5, 8], "Y": [10, 13, 16, 20]}),
        "Groups": pd.DataFrame({"Label": ["A", "B", "C"], "Sample 1": [2., 85., 97.],
                               "Sample 2": [7., 90., 104.]}),
        "Cox": pd.read_csv(FIXTURES / "cox-ph-test/dati.csv"),
        "Models": pd.read_csv(FIXTURES / "ols-compare/dati.csv"),
    })

    xy = _calculate(smoke, window, "A", XY_METHOD, {"X": "X", "Y columns": ["Y"]})
    axes = xy.result.figure.axes[0]
    style, sources = window.project.format_inputs(xy)
    dialog = GraphFormatDialog(window, axes, style, xy=sources)
    try:
        dialog.show()
        dialog.tabs.setCurrentIndex(2)
        dialog.add_xy_series_entry("B", "X", "Y")
        smoke.shot(dialog, "release-120-xy-sources")
        dialog.accept()
        assert dialog.xy_result is not None
        window.project.apply_format(xy, dialog.result, xy_update=dialog.xy_update, xy_result=dialog.xy_result)
    finally:
        dialog.close()
        dialog.deleteLater()
    series = graph_series(xy.result.figure.axes[0])
    assert [list(item.artist.get_xdata()) for item in series] == [[0, 2, 4], [1, 3, 5, 8]]
    window.open_sheet(("graph", window.project.runs.index(xy)))
    smoke.wait()
    window.undo()
    assert len(graph_series(xy.result.figure.axes[0])) == 1
    window.undo(redo=True)
    assert len(graph_series(xy.result.figure.axes[0])) == 2
    smoke.shot(window, "release-120-xy")

    bars = _calculate(smoke, window, "Groups", GROUPED_GRAPH,
                      {"Variables": ["Sample 1", "Sample 2"], "Row titles": "Label", "Graph style": BARS})
    dialog = AxisBreaksDialog(window, bars.result.figure.axes[0], {})
    try:
        dialog.show()
        dialog.count.set("2")
        dialog.axis.set("y")
        for row, values in enumerate(((0, 12, 35), (78, 110, 65))):
            for name, value in zip(("low", "high", "share"), values, strict=True):
                dialog.cells[(row, name)].setText(str(value))
        smoke.shot(dialog, "release-120-y-axis")
        dialog.accept()
        assert dialog.result is not None, dialog.problem.text()
        window.project.apply_format(bars, {AXIS_BREAKS: dialog.result})
    finally:
        dialog.close()
        dialog.deleteLater()
    assert len(segment_axes(bars.result.figure)) == 2
    window.open_sheet(("graph", window.project.runs.index(bars)))
    smoke.wait()
    smoke.shot(window, "release-120-broken-y")

    cox_run = _statistics(smoke, window, "Cox", cox.METHOD, {
        "Time": "Tempo", "Event": "Evento", "Predictors": ["X", "Gruppo"],
        "Categorical predictors": ["Gruppo"], "Ties": "Efron", ph.PH_TEST: True,
    }, ph.PH_TEST, ui("Diagnostics"), "release-120-cox")
    cox_test = cox_run.result.tables[ph.SHEET]
    assert cox_test["df"].tolist() == [1, 2, 3]
    assert isclose(cox_test.at[ph.GLOBAL, "Chi-square"], 1.44265901142073, abs_tol=1e-6)

    linear_run = _statistics(smoke, window, "Models", "Multiple regression", {
        "Response": "Y", "Family": "Linear", "Predictors": ["A", "B"],
        ols.COMPARE: True, ols.SECOND_PREDICTORS: ["A"],
    }, ols.COMPARE, tr("mlr.cmp.tab"), "release-120-models")
    test = linear_run.result.tables[ols.TEST_SHEET]
    assert isclose(test.at[ols.PARTIAL_F, "F"], 15.5006351154933, abs_tol=1e-8)

    path = smoke.folder / f"{smoke.language}-release-120.alab"
    window.project.save(path)
    assert window.close_project()
    window.open_path(path)
    smoke.wait()
    reopened = window.project.runs
    assert len(reopened) == 4
    window.open_sheet(("graph", next(i for i, run in enumerate(reopened) if run.method == XY_METHOD)))
    smoke.wait()
    assert len(graph_series(next(run for run in reopened if run.method == XY_METHOD).result.figure.axes[0])) == 2
    smoke.notes.append(f"{smoke.language}: four 0.120 workflows completed and project reopened")
