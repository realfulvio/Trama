"""Reproducible verification adapter for Paired dot plot (motore.json + finestra.json).

Reads ONLY real Trama objects (Dataset, analyse, MainWindow, live Matplotlib canvas/artists and
linked result tables). Never reads atteso.json or oracolo.py and never rounds numeric values.

Usage:
    python tests/verify_dumbbell_plot.py --csv /path/to/dati/coppie.csv --out-dir /path/to/pack
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "QtAgg")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from analisi import dumbbell_plot as dp  # noqa: E402
from analisi.data import Dataset  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from analisi.workbench import analyse  # noqa: E402
from trama_qt.window import MainWindow  # noqa: E402


def _load_coppie_frame(csv_path: Path) -> pd.DataFrame:
    """Import CSV keeping ``id`` strictly textual and measurements float64/NaN."""
    rows = []
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for rec in reader:
            def _num(raw):
                t = (raw or "").strip()
                return float(t) if t else np.nan
            rows.append({
                "id": str(rec["id"]),
                "prima": _num(rec["prima"]),
                "dopo": _num(rec["dopo"]),
            })
    df = pd.DataFrame(rows)
    df["id"] = df["id"].astype(object)
    return df


def _payload_from_tables(pairs_df: pd.DataFrame, skipped_df: pd.DataFrame) -> dict:
    omesse = [int(v) for v in skipped_df["Source row"].tolist()]
    righe = [
        {
            "origine": int(row["Source row"]),
            "etichetta": str(row["Label"]),
            "da": float(row["First"]),
            "a": float(row["Second"]),
            "delta": float(row["Delta"]),
            "posizione": int(row["Position"]),
        }
        for _, row in pairs_df.iterrows()
    ]
    return {"omesse": omesse, "righe": righe}


def run_engine_cases(csv_path: Path) -> dict:
    """Produce motore.json from real analisi.workbench.analyse() calls, starting fresh per case."""
    results = {}

    # 1. origine: Worksheet order
    ds = Dataset(_load_coppie_frame(csv_path))
    res = analyse(dp.METHOD, ds.frame(mask_excluded=True), {
        dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id", dp.SORT_ORDER: dp.WORKSHEET_ORDER,
    })
    results["origine"] = _payload_from_tables(res.tables[dp.PAIRS_SHEET], res.tables[dp.SKIPPED_SHEET])

    # 2. delta: Difference descending
    ds = Dataset(_load_coppie_frame(csv_path))
    res = analyse(dp.METHOD, ds.frame(mask_excluded=True), {
        dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id", dp.SORT_ORDER: dp.DIFF_DESC,
    })
    results["delta"] = _payload_from_tables(res.tables[dp.PAIRS_SHEET], res.tables[dp.SKIPPED_SHEET])

    # 3. inverso: Swap measures, Difference descending
    ds = Dataset(_load_coppie_frame(csv_path))
    res = analyse(dp.METHOD, ds.frame(mask_excluded=True), {
        dp.FIRST: "dopo", dp.SECOND: "prima", dp.LABEL: "id", dp.SORT_ORDER: dp.DIFF_DESC,
    })
    results["inverso"] = _payload_from_tables(res.tables[dp.PAIRS_SHEET], res.tables[dp.SKIPPED_SHEET])

    # 4. modifica: Difference descending, row 1 dopo = 1.375, exclude row 7 prima
    ds = Dataset(_load_coppie_frame(csv_path))
    ds.raw.loc[0, "dopo"] = 1.375
    ds.excluded.add((6, list(ds.raw.columns).index("prima")))
    res = analyse(dp.METHOD, ds.frame(mask_excluded=True), {
        dp.FIRST: "prima", dp.SECOND: "dopo", dp.LABEL: "id", dp.SORT_ORDER: dp.DIFF_DESC,
    })
    results["modifica"] = _payload_from_tables(res.tables[dp.PAIRS_SHEET], res.tables[dp.SKIPPED_SHEET])

    return results


def _wait(app: QApplication, window: MainWindow, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    if window.job is not None:
        raise TimeoutError("Trama calculation did not finish in time")


def _extract_window_case(app: QApplication, csv_path: Path, *, first: str, second: str, sort_order: str,
                         edit_and_exclude: bool = False, verify_tie_and_jump: bool = False) -> dict:
    """Run one fresh MainWindow session, draw live canvas, extract coordinates via axes transform."""
    window = MainWindow()
    try:
        window.project.dirty = False
        window.resize(1280, 820)
        window.show()
        app.processEvents()

        # Import dataset into the real MainWindow project keeping id textual.
        df = _load_coppie_frame(csv_path)
        title = window.project.unique_title("coppie")
        ds = Dataset(df)
        window.project.tables[title] = ds
        window.refresh()
        window.show_sheet("data", title)
        app.processEvents()

        if edit_and_exclude:
            def _modify(table_ds):
                table_ds.raw = table_ds.raw.copy()
                table_ds.raw.loc[0, "dopo"] = 1.375
                table_ds.excluded.add((6, list(table_ds.raw.columns).index("prima")))
            window.project.edit(title, "Modify and exclude", _modify)
            app.processEvents()

        options = {
            dp.FIRST: first,
            dp.SECOND: second,
            dp.LABEL: "id",
            dp.SORT_ORDER: sort_order,
            dp.SHOW_DELTA: True,
        }
        candidate = window.project.candidate(title, dp.METHOD, options)
        frame = window.project.tables[title].frame(mask_excluded=True)
        window.calculate_candidate(candidate, frame, None)
        _wait(app, window)

        run_idx = len(window.project.runs) - 1
        run = window.project.runs[run_idx]
        window.show_sheet("graph", run_idx)
        app.processEvents()

        canvases = getattr(window.page, "canvases", ()) or ()
        canvas = canvases[0] if canvases else None
        if canvas is None:
            raise RuntimeError("Graph canvas not attached on MainWindow page")
        canvas.draw()
        app.processEvents()

        ax = canvas.figure.axes[0]
        by_gid = {c.get_gid(): c for c in ax.collections}

        # Extract rendered coordinates via actual axes display transform, sorted top-to-bottom (-disp_y).
        def _drawn_sorted(gids):
            points = []
            for gid in gids:
                col = by_gid.get(gid)
                if col is None:
                    continue
                offsets = col.get_offsets()
                if len(offsets):
                    disp = ax.transData.transform(offsets)
                    data_back = ax.transData.inverted().transform(disp)
                    for (dx, dy), (xv, yv) in zip(disp, data_back, strict=True):
                        points.append((float(dy), float(xv), float(yv)))
            points.sort(key=lambda t: -t[0])
            return points

        first_drawn = _drawn_sorted(("dumbbell-first", "dumbbell-first-tie"))
        second_drawn = _drawn_sorted(("dumbbell-second", "dumbbell-second-tie"))

        # Verify every segment endpoint matches the rendered marker coordinates.
        segs = by_gid["dumbbell-segments"].get_segments()
        seg_records = []
        for seg in segs:
            disp_seg = ax.transData.transform(seg)
            back_seg = ax.transData.inverted().transform(disp_seg)
            seg_records.append((float(disp_seg[0][1]), float(back_seg[0][0]), float(back_seg[1][0])))
        seg_records.sort(key=lambda t: -t[0])

        pairs_df = run.result.tables[dp.PAIRS_SHEET]
        skipped_df = run.result.tables[dp.SKIPPED_SHEET]
        if not (len(first_drawn) == len(second_drawn) == len(seg_records) == len(pairs_df)):
            raise AssertionError("Mismatch between rendered markers/segments and linked Pairs table")

        for i in range(len(pairs_df)):
            da_pt = first_drawn[i][1]
            a_pt = second_drawn[i][1]
            _, seg_da, seg_a = seg_records[i]
            if not (math.isclose(da_pt, seg_da, abs_tol=1e-12) and math.isclose(a_pt, seg_a, abs_tol=1e-12)):
                raise AssertionError(f"Segment endpoints mismatch at position {i + 1}: {(seg_da, seg_a)} vs {(da_pt, a_pt)}")

        if verify_tie_and_jump:
            # Verify both concentric markers exist on row 3 (delta == 0) and jumping selects row 3 (0-based idx 2).
            ring_offs = by_gid["dumbbell-first-tie"].get_offsets()
            dot_offs = by_gid["dumbbell-second-tie"].get_offsets()
            if len(ring_offs) != 1 or len(dot_offs) != 1:
                raise AssertionError(f"Expected 1 concentric tie marker pair, got {len(ring_offs)}, {len(dot_offs)}")
            if not (math.isclose(float(ring_offs[0][0]), 5.0, abs_tol=1e-12)
                    and math.isclose(float(dot_offs[0][0]), 5.0, abs_tol=1e-12)
                    and math.isclose(float(ring_offs[0][1]), float(dot_offs[0][1]), abs_tol=1e-12)):
                raise AssertionError("Concentric tie markers are not aligned on exact value 5.0")
            # Select global index 2 (row 3 in Worksheet order) and jump to source row
            window.page.dumbbell_select(2)
            ok = window.page.dumbbell_jump()
            app.processEvents()
            if not ok or window.selected != ("data", title) or window.sheet.currentIndex().row() != 2:
                raise AssertionError("Jump from row 3 tie point did not select worksheet row 3")

        omesse = [int(v) for v in skipped_df["Source row"].tolist()]
        righe = []
        for pos_0b in range(len(pairs_df)):
            row = pairs_df.iloc[pos_0b]
            righe.append({
                "origine": int(row["Source row"]),
                "etichetta": str(row["Label"]),
                "da": float(first_drawn[pos_0b][1]),
                "a": float(second_drawn[pos_0b][1]),
                "delta": float(row["Delta"]),
                "posizione": int(row["Position"]),
            })
        return {"omesse": omesse, "righe": righe}
    finally:
        window.project.dirty = False
        window.close()
        app.processEvents()


def run_window_cases(csv_path: Path) -> dict:
    """Produce finestra.json from real MainWindow sessions with isolated preferences."""
    app = QApplication.instance() or QApplication(sys.argv[:1])
    set_language("it")
    return {
        "origine": _extract_window_case(
            app, csv_path, first="prima", second="dopo", sort_order=dp.WORKSHEET_ORDER, verify_tie_and_jump=True,
        ),
        "delta": _extract_window_case(
            app, csv_path, first="prima", second="dopo", sort_order=dp.DIFF_DESC,
        ),
        "inverso": _extract_window_case(
            app, csv_path, first="dopo", second="prima", sort_order=dp.DIFF_DESC,
        ),
        "modifica": _extract_window_case(
            app, csv_path, first="prima", second="dopo", sort_order=dp.DIFF_DESC, edit_and_exclude=True,
        ),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True, help="Path to dati/coppie.csv")
    parser.add_argument("--out-dir", type=Path, required=True, help="Directory where motore.json and finestra.json are written")
    args = parser.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="trama-dumbbell-verify-") as tmp:
        os.environ["HOME"] = tmp
        os.environ["APPDATA"] = tmp
        os.environ["MPLCONFIGDIR"] = str(Path(tmp) / "mpl")

        motore = run_engine_cases(args.csv)
        (args.out_dir / "motore.json").write_text(
            json.dumps(motore, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        finestra = run_window_cases(args.csv)
        (args.out_dir / "finestra.json").write_text(
            json.dumps(finestra, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"Wrote {args.out_dir / 'motore.json'} and {args.out_dir / 'finestra.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
