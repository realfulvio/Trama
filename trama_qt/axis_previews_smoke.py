"""Exercise both draggable axis overlays from the packaged application."""
from matplotlib.figure import Figure
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from analisi.axis_guides import DEFAULT_GUIDE_COLOR, new_guide_id, normalise_bands, normalise_guides

from .axis_guides import AxisBandsDialog, AxisGuidesDialog
from .special_cells_walsh_smoke import _check_keys


def run(smoke, window):
    figure = Figure(figsize=(8, 5))
    axes = figure.add_subplot()
    axes.plot(range(1, 9), [1, 3, 2, 4, 3, 5, 4, 6], "o-", label="A")
    axes.plot(range(1, 9), [5, 6, 4, 3, 2, 4, 3, 1], "s-", label="B")
    axes.set(xlabel="X", ylabel="A, B")
    axes.legend()
    guides = normalise_guides([dict(id=new_guide_id(), axis="y", value=2.5, line=True, tick=True)])
    bands = normalise_bands([dict(id=new_guide_id(), axis="x", lower=2., upper=4., color=DEFAULT_GUIDE_COLOR)])
    for name, editor, records, key in (("axis-guides", AxisGuidesDialog, guides, "value"),
                                       ("axis-bands", AxisBandsDialog, bands, "upper")):
        dialog = editor(window, axes, records, {"x": "linear", "y": "linear"})
        original = records[0][key]
        try:
            dialog.show()
            _check_keys(smoke, dialog, dialog.table, name)
            preview = dialog.preview
            preview.ensure_ready()
            preview.setFocus()
            QTest.qWait(120)
            if key == "value":
                QTest.keyClick(preview, Qt.Key.Key_Up)
                smoke.expect(dialog.records[0][key] > original, "Up did not move the guide")
                QTest.keyClick(preview, Qt.Key.Key_Escape)
                smoke.expect(dialog.isVisible() and dialog.records[0][key] == original, "Escape did not undo the move")
                start = QPoint(round(preview.value_to_logical("x", 3)), round(preview.value_to_logical("y", original)))
                end = QPoint(start.x(), round(preview.value_to_logical("y", 4)))
                target = end.y()
            else:
                start = preview.band_handle_points(0)["upper"].toPoint()
                end = QPoint(round(preview.value_to_logical("x", 5)), start.y())
                target = end.x()
            QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
            try:
                for step in range(1, 7):
                    QTest.mouseMove(preview, start + (end - start) * (step / 6))
                    QTest.qWait(20)
            finally:
                QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
            QTest.qWait(100)
            value = dialog.records[0][key]
            error = abs(preview.value_to_logical(records[0]["axis"], value) - target)
            smoke.expect(error <= 1, f"{name}: drag off by {error} logical pixels")
            smoke.shot(dialog, name)
            if key == "value":
                dialog.cancel_button.click()
                smoke.expect(dialog.result is None, "Cancel returned a changed guide")
            else:
                dialog.apply_button.setFocus()
                QTest.keyClick(dialog.apply_button, Qt.Key.Key_Return)
                smoke.expect(dialog.result and dialog.result[0]["upper"] == value
                             and dialog.result[0]["lower"] == 2., "Apply changed the wrong edge")
            smoke.expect(records[0][key] == original and not dialog.isVisible(), f"{name}: unfinished transaction")
            smoke.notes.append(f"[{smoke.language}] {name} drag {key}={value!r} error={error!r} logical pixels.")
        finally:
            dialog.close()
            dialog.deleteLater()
