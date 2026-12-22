"""Packaged desktop checks for duplicate rows, series order and the Mann–Whitney options."""
from pathlib import Path
import traceback

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi import hodges_lehmann as hl
from analisi.i18n import active_language, set_language
from analisi.presentation import graph_series
from analisi.rank_tests import MANN_WHITNEY
from analisi.series_layers import xy_layer_groups
from analisi.xy_series import xy_series

from . import theme
from .analysis_dialog import AnalysisDialog
from .series_order import SeriesOrderDialog
from .window import MainWindow


def _capture(widget, file):
    QTest.qWait(180)
    if not widget.isVisible() or not widget.grab().save(str(file)):
        raise RuntimeError(f"Cannot capture {file.name}")


def _check(window, out, language):
    frame = pd.DataFrame({"ID": ["A", "B", "A", "C", "B", "D"],
                          "Visit": [1, 2, 1, 3, 2, 1], "Score": [18, 19, 20, 23, 17, 15]})
    window.project.add_tables({"Visits": frame})
    window.open_sheet(("data", "Visits"))
    QTest.qWait(280)
    revision = window.project.revision
    window.actions["find_duplicates"].trigger()
    panel = window.duplicate_rows
    columns = {option.name: option.column_id for option in panel.available_options()}
    panel.set_key_ids([columns["ID"], columns["Visit"]])
    panel.start_scan()
    panel.run_scan_now()
    assert [tuple(group.rows_1based) for group in panel.result.groups] == [(1, 3), (2, 5)]
    _capture(panel, out / f"{language}-duplicates.png")
    panel.close()

    data = pd.DataFrame({"X": [1, 2, 3, 4, 5], "A": [4, 3, 2, 3, 4], "B": [2, 3, 2, 2, 2],
                         "C": [3, 3, 2, 3, 1], "D": [1, 3, 2, 4, 5], "E": [3, 1, 2, 2, 4],
                         "F": [4, 4, 2, 2, 3]})
    options = {"X": "X", "Y columns": list("ABCDEF")}
    figure = xy_series(data, options).figure
    axes = figure.axes[0]
    groups = [(axis, list(series)) for axis, series in xy_layer_groups(figure, graph_series(axes))]
    dialog = SeriesOrderDialog(window, groups, groups, axes, preview_options=options)
    dialog.show()
    dialog.activateWindow()
    QTest.qWait(220)
    items = dialog.list
    items.setCurrentRow(1)
    items.item(3).setSelected(True)
    QTest.keyClick(items, Qt.Key.Key_End, Qt.KeyboardModifier.AltModifier)
    dialog.flush_preview()
    assert [items.item(i).text() for i in range(items.count())] == list("ACEFBD")
    _capture(dialog, out / f"{language}-order.png")
    dialog.reject()
    figure.clear()

    sample = pd.DataFrame({"Response": [1., 2., 3., 5., 6., 7.], "Group": ["X"] * 3 + ["Y"] * 3})
    recipe = {"Response": "Response", "Group": "Group", "P value": "Automatic"}
    analysis = AnalysisDialog(window, sample, current=(MANN_WHITNEY, recipe))
    analysis.show()
    analysis.activateWindow()
    analysis.tabs.setCurrentIndex(1)
    QTest.qWait(200)
    estimate = analysis.controls[hl.ESTIMATE][1]
    level = analysis.controls[hl.LEVEL][1]
    assert not estimate.isChecked() and not level.isEnabled()
    estimate.setFocus()
    QTest.keyClick(estimate, Qt.Key.Key_Space)
    QTest.keyClick(estimate, Qt.Key.Key_Tab)
    assert estimate.isChecked() and level.isEnabled() and analysis.focusWidget() == level
    _capture(analysis, out / f"{language}-estimate.png")
    QTest.keyClick(level, Qt.Key.Key_Return)
    assert analysis.result is not None and not analysis.isVisible()
    assert window.project.revision == revision


def run(folder, size=None):
    out = Path(folder)
    out.mkdir(exist_ok=True, parents=True)
    app = QApplication.instance()
    previous = active_language()
    report = []
    status = "FAIL"
    try:
        for language in ("it", "en"):
            set_language(language)
            theme.install_qt_translations(app, language)
            window = MainWindow()
            try:
                window.resize(*map(int, (size or "1024x768").lower().split("x")))
                window.show()
                _check(window, out, language)
                report.append(f"{language} PASS duplicates, order, estimate. DPR {window.devicePixelRatioF()}")
            finally:
                window.project.dirty = False
                window.close()
                window.deleteLater()
                app.processEvents()
        status = "PASS"
    except Exception:
        report.append(traceback.format_exc())
    finally:
        set_language(previous)
        theme.install_qt_translations(app, previous)
    (out / "report.txt").write_text("\n".join(report + [f"STATUS: {status}", ""]), encoding="utf-8")
    (out / "status.txt").write_text(status + "\n", encoding="utf-8")
    return status
