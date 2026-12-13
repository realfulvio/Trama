"""Portable acceptance of XY interval bands and project-wide search."""
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from trama_qt.shortcuts_dialog import ShortcutsDialog


def _check_f1(smoke, widget, needle=None):
    dialog_labels = []
    original = ShortcutsDialog.exec

    def inspect(dialog):
        for i in range(dialog.tree.topLevelItemCount()):
            group = dialog.tree.topLevelItem(i)
            dialog_labels.extend((group.child(j).text(0), group.child(j).text(1))
                                 for j in range(group.childCount()))
        return 0

    ShortcutsDialog.exec = inspect
    try:
        QTest.keyClick(widget, Qt.Key.Key_F1)
        smoke.app.processEvents()
    finally:
        ShortcutsDialog.exec = original
    smoke.expect(bool(dialog_labels), "F1 did not open the shortcut list")
    if needle:
        smoke.expect(any(needle in keys for _, keys in dialog_labels), f"{needle} was missing from the shortcut list")


def check_xy_bands(smoke, window):
    import pandas as pd

    from analisi.xy_error_bands import BAND_STYLE, BARS_STYLE, extract_band_geometry, visible_y_bar_artists
    from trama_qt.graph_format import GraphFormatDialog
    from trama_qt.project import compute

    table = "Intervals"
    window.project.add_tables({table: pd.DataFrame({
        "X": [1, 2, 3, 4, 5, 6, 7],
        "Y": [10, 12, 15, 16, 20, 17, 19],
        "E_meno": [1, 2, float("nan"), 1, 3, 1, 2],
        "E_piu": [2, 1, 2, 3, 2, 2, 2],
    })})

    def exclude_row(dataset):
        dataset.excluded.update({(5, col) for col in range(len(dataset.raw.columns))})

    window.project.edit(table, "Exclude row", exclude_row)
    options = {
        "X": "X", "Y": "Y", "Y lower error": "E_meno", "Y upper error": "E_piu",
        "Y error values": "Distances",
    }
    run = window.project.candidate(table, "XY error bars", options)
    window.project.add_result(run, compute(run, window.project.input_frame(run)))

    def apply(mode, capture=False):
        window.show_sheet("graph", window.project.runs.index(run))
        smoke.app.processEvents()
        style, xy = window.project.format_inputs(run)
        dialog = GraphFormatDialog(window, run.result.figure.axes[0], style, xy=xy)
        try:
            dialog.tabs.setCurrentWidget(dialog.appearance_page)
            dialog.choices["legend"].set("best")
            dialog.series_fields["line_style"].set("solid")
            controls = dialog.xy_band_controls
            controls.mode.setCurrentIndex(controls.mode.findData(mode))
            dialog.show()
            QApplication.setActiveWindow(dialog)
            controls.mode.setFocus()
            smoke.app.processEvents()
            if capture:
                before = QApplication.focusWidget()
                QTest.keyClick(controls.mode, Qt.Key.Key_Tab)
                smoke.app.processEvents()
                smoke.expect(QApplication.focusWidget() is not before, "Tab did not move focus in Format Graph")
                smoke.shot(dialog, "xy-band-format")
            QTest.keyClick(dialog, Qt.Key.Key_Return)
            smoke.app.processEvents()
            if dialog.result is None:
                raise RuntimeError("Enter did not apply the XY interval mode")
            window.project.apply_format(run, dialog.result)
        finally:
            dialog.close()
            dialog.deleteLater()
        window.show_sheet("graph", window.project.runs.index(run))
        smoke.app.processEvents()
        return run.result.figure

    figure = apply(BAND_STYLE, capture=True)
    expected = [
        {"x": [1., 2.], "inferiore": [9., 10.], "superiore": [12., 13.]},
        {"x": [4., 5.], "inferiore": [15., 17.], "superiore": [19., 22.]},
    ]
    smoke.expect(extract_band_geometry(figure) == expected, "The band limits or gaps changed")
    smoke.expect(visible_y_bar_artists(figure) == 0, "Vertical bars are visible in Band mode")
    smoke.shot(window, "xy-error-band")
    saved = smoke.folder / f"{smoke.language}-xy-error-band.alab"
    window.project.save(saved)
    figure = apply(BARS_STYLE)
    smoke.expect(not extract_band_geometry(figure), "A band remained when Bars was restored")
    smoke.expect(visible_y_bar_artists(figure) > 0, "Vertical bars were not restored")
    window.project.dirty = False
    window.close_project()
    window.open_path(saved)
    restored = next(r for r in window.project.runs if r.method == run.method)
    window.open_sheet(("graph", window.project.runs.index(restored)))
    smoke.wait()
    smoke.expect(extract_band_geometry(restored.result.figure) == expected, "The band changed on re-opening")
    QApplication.setActiveWindow(window)
    _check_f1(smoke, window)


def check_project_search(smoke, window):
    import pandas as pd

    from analisi.info import InfoSheet

    window.project.add_tables({
        "Misure": pd.DataFrame({
            "Condizione": ["Dose Ω", "Controllo", "Dose β", "dose ω"],
            "Misura": [1.25, 3.125, 4.5, 6.1],
            "Descrizione": ["Base", "Esclusa", "Dose Ω intermedia", "Controllo"],
        }),
        "Controlli": pd.DataFrame({"Condizione": ["Dose Ω", "Dose β"], "Misura": [2.25, 4.]}),
    })
    info = InfoSheet("Esperimento", fields=(("Protocollo", "Dose Ω"),), notes="Si confronta Dose Ω")
    window.project.update_info_sheets({info.uid: info})
    window.project.dirty = False
    window.refresh()
    window.show_sheet("data", "Misure")
    window.actions["find_project"].trigger()
    panel = window.project_search
    if panel is None or not panel.isVisible():
        raise RuntimeError("Find in Project did not open")
    try:
        QApplication.setActiveWindow(panel)
        panel.query.setFocus()
        panel.query.setText("Dose Ω")
        panel.scope_data.setChecked(True)
        panel.scope_results.setChecked(True)
        panel.scope_info.setChecked(True)
        smoke.app.processEvents()
        QTest.keyClick(panel.query, Qt.Key.Key_Return)
        panel.run_scan_now()
        smoke.expect(panel.model.rowCount() == 6, "The match count is not six")
        smoke.shot(panel, "project-search")
        _check_f1(smoke, panel.query, "Ctrl+Alt+F")
        matches = panel.model.matches()
        smoke.expect(bool(matches and panel.open_match(matches[0])), "Could not open the first match")
        smoke.expect(window.selected == ("data", "Misure"), "Search opened the wrong worksheet")
        smoke.expect(not window.project.dirty, "Search modified the project")
    finally:
        panel.close()
        smoke.app.processEvents()
