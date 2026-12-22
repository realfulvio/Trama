"""Honest oracle extractor for Scatter plot with marginal histograms (engine + real Classic Qt window).

Reads values strictly from Trama's engine results and from the real Classic Qt window
(Matplotlib canvas artists, Qt result FrameView models, and interactive bar selection table model).
Never reads ``atteso.json`` and never recomputes bins, shares, or points.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
import time
from unittest import mock

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import marginal_scatter as ms  # noqa: E402
from analisi.data import load_tables  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from analisi.workbench import analyse  # noqa: E402
from trama_qt import theme  # noqa: E402
from trama_qt.analysis_dialog import AnalysisDialog  # noqa: E402
from trama_qt.window import MainWindow  # noqa: E402


# == engine extraction =================================================================================

def extract_engine_case(csv_path: Path, nx: int, ny: int) -> dict:
    frame = pd.read_csv(csv_path, encoding="utf-8-sig")
    result = analyse(
        ms.METHOD,
        frame,
        {ms.X: "X", ms.Y: "Y", ms.ROW_ID: "ID", ms.BINS_X: nx, ms.BINS_Y: ny},
    )
    meta = getattr(result.figure, ms.ATTR_DATA)
    pairs = result.tables[ms.PAIRS_SHEET]
    skipped = result.tables[ms.SKIPPED_SHEET]

    def read_axis(sheet_name: str, axis_key: str) -> list[dict]:
        tbl = result.tables[sheet_name]
        items = []
        for idx, row in tbl.iterrows():
            rec = ms.bar_record(meta, axis_key, int(idx))
            ids = [str(meta["valid_ids"][p]) for p in rec["pair_indices"].tolist()]
            items.append({
                "lo": float(row["Lower"]),
                "hi": float(row["Upper"]),
                "n": int(row["Count"]),
                "ids": ids,
                "quota": float(row["Share"]),
            })
        return items

    return {
        "punti": [[str(r["Row label"]), float(r["X"]), float(r["Y"])] for _, r in pairs.iterrows()],
        "scarti": [str(v) for v in skipped["Row label"].tolist()],
        "X": read_axis(ms.X_BINS_SHEET, "X"),
        "Y": read_axis(ms.Y_BINS_SHEET, "Y"),
    }


def extract_engine_all(data_dir: Path) -> dict:
    ms.clear_cache()
    set_language("en")
    return {
        "base": extract_engine_case(data_dir / "coppie.csv", 4, 3),
        "riclassifica": extract_engine_case(data_dir / "coppie.csv", 2, 2),
        "modifica": extract_engine_case(data_dir / "aggiornato.csv", 4, 3),
        "costante": extract_engine_case(data_dir / "costante.csv", 4, 3),
    }


# == Classic Qt window extraction ======================================================================

def _wait(app: QApplication, win: MainWindow, timeout: float = 30.0) -> None:
    app.processEvents()
    end = time.monotonic() + timeout
    while win.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    while win.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    if win.job is not None:
        raise TimeoutError("Background job did not finish in time")


def _accept_dialog(*, x_col: str, y_col: str, id_col: str, nx: int, ny: int):
    def _run(dlg: AnalysisDialog):
        if dlg.method != ms.METHOD:
            dlg.method = ms.METHOD
            dlg.configure_fields()
        for field, value in ((ms.X, x_col), (ms.Y, y_col), (ms.ROW_ID, id_col)):
            combo = dlg.controls[field][1]
            combo.setCurrentIndex(combo.findData(value))
        dlg.controls[ms.BINS_X][1].setValue(int(nx))
        dlg.controls[ms.BINS_Y][1].setValue(int(ny))
        dlg.accept()
        return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected

    return _run


def _read_qt_table(view) -> tuple[list[str], list[list[str]]]:
    model = view.model()
    headers = [str(model.headerData(c, Qt.Orientation.Horizontal)) for c in range(model.columnCount())]
    rows = []
    for r in range(model.rowCount()):
        rows.append([str(model.data(model.index(r, c), Qt.ItemDataRole.DisplayRole)) for c in range(model.columnCount())])
    return headers, rows


def _read_qt_raw_frame(view) -> pd.DataFrame:
    return view.model().frame


def _extract_from_window(app: QApplication, win: MainWindow, run_index: int) -> dict:
    # 1. Open result sheet and read real Qt FrameView tables (X bins, Y bins, Valid pairs, Skipped rows)
    win.open_sheet(("result", run_index))
    app.processEvents()
    tabs = win.result_tabs
    views_by_key: dict[str, object] = {}
    run = win.project.runs[run_index]
    for i, key in enumerate(run.result.tables):
        views_by_key[key] = tabs.widget(i)

    pairs_df = _read_qt_raw_frame(views_by_key[ms.PAIRS_SHEET])
    skipped_df = _read_qt_raw_frame(views_by_key[ms.SKIPPED_SHEET])
    xb_df = _read_qt_raw_frame(views_by_key[ms.X_BINS_SHEET])
    yb_df = _read_qt_raw_frame(views_by_key[ms.Y_BINS_SHEET])

    # Verify Qt display model rows exist and match raw table row count
    _, pairs_display = _read_qt_table(views_by_key[ms.PAIRS_SHEET])
    assert len(pairs_display) == len(pairs_df)

    # 2. Open graph sheet, force canvas draw, and read REAL Matplotlib artists (scatter offsets & bar patches)
    win.open_sheet(("graph", run_index))
    app.processEvents()
    canvas = win.page.canvases[0]
    canvas.draw()
    app.processEvents()

    fig = canvas.figure
    meta = getattr(fig, ms.ATTR_DATA)
    scatter_offsets = meta["scatter_artist"].get_offsets()
    assert len(scatter_offsets) == len(pairs_df)

    punti = []
    for i in range(len(pairs_df)):
        row_id = str(pairs_df["Row label"].iloc[i])
        cx = float(scatter_offsets[i, 0])
        cy = float(scatter_offsets[i, 1])
        # Verify canvas artist coordinates agree with Qt table coordinates
        assert math.isclose(cx, float(pairs_df["X"].iloc[i]), abs_tol=1e-12, rel_tol=1e-12)
        assert math.isclose(cy, float(pairs_df["Y"].iloc[i]), abs_tol=1e-12, rel_tol=1e-12)
        punti.append([row_id, cx, cy])

    scarti = [str(v) for v in skipped_df["Row label"].tolist()]

    # 3. Extract X and Y bins directly from real canvas bar patches + Qt bin table + interactive bar selection
    def extract_axis_from_canvas_and_ui(axis_key: str, patches, tbl_df: pd.DataFrame) -> list[dict]:
        assert len(patches) == len(tbl_df)
        out = []
        for j, patch in enumerate(patches):
            if axis_key == "X":
                lo = float(patch.get_x())
                hi = float(patch.get_x() + patch.get_width())
                height = float(patch.get_height())
            else:
                lo = float(patch.get_y())
                hi = float(patch.get_y() + patch.get_height())
                height = float(patch.get_width())

            # Cross-check canvas patch bounds & height against the Qt result table
            assert math.isclose(lo, float(tbl_df["Lower"].iloc[j]), abs_tol=1e-12, rel_tol=1e-12)
            assert math.isclose(hi, float(tbl_df["Upper"].iloc[j]), abs_tol=1e-12, rel_tol=1e-12)
            n_val = int(round(height))
            assert math.isclose(height, float(tbl_df["Count"].iloc[j]), abs_tol=1e-12, rel_tol=1e-12)
            assert n_val == int(tbl_df["Count"].iloc[j])

            # Select the bar in the real Qt UI and read IDs directly from the virtual row list widget
            win.page.marginal_select_bar((axis_key, j))
            app.processEvents()
            rows_model = win.page.marginal_rows_model
            ids_from_ui = [
                str(rows_model.data(rows_model.index(r, 1), Qt.ItemDataRole.DisplayRole))
                for r in range(rows_model.rowCount())
            ]
            assert len(ids_from_ui) == n_val
            hl_pts = getattr(fig, "_trama_marginal_highlight_points", None)
            assert hl_pts is not None and len(hl_pts) == n_val

            out.append({
                "lo": lo,
                "hi": hi,
                "n": n_val,
                "ids": ids_from_ui,
                "quota": float(tbl_df["Share"].iloc[j]),
            })
        win.page.marginal_select_bar(None)
        app.processEvents()
        return out

    x_out = extract_axis_from_canvas_and_ui("X", meta["x_bars"], xb_df)
    y_out = extract_axis_from_canvas_and_ui("Y", meta["y_bars"], yb_df)
    return {"punti": punti, "scarti": scarti, "X": x_out, "Y": y_out}


def extract_window_all(data_dir: Path) -> dict:
    app = QApplication.instance() or QApplication([])
    ms.clear_cache()
    set_language("en")
    theme.apply(app, dark=False)

    win = MainWindow()
    win.resize(1200, 820)
    win.show()
    app.processEvents()
    try:
        # --- Case 1: base (coppie.csv, 4 x 3) ---
        win.project.add_tables(load_tables(data_dir / "coppie.csv"))
        win.show_sheet("data", "coppie")
        win.update_actions()
        app.processEvents()

        with mock.patch.object(AnalysisDialog, "exec", _accept_dialog(x_col="X", y_col="Y", id_col="ID", nx=4, ny=3)):
            win.actions["marginal_scatter"].trigger()
        _wait(app, win)

        # Verify P08 (Y=88) and P09 (X=-50) do NOT extend limits
        fig0 = win.project.runs[0].result.figure
        meta0 = getattr(fig0, ms.ATTR_DATA)
        xlim0 = meta0["ax_scatter"].get_xlim()
        ylim0 = meta0["ax_scatter"].get_ylim()
        assert xlim0[0] > -1.0 and xlim0[1] < 5.0, f"P09 extended X limits: {xlim0}"
        assert ylim0[0] > -4.0 and ylim0[1] < 4.0, f"P08 extended Y limits: {ylim0}"

        base = _extract_from_window(app, win, 0)

        # --- Case 2: riclassifica (2 x 2 on the same sheet) ---
        win.open_sheet(("graph", 0))
        app.processEvents()
        with mock.patch.object(AnalysisDialog, "exec", _accept_dialog(x_col="X", y_col="Y", id_col="ID", nx=2, ny=2)):
            win.change_parameters()
        _wait(app, win)
        riclassifica = _extract_from_window(app, win, 0)

        # --- Case 3: modifica (back to 4 x 3, then edit X of P05 from 4 -> 8 on worksheet) ---
        win.open_sheet(("graph", 0))
        app.processEvents()
        with mock.patch.object(AnalysisDialog, "exec", _accept_dialog(x_col="X", y_col="Y", id_col="ID", nx=4, ny=3)):
            win.change_parameters()
        _wait(app, win)

        win.show_sheet("data", "coppie")
        app.processEvents()
        model = win.sheet.model()
        cols = [str(c) for c in model.frame.columns]
        x_col_idx = cols.index("X")
        p05_row = model.frame["ID"].tolist().index("P05")
        assert model.setData(model.index(p05_row, x_col_idx), "8", Qt.ItemDataRole.EditRole)
        _wait(app, win)
        modifica = _extract_from_window(app, win, 0)

        # Verify ONE single Undo restores the exact previous base case!
        win.undo()
        _wait(app, win)
        restored = _extract_from_window(app, win, 0)
        assert restored == base, "Single Undo did not restore the exact base case"

        # --- Case 4: costante (costante.csv, 4 x 3) ---
        win.project.add_tables(load_tables(data_dir / "costante.csv"))
        win.show_sheet("data", "costante")
        win.update_actions()
        app.processEvents()

        with mock.patch.object(AnalysisDialog, "exec", _accept_dialog(x_col="X", y_col="Y", id_col="ID", nx=4, ny=3)):
            win.actions["marginal_scatter"].trigger()
        _wait(app, win)
        costante = _extract_from_window(app, win, 1)

        return {
            "base": base,
            "riclassifica": riclassifica,
            "modifica": modifica,
            "costante": costante,
        }
    finally:
        win.project.dirty = False
        win.close()
        app.processEvents()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, help="Directory containing coppie.csv, aggiornato.csv, costante.csv")
    parser.add_argument("--motore", type=Path, help="Output JSON path for engine extraction")
    parser.add_argument("--finestra", type=Path, help="Output JSON path for Classic Qt window extraction")
    args = parser.parse_args()

    if args.motore is not None:
        payload = extract_engine_all(args.data_dir)
        args.motore.parent.mkdir(parents=True, exist_ok=True)
        args.motore.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
        print(f"Wrote {args.motore}")

    if args.finestra is not None:
        payload = extract_window_all(args.data_dir)
        args.finestra.parent.mkdir(parents=True, exist_ok=True)
        args.finestra.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
        print(f"Wrote {args.finestra}")


if __name__ == "__main__":
    main()
