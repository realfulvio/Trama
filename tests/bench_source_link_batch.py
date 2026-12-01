"""Benchmark: 12 linked worksheets x 50,000 rows (>= 2 sheets in one .xlsx + two-sheet Join recipe).

Run cleanly:
    QT_QPA_PLATFORM=offscreen .venv/bin/python tests/bench_source_link_batch.py
"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import tracemalloc
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from openpyxl import Workbook
import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi import source_link as engine
from analisi import worksheet_join, xlsx_source
from analisi.source_link import FILE, UpdateCancelled
from analisi.text_import import ImportOptions, TextImport, read_text_bytes
from analisi.xlsx_source import WORKBOOK
from trama_qt import theme
from trama_qt.project import Project, SourceUpdateSpec
from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog, _BatchEntry
from analisi.worksheet_history import WorksheetState


ROWS = 50_000
CSV_SHEETS = 10  # Sheets 1..10 from individual CSV files; sheets 11..12 share one .xlsx workbook.


def _write_csv(path: Path, shift: int):
    ids = [f"K{i:05d}" for i in range(ROWS)]
    vals = np.arange(ROWS, dtype=np.int64) + shift
    df = pd.DataFrame({"ID": ids, "Val": vals})
    df.to_csv(path, index=False, lineterminator="\n")


def _write_xlsx(path: Path, shift11: int, shift12: int):
    book = Workbook(write_only=True)
    for name, shift in (("S11", shift11), ("S12", shift12)):
        ws = book.create_sheet(name)
        ws.append(["ID", "Fattore"])
        for i in range(ROWS):
            ws.append([f"K{i:05d}", int(i + shift)])
    book.save(path)


def _build_project(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    project = Project()
    project.path = folder / "bench.alab"

    csv_paths = []
    for s in range(1, CSV_SHEETS + 1):
        p = folder / f"s{s:02d}.csv"
        _write_csv(p, shift=s)
        raw_bytes, text = read_text_bytes(p)
        parsed = TextImport.parse(text, ".csv", "Comma")
        opts = ImportOptions()
        sources = engine.column_sources(parsed, opts, parsed.plan(opts).columns)
        title = f"S{s:02d}"
        project.add_tables({title: parsed.table(opts)})
        project.attach_source(title, engine.LinkSpec(
            p, len(raw_bytes), sha256(raw_bytes).hexdigest(), ",", opts, sources, "ID",
        ))
        csv_paths.append(p)

    wb_path = folder / "shared.xlsx"
    _write_xlsx(wb_path, shift11=11, shift12=12)
    wb_bytes = wb_path.read_bytes()
    wb_sha = sha256(wb_bytes).hexdigest()
    for name in ("S11", "S12"):
        opts = xlsx_source.WorkbookOptions(name, 1)
        sheet = xlsx_source.read_sheet(wb_bytes, opts)
        positions = list(range(sheet.width))
        project.add_tables({name: sheet.table(positions)})
        project.attach_source(name, engine.LinkSpec(
            wb_path, len(wb_bytes), wb_sha, "", opts,
            engine.header_sources(sheet.header, positions), "ID", kind=WORKBOOK,
        ))

    # Local conflict edit on row 0 of S01 and S11 so conflict resolution is exercised too.
    project.edit_cell("S01", 0, 1, "999999")
    project.edit_cell("S11", 0, 1, "888888")

    # Two-source Join recipe reading S01 and S11.
    from trama_qt.project import compute
    join_opts = {
        worksheet_join.RIGHT_SHEET: "S11",
        worksheet_join.LEFT_KEYS: ["ID"],
        worksheet_join.RIGHT_KEYS: ["ID"],
        worksheet_join.JOIN_TYPE: worksheet_join.LEFT,
        worksheet_join.CARDINALITY: worksheet_join.ONE_TO_ONE,
    }
    join = project.candidate("S01", worksheet_join.METHOD, join_opts)
    project.add_result(join, compute(join, project.input_frame(join), join_data=project.join_data(join)))

    # Update disk files (row-wise modifications across all 12 sheets).
    for s, p in enumerate(csv_paths, start=1):
        _write_csv(p, shift=s + 100)
    _write_xlsx(wb_path, shift11=111, shift12=112)

    project.history.changes.clear()
    project.history.position = 0
    return project, csv_paths, wb_path, join


def run_benchmark():
    app = QApplication.instance() or QApplication(["bench-source-link-batch", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)

        # --- Single-sheet baseline (S01 CSV 50,000 rows + S11 XLSX 50,000 rows) ---
        project_single, csv_s, wb_s, _ = _build_project(folder / "single")
        t0 = time.perf_counter()
        ds1 = project_single.tables["S01"]
        plan_single_csv = engine.plan_update(ds1.source_link, ds1.raw, frozenset(ds1.excluded), csv_s[0])
        single_csv_read_s = time.perf_counter() - t0
        dec1 = {c.identity: FILE for c in plan_single_csv.conflict_items}
        t0 = time.perf_counter()
        aff1 = project_single.update_from_source("S01", plan_single_csv, decisions=dec1)
        task1 = project_single.plan_refresh(aff1)
        project_single.apply_refresh(task1, project_single.run_refresh(task1))
        single_csv_apply_calc_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        project_single.undo()
        single_csv_undo_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        ds11 = project_single.tables["S11"]
        plan_single_wb = engine.plan_update(ds11.source_link, ds11.raw, frozenset(ds11.excluded), wb_s)
        single_wb_read_s = time.perf_counter() - t0

        # --- 12-sheet x 50,000-row batch ---
        project, csv_paths, wb_path, join_run = _build_project(folder / "batch")
        titles = [f"S{i:02d}" for i in range(1, 13)]

        reads = []
        orig_read = engine.read_file

        def spy_read(path, *args, **kwargs):
            reads.append(Path(path).name)
            return orig_read(path, *args, **kwargs)

        calc_uids = []
        import trama_qt.project as qt_project
        orig_compute = qt_project.compute

        def spy_compute(run, *args, **kwargs):
            calc_uids.append(run.uid)
            return orig_compute(run, *args, **kwargs)

        targets = [
            engine.BatchTarget(
                t, project.tables[t].source_link, project.tables[t].raw,
                frozenset(project.tables[t].excluded),
                csv_paths[i] if i < CSV_SHEETS else wb_path,
            )
            for i, t in enumerate(titles)
        ]

        t0 = time.perf_counter()
        with mock.patch.object(engine, "read_file", side_effect=spy_read):
            results = engine.plan_batch(targets)
        batch_read_plan_s = time.perf_counter() - t0

        entries = [
            _BatchEntry(
                title=target.title,
                link=target.link,
                raw=target.raw,
                expected_state=WorksheetState.capture(project.tables[target.title]),
                frozen=False,
                target=target,
                result=result,
                decisions={c.identity: FILE for c in result.plan.conflict_items} if result.plan else {},
            )
            for target, result in zip(targets, results, strict=True)
        ]
        t0 = time.perf_counter()
        dlg = BatchUpdatePreviewDialog(None, project, entries)
        dlg.show()
        app.processEvents()
        preview_open_s = time.perf_counter() - t0
        dlg.close()
        dlg.deleteLater()
        app.processEvents()

        specs = [
            SourceUpdateSpec(e.title, e.result.plan, decisions=dict(e.decisions))
            for e in entries
        ]
        t0 = time.perf_counter()
        affected = project.update_from_sources(specs)
        batch_apply_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        with mock.patch.object(qt_project, "compute", side_effect=spy_compute):
            task = project.plan_refresh(affected)
            errors = project.apply_refresh(task, project.run_refresh(task))
        assert not errors, errors
        batch_calc_s = time.perf_counter() - t0
        apply_calcs = calc_uids.count(join_run.uid)

        t0 = time.perf_counter()
        _, undo_affected = project.undo()
        undo_state_s = time.perf_counter() - t0
        with mock.patch.object(qt_project, "compute", side_effect=spy_compute):
            task_u = project.plan_refresh(undo_affected)
            project.apply_refresh(task_u, project.run_refresh(task_u))
        undo_total_s = time.perf_counter() - t0
        undo_calcs = calc_uids.count(join_run.uid) - apply_calcs

        t0 = time.perf_counter()
        _, redo_affected = project.undo(redo=True)
        task_r = project.plan_refresh(redo_affected)
        project.apply_refresh(task_r, project.run_refresh(task_r))
        redo_total_s = time.perf_counter() - t0

        # Separate peak-memory measurement so tracemalloc does not skew timing pass.
        project_mem, csv_mem, wb_mem, _ = _build_project(folder / "mem")
        targets_mem = [
            engine.BatchTarget(
                t, project_mem.tables[t].source_link, project_mem.tables[t].raw,
                frozenset(project_mem.tables[t].excluded),
                csv_mem[i] if i < CSV_SHEETS else wb_mem,
            )
            for i, t in enumerate(titles)
        ]
        tracemalloc.start()
        results_mem = engine.plan_batch(targets_mem)
        specs_mem = [
            SourceUpdateSpec(
                r.title, r.plan,
                decisions={c.identity: FILE for c in r.plan.conflict_items} if r.plan else {},
            )
            for r in results_mem
        ]
        aff_mem = project_mem.update_from_sources(specs_mem)
        t_mem = project_mem.plan_refresh(aff_mem)
        project_mem.apply_refresh(t_mem, project_mem.run_refresh(t_mem))
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        # Measure worker cancel latency on 12-sheet batch from the moment cancel is set.
        cancel_flag = threading.Event()
        read_count_before_cancel = 0
        cancel_set_at = None

        def cancelling_read(path, *args, cancel=None, **kwargs):
            nonlocal read_count_before_cancel, cancel_set_at
            read_count_before_cancel += 1
            out = orig_read(path, *args, cancel=cancel, **kwargs)
            if read_count_before_cancel == 2:
                cancel_set_at = time.perf_counter()
                cancel_flag.set()
            return out

        cancelled = False
        with mock.patch.object(engine, "read_file", side_effect=cancelling_read):
            try:
                engine.plan_batch(targets, cancel=cancel_flag.is_set)
            except UpdateCancelled:
                cancelled = True
        cancel_latency_s = (time.perf_counter() - cancel_set_at) if cancel_set_at is not None else 0.0

        metrics = {
            "sheets": len(titles),
            "rows_per_sheet": ROWS,
            "total_rows": len(titles) * ROWS,
            "distinct_files": len(set(reads)),
            "reads_in_pass": len(reads),
            "xlsx_reads": sum(1 for r in reads if r == "shared.xlsx"),
            "downstream_join_recalcs_apply": apply_calcs,
            "downstream_join_recalcs_undo": undo_calcs,
            "single_csv_read_plan_s": round(single_csv_read_s, 3),
            "single_xlsx_read_plan_s": round(single_wb_read_s, 3),
            "single_csv_apply_calc_s": round(single_csv_apply_calc_s, 3),
            "single_csv_undo_s": round(single_csv_undo_s, 3),
            "batch_read_plan_s": round(batch_read_plan_s, 3),
            "preview_open_s": round(preview_open_s, 3),
            "batch_apply_s": round(batch_apply_s, 3),
            "batch_join_calc_s": round(batch_calc_s, 3),
            "batch_undo_state_s": round(undo_state_s, 3),
            "batch_undo_with_recalc_s": round(undo_total_s, 3),
            "batch_redo_with_recalc_s": round(redo_total_s, 3),
            "peak_memory_mib": round(peak_mem / (1024 * 1024), 2),
            "cancel_triggered": cancelled,
            "cancel_reads_before_stop": read_count_before_cancel,
            "cancel_latency_after_signal_s": round(cancel_latency_s, 4),
        }
        assert len(reads) == CSV_SHEETS + 1, reads
        assert metrics["xlsx_reads"] == 1
        assert len(calc_uids) == 2  # 1 during Apply + 1 during Undo
        assert cancelled
        print(json.dumps(metrics, indent=2))
        return metrics


if __name__ == "__main__":
    run_benchmark()
