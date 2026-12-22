"""Oracle extractor for Ternary plot: produces engine and real Qt window JSON outputs.

This extractor never copies ``atteso.json`` and never recomputes ternary coordinates on its own:
- ``extract_engine`` reads directly from ``analisi.ternary_plot.ternary_plot`` results (tables + spatial index).
- ``extract_window`` drives the real Classic Qt MainWindow under isolated ``HOME``/``MPLCONFIGDIR``,
  reads ``x, y`` from rendered Matplotlib artists via inverse axes transform, ``parts`` from the real
  Coordinates table view, ``scarti`` from the Skipped table view, and ``centro`` from the interactive
  overlap selector after clicking the center of the triangle.
"""
from __future__ import annotations

import argparse
import json
from math import sqrt
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi import ternary_plot as engine


_REASON_TO_CODE = {
    "missing": "missing",
    "missing value": "missing",
    "valore mancante": "missing",
    "negative": "negative",
    "negative value": "negative",
    "valore negativo": "negative",
    "zero": "zero",
    "zero sum": "zero",
    "somma nulla": "zero",
    "excluded": "excluded",
    "excluded cell": "excluded",
    "cella esclusa": "excluded",
    "non_finite": "non_finite",
    "non-finite value": "non_finite",
    "valore non finito": "non_finite",
}


def _load_csv_frame(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def _engine_case(frame: pd.DataFrame, *, rotate: bool = False) -> dict:
    cols = ("B", "C", "A") if rotate else ("A", "B", "C")
    options = {
        engine.LEFT_A: cols[0],
        engine.RIGHT_B: cols[1],
        engine.TOP_C: cols[2],
        engine.ROW_ID: "ID",
        engine.GROUP: "Zona",
        engine.SCALE: engine.SCALE_PERCENT,
        engine.GRID_STEP: 20,
        engine.SHOW_IDS: False,
    }
    res = engine.ternary_plot(frame, options)
    coords = res.tables[engine.COORDINATES_SHEET]
    skipped = res.tables[engine.SKIPPED_SHEET]
    meta = getattr(res.figure, engine.ATTR_DATA)

    punti = [
        {
            "id": str(row["ID"]),
            "parts": [float(row["Share A"]), float(row["Share B"]), float(row["Share C"])],
            "x": float(row["x"]),
            "y": float(row["y"]),
        }
        for _, row in coords.iterrows()
    ]
    scarti = {str(row["ID"]): str(row["Code"]) for _, row in skipped.iterrows()}
    center_indices = engine.find_candidates_at_data(meta, 0.5, sqrt(3.0) / 6.0, 1e-9)
    centro = [str(meta["ids"][idx]) for idx in center_indices]
    return {"punti": punti, "scarti": scarti, "centro": centro}


def extract_engine(data_dir: Path) -> dict:
    """Run the pure ternary engine on ``componenti.csv`` (base, rotazione) and ``aggiornato.csv`` (modifica)."""
    base_df = _load_csv_frame(data_dir / "componenti.csv")
    updated_df = _load_csv_frame(data_dir / "aggiornato.csv")
    return {
        "base": _engine_case(base_df, rotate=False),
        "rotazione": _engine_case(base_df, rotate=True),
        "modifica": _engine_case(updated_df, rotate=False),
    }


def _wait_window(window, app, timeout: float = 20.0) -> None:
    end = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    if window.job is not None:
        raise TimeoutError("Timed out waiting for Classic Qt background calculation.")


def _pump(app, rounds: int = 8) -> None:
    for _ in range(rounds):
        app.processEvents()
        time.sleep(0.005)


def _read_window_case(window, app, *, verify_jump_s05: bool = False, table_title: str = "") -> dict:
    """Extract punti (x,y from rendered Matplotlib artists via inverse transform; parts from result view),
    scarti (from skipped result view), and centro (from the interactive overlap selector)."""
    from matplotlib.backend_bases import MouseEvent
    from matplotlib.collections import PathCollection

    # 1. Read Coordinates and Skipped tables directly from the real Result page views
    window.show_sheet("result", 0)
    _pump(app)
    tabs = window.result_tabs
    coords_view = None
    skipped_view = None
    for idx in range(tabs.count()):
        view = tabs.widget(idx)
        model = view.model()
        frame = getattr(model, "frame", None)
        if frame is None:
            continue
        cols = set(frame.columns)
        if {"ID", "Share A", "Share B", "Share C"}.issubset(cols):
            coords_view = view
        elif {"ID", "Reason"}.issubset(cols):
            skipped_view = view
    if coords_view is None or skipped_view is None:
        raise RuntimeError("Could not locate Coordinates / Skipped table views in Result page.")

    c_model = coords_view.model()
    c_cols = list(c_model.frame.columns)
    id_col = c_cols.index("ID")
    sa_col = c_cols.index("Share A")
    sb_col = c_cols.index("Share B")
    sc_col = c_cols.index("Share C")

    ids_and_parts = []
    for r in range(c_model.rowCount()):
        row_id = str(c_model.frame.iat[r, id_col])
        parts = [
            float(c_model.frame.iat[r, sa_col]),
            float(c_model.frame.iat[r, sb_col]),
            float(c_model.frame.iat[r, sc_col]),
        ]
        ids_and_parts.append((row_id, parts))

    s_model = skipped_view.model()
    s_cols = list(s_model.frame.columns)
    s_id_col = s_cols.index("ID")
    s_reason_col = s_cols.index("Code") if "Code" in s_cols else s_cols.index("Reason")
    scarti = {}
    for r in range(s_model.rowCount()):
        sid = str(s_model.frame.iat[r, s_id_col])
        raw_reason = str(s_model.frame.iat[r, s_reason_col]).strip().casefold()
        scarti[sid] = _REASON_TO_CODE.get(raw_reason, raw_reason)

    # 2. Switch to Graph view and read rendered (x, y) from actual PathCollection artists via inverse axes transform
    window.show_sheet("graph", 0)
    _pump(app)
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    canvas = window.page.findChild(FigureCanvasQTAgg)
    if canvas is None:
        raise RuntimeError("Could not locate FigureCanvasQTAgg in Graph page.")
    figure = canvas.figure
    ax = figure.axes[0]
    canvas.draw()
    _pump(app)

    extracted_xy: dict[int, tuple[float, float]] = {}
    for coll in ax.collections:
        if not isinstance(coll, PathCollection):
            continue
        pt_indices = getattr(coll, engine.POINT_INDICES_ATTR, None)
        if pt_indices is None:
            continue
        offsets = np.asarray(coll.get_offsets(), dtype=np.float64)
        if len(offsets) == 0:
            continue
        # Forward to real display pixels, then inverse transform back to data coordinates via axes.transData
        display_pts = ax.transData.transform(offsets)
        recovered = ax.transData.inverted().transform(display_pts)
        for pt_idx, (rx, ry) in zip(pt_indices.tolist(), recovered.tolist(), strict=True):
            extracted_xy[int(pt_idx)] = (float(rx), float(ry))

    if len(extracted_xy) != len(ids_and_parts):
        raise RuntimeError(f"Artist point count ({len(extracted_xy)}) != table row count ({len(ids_and_parts)}).")

    punti = []
    for i, (row_id, parts) in enumerate(ids_and_parts):
        rx, ry = extracted_xy[i]
        punti.append({"id": row_id, "parts": parts, "x": rx, "y": ry})

    # 3. Click the center of the triangle on the real canvas and read candidates from the selector model
    center_disp = ax.transData.transform((0.5, sqrt(3.0) / 6.0))
    ev = MouseEvent("button_press_event", canvas, float(center_disp[0]), float(center_disp[1]), button=1)
    canvas.callbacks.process("button_press_event", ev)
    _pump(app, rounds=12)

    cand_model = window.page.ternary_candidates_model
    cand_table = window.page.ternary_candidates_table
    centro = [str(cand_model.data(cand_model.index(r, 1))) for r in range(cand_model.rowCount())]

    if verify_jump_s05:
        if "S05" not in centro:
            raise RuntimeError(f"Expected S05 in center candidates, got {centro}")
        s05_row = centro.index("S05")
        cand_table.selectRow(s05_row)
        cand_table.setCurrentIndex(cand_model.index(s05_row, 0))
        _pump(app)
        window.page.ternary_go_btn.click()
        _pump(app)
        if window.selected != ("data", table_title):
            raise RuntimeError(f"Expected worksheet selection ('data', {table_title!r}), got {window.selected!r}")
        if window.sheet.currentIndex().row() != 4:
            raise RuntimeError(f"Expected jump to S05 (row index 4), got {window.sheet.currentIndex().row()}")

    return {"punti": punti, "scarti": scarti, "centro": centro}


def extract_window(data_dir: Path, *, screenshot_selector: Path | None = None) -> dict:
    """Drive the real Classic Qt window end-to-end and extract base, rotazione, and modifica cases."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("MPLBACKEND", "QtAgg")

    with tempfile.TemporaryDirectory(prefix="trama-ternary-extract-") as tmpdir:
        env_patch = {
            "HOME": tmpdir,
            "APPDATA": tmpdir,
            "XDG_CONFIG_HOME": tmpdir,
            "MPLCONFIGDIR": str(Path(tmpdir) / "mpl"),
        }
        with patch.dict(os.environ, env_patch):
            from PySide6.QtWidgets import QApplication
            from analisi.data import Dataset
            from analisi.i18n import set_language
            from trama_qt import theme
            from trama_qt.analysis_dialog import AnalysisDialog
            from trama_qt.project import GRAPHING
            from trama_qt.window import MainWindow

            app = QApplication.instance() or QApplication([])
            set_language("it")
            theme.STATE["mode"] = "light"
            theme.apply(app)
            engine.clear_cache()

            window = MainWindow()
            try:
                window.project.dirty = False
                window.resize(1280, 820)
                window.show()
                _pump(app)

                df = _load_csv_frame(data_dir / "componenti.csv")
                title = window.project.unique_title("Componenti")
                window.project.tables[title] = Dataset(df.copy())
                window.refresh()
                window.show_sheet("data", title)
                _pump(app)

                # Configure Ternary plot via real AnalysisDialog
                frame = window.project.tables[title].frame(mask_excluded=True)
                dlg = AnalysisDialog(window, frame, only=list(GRAPHING), current=(engine.METHOD, {}))
                try:
                    dlg.show()
                    _pump(app)
                    ed = dlg.ternary
                    ed._select_combo(ed.a_box, "A")
                    ed._select_combo(ed.b_box, "B")
                    ed._select_combo(ed.c_box, "C")
                    ed._select_combo(ed.id_box, "ID")
                    ed._select_combo(ed.group_box, "Zona")
                    ed._select_combo(ed.scale_box, engine.SCALE_PERCENT)
                    ed._select_combo(ed.step_box, 20)
                    ed.show_ids_box.setChecked(False)
                    _pump(app)
                    dlg.accept()
                    method, options = dlg.result
                finally:
                    dlg.close()

                cand = window.project.candidate(title, method, options)
                window.calculate_candidate(cand, frame, None)
                _wait_window(window, app)

                # Case 1: base (plus click center, verify S04 & S05, optional selector screenshot, jump to S05)
                base_case = _read_window_case(window, app, verify_jump_s05=False, table_title=title)
                if screenshot_selector is not None:
                    screenshot_selector.parent.mkdir(parents=True, exist_ok=True)
                    window.grab().save(str(screenshot_selector))
                # Now verify jump to S05 from selector
                base_case = _read_window_case(window, app, verify_jump_s05=True, table_title=title)

                # Case 2: rotazione (B, C, A) via real Rotate button in dialog
                run = window.project.runs[0]
                dlg_rot = AnalysisDialog(window, frame, current=(run.method, run.options))
                try:
                    dlg_rot.show()
                    _pump(app)
                    dlg_rot.ternary.rotate_btn.click()
                    _pump(app)
                    dlg_rot.accept()
                    _, rot_options = dlg_rot.result
                finally:
                    dlg_rot.close()

                cand_rot = window.project.candidate(title, engine.METHOD, rot_options, index=0)
                window.calculate_candidate(cand_rot, frame, 0)
                _wait_window(window, app)
                rot_case = _read_window_case(window, app, verify_jump_s05=False, table_title=title)

                # Return to A, B, C
                cand_back = window.project.candidate(title, engine.METHOD, options, index=0)
                window.calculate_candidate(cand_back, frame, 0)
                _wait_window(window, app)

                # Case 3: modifica — change ONLY B of S04 from 1 to 4 on the worksheet via real edit_cell
                b_col_idx = list(window.project.tables[title].raw.columns).index("B")
                affected = window.project.edit_cell(title, 3, b_col_idx, "4")
                window.refresh_runs(affected)
                _wait_window(window, app)
                mod_case = _read_window_case(window, app, verify_jump_s05=False, table_title=title)

                # Single Undo must restore BOTH S04 and S05 at the center!
                window.undo()
                _wait_window(window, app)
                after_undo = _read_window_case(window, app, verify_jump_s05=False, table_title=title)
                if after_undo["centro"] != ["S04", "S05"]:
                    raise RuntimeError(
                        f"Single Undo did not restore ['S04', 'S05'] at center; got {after_undo['centro']!r}"
                    )

                return {
                    "base": base_case,
                    "rotazione": rot_case,
                    "modifica": mod_case,
                }
            finally:
                window.project.dirty = False
                window.close()
                _pump(app)


def write_json(payload: dict, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract ternary plot oracle JSON from engine or Classic Qt window.")
    parser.add_argument("mode", choices=("engine", "window"))
    parser.add_argument("data_dir", type=Path, help="Directory containing componenti.csv and aggiornato.csv")
    parser.add_argument("output", type=Path, help="Destination JSON file")
    parser.add_argument("--selector-png", type=Path, default=None, help="Optional PNG screenshot of overlap selector")
    args = parser.parse_args(argv)

    if args.mode == "engine":
        payload = extract_engine(args.data_dir)
    else:
        payload = extract_window(args.data_dir, screenshot_selector=args.selector_png)
    write_json(payload, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
