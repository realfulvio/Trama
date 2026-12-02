"""New observations of a K-means fit, driven from the Analyze menu of the packaged Classica Qt application.

``python -m trama_qt --smoke FOLDER --scenario qt-kmeans-new-observations`` loads the two worksheets of the delivered
example, opens Analyze data… from the menu, picks K-means clustering in the method tree once for each column scaling
(none, centered, standardized), maps X and Y on the New observations page (Tab, F1, Enter), exports the assignment
table with the Export command, checks it against the independent Euclidean oracle, edits the second sheet (the fit is
reused), undoes the edit, edits the estimation sheet (one new fit each), saves and reopens the project, tries to
delete the second sheet (refused while it is read) and checks the diagnosis of a recipe whose sheet is gone.
Screenshots and exports go to FOLDER.
"""
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from analisi import kmeans_new_observations as new

from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog

DATA = Path(__file__).resolve().parents[1] / "tests" / "data" / "kmeans_new_observations"
MAP = {"X": "misura_x", "Y": "misura_y"}
SCALES = {"nessuna": "Unscaled", "centrata": "Centered", "standardizzata": "Standardized"}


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


def _fill(smoke, dialog, scale, shoot):
    dialog.query.setText("k-means")
    dialog.fill_methods()
    tree = dialog.methods
    for top in range(tree.topLevelItemCount()):
        folder = tree.topLevelItem(top)
        for child in range(folder.childCount()):
            item = folder.child(child)
            if item.data(0, Qt.ItemDataRole.UserRole) == new.METHOD:
                tree.setCurrentItem(item)
    assert dialog.method == new.METHOD, dialog.method
    box = dialog.controls["Variables"][1]
    for row in range(box.count()):
        item = box.item(row)
        item.setCheckState(Qt.CheckState.Checked if item.text() in MAP else Qt.CheckState.Unchecked)
    dialog.controls["Clusters"][1].setText("2")
    seed = dialog.controls["Seed"][1]  # a fixed seed, as the package asks
    seed.fixed.setChecked(True)
    seed.number.setText("42")
    _choose(dialog.controls["Column scaling"][1], scale)
    dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
    editor = dialog.kmeans_new
    editor.enable.setChecked(True)
    _choose(editor.sheet, "nuovi")
    for row in range(editor.mapping.rowCount()):
        _choose(editor.mapping.cellWidget(row, 1), MAP[editor.mapping.item(row, 0).text()])
    _choose(editor.label, "id")
    editor.graph.setChecked(scale == "Standardized")
    smoke.app.processEvents()
    if shoot:
        smoke.shot(dialog, "kmeans-new-observations-dialog")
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


def _create(smoke, window, scale, shoot):
    original = QDialog.exec

    def answer(dialog):
        if isinstance(dialog, AnalysisDialog):
            dialog.show()
            smoke.app.processEvents()
            _fill(smoke, dialog, scale, shoot)
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected
        return original(dialog)

    window.show_sheet("data", "stima")
    _settle(smoke)
    QDialog.exec = answer
    try:
        window.actions["analyze"].trigger()  # Analyze › Analyze data…
    finally:
        QDialog.exec = original
    _settle(smoke)
    return window.project.runs[-1]


def _export(smoke, window, index, title, name):
    """The Export command of the window on result table ``title``; returns the CSV path."""
    window.open_sheet(("result", index))
    _settle(smoke)
    window.result_tabs.setCurrentIndex(list(window.project.runs[index].result.tables).index(title))
    path = smoke.folder / name
    with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(path), "CSV (*.csv)")):
        window.export()
    return path


def check_kmeans_new_observations(smoke, window):
    project = window.project
    project.add_tables({"stima": pd.read_csv(DATA / "stima.csv"), "nuovi": pd.read_csv(DATA / "nuovi.csv")})
    truth = pd.read_csv(DATA / "atteso.csv", keep_default_na=False)
    new.clear_cache()  # each language starts like a fresh application
    fits = new.STATS["fits"]
    indices = {}
    for number, (scala, scale) in enumerate(SCALES.items()):
        run = _create(smoke, window, scale, shoot=number == 2)
        assert run.result is not None, run.calculation_error
        index = indices[scala] = project.runs.index(run)
        path = _export(smoke, window, index, new.ASSIGNMENTS_SHEET, f"{smoke.language}-assegnazioni-{scala}.csv")
        _export(smoke, window, index, new.MODEL_SHEET, f"{smoke.language}-modello-{scala}.csv")
        exported = pd.read_csv(path, index_col=0)
        want = truth[truth["scala"] == scala].reset_index(drop=True)
        good = (want["stato"] != "mancante").to_numpy()
        error = float(np.max(np.abs(exported["Distance"].to_numpy(float)[good] - want["distanza"][good].astype(float))))
        smoke.expect(error < 1e-10, f"{scala}: exported distances differ from the oracle by {error:g}")
        smoke.notes.append(f"kmeans-new-observations {scala}: max |Trama - oracle| = {error:.3g}")
    smoke.expect(new.STATS["fits"] == fits + 3, f"three analyses made {new.STATS['fits'] - fits} fits")

    index = indices["standardizzata"]
    run = project.runs[index]
    window.open_sheet(("result", index))
    _settle(smoke)
    window.result_tabs.setCurrentIndex(list(run.result.tables).index(new.ASSIGNMENTS_SHEET))
    smoke.shot(window, "kmeans-new-observations-result")
    window.result_tabs.setCurrentIndex(list(run.result.tables).index(new.RULE_SHEET))
    smoke.shot(window, "kmeans-new-observations-rule")
    window.result_tabs.setCurrentIndex(list(run.result.tables).index(new.DISTANCES_SHEET))
    smoke.shot(window, "kmeans-new-observations-distances")

    table = run.result.tables[new.ASSIGNMENTS_SHEET].copy()
    fits = new.STATS["fits"]
    window.show_sheet("data", "nuovi")
    model = window.sheet.model()
    model.setData(model.index(2, 2), "-3")  # misura_x of "scala"
    _settle(smoke)
    smoke.expect(new.STATS["fits"] == fits, "editing the new-observation sheet fitted K-means again")
    smoke.notes.append(f"kmeans-new-observations: fits after editing the second sheet = {new.STATS['fits'] - fits}")
    changed = project.runs[index].result.tables[new.ASSIGNMENTS_SHEET].loc[3, "Cluster"]
    window.undo()
    _settle(smoke)
    restored = project.runs[index].result.tables[new.ASSIGNMENTS_SHEET]
    smoke.expect(restored.loc[3, "Cluster"] == table.loc[3, "Cluster"] != changed,
                 "Undo did not restore the assignment in one step")
    fits = new.STATS["fits"]
    window.show_sheet("data", "stima")
    model = window.sheet.model()
    model.setData(model.index(0, 1), "-4")
    _settle(smoke)
    smoke.notes.append(f"kmeans-new-observations: fits after editing the estimation sheet = {new.STATS['fits'] - fits}"
                       " (three K-means read it)")
    smoke.expect(new.STATS["fits"] == fits + 3, "editing the estimation sheet did not refit each K-means once")
    window.undo()
    _settle(smoke)

    path = smoke.folder / f"{smoke.language}-K-means-nuove-osservazioni.alab"
    project.save(path)
    recipe = dict(project.runs[index].options)
    project.dirty = False
    window.close_project()
    new.clear_cache()  # as after a fresh start of the application
    fits = new.STATS["fits"]
    window.open_path(path)
    _settle(smoke)
    window.open_sheet(("result", index))
    _settle(smoke)
    smoke.notes.append(f"kmeans-new-observations: fits after opening the project = {new.STATS['fits'] - fits}")
    smoke.expect(window.project.runs[index].options == recipe, "the recipe changed after reopening")
    again = window.project.runs[index].result.tables[new.ASSIGNMENTS_SHEET]
    pd.testing.assert_frame_equal(again, table)

    # The source sheet cannot be deleted while the analysis reads it; a project that lost it reports the sheet field.
    try:
        window.project.delete_sheet(("data", "nuovi"))
        refused = None
    except ValueError as error:
        refused = str(error)
    smoke.expect(refused is not None and "nuovi" in window.project.tables, "the source sheet was deleted")
    smoke.notes.append(f"kmeans-new-observations: delete source refused -> {refused}")
    lost = window.project.runs[index]
    problem = window.project.new_observations_problem(type("Run", (), {
        "options": {**lost.options, new.SHEET: "sparito"}, "source": None, "title": lost.title})())
    smoke.expect(problem is not None and problem.field == new.SHEET, "a missing source sheet is not diagnosed")
    smoke.notes.append(f"kmeans-new-observations: missing source -> {problem}")
