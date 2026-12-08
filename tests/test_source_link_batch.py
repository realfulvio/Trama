"""Headless unit and project tests for multi-worksheet linked source synchronization."""
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from openpyxl import Workbook, load_workbook
import pandas as pd

from analisi import source_link as engine
from analisi import worksheet_join, xlsx_source
from analisi.analysis_chain import ResultSource
from analisi.source_link import FILE, PROJECT, UpdateCancelled
from analisi.text_import import ImportOptions, TextImport, read_text_bytes
from analisi.xlsx_source import WORKBOOK
from trama_qt.project import Project as QtProject, SourceUpdateSpec, compute


def _sha256_and_mtime(path: Path):
    st = path.stat()
    return sha256(path.read_bytes()).hexdigest(), st.st_mtime_ns


def _make_joined_project(folder: Path, *, with_unrelated=True, with_chained_on_join=True):
    """Build the 3-sheet + Join + Regression baseline (plus optional chained regression & unrelated sheet)."""
    csv_path = folder / "misure.csv"
    csv_path.write_text(
        "ID,Dose,Segnale\nA,1,3\nB,2,5\nC,3,7\nD,4,9\n",
        encoding="utf-8",
    )

    wb_path = folder / "visite.xlsx"
    book = Workbook()
    book.active.title = "Taratura"
    book.active.append(["ID", "Fattore"])
    for row in [["A", 2], ["B", 3], ["C", 4], ["D", 5]]:
        book.active.append(row)
    controls = book.create_sheet("Controlli")
    controls.append(["ID", "Valore"])
    for row in [["Q1", 10], ["Q2", 20], ["Q3", 30]]:
        controls.append(row)
    book.save(wb_path)

    project = QtProject()
    project.path = folder / "progetto.alab"

    raw_bytes, text = read_text_bytes(csv_path)
    parsed = TextImport.parse(text, csv_path.suffix, "Automatic")
    opts_csv = ImportOptions()
    sources_csv = engine.column_sources(parsed, opts_csv, parsed.plan(opts_csv).columns)
    project.add_tables({"Misure": parsed.table(opts_csv)})
    project.attach_source("Misure", engine.LinkSpec(
        csv_path, len(raw_bytes), sha256(raw_bytes).hexdigest(), parsed.delimiter, opts_csv, sources_csv, "ID",
    ))

    wb_bytes = wb_path.read_bytes()
    wb_sha = sha256(wb_bytes).hexdigest()
    for title in ("Taratura", "Controlli"):
        opts_wb = xlsx_source.WorkbookOptions(title, 1)
        sheet = xlsx_source.read_sheet(wb_bytes, opts_wb)
        positions = list(range(sheet.width))
        sources_wb = engine.header_sources(sheet.header, positions)
        project.add_tables({title: sheet.table(positions)})
        project.attach_source(title, engine.LinkSpec(
            wb_path, len(wb_bytes), wb_sha, "", opts_wb, sources_wb, "ID", kind=WORKBOOK,
        ))

    if with_unrelated:
        project.add_tables({"Appunti": pd.DataFrame({
            "X": pd.Series([1.0, 2.0, 3.0], dtype="Float64"),
            "Y": pd.Series([10.0, 20.0, 30.0], dtype="Float64"),
        })})
        unrelated = project.candidate("Appunti", "Linear regression", {"X": "X", "Y": "Y"})
        project.add_result(unrelated, compute(unrelated, project.input_frame(unrelated)))
    else:
        unrelated = None

    # Local project edits matching the verification fixture.
    project.edit_cell("Misure", 1, 2, "6")       # B: Segnale 5 -> 6 (kept in conflict vs 9)
    project.edit_cell("Taratura", 1, 1, "4")     # B: Fattore 3 -> 4 (file 7 wins)
    project.edit_cell("Controlli", 1, 1, "22")   # Q2: Valore 20 -> 22 (kept local)
    project.set_table_background("Misure", (1, 0, 1, 2), "#ffcc66")
    project.toggle_exclusion("Controlli", {(1, 1)})

    join_opts = {
        worksheet_join.RIGHT_SHEET: "Taratura",
        worksheet_join.LEFT_KEYS: ["ID"],
        worksheet_join.RIGHT_KEYS: ["ID"],
        worksheet_join.JOIN_TYPE: worksheet_join.LEFT,
        worksheet_join.CARDINALITY: worksheet_join.ONE_TO_ONE,
    }
    join_run = project.candidate("Misure", worksheet_join.METHOD, join_opts)
    project.add_result(join_run, compute(join_run, project.input_frame(join_run),
                                         join_data=project.join_data(join_run)))

    fit_run = project.candidate("Misure", "Linear regression", {"X": "Dose", "Y": "Segnale"})
    project.add_result(fit_run, compute(fit_run, project.input_frame(fit_run)))

    chained_run = None
    if with_chained_on_join:
        joined_frame = join_run.result.tables[worksheet_join.JOINED]
        chained_run = replace(
            project.candidate("Misure", "Linear regression", {"X": "Dose", "Y": "Fattore"}),
            source=ResultSource(analysis_id=join_run.uid, table=worksheet_join.JOINED),
        )
        project.add_result(chained_run, compute(chained_run, joined_frame))

    project.dirty = False
    project.history.changes.clear()
    project.history.position = 0
    return project, csv_path, wb_path, join_run, fit_run, chained_run, unrelated


def _write_aggiornato_sources(csv_path: Path, wb_path: Path):
    csv_path.write_text(
        "ID,Dose,Segnale\nC,3,8\nB,2,9\nA,1,3\nE,5,11\n",
        encoding="utf-8",
    )
    book = Workbook()
    book.active.title = "Taratura"
    book.active.append(["ID", "Fattore"])
    for row in [["A", 2], ["B", 7], ["C", 5], ["E", 6]]:
        book.active.append(row)
    controls = book.create_sheet("Controlli")
    controls.append(["ID", "Valore"])
    for row in [["Q3", 36], ["Q1", 10], ["Q2", 20], ["Q4", 40]]:
        controls.append(row)
    book.save(wb_path)


class BatchSourceLinkEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_main_case_single_read_atomic_apply_single_undo_and_recalc(self):
        project, csv_path, wb_path, join_run, fit_run, chained_run, unrelated = _make_joined_project(self.folder)
        _write_aggiornato_sources(csv_path, wb_path)
        csv_before = _sha256_and_mtime(csv_path)
        wb_before = _sha256_and_mtime(wb_path)

        targets = [
            engine.BatchTarget(title, project.tables[title].source_link, project.tables[title].raw,
                               frozenset(project.tables[title].excluded),
                               csv_path if title == "Misure" else wb_path)
            for title in ("Misure", "Taratura", "Controlli")
        ]

        reads = []
        original_read = engine.read_file

        def tracked_read(path, *args, **kwargs):
            reads.append((Path(path).name, kwargs.get("text", True)))
            return original_read(path, *args, **kwargs)

        with mock.patch.object(engine, "read_file", side_effect=tracked_read):
            results = engine.plan_batch(targets)

        # One read per distinct physical file; both workbook sheets share the exact same revision.
        self.assertEqual(len(reads), 2)
        self.assertEqual({r[0] for r in reads}, {"misure.csv", "visite.xlsx"})
        plan_m, plan_t, plan_c = [r.plan for r in results]
        self.assertEqual(plan_t.sha256, plan_c.sha256)
        self.assertEqual(plan_t.stamp, plan_c.stamp)

        dec_m = {plan_m.conflict_items[0].identity: PROJECT}
        dec_t = {plan_t.conflict_items[0].identity: FILE}

        affected = project.update_from_sources([
            SourceUpdateSpec("Misure", plan_m, decisions=dec_m),
            SourceUpdateSpec("Taratura", plan_t, decisions=dec_t),
            SourceUpdateSpec("Controlli", plan_c, decisions={}),
        ])
        self.assertEqual([r.uid for r in affected], [join_run.uid, fit_run.uid])
        self.assertNotIn(unrelated, affected)

        # Plan and run affected refresh once each in dependency order.
        import trama_qt.project as qt_project
        calc_uids = []
        orig_compute = qt_project.compute

        def spy_compute(run, *args, **kwargs):
            calc_uids.append(run.uid)
            return orig_compute(run, *args, **kwargs)

        with mock.patch.object(qt_project, "compute", side_effect=spy_compute):
            task = project.plan_refresh(affected)
            errors = project.apply_refresh(task, project.run_refresh(task))
            self.assertEqual(errors, [])
        self.assertEqual(len(calc_uids), 3)
        self.assertEqual(set(calc_uids), {join_run.uid, fit_run.uid, chained_run.uid})
        self.assertLess(calc_uids.index(join_run.uid), calc_uids.index(chained_run.uid))
        self.assertNotIn(unrelated.uid, calc_uids)

        joined_df = join_run.result.tables[worksheet_join.JOINED]
        self.assertEqual(list(joined_df["ID"]), ["C", "B", "A", "E"])
        self.assertEqual([int(x) for x in joined_df["Dose"]], [3, 2, 1, 5])
        self.assertEqual([int(x) for x in joined_df["Segnale"]], [8, 6, 3, 11])
        self.assertEqual([int(x) for x in joined_df["Fattore"]], [5, 7, 2, 6])

        slope = float(fit_run.result.tables["Regression"].loc["Slope"].iloc[0])
        intercept = float(fit_run.result.tables["Regression"].loc["Intercept"].iloc[0])
        self.assertAlmostEqual(slope, float(Fraction(68, 35)), places=12)
        self.assertAlmostEqual(intercept, float(Fraction(58, 35)), places=12)

        # Moved background follows row B (now row 1 in Misure); Controlli exclusion follows Q2=22.
        self.assertEqual(project.tables["Misure"].cell_backgrounds.get((1, "Segnale")), "#ffcc66")
        row_q2 = list(project.tables["Controlli"].raw["ID"]).index("Q2")
        self.assertIn((row_q2, 1), project.tables["Controlli"].excluded)
        self.assertEqual(int(project.tables["Controlli"].raw.loc[row_q2, "Valore"]), 22)

        # Save + reopen .alab offline.
        out = self.folder / "out.alab"
        project.save(out)
        reopened = QtProject()
        reopened.load(out)
        self.assertEqual(list(reopened.tables["Misure"].raw["ID"]), ["C", "B", "A", "E"])
        self.assertEqual(list(reopened.tables["Taratura"].raw["ID"]), ["A", "B", "C", "E"])
        self.assertEqual(list(reopened.tables["Controlli"].raw["ID"]), ["Q3", "Q1", "Q2", "Q4"])

        # Source files untouched (SHA-256 and mtime).
        self.assertEqual(_sha256_and_mtime(csv_path), csv_before)
        self.assertEqual(_sha256_and_mtime(wb_path), wb_before)

        # Single Undo restores all 3 worksheets.
        self.assertEqual(len(project.history.changes), 1)
        first_title, undo_affected = project.undo()
        self.assertEqual(first_title, "Misure")
        self.assertEqual(project.undo_changed_titles, ("Misure", "Taratura", "Controlli"))
        self.assertEqual({r.uid for r in undo_affected}, {join_run.uid, fit_run.uid})
        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["A", "B", "C", "D"])
        self.assertEqual(list(project.tables["Taratura"].raw["ID"]), ["A", "B", "C", "D"])
        self.assertEqual(list(project.tables["Controlli"].raw["ID"]), ["Q1", "Q2", "Q3"])

        # Single Redo restores all 3 cleanly.
        _, redo_affected = project.undo(redo=True)
        self.assertEqual({r.uid for r in redo_affected}, {join_run.uid, fit_run.uid})
        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["C", "B", "A", "E"])
        self.assertEqual(list(project.tables["Controlli"].raw["ID"]), ["Q3", "Q1", "Q2", "Q4"])

        # Idempotent re-apply against unchanged sources does nothing.
        results2 = engine.plan_batch([
            engine.BatchTarget(title, project.tables[title].source_link, project.tables[title].raw,
                               frozenset(project.tables[title].excluded),
                               csv_path if title == "Misure" else wb_path)
            for title in ("Misure", "Taratura", "Controlli")
        ])
        res = project.update_from_sources([
            SourceUpdateSpec(r.title, r.plan, decisions={})
            for r in results2
        ])
        self.assertIsNone(res)
        self.assertEqual(len(project.history.changes), 1)

    def test_formula_failure_aborts_whole_batch_atomically(self):
        project, csv_path, wb_path, _, _, _, _ = _make_joined_project(self.folder)
        project.set_formula("Taratura", "LogF", "log(Fattore)")
        project.history.changes.clear()
        project.history.position = 0
        project.dirty = False

        _write_aggiornato_sources(csv_path, wb_path)

        results = engine.plan_batch([
            engine.BatchTarget(title, project.tables[title].source_link, project.tables[title].raw,
                               frozenset(project.tables[title].excluded),
                               csv_path if title == "Misure" else wb_path)
            for title in ("Misure", "Taratura")
        ])
        plan_m, plan_t = results[0].plan, results[1].plan
        from analisi.data import Dataset
        orig_frame = Dataset.frame

        def fail_on_taratura(ds, *args, **kwargs):
            if ds.formulas and "LogF" in ds.formulas:
                raise ValueError("Invalid formula evaluation on incoming values")
            return orig_frame(ds, *args, **kwargs)

        with mock.patch.object(Dataset, "frame", fail_on_taratura):
            with self.assertRaises(ValueError):
                project.update_from_sources([
                    SourceUpdateSpec("Misure", plan_m, decisions={plan_m.conflict_items[0].identity: PROJECT}),
                    SourceUpdateSpec("Taratura", plan_t, decisions={plan_t.conflict_items[0].identity: FILE}),
                ])

        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["A", "B", "C", "D"])
        self.assertEqual(list(project.tables["Taratura"].raw["ID"]), ["A", "B", "C", "D"])
        self.assertEqual(len(project.history.changes), 0)
        self.assertFalse(project.dirty)

    def test_non_estimable_downstream_recipe_uses_normal_error_and_recovers_on_undo(self):
        project, csv_path, wb_path, join_run, _, chained_run, _ = _make_joined_project(self.folder)
        # Update Misure so all remaining rows have identical Dose=2 -> chained Linear regression becomes non-estimable.
        csv_path.write_text("ID,Dose,Segnale\nA,2,3\nB,2,9\nC,2,8\nE,2,11\n", encoding="utf-8")
        _write_aggiornato_sources_wb_only = Workbook()
        _write_aggiornato_sources_wb_only.active.title = "Taratura"
        _write_aggiornato_sources_wb_only.active.append(["ID", "Fattore"])
        for row in [["A", 2], ["B", 7], ["C", 5], ["E", 6]]:
            _write_aggiornato_sources_wb_only.active.append(row)
        ws_c = _write_aggiornato_sources_wb_only.create_sheet("Controlli")
        ws_c.append(["ID", "Valore"])
        ws_c.append(["Q1", 10])
        _write_aggiornato_sources_wb_only.save(wb_path)

        results = engine.plan_batch([
            engine.BatchTarget(title, project.tables[title].source_link, project.tables[title].raw,
                               frozenset(project.tables[title].excluded),
                               csv_path if title == "Misure" else wb_path)
            for title in ("Misure", "Taratura")
        ])
        plan_m, plan_t = results[0].plan, results[1].plan
        affected = project.update_from_sources([
            SourceUpdateSpec("Misure", plan_m, decisions={plan_m.conflict_items[0].identity: FILE}),
            SourceUpdateSpec("Taratura", plan_t, decisions={plan_t.conflict_items[0].identity: FILE}),
        ])
        # Evaluating chained_run on constant X produces a normal calculation error rather than crashing.
        join_run.result = compute(join_run, project.input_frame(join_run), join_data=project.join_data(join_run))
        with self.assertRaises(ValueError):
            compute(chained_run, project.input_frame(chained_run))

        project.undo()
        join_run.result = compute(join_run, project.input_frame(join_run), join_data=project.join_data(join_run))
        restored = compute(chained_run, project.input_frame(chained_run))
        self.assertIn("Regression", restored.tables)

    def test_tsv_positional_without_header_and_relative_paths(self):
        tsv_path = self.folder / "posizioni.tsv"
        tsv_path.write_text("1\t10\n2\t20\n", encoding="utf-8")
        csv2_path = self.folder / "altro.csv"
        csv2_path.write_text("k,v\nx,1\ny,2\n", encoding="utf-8")

        raw1, text1 = read_text_bytes(tsv_path)
        p1 = TextImport.parse(text1, ".tsv", "Tab")
        opt1 = ImportOptions(header=False)
        src1 = engine.column_sources(p1, opt1, p1.plan(opt1).columns)

        raw2, text2 = read_text_bytes(csv2_path)
        p2 = TextImport.parse(text2, ".csv", "Comma")
        opt2 = ImportOptions(header=True)
        src2 = engine.column_sources(p2, opt2, p2.plan(opt2).columns)

        moved_dir = self.folder / "copia"
        moved_dir.mkdir()
        (moved_dir / "posizioni.tsv").write_text("1\t15\n3\t30\n", encoding="utf-8")
        (moved_dir / "altro.csv").write_text("k,v\nx,1\ny,5\n", encoding="utf-8")

        project = QtProject()
        project.path = moved_dir / "proj.alab"
        project.add_tables({"Posizionale": p1.table(opt1), "Altro": p2.table(opt2)})
        project.attach_source("Posizionale", engine.LinkSpec(
            tsv_path, len(raw1), sha256(raw1).hexdigest(), p1.delimiter, opt1, src1, 0,
        ))
        project.attach_source("Altro", engine.LinkSpec(
            csv2_path, len(raw2), sha256(raw2).hexdigest(), p2.delimiter, opt2, src2, "k",
        ))
        for title, rel in (("Posizionale", "posizioni.tsv"), ("Altro", "altro.csv")):
            link = project.tables[title].source_link.with_relative(self.folder)
            project.tables[title].source_link = replace(link, path=str(self.folder / "spostato" / rel))

        targets = []
        for title in ("Posizionale", "Altro"):
            ds = project.tables[title]
            found, elsewhere = engine.locate(ds.source_link, project.path)
            self.assertTrue(elsewhere)
            targets.append(engine.BatchTarget(title, ds.source_link, ds.raw, frozenset(), found,
                                              found_elsewhere=elsewhere))
        results = engine.plan_batch(targets)
        project.update_from_sources([
            SourceUpdateSpec(r.title, r.plan, decisions={}) for r in results
        ])
        self.assertEqual([int(x) for x in project.tables["Posizionale"].raw.iloc[:, 1]], [15, 30])
        self.assertEqual([int(x) for x in project.tables["Altro"].raw["v"]], [1, 5])
        self.assertEqual(Path(project.tables["Posizionale"].source_link.path), moved_dir / "posizioni.tsv")

    def test_second_file_error_mid_preview_stale_and_cancellation(self):
        csv1 = self.folder / "uno.csv"
        csv1.write_text("ID,v\nA,1\nB,2\n", encoding="utf-8")
        csv2 = self.folder / "due.csv"
        csv2.write_text("ID,v\nX,10\n", encoding="utf-8")

        raw1, t1 = read_text_bytes(csv1)
        p1 = TextImport.parse(t1, ".csv", "Comma")
        opt = ImportOptions()
        raw2, t2 = read_text_bytes(csv2)
        p2 = TextImport.parse(t2, ".csv", "Comma")

        project = QtProject()
        project.add_tables({"Uno": p1.table(opt), "Due": p2.table(opt)})
        project.attach_source("Uno", engine.LinkSpec(
            csv1, len(raw1), sha256(raw1).hexdigest(), p1.delimiter, opt,
            engine.column_sources(p1, opt, p1.plan(opt).columns), "ID",
        ))
        project.attach_source("Due", engine.LinkSpec(
            csv2, len(raw2), sha256(raw2).hexdigest(), p2.delimiter, opt,
            engine.column_sources(p2, opt, p2.plan(opt).columns), "ID",
        ))
        link1, ds1 = project.tables["Uno"].source_link, project.tables["Uno"].raw
        link2, ds2 = project.tables["Due"].source_link, project.tables["Due"].raw

        csv1.write_text("ID,v\nA,10\nB,2\n", encoding="utf-8")
        csv2.write_text("ID,v\nX,10\nX,20\n", encoding="utf-8")
        res = engine.plan_batch([
            engine.BatchTarget("Uno", link1, ds1, frozenset(), csv1),
            engine.BatchTarget("Due", link2, ds2, frozenset(), csv2),
        ])
        self.assertIsNotNone(res[0].plan)
        self.assertFalse(res[0].plan.problems)
        self.assertTrue(res[1].plan.problems)

        csv2.write_text("ID,v\nX,30\n", encoding="utf-8")
        real_read = engine.read_file

        def mutating_read(path, *args, **kwargs):
            out = real_read(path, *args, **kwargs)
            if Path(path).name == "due.csv":
                csv1.write_text("ID,v\nA,999\nB,2\n", encoding="utf-8")
            return out

        with mock.patch.object(engine, "read_file", side_effect=mutating_read):
            stale_res = engine.plan_batch([
                engine.BatchTarget("Uno", link1, ds1, frozenset(), csv1),
                engine.BatchTarget("Due", link2, ds2, frozenset(), csv2),
            ])
        self.assertTrue(stale_res[0].stale)
        self.assertFalse(stale_res[1].stale)

        calls = 0

        def counting_read(path, *args, **kwargs):
            nonlocal calls
            calls += 1
            return real_read(path, *args, **kwargs)

        with mock.patch.object(engine, "read_file", side_effect=counting_read):
            with self.assertRaises(UpdateCancelled):
                engine.plan_batch(
                    [
                        engine.BatchTarget("Uno", link1, ds1, frozenset(), csv1),
                        engine.BatchTarget("Due", link2, ds2, frozenset(), csv2),
                    ],
                    cancel=lambda: calls >= 1,
                )
        self.assertEqual(calls, 1)

    def test_batch_detects_changed_bytes_when_the_last_file_keeps_its_stamp(self):
        project, path, *_ = _make_joined_project(self.folder, with_unrelated=False, with_chained_on_join=False)
        dataset = project.tables["Misure"]
        target = engine.BatchTarget("Misure", dataset.source_link, dataset.raw, frozenset(dataset.excluded), path)
        stat = path.stat()
        changed = path.read_bytes().replace(b"C,3,7", b"C,3,8")

        def finish(done, total):
            if done == total:
                path.write_bytes(changed)
                os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))

        [result] = engine.plan_batch([target], progress=finish)

        self.assertEqual(engine.stamp_of(path), result.plan.stamp)
        self.assertTrue(result.stale)

    def test_batch_expires_only_the_link_whose_path_changes(self):
        project, _, source, *_ = _make_joined_project(self.folder, with_unrelated=False, with_chained_on_join=False)
        alias = self.folder / "alias.xlsx"
        try:
            alias.symlink_to(source)
        except OSError as error:
            self.skipTest(f"Cannot create a symbolic link: {error}")
        targets = []
        for title, path in (("Taratura", source), ("Controlli", alias)):
            dataset = project.tables[title]
            targets.append(engine.BatchTarget(title, dataset.source_link, dataset.raw, frozenset(dataset.excluded), path))

        def finish(done, total):
            if done == total:
                alias.unlink()

        direct, via_alias = engine.plan_batch(targets, progress=finish)

        self.assertFalse(direct.stale)
        self.assertTrue(via_alias.stale)


if __name__ == "__main__":
    unittest.main()
