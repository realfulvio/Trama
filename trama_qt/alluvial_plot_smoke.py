"""Desktop Qt smoke suite and screenshot generator for the Alluvial plot workflow."""
from __future__ import annotations

import json
from pathlib import Path
import time
from unittest import mock

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

from analisi import alluvial_plot as engine
from analisi.i18n import set_language
from analisi.presentation import Layout

from . import theme
from .analysis_dialog import AnalysisDialog
from .window import MainWindow


def _wait(app: QApplication, window: MainWindow, timeout: float = 30.0) -> None:
    end = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert window.job is None, "background analysis job timed out"


def _write_visite(folder: Path) -> Path:
    path = folder / "visite.csv"
    path.write_text(
        "\n".join(
            [
                "Campione,Ingresso,Visita,Esito,Peso",
                "U01,A,B $,X,2",
                "U02,A,B $,Y,1",
                "U03,A,B $,X,3",
                "U04,B $,A,Y,4",
                "U05,0,A,X,1",
                "U06,B $,B $,X,2",
                "U07,0,B $,Y,1",
                "U08,A,A,C,2",
                "U09,B $,,X,5",
                "U10,A,B $,,2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _write_invalid_weight(folder: Path) -> Path:
    path = folder / "peso-invalido.csv"
    path.write_text(
        "\n".join(
            [
                "Campione,Ingresso,Visita,Esito,Peso",
                "U11,A,B $,X,2",
                "U12,B $,A,Y,1.5",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _shot(widget, path: Path, app: QApplication) -> None:
    app.processEvents()
    widget.grab().save(str(path))


def run(folder, *, dark: bool = False) -> str:
    """Exercise the Alluvial plot workflow end-to-end across IT/EN, light/dark, and 1024x768/1600x1000."""
    out_dir = Path(folder)
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance()
    assert app is not None

    visite_csv = _write_visite(out_dir)
    invalid_csv = _write_invalid_weight(out_dir)

    report: dict = {"screenshots": [], "checks": {}}

    def close_later(win: MainWindow) -> None:
        win.project.dirty = False
        win.close()
        app.processEvents()

    try:
        # 1. Invalid weight holds dialog open on Count at 1024x768 (IT)
        set_language("it")
        theme.apply(app, dark=False)
        win_bad = MainWindow()
        win_bad.resize(1024, 768)
        win_bad.show()
        win_bad.open_path(invalid_csv)
        _wait(app, win_bad)
        bad_df = win_bad.project.tables[win_bad.selected[1]].frame(mask_excluded=True)
        dlg_bad = AnalysisDialog(win_bad, bad_df, current=(engine.METHOD, {}))
        dlg_bad.show()
        dlg_bad.controls[engine.STAGES][1].set_values(["Ingresso", "Visita", "Esito"])
        cbox = dlg_bad.controls[engine.COUNT][1]
        cbox.setCurrentIndex(cbox.findData("Peso"))
        dlg_bad.accept()
        assert dlg_bad.result is None and dlg_bad.isVisible() and dlg_bad.error_field == engine.COUNT
        shot_bad = out_dir / "alluvial_dialog_invalid_weight_it_1024x768.png"
        _shot(dlg_bad, shot_bad, app)
        report["screenshots"].append(shot_bad.name)
        report["checks"]["invalid_count_holds_dialog"] = True
        dlg_bad.reject()
        dlg_bad.deleteLater()
        close_later(win_bad)

        # 2. Full IT workflow at 1024x768 & 1600x1000
        set_language("it")
        theme.apply(app, dark=bool(dark))
        win = MainWindow()
        win.resize(1024, 768)
        win.show()
        win.open_path(visite_csv)
        _wait(app, win)
        title = win.selected[1]

        def run_three_stage(dlg: AnalysisDialog):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            dlg.controls[engine.STAGES][1].set_values(["Ingresso", "Visita", "Esito"])
            c_ctrl = dlg.controls[engine.COUNT][1]
            c_ctrl.setCurrentIndex(c_ctrl.findData("Peso"))
            if not dark:
                _shot(dlg, out_dir / "alluvial_dialog_it_1024x768.png", app)
                report["screenshots"].append("alluvial_dialog_it_1024x768.png")
            dlg.accept()
            return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run_three_stage):
            win.analyze(engine.METHOD)
        _wait(app, win)
        run_obj = win.project.runs[0]
        assert run_obj.calculation_error is None, run_obj.calculation_error

        # Select path A -> B $ -> X and screenshot at narrow 1024x768
        win.open_sheet(("graph", 0))
        app.processEvents()
        meta = getattr(win.page.canvases[0].figure, engine.ATTR_DATA)
        abx_idx = next(p["path_idx"] for p in meta["paths"] if p["labels"] == ("A", "B $", "X"))
        win.page.alluvial_select_path(abx_idx)
        app.processEvents()
        win.page.canvases[0].draw()
        narrow_shot = out_dir / ("alluvial_graph_dark_1024x768.png" if dark else "alluvial_graph_it_1024x768.png")
        _shot(win, narrow_shot, app)
        report["screenshots"].append(narrow_shot.name)

        # Show source rows in worksheet (must select ONLY U01=0 and U03=2)
        win.page.alluvial_show_rows_btn.click()
        app.processEvents()
        assert sorted({idx.row() for idx in win.sheet.selectionModel().selectedRows()}) == [0, 2]
        src_shot = out_dir / "alluvial_source_rows_selected_it.png"
        _shot(win, src_shot, app)
        report["screenshots"].append(src_shot.name)
        report["checks"]["source_rows_exact"] = [0, 2]

        # Reorder worksheet rows and re-verify source selection
        win.move_rows(0, 1, 5)
        _wait(app, win)
        win.open_sheet(("graph", 0))
        app.processEvents()
        win.page.alluvial_select_path(abx_idx)
        win.page.alluvial_show_rows_btn.click()
        app.processEvents()
        assert sorted({idx.row() for idx in win.sheet.selectionModel().selectedRows()}) == [1, 4]
        report["checks"]["source_rows_after_reorder"] = [1, 4]
        win.undo()
        _wait(app, win)

        # Cell exclusion on U01 Visita -> exits all stages + skipped row recorded
        win.show_sheet("data", title)
        cols = [str(c) for c in win.sheet.model().frame.columns]
        offset = win.sheet.model().columnCount() - len(cols)
        visita_col = offset + cols.index("Visita")
        win.sheet.select_block(0, visita_col, 0, visita_col)
        win.toggle_exclusion()
        _wait(app, win)
        assert int(win.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Total count"]) == 14
        win.undo()
        _wait(app, win)
        assert int(win.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Total count"]) == 16
        win.undo(redo=True)
        _wait(app, win)
        assert int(win.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Total count"]) == 14
        win.undo()
        _wait(app, win)
        assert int(win.project.runs[0].result.tables[engine.SETTINGS_SHEET]["Value"]["Total count"]) == 16

        # Order change + Percentage mode + dark theme screenshot at 1600x1000
        def switch_order_and_percent(dlg: AnalysisDialog):
            dlg.controls[engine.LEVEL_ORDERS][1].set_order("Ingresso", ["0", "B $", "A"])
            abox = dlg.controls[engine.AXIS_MODE][1]
            abox.setCurrentIndex(abox.findData(engine.AXIS_PERCENT))
            dlg.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(AnalysisDialog, "exec", switch_order_and_percent):
            win.open_sheet(("graph", 0))
            win.change_parameters()
        _wait(app, win)
        theme.apply(app, dark=True)
        win.resize(1600, 1000)
        win.open_sheet(("graph", 0))
        app.processEvents()
        win.page.canvases[0].draw()
        dark_shot = out_dir / "alluvial_graph_dark_percent_1600x1000.png"
        _shot(win, dark_shot, app)
        report["screenshots"].append(dark_shot.name)

        # Linked layout check + screenshot
        theme.apply(app, dark=False)
        lkey = win.project.put_layout(
            Layout(name="Alluvial report layout", columns=1, panels=[(win.project.runs[0].title, win.project.runs[0].slot)])
        )
        win.open_sheet(("layout", lkey))
        app.processEvents()
        layout_shot = out_dir / "alluvial_linked_layout_1600x1000.png"
        _shot(win, layout_shot, app)
        report["screenshots"].append(layout_shot.name)

        # Save & reopen .alab in English
        alab_path = out_dir / "alluviale_smoke.alab"
        win.project.save(alab_path)
        set_language("en")
        win2 = MainWindow()
        win2.resize(1200, 800)
        win2.show()
        win2.open_path(alab_path)
        app.processEvents()
        _wait(app, win2)
        win2.open_sheet(("graph", 0))
        app.processEvents()
        _wait(app, win2)
        assert len(win2.project.runs) == 1 and win2.project.runs[0].calculation_error is None
        win2.page.canvases[0].draw()
        en_shot = out_dir / "alluvial_graph_en_1200x800.png"
        _shot(win2, en_shot, app)
        report["screenshots"].append(en_shot.name)

        (out_dir / "smoke_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        close_later(win2)
        close_later(win)
        return "PASS"
    finally:
        set_language("en")
        theme.apply(app, dark=False)
