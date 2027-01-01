"""Walk a paired worksheet from the special cells search to the Wilcoxon result."""
import pandas as pd
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest

from analisi.rank_tests import WILCOXON
from analisi.wilcoxon_walsh import ESTIMATE, LEVEL, SHEET

from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog


def _check_keys(smoke, dialog, control, title):
    dialog.activateWindow()
    control.setFocus()
    smoke.expect(QTest.qWaitForWindowActive(dialog, 3000), f"{title} did not receive focus")
    before = dialog.focusWidget()
    QTest.keyClick(control, Qt.Key.Key_Tab)
    focus = dialog.focusWidget()
    smoke.expect(focus is not None and focus is not before and focus.isVisible(), f"{title} Tab")
    seen = []

    def dismiss():
        help_dialog = smoke.app.activeModalWidget()
        if isinstance(help_dialog, ShortcutsDialog):
            seen.append(True)
            help_dialog.reject()

    control.setFocus()
    QTimer.singleShot(100, dismiss)
    QTest.keyClick(control, Qt.Key.Key_F1)
    smoke.expect(bool(seen), f"{title} F1")
    dialog.activateWindow()
    control.setFocus()
    QTest.qWaitForWindowActive(dialog, 3000)



def run(smoke, window):
    frame = pd.DataFrame({
        "First": [-53., -29., -27., -8., 29., 30., 70., 156., 200., 210.],
        "Second": [10.] * 10,
        "Comment": ["OK" if i not in (2, 8) else None for i in range(1, 11)],
    })
    frame.attrs["table_format"] = "multivariable"
    title, = window.project.add_tables({"Pairs": frame})
    window.open_sheet(("data", title))
    window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
    smoke.app.processEvents()
    revision = window.project.revision
    window.activateWindow()
    window.sheet.setFocus()
    QTest.qWaitForWindowActive(window, 3000)
    QTest.keyClick(window.sheet, Qt.Key.Key_F5)
    smoke.app.processEvents()
    panel = window.special_cells
    if panel is None or not panel.isVisible():
        smoke.problem("Special cells did not open")
        return
    try:
        panel.set_kind("empty")
        panel.set_scope("sheet")
        panel.refresh_scan()
        panel.run_scan_now()
        smoke.app.processEvents()
        model = panel.table_model
        addresses = [model.data(model.index(i, 0)) for i in range(model.rowCount())]
        smoke.expect(addresses == ["C2", "C8"], f"Wrong empty cells: {addresses}")
        panel.next_button.click()
        panel.run_scan_now()
        smoke.app.processEvents()
        smoke.expect(window.sheet.currentIndex() == window.sheet.model().index(1, 2),
                     "Next did not take the user to C2")
        smoke.shot(panel, "special-cells")
        _check_keys(smoke, panel, panel.results_view, "Special cells")
        panel.results_view.setCurrentIndex(model.index(1, 0))
        QTest.keyClick(panel.results_view, Qt.Key.Key_Return)
        smoke.app.processEvents()
        smoke.expect(window.sheet.currentIndex() == window.sheet.model().index(7, 2),
                     "Enter did not reach C8")
        QTest.keyClick(panel, Qt.Key.Key_Escape)
        smoke.app.processEvents()
        smoke.expect(not panel.isVisible() and window.sheet.currentIndex() == window.sheet.model().index(0, 0),
                     "Esc did not return to A1")
        smoke.expect(revision == window.project.revision, "Special cells edited the worksheet")
    finally:
        if panel.isVisible():
            panel.reject()

    def choose_estimate():
        dialog = smoke.app.activeModalWidget()
        if not isinstance(dialog, AnalysisDialog):
            smoke.problem("The paired test dialog did not open")
            return
        try:
            for field in ("First", "Second"):
                combo = dialog.controls[field][1]
                combo.setCurrentIndex(combo.findData(field))
            check = dialog.controls[ESTIMATE][1]
            for i in range(dialog.tabs.count()):
                if dialog.tabs.widget(i).isAncestorOf(check):
                    dialog.tabs.setCurrentIndex(i)
                    break
            smoke.app.processEvents()
            smoke.expect(check.isVisible() and not check.isChecked(), "Estimate not available as an opt-in")
            _check_keys(smoke, dialog, check, "Wilcoxon")
            check.setFocus()
            QTest.keyClick(check, Qt.Key.Key_Space)
            level = dialog.controls[LEVEL][1]
            level.setCurrentIndex(level.findData("95%"))
            smoke.expect(level.isEnabled() and level.currentData() == "95%", "Level not enabled")
            smoke.shot(dialog, "walsh-options")
            dialog.run_button.setFocus()
            QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
        finally:
            if dialog.isVisible():
                dialog.reject()

    QTimer.singleShot(150, choose_estimate)
    window.analyze(method=WILCOXON, only=WILCOXON)
    smoke.wait()
    if not window.project.runs:
        smoke.problem("Wilcoxon did not produce a result")
        return
    expected = {"Estimate": 41.5, "Lower limit": -27.5, "Upper limit": 110.,
                "Critical index": 8, "Actual coverage": 0.951171875}
    saved = smoke.folder / f"{smoke.language}-paired.alab"
    for phase in ("first", "reopened"):
        if phase == "reopened":
            window.project.save(saved)
            window.close_project()
            window.open_path(saved)
            smoke.wait()
        window.open_sheet(("result", 0))
        smoke.wait()
        result = window.project.runs[0].result.tables
        values = result[SHEET]["Value"]
        for field, value in expected.items():
            smoke.expect(values[field] == value, f"{phase} {field}: {values[field]} instead of {value}")
        window.result_tabs.setCurrentIndex(list(result).index(SHEET))
        smoke.app.processEvents()
        smoke.shot(window, f"walsh-{phase}")
    smoke.notes.append(f"[{smoke.language}] Empty cells {addresses}. Paired result after reopening: {expected}")
