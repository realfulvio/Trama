"""Exercise XY point exploration and the shared breakpoint in packaged Classica Qt."""

import numpy as np
import pandas as pd
from PySide6.QtCore import QEvent, QPoint, QPointF, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest

from analisi.i18n import ui
from analisi.parameter_intervals import BREAKPOINT_SET
from analisi.xy_series import XY_METHOD

from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog


def _calculate(smoke, window, title, method, options):
    frame = window.project.tables[title].frame(mask_excluded=True)
    candidate = window.project.candidate(title, method, options)
    window.calculate_candidate(candidate, frame, None, only=method)
    smoke.wait()
    assert candidate.result is not None, candidate.calculation_error
    return window.project.runs.index(candidate)


def _explore(smoke, window):
    title, = window.project.add_tables({"Signals": pd.DataFrame({
        "ID": ["a", "b", "c", "d"], "X": [1., 2., 2., 3.],
        "S1": [10., 12.1234567890123, 14., None], "S2": [100., 120., None, 130.],
    })})
    index = _calculate(smoke, window, title, XY_METHOD, {"X": "X", "Y columns": ["S1", "S2"],
                                                         "Series side": {"S2": "Right"}})
    window.show_sheet("graph", index)
    panel = window.page.xy_explorer
    canvas = panel.canvas
    window.activateWindow()
    smoke.app.processEvents()
    canvas.setFocus()
    QTest.keyClick(canvas, Qt.Key.Key_I, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    smoke.wait()
    assert window.actions["inspect_xy_points"].isChecked() and not panel.isHidden()
    helped = []

    def close_help():
        dialog = smoke.app.activeModalWidget()
        if isinstance(dialog, ShortcutsDialog):
            helped.append(True)
            dialog.reject()

    QTimer.singleShot(100, close_help)
    QTest.keyClick(panel.next, Qt.Key.Key_F1)
    QTest.qWait(120)
    assert helped, "F1 did not open keyboard shortcuts"
    x, y = canvas.figure.axes[1].transData.transform((2., 120.))
    ratio = canvas.device_pixel_ratio
    target = QPoint(round(x / ratio), round(canvas.height() - y / ratio))
    event = QMouseEvent(QEvent.Type.MouseMove, QPointF(target), QPointF(canvas.mapToGlobal(target)),
                        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    smoke.app.sendEvent(canvas, event)
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=target)
    assert panel.x == 2. and panel.locked and panel.model.rowCount() == 3
    smoke.shot(window, "xy-points")
    panel.copy.click()
    assert "12.1234567890123" in smoke.app.clipboard().text().replace(",", ".")
    panel.table.setCurrentIndex(panel.model.index(1, 0))
    panel.table.setFocus()
    QTest.keyClick(panel.table, Qt.Key.Key_Return)
    smoke.wait()
    cell = window.sheet.currentIndex()
    assert window.selected == ("data", title) and (cell.row(), cell.column()) == (2, 2)


def _breakpoint(smoke, window, *, profile=False):
    method = "Global nonlinear regression"
    scenario = "shared-breakpoint-profile" if profile else "shared-breakpoint"
    x = np.arange(20.)
    y = np.random.default_rng(27 if profile else 3).normal(size=(len(x), 2)) + [0., 3.]
    title, = window.project.add_tables({scenario: pd.DataFrame({"X": x, "A": y[:, 0], "B": y[:, 1]})})
    recipe = {"Input format": "Wide XY", "X": "X", "Y columns": ["A", "B"],
              "Model": "Segmental linear regression", "Shared parameters": ["X0"], "Initial values": {"X0": 15.}}
    if profile:
        recipe["Parameter intervals"] = "Profile likelihood"
    dialog = AnalysisDialog(window, window.project.tables[title].frame(mask_excluded=True),
                            current=(method, recipe), only=method)
    dialog.show()
    try:
        QTest.keyClick(dialog.run_button, Qt.Key.Key_Tab)
        assert dialog.focusWidget() is not dialog.run_button
        smoke.shot(dialog, f"{scenario}-dialog")
        QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
        assert dialog.result is not None, dialog.banner.text()
        index = _calculate(smoke, window, title, *dialog.result)
    finally:
        dialog.close()
        dialog.deleteLater()

    def estimate():
        result = window.project.runs[index].result
        row = result.tables["Parameters"].query("Parameter == 'X0'").iloc[0]
        assert row["Scope"] == "Shared"
        if profile:
            parts = result.tables[BREAKPOINT_SET]
            assert parts["Contains estimate"].tolist() == [True, False]
            np.testing.assert_allclose(parts[["Lower limit", "Upper limit"]],
                                       [[1.0383562388659113, 10.857969687593902],
                                        [11.666651649468822, 17.472902849399745]], rtol=0, atol=1e-8)
        return row["Estimate"], result.tables["Joint fit"].at["Residual SS", "Value"]

    expected = (5., 27.838679994398007) if profile else (1.4551953074187907, 40.64339227316315)
    np.testing.assert_allclose(estimate(), expected, rtol=0, atol=1e-8)
    window.show_sheet("result" if profile else "graph", index)
    smoke.wait()
    if profile:
        tab = list(window.project.runs[index].result.tables).index(BREAKPOINT_SET)
        assert window.result_tabs.tabText(tab) == ui(BREAKPOINT_SET)
        window.result_tabs.setCurrentIndex(tab)
    smoke.shot(window, scenario if profile else f"{scenario}-graph")
    saved = smoke.folder / f"{smoke.language}-{scenario}.alab"
    window.project.save(saved)
    assert window.close_project()
    window.open_path(saved)
    smoke.wait()
    window.open_sheet(("result", index))
    smoke.wait()
    np.testing.assert_allclose(estimate(), expected, rtol=0, atol=1e-8)


def check_release_143(smoke, window):
    _explore(smoke, window)
    _breakpoint(smoke, window)
    _breakpoint(smoke, window, profile=True)
