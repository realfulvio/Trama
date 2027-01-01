"""Exercise formula assistance from the live worksheet in both languages."""

import time

import pandas as pd
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest

from .shortcuts_dialog import ShortcutsDialog
from .variables import VariablesDialog


def _visible_after_layout(viewport, *widgets):
    # A busy Windows event loop may deliver the zero timer after the first paint.
    # Wait for the requested geometry, without calling the editor to force a scroll.
    limit = time.monotonic() + 2
    while time.monotonic() < limit:
        QTest.qWait(20)
        if all(widget.isVisible() and 0 <= (top := widget.mapTo(viewport, QPoint()).y())
               and top + widget.height() <= viewport.height() for widget in widgets):
            return True
    return False


def run(smoke, window):
    frame = pd.DataFrame({"ID": ["A01", "A02", "B01", "B02"], "Signal": [9., 7., 13., 11.],
                          "Offset": [1., 1., 3., 3.], "Angle": [0., 60., 90., 180.]})
    frame.attrs["table_format"] = "multivariable"
    title, = window.project.add_tables({"Measurements": frame})
    original = "=Signal - Offset"
    window.project.set_formula(title, "Corrected", original)
    window.open_sheet(("data", title))
    window.sheet.setCurrentIndex(window.sheet.model().index(0, 4))
    window.activateWindow()
    window.project.dirty = False
    smoke.app.processEvents()
    smoke.notes.append(f"[{smoke.language}] {smoke.app.platformName()} DPR {window.devicePixelRatioF()}")

    def close_help():
        shortcuts = smoke.app.activeModalWidget()
        if isinstance(shortcuts, ShortcutsDialog):
            shortcuts.reject()
            help_seen.append(True)

    def use_properties():
        dialog = smoke.app.activeModalWidget()
        if not isinstance(dialog, VariablesDialog):
            smoke.problem("Variable Properties did not open")
            return
        try:
            smoke.expect(dialog.formula_preview.toPlainText() == original, "the current formula is not shown")
            smoke.expect(len(dialog.formula_preview.extraSelections()) == 2, "expected two highlighted inputs")
            dialog.formula_button.setFocus()
            QTest.keyClick(dialog.formula_button, Qt.Key.Key_Tab)
            smoke.expect(dialog.focusWidget() is dialog.formula_preview, "Tab did not reach the formula")
            smoke.shot(dialog, "formula-properties")
            QTimer.singleShot(100, close_help)
            QTest.keyClick(dialog.formula_preview, Qt.Key.Key_F1)
            smoke.expect(bool(help_seen), "F1 did not open keyboard shortcuts")
            dialog.formula_button.setFocus()
            QTest.keyClick(dialog.formula_button, Qt.Key.Key_Space)
        finally:
            if dialog.isVisible():
                dialog.reject()

    help_seen = []
    QTimer.singleShot(150, use_properties)
    window.actions["variable_properties"].trigger()
    panel = window.formula_editor
    if panel is None or panel.target_name() != "Corrected":
        smoke.problem("the formula editor did not open on the selected column")
        return
    window.activateWindow()
    panel.expression.setFocus()
    panel.expression.selectAll()
    QTest.keyClicks(panel.expression, "=ROUND(")
    browser = panel.function_list
    browser.category.setCurrentIndex(browser.category.findData("trig"))
    browser.search.setFocus()
    QTest.keyClicks(browser.search, "cos")
    smoke.expect(browser.matches[0].name == "COS" and "COS(x)" in browser.detail.text(),
                 "COS syntax is missing")
    viewport = panel.scroll.viewport()
    smoke.expect(_visible_after_layout(viewport, browser.search, browser.detail),
                 "function search or example outside the visible area")
    view = window.sheet
    cell = view.visualRect(view.model().index(0, 4))
    smoke.expect(0 <= cell.left() and cell.right() < view.viewport().width(),
                 "the formula destination moved out of sight")
    smoke.shot(window, "formula-help")
    QTest.keyClick(browser.search, Qt.Key.Key_Return)
    panel.call_hint.click()
    QTest.keyClick(browser.search, Qt.Key.Key_Down)
    smoke.expect(browser.detail.text().startswith("COSH(x)"), "could not browse related functions")
    panel.expression.setFocus()
    panel.call_hint.click()
    smoke.expect(browser.detail.text().startswith("COS(x)") and browser.results.currentRow() == 0,
                 "reopening the argument hint left another function selected")
    panel.expression.setFocus()
    QTest.keyClicks(panel.expression, "RAD(Angle)")
    QTest.keyClick(panel.expression, Qt.Key.Key_Right)
    QTest.keyClicks(panel.expression, ", 4")
    smoke.expect(_visible_after_layout(viewport, panel.expression, panel.call_hint),
                 "expression or argument hint outside the visible area")
    smoke.expect(panel.call_hint.current == ("ROUND", 2), "argument hint did not follow the cursor")
    smoke.shot(window, "formula-argument")
    panel.call_hint.click()
    smoke.expect(browser.matches[0].name == "ROUND", "argument help did not select the active function")
    panel.expression.setFocus()
    QTest.keyClicks(panel.expression, ")")
    smoke.expect(not window.project.dirty, "browsing functions edited the project")
    QTest.keyClick(panel.expression, Qt.Key.Key_Return)
    expected = [1., .5, 0., -1.]
    if window.formula_editor is not None:
        smoke.problem("could not apply the formula: " + panel.problem.text())
        return
    smoke.expect(window.project.tables[title].frame()["Corrected"].tolist() == expected, "wrong calculated values")
    window.actions["undo"].trigger()
    smoke.expect(window.project.tables[title].formulas["Corrected"] == original, "Undo lost the previous formula")
    window.actions["redo"].trigger()
    saved = smoke.folder / f"{smoke.language}-formulas.alab"
    window.project.save(saved)
    window.close_project()
    window.open_path(saved)
    window.open_sheet(("data", title))
    smoke.wait()
    smoke.expect(window.project.tables[title].frame()["Corrected"].tolist() == expected, "values changed on reopen")
    smoke.shot(window, "formula-reopened")
    smoke.notes.append(f"[{smoke.language}] Corrected after saving: "
                       f"{window.project.tables[title].frame()['Corrected'].tolist()}")
