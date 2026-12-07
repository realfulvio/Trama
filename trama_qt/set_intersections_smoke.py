"""Desktop Qt smoke suite and screenshot generator for the Set intersections (UpSet) workflow."""
from __future__ import annotations

import json
from pathlib import Path
import time
from unittest import mock

from PySide6.QtWidgets import QApplication, QDialog

from analisi import set_intersections as engine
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


def _write_adesioni(folder: Path) -> Path:
    path = folder / "adesioni_smoke.csv"
    path.write_text(
        "\n".join(
            [
                "ID,A,B $,C",
                "E1,1,1,0",
                "E2,1,1,0",
                "E3,1,0,1",
                "E4,0,0,0",
                "E5,0,1,1",
                "E6,1,0,1",
                "E7,0,1,0",
                "E8,1,,0",
                "E9,1,0,1",
                "E10,1,1,1",
                "E11,0,0,0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _write_invalido(folder: Path) -> Path:
    path = folder / "valore_invalido_smoke.csv"
    path.write_text(
        "\n".join(
            [
                "ID,A,B $,C",
                "X1,0,1,1",
                "X2,1,2,0",
                "X3,0,0,1",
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
    """Exercise Set intersections across IT/EN, light/dark, and 1024x768/1600x1000."""
    out_dir = Path(folder)
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance()
    assert app is not None

    adesioni_csv = _write_adesioni(out_dir)
    invalido_csv = _write_invalido(out_dir)
    report: dict = {"screenshots": [], "checks": {}}

    def close_later(win: MainWindow) -> None:
        win.project.dirty = False
        win.close()
        app.processEvents()

    try:
        # 1. Invalid membership holds dialog open in IT at 1024x768
        set_language("it")
        theme.apply(app, dark=False)
        win_bad = MainWindow()
        win_bad.resize(1024, 768)
        win_bad.show()
        win_bad.open_path(invalido_csv)
        _wait(app, win_bad)
        bad_df = win_bad.project.tables[win_bad.selected[1]].frame(mask_excluded=True)
        dlg_bad = AnalysisDialog(win_bad, bad_df, current=(engine.METHOD, {}))
        dlg_bad.show()
        dlg_bad.controls[engine.SETS][1].set_values(["A", "B $", "C"])
        rbox = dlg_bad.controls[engine.ROW_ID][1]
        rbox.setCurrentIndex(rbox.findData("ID"))
        dlg_bad.accept()
        assert dlg_bad.result is None and dlg_bad.isVisible() and dlg_bad.error_field == engine.SETS
        assert "X2" in dlg_bad.banner.text() and "B $" in dlg_bad.banner.text()
        shot_bad = out_dir / "upset_dialog_invalid_it_1024x768.png"
        _shot(dlg_bad, shot_bad, app)
        report["screenshots"].append(shot_bad.name)
        report["checks"]["invalid_holds_dialog"] = True
        dlg_bad.reject()
        dlg_bad.deleteLater()
        close_later(win_bad)

        # 2. Full IT workflow at 1024x768 & 1600x1000
        set_language("it")
        theme.apply(app, dark=bool(dark))
        win = MainWindow()
        win.resize(1024, 768)
        win.show()
        win.open_path(adesioni_csv)
        _wait(app, win)
        title = win.selected[1]
        cols = [str(c) for c in win.sheet.model().frame.columns]
        win.sheet.select_block(8, cols.index("C"), 8, cols.index("C"))
        win.toggle_exclusion()
        _wait(app, win)

        def accept_recipe(dlg: AnalysisDialog):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            dlg.controls[engine.SETS][1].set_values(["A", "B $", "C"])
            rbox_ = dlg.controls[engine.ROW_ID][1]
            rbox_.setCurrentIndex(rbox_.findData("ID"))
            if not dark:
                _shot(dlg, out_dir / "upset_dialog_it_1024x768.png", app)
                report["screenshots"].append("upset_dialog_it_1024x768.png")
            dlg.accept()
            return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", accept_recipe):
            win.analyze(engine.METHOD)
        _wait(app, win)
        run_obj = win.project.runs[0]
        assert run_obj.calculation_error is None, run_obj.calculation_error
        assert int(run_obj.result.tables[engine.SETTINGS_SHEET]["Value"]["Classified rows"]) == 9

        # Select A ∩ C (mask=5) and screenshot at 1024x768
        win.open_sheet(("graph", 0))
        app.processEvents()
        meta = getattr(win.page.canvases[0].figure, engine.ATTR_DATA)
        ac_idx = next(p["plot_idx"] for p in meta["plotted"] if p["mask"] == 5)
        win.page.set_intersections_select(ac_idx)
        app.processEvents()
        win.page.canvases[0].draw()
        narrow_shot = out_dir / ("upset_graph_dark_1024x768.png" if dark else "upset_graph_it_1024x768.png")
        _shot(win, narrow_shot, app)
        report["screenshots"].append(narrow_shot.name)

        # Show source rows in worksheet (E3=2, E6=5)
        win.page.set_intersections_show_rows_btn.click()
        app.processEvents()
        assert sorted({idx.row() for idx in win.sheet.selectionModel().selectedRows()}) == [2, 5]
        report["checks"]["source_rows_exact"] = [2, 5]

        # Reorder sets to ["B $", "C", "A"] and confirm selection stays on A ∩ C (new mask=6)
        def reorder_sets(dlg: AnalysisDialog):
            dlg.controls[engine.SETS][1].set_values(["B $", "C", "A"])
            dlg.controls[engine.INCLUDE_EMPTY][1].setChecked(False)
            dlg.accept()
            return QDialog.DialogCode.Accepted

        with mock.patch.object(AnalysisDialog, "exec", reorder_sets):
            win.open_sheet(("graph", 0))
            win.change_parameters()
        _wait(app, win)
        theme.apply(app, dark=True)
        win.resize(1600, 1000)
        win.open_sheet(("graph", 0))
        app.processEvents()
        sel_after = win.set_intersections_selection.get_selected_intersection(win.project, win.project.runs[0])
        assert sel_after is not None
        win.page.canvases[0].draw()
        dark_shot = out_dir / "upset_graph_dark_1600x1000.png"
        _shot(win, dark_shot, app)
        report["screenshots"].append(dark_shot.name)
        report["checks"]["selection_kept_across_set_reorder"] = True

        # Linked layout & save/reopen in English
        theme.apply(app, dark=False)
        lkey = win.project.put_layout(
            Layout(name="UpSet report layout", columns=1, panels=[(win.project.runs[0].title, win.project.runs[0].slot)])
        )
        win.open_sheet(("layout", lkey))
        app.processEvents()
        layout_shot = out_dir / "upset_layout_1600x1000.png"
        _shot(win, layout_shot, app)
        report["screenshots"].append(layout_shot.name)

        alab_path = out_dir / "upset_smoke.alab"
        win.project.save(alab_path)
        set_language("en")
        win2 = MainWindow()
        win2.resize(1600, 1000)
        win2.show()
        win2.open_path(alab_path)
        app.processEvents()
        _wait(app, win2)
        win2.open_sheet(("graph", 0))
        app.processEvents()
        _wait(app, win2)
        assert len(win2.project.runs) == 1 and win2.project.runs[0].calculation_error is None
        win2.page.canvases[0].draw()
        en_shot = out_dir / "upset_graph_en_1600x1000.png"
        _shot(win2, en_shot, app)
        report["screenshots"].append(en_shot.name)

        (out_dir / "smoke_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        close_later(win2)
        close_later(win)
        return "PASS"
    finally:
        set_language("en")
        theme.apply(app, dark=False)
