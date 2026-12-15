"""Exercise analysis preferences from Classica Qt in both desktop languages."""

from unittest.mock import patch

import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest

from analisi import anova_diagnostics as diag
from analisi.i18n import load_preferences

from . import analysis_defaults as defaults
from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog


def _choose(dialog, field, value):
    widget = dialog.controls[field][1]
    index = widget.findData(value)
    assert index >= 0, (field, value)
    widget.setCurrentIndex(index)


def _drive(smoke, window, method, interact, *, edit=False):
    errors = []
    seen = []

    def handle():
        dialog = smoke.app.activeModalWidget()
        try:
            assert isinstance(dialog, AnalysisDialog) and dialog.method == method, "Analysis dialog not opened"
            seen.append(dialog.method)
            interact(dialog)
        except Exception as error:
            errors.append(error)
        finally:
            if dialog is not None and dialog.isVisible():
                dialog.reject()

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(handle)
    timer.start(100)
    try:
        if edit:
            window.actions["change"].trigger()
        else:
            window.analyze(method=method)
    finally:
        timer.stop()
    if errors:
        raise errors[0]
    assert seen == [method]
    smoke.wait()


def _keyboard(smoke, dialog, box):
    smoke.app.setActiveWindow(dialog)
    smoke.app.processEvents()
    assert dialog.focusWidget() is box, "Expected field did not take focus"
    QTest.keyClick(box, Qt.Key.Key_Tab)
    assert dialog.focusWidget() is not box, "Tab did not advance"
    help_opened = []

    def close_help():
        active = smoke.app.activeModalWidget()
        if isinstance(active, ShortcutsDialog):
            help_opened.append(True)
            active.reject()

    timer = QTimer()
    timer.timeout.connect(close_help)
    timer.start(40)
    try:
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
    finally:
        timer.stop()
    assert help_opened == [True], "F1 did not open shortcuts"
    QTest.keyClick(dialog, Qt.Key.Key_Return)
    assert dialog.result is not None, dialog.banner.text()


def check_analysis_defaults(smoke, window):
    cluster_data = pd.DataFrame({"X": [0., 1., 2., 9., 10., 12.], "Y": [2., 2., 2., 4., 4., 5.]})
    anova_data = pd.DataFrame({"Value": [9., 11., 13., 15., 15., 17., 23., 25.],
                               "Treatment": ["A"] * 4 + ["B"] * 4, "Visit": ["1", "1", "2", "2"] * 2})
    window.project.add_tables({"Observations": cluster_data, "Experiment": anova_data})
    preferences = smoke.folder / f"{smoke.language}-analysis-settings.json"

    def select_default(dialog, section, shot):
        box = dialog.remember_defaults[section]
        assert not box.isChecked()
        assert dialog.focus_field(section)
        QTest.keyClick(box, Qt.Key.Key_Space)
        assert box.isChecked()
        smoke.shot(dialog, shot)
        return box

    def hierarchy_settings(dialog):
        _choose(dialog, "Scale columns", "None")
        _choose(dialog, "Linkage", "single")
        _choose(dialog, "Row cut", "Count")
        dialog.controls["Merge map"][1].setChecked(True)
        dialog.hierarchy_graphs["Heat map"].setChecked(True)
        select_default(dialog, defaults.HIERARCHY_FIT, "hierarchy-fit-defaults")
        select_default(dialog, defaults.HIERARCHY_OUTPUT, "hierarchy-output-defaults")
        box = select_default(dialog, defaults.HIERARCHY_GRAPHS, "hierarchy-graph-defaults")
        _keyboard(smoke, dialog, box)

    def select_anova_data(dialog):
        _choose(dialog, "Response", "Value")
        factors = dialog.controls["Factors"][1]
        for index in range(factors.count()):
            item = factors.item(index)
            item.setCheckState(Qt.CheckState.Checked if item.text() in ("Treatment", "Visit")
                               else Qt.CheckState.Unchecked)
        dialog.controls["Interaction order"][1].setText("2")

    def anova_settings(dialog):
        select_anova_data(dialog)
        dialog.controls[diag.DIAGNOSTICS][1].setChecked(True)
        assumption_tests = dialog.controls[diag.ASSUMPTIONS][1]
        assumption_tests.setChecked(True)
        assert diag.ALPHA not in dialog.hidden
        dialog.controls[diag.ALPHA][1].setText("invalid")
        assumption_tests.setChecked(False)
        assert diag.ALPHA in dialog.hidden
        _choose(dialog, diag.GRAPH, diag.GRAPH_QQ)
        _choose(dialog, diag.QQ_SCALE, diag.QQ_RESPONSE)
        dialog.anova.linked_plots[diag.GRAPH_RESIDUALS].setChecked(True)
        box = select_default(dialog, defaults.ANOVA_DIAGNOSTICS, "anova-diagnostic-defaults")
        _keyboard(smoke, dialog, box)

    def check_new_hierarchy(dialog):
        assert dialog.controls["Linkage"][1].currentData() == "single"
        assert dialog.controls["Merge map"][1].isChecked()
        assert dialog.hierarchy_graphs["Heat map"].isChecked()
        _choose(dialog, "Linkage", "complete")
        dialog.remember_defaults[defaults.HIERARCHY_FIT].setChecked(True)
        dialog.reject()

    def check_new_anova(dialog):
        assert dialog.controls[diag.GRAPH][1].currentData() == diag.GRAPH_QQ
        assert dialog.controls[diag.QQ_SCALE][1].currentData() == diag.QQ_RESPONSE
        assert dialog.anova.linked_plots[diag.GRAPH_RESIDUALS].isChecked()
        select_anova_data(dialog)
        dialog.anova.linked_plots[diag.GRAPH_RESIDUALS].setChecked(False)
        _choose(dialog, diag.GRAPH, diag.GRAPH_NONE)
        dialog.anova.linked_plots[diag.GRAPH_QQ].setChecked(True)
        _choose(dialog, diag.QQ_SCALE, diag.QQ_NORMAL)
        dialog.accept()
        assert dialog.result is not None, dialog.banner.text()

    def edit_qq(dialog):
        axes = dialog.controls[diag.QQ_SCALE][1]
        assert axes.currentData() == diag.QQ_NORMAL
        QTest.keyClick(axes, Qt.Key.Key_Down)
        assert axes.currentData() == diag.QQ_RESPONSE
        dialog.controls[diag.QQ_LINE][1].setChecked(False)
        smoke.shot(dialog, "qq-parameters")
        _keyboard(smoke, dialog, axes)

    with patch("trama_qt.analysis_dialog.config_path", return_value=preferences):
        window.show_sheet("data", "Observations")
        _drive(smoke, window, defaults.HIERARCHICAL, hierarchy_settings)
        hierarchy, heatmap = window.project.runs
        assert len(hierarchy.result.tables["Merge map"]) == len(cluster_data) - 1
        assert heatmap.result.figure is not None
        window.show_sheet("data", "Observations")
        _drive(smoke, window, defaults.HIERARCHICAL, check_new_hierarchy)
        assert load_preferences(preferences)[defaults.HIERARCHY_FIT]["Linkage"] == "single"
        window.show_sheet("data", "Experiment")
        _drive(smoke, window, defaults.ANOVA, anova_settings)
        anova, residuals = window.project.runs[-2:]
        expected = anova.result.tables["ANOVA (type III)"]
        qq_coordinates = anova.result.tables[diag.QQ_SHEET].copy()
        assert anova.options[diag.QQ_SCALE] == diag.QQ_RESPONSE
        assert list(qq_coordinates["Plotting position"]) == [.25, .75] * 4
        assert abs(float(expected.loc["Treatment", "F"]) - 64.) < 1e-10
        assert residuals.result.figure is not None
        window.show_sheet("data", "Experiment")
        _drive(smoke, window, defaults.ANOVA, check_new_anova)
        parent, qq = window.project.runs[4:]
        assert qq.options[diag.GRAPH] == diag.GRAPH_QQ
        window.open_sheet(("graph", 5))
        smoke.wait()
        _drive(smoke, window, diag.METHOD, edit_qq, edit=True)
        assert window.project.runs[4] is parent
        assert window.project.runs[5].uid == qq.uid

    path = smoke.folder / f"{smoke.language}-analysis-defaults.alab"
    window.project.save(path)
    assert window.close_project()
    window.open_path(path)
    for index in (1, 2, 3, 5):
        window.open_sheet(("graph", index))
        smoke.wait()
        assert window.project.runs[index].result.figure is not None
    pd.testing.assert_frame_equal(window.project.runs[2].result.tables["ANOVA (type III)"], expected)
    pd.testing.assert_frame_equal(window.project.runs[2].result.tables[diag.QQ_SHEET], qq_coordinates)
    edited = window.project.runs[5]
    assert (edited.uid, edited.source) == (qq.uid, qq.source)
    assert edited.options[diag.QQ_SCALE] == diag.QQ_RESPONSE and not edited.options[diag.QQ_LINE]
    axes = edited.result.figure.axes[0]
    assert not axes.lines
    assert axes.get_title() == ("Q–Q normale" if smoke.language == "it" else "Normal Q–Q")
    assert axes.get_xlabel() == ("Residuo osservato" if smoke.language == "it" else "Observed residual")
    smoke.shot(window, "analysis-defaults-reopened")
    smoke.notes.append(f"[{smoke.language}] Analysis defaults, Tab/F1/Enter, Cancel and reopened graphs OK")
