"""Supplementary observations of a PCA, driven from the Analyze menu of the packaged Classica Qt application.

``python -m trama_qt --smoke FOLDER --scenario qt-pca-supplementary`` loads the two worksheets of the delivered
example, opens Analyze data… from the menu, picks Principal component analysis in the method tree, maps the three
variables on the Supplementary page (Tab, F1, Enter), checks the projection against the R oracle, edits the second
sheet (the fit is reused), undoes the edit, saves and reopens the project. Screenshots go to FOLDER.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from analisi import pca_supplementary as supp

from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog

DATA = Path(__file__).resolve().parents[1] / "tests" / "data" / "pca_supplementary"
MAP = {"Durezza": "Hard", "Massa": "Weight", "Luce": "Light"}


def _settle(smoke, rounds=20):
    """Wait until no calculation is running, also when one recalculation starts the next."""
    for _ in range(rounds):
        try:
            smoke.wait()
            return
        except RuntimeError:
            if smoke.window.job is None:
                return
    smoke.wait()


def _choose(box, value):
    position = box.findData(value)
    assert position >= 0, (box.objectName(), value)
    box.setCurrentIndex(position)


def _fill(smoke, dialog):
    dialog.query.setText("principal")
    dialog.fill_methods()
    tree = dialog.methods
    for top in range(tree.topLevelItemCount()):
        folder = tree.topLevelItem(top)
        for child in range(folder.childCount()):
            item = folder.child(child)
            if item.data(0, Qt.ItemDataRole.UserRole) == supp.METHOD:
                tree.setCurrentItem(item)
    assert dialog.method == supp.METHOD, dialog.method
    box = dialog.controls["Variables"][1]
    for row in range(box.count()):
        item = box.item(row)
        item.setCheckState(Qt.CheckState.Checked if item.text() in MAP else Qt.CheckState.Unchecked)
    dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
    editor = dialog.pca_supplementary
    editor.enable.setChecked(True)
    _choose(editor.sheet, "nuove")
    for row in range(editor.mapping.rowCount()):
        _choose(editor.mapping.cellWidget(row, 1), MAP[editor.mapping.item(row, 0).text()])
    _choose(editor.label, "ID")
    smoke.app.processEvents()
    smoke.shot(dialog, "pca-supplementary-dialog")
    # Tab leaves the map; F1 opens the keyboard shortcuts; Enter confirms with the default button.
    first = editor.mapping.cellWidget(0, 1)
    dialog.activateWindow()
    first.setFocus()
    smoke.app.processEvents()
    QTest.keyClick(first, Qt.Key.Key_Tab)
    smoke.expect(dialog.focusWidget() is not first, "Tab did not leave the column map")

    def close_help():
        shown = smoke.app.activeModalWidget()
        smoke.expect(isinstance(shown, ShortcutsDialog), "F1 did not open keyboard shortcuts")
        if isinstance(shown, ShortcutsDialog):
            shown.reject()

    QTimer.singleShot(100, close_help)
    QTest.keyClick(dialog, Qt.Key.Key_F1)
    QTest.qWait(150)
    QTest.keyClick(editor.mapping, Qt.Key.Key_Return)
    smoke.expect(dialog.result is not None, "Enter did not confirm the analysis")


def check_pca_supplementary(smoke, window):
    project = window.project
    project.add_tables({"stima": pd.read_csv(DATA / "stima.csv"), "nuove": pd.read_csv(DATA / "nuove.csv")})
    window.show_sheet("data", "stima")
    _settle(smoke)
    original = QDialog.exec

    def answer(dialog):
        if isinstance(dialog, AnalysisDialog):
            dialog.show()
            smoke.app.processEvents()
            _fill(smoke, dialog)
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected
        return original(dialog)

    QDialog.exec = answer
    try:
        window.actions["analyze"].trigger()  # Analyze › Analyze data…
    finally:
        QDialog.exec = original
    _settle(smoke)
    run = project.runs[-1]
    assert run.result is not None, run.calculation_error
    table = run.result.tables[supp.SCORES_SHEET]
    truth = pd.read_csv(DATA / "atteso.csv")
    truth = truth[truth["standardizza"]].reset_index(drop=True)
    names = ["PC1", "PC2", "PC3"]
    error = float(np.nanmax(np.abs(table[names].to_numpy(float)[:5] - truth[names].to_numpy(float)[:5])))
    smoke.expect(error < 1e-8, f"supplementary scores differ from R by {error:g}")
    smoke.notes.append(f"pca-supplementary: max |Trama - R| = {error:.3g}")
    index = project.runs.index(run)
    window.open_sheet(("result", index))
    _settle(smoke)
    window.result_tabs.setCurrentIndex(list(run.result.tables).index(supp.SCORES_SHEET))
    smoke.shot(window, "pca-supplementary-result")
    window.open_sheet(("graph", index))
    _settle(smoke)
    smoke.shot(window, "pca-supplementary-graph")

    fits = supp.STATS["fits"]
    window.show_sheet("data", "nuove")
    model = window.sheet.model()
    model.setData(model.index(2, 3), "35")
    _settle(smoke)
    smoke.expect(supp.STATS["fits"] == fits, "editing the supplementary sheet fitted the PCA again")
    changed = float(project.runs[index].result.tables[supp.SCORES_SHEET].loc[3, "PC1"])
    window.undo()
    _settle(smoke)
    restored = float(project.runs[index].result.tables[supp.SCORES_SHEET].loc[3, "PC1"])
    smoke.expect(abs(restored - float(table.loc[3, "PC1"])) < 1e-12 and changed != restored,
                 "Undo did not restore the projection in one step")

    path = smoke.folder / f"{smoke.language}-pca-supplementary.alab"
    project.save(path)
    recipe = dict(project.runs[index].options)
    project.dirty = False
    window.close_project()
    window.open_path(path)
    _settle(smoke)
    smoke.expect(window.project.runs[index].options == recipe, "the recipe changed after reopening")
    window.open_sheet(("result", index))
    _settle(smoke)
    again = window.project.runs[index].result.tables[supp.SCORES_SHEET]
    smoke.expect(np.allclose(again[names].to_numpy(float)[:5], table[names].to_numpy(float)[:5], atol=1e-12),
                 "the reopened projection differs")
