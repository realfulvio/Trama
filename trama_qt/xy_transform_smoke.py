"""Verify the shipped XY formula and summary workflow through Classica Qt."""

import traceback

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
from scipy.special import stdtrit

from analisi import xy_summary
from analisi import xy_transform as xy

from .analysis_dialog import AnalysisDialog
from .project import Project
from .shortcuts_dialog import ShortcutsDialog


def check_xy_transform(smoke, window):
    folder = smoke.folder
    stem = smoke.language
    errors, helped = [], []
    source = Project()
    frame = pd.DataFrame({
        "Dose": [2., 4., 8.], "A [Mean]": [10., 20., 25.], "A [SD]": [2., 3., 1.],
        "A [N]": [9., np.nan, 4.], "B [Center]": [5., 8., 10.],
        "B [Lower]": [4., 3., 9.], "B [Upper]": [7., 9., 12.],
    })
    frame.attrs["table_format"] = "XY with precomputed error"
    frame.attrs["worksheet_roles"] = {"x": ["Dose"],
                                      "y": [["A [Mean]", "A [SD]", "A [N]"],
                                            ["B [Center]", "B [Lower]", "B [Upper]"]]}
    sheet, = source.add_tables({"Summary": frame})
    path = folder / f"{stem}-xy-summary-source.alab"
    source.save(path)
    window.open_path(path)
    smoke.wait()

    def close_help():
        dialog = smoke.app.activeModalWidget()
        if isinstance(dialog, ShortcutsDialog):
            helped.append(True)
            dialog.reject()

    def configure():
        dialog = smoke.app.activeModalWidget()
        try:
            assert isinstance(dialog, AnalysisDialog) and dialog.method == xy.METHOD
            dialog.activateWindow()
            QTest.qWait(70)
            chooser = dialog.controls["X"][1]
            chooser.setCurrentIndex(chooser.findData("Dose"))
            for field in (xy.X_OPERATION, xy.Y_OPERATION):
                chooser = dialog.controls[field][1]
                chooser.setCurrentIndex(chooser.findData(xy.CUSTOM))
            x_formula = dialog.controls[xy.X_FORMULA][1]
            y_formula = dialog.controls[xy.Y_FORMULA][1]
            x_formula.setText("Unknown + X")
            y_formula.setText("=IF(Y>0, LOG10(Y)+X, Y/0)")
            responses = dialog.controls[xy.Y_COLUMNS][1]
            assert {responses.item(row).text() for row in range(responses.count())} == {
                "Dose", "A [Mean]", "B [Center]"}
            for row in range(responses.count()):
                item = responses.item(row)
                item.setCheckState(Qt.CheckState.Checked if item.text() != "Dose" else Qt.CheckState.Unchecked)
            policy = dialog.controls[xy_summary.UNCERTAINTY][1]
            policy.setCurrentIndex(policy.findData(xy_summary.LIMITS))
            assert xy_summary.CONFIDENCE not in dialog.hidden
            confidence = dialog.controls[xy_summary.CONFIDENCE][1]
            confidence.setText("90")
            dialog.run_button.setFocus()
            QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
            assert dialog.result is None and dialog.focusWidget() is x_formula
            x_formula.selectAll()
            QTest.keyClicks(x_formula, "=X+1")
            assert dialog.banner.isHidden()
            assert xy.X_PARAMETER in dialog.hidden and xy.Y_PARAMETER in dialog.hidden
            QTest.keyClick(x_formula, Qt.Key.Key_Tab)
            assert dialog.focusWidget() is not x_formula
            QTimer.singleShot(100, close_help)
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            QTest.qWait(130)
            assert helped == [True]
            smoke.shot(dialog, "xy-formula-dialog")
            dialog.run_button.setFocus()
            QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
            assert dialog.result is not None, dialog.banner.text()
        except Exception:
            errors.append(traceback.format_exc())
            if isinstance(dialog, QDialog):
                dialog.reject()

    QTimer.singleShot(0, configure)
    window.actions["xy_transform"].trigger()
    assert not errors, errors
    smoke.wait()
    record, = window.project.runs
    options = record.options.copy()
    assert options[xy.X_FORMULA] == "=X+1" and options[xy_summary.CONFIDENCE] == 90.
    assert record.calculation_error is None

    def read():
        return window.project.runs[0].result.tables[xy.TRANSFORMED]

    expected_x = np.array([3., 5., 9.])
    intervals = -stdtrit(np.array([8., np.nan, 3.]), .05) * np.array([2/3, np.nan, .5])
    np.testing.assert_array_equal(read()["Dose"], expected_x)
    np.testing.assert_allclose(read()["A [Mean]"], np.log10([10., 20., 25.]) + expected_x)
    np.testing.assert_allclose(read()["A [Lower]"], np.log10(frame["A [Mean]"] - intervals) + expected_x)
    np.testing.assert_allclose(read()["A [Upper]"], np.log10(frame["A [Mean]"] + intervals) + expected_x)
    np.testing.assert_allclose(read()["B [Lower]"], np.log10(frame["B [Lower]"]) + expected_x)
    np.testing.assert_allclose(read()["B [Upper]"], np.log10(frame["B [Upper]"]) + expected_x)
    assert "A [SD]" not in read()
    assert read().attrs["worksheet_roles"]["y"][0] == ["A [Mean]", "A [Lower]", "A [Upper]", "A [N]"]

    window.show_sheet("data", sheet)
    window.edit_cell(sheet, 0, 1, "100")
    smoke.wait()
    assert read()["A [Mean]"].iloc[0] == 5.
    window.undo()
    smoke.wait()
    assert read()["A [Mean]"].iloc[0] == 4.
    before = read().copy()
    path = folder / f"{stem}-xy-formulas.alab"
    window.project.save(path)
    window.project.dirty = False
    window.open_path(path)
    smoke.wait()
    assert window.project.runs[0].options == options
    pd.testing.assert_frame_equal(read(), before)
    window.show_sheet("result", 0)
    smoke.shot(window, "xy-formula-intervals")
