"""Tests for AGY-01: multi-sheet and single-series simple XY linking in legacy ZIP imports."""
from io import BytesIO
import json
from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import time
import tracemalloc
import unittest
from zipfile import ZipFile

from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import pandas as pd

from analisi.presentation import graph_series
from analisi.worksheet_column_identity import COLUMN_IDS, current_ids
from analisi.xy_series import SERIES_SOURCES, XY_METHOD
from trama_qt.project import Project, compute
from test_legacy_binary_editable import _group
from test_legacy_binary_graphs import _record


def _text_object(text_id, text, *, ansi=False, hidden=False):
    flags = 0x330 if hidden else 0x130
    header = pack("<H", 2) + bytes(16) + pack("<4h2H", 100, 100, 300, 140, 0, flags)
    encoding = "cp1252" if ansi else "utf-8"
    codepage = 1252 if ansi else 65001
    props = [(1, 14 if text_id == 0 else 12), (2, 1), (10, codepage)]
    raw_text = text.encode(encoding)
    style = pack("<HHI", 1, len(props), 0) + b"".join(pack("<HI", k, v) for k, v in props)
    base = 0 if ansi else 0x1000
    body = _record(base + 0x2C, raw_text) + _record(base + 0x2D, style)
    tag = 0x802B if ansi else 0x902B
    return _group(0x8020, header, _group(tag, pack("<H", text_id) + bytes(16), body))


def _graph_binary(sheet_fens, series_specs, *, title="Prima", xlabel="Tempo", ylabel="Risposta",
                  xlim=(0.0, 10.0), ylim=(0.0, 40.0), ansi=False):
    chart = bytearray(48)
    pack_into("<4h", chart, 0, 200, 100, 1200, 700)
    pack_into("<H", chart, 32, 0)
    body = _record(0x13, chart)
    body += _record(0x14, pack("<" + "i" * (1 + len(sheet_fens)), len(sheet_fens), *sheet_fens))
    order = [key for key, *_ in series_specs]
    body += _record(0x15, pack("<" + "i" * (1 + len(order)), len(order), *order))
    links = pack("<H", len(series_specs)) + b"".join(pack("<3i", ds_fen, -1, -1) for _, ds_fen, *_ in series_specs)
    body += _record(0x16, links)

    for uid, (lo, hi), title_id in ((0, xlim, 1), (1, ylim, 2), (2, ylim, 3)):
        step = max((hi - lo) / 5.0, 1e-6)
        length = 1000
        axis = bytearray(60)
        pack_into("<2d", axis, 16, lo, hi)
        pack_into("<4H", axis, 42, length, 0, 0, title_id)
        pack_into("<H", axis, 54, uid)
        settings = bytearray(134)
        pack_into("<H3d", settings, 0, uid, lo, hi, (hi - lo) / length)
        pack_into("<2d", settings, 54, step, lo)
        body += _record(0x17, axis) + _group(0x8025, settings, b"")

    objects = []
    for key, ds_fen, marker, size, color_hex, extents in series_specs:
        raw_series = bytearray(144)
        pack_into("<8H", raw_series, 0, key, 0, ds_fen, 1, 0, 0, 0, 0)
        pack_into("<4d", raw_series, 26, *extents)
        pack_into("<4H", raw_series, 58, 10 if key == 1 else 8, marker, size, 1)
        raw_series[68:71] = bytes.fromhex(color_hex.removeprefix("#"))
        objects.append(_group(0x8020, pack("<H", 9) + bytes(28),
                              _group(0x8028, raw_series, _record(0x29, bytes(4)))))

    for uid in (0, 1):
        objects.append(_group(0x8020, pack("<H", 8) + bytes(26) + pack("<H", 0x30),
                              _record(0x2A, pack("<H", uid))))
    for tid, caption in ((0, title), (1, xlabel), (2, ylabel)):
        objects.append(_text_object(tid, caption, ansi=ansi))

    body += _group(0x8018, pack("<3I", 11, len(objects), 0), b"".join(objects))
    return b"PCFFGRA4" + _group(0x8001, bytes(12), _group(0x8012, pack("<H", 0), body))


def _write_xy_pzt(path, sheets, series_order, *, graph_title="Prima", xlabel="Tempo", ylabel="Risposta",
                  xlim=(0.0, 10.0), ylim=(0.0, 40.0), ansi=False, input_ids_override=None,
                  sheet_fens_override=None):
    with ZipFile(path, "w") as archive:
        def write_json(name, obj):
            archive.writestr(name, json.dumps(obj))

        write_json("document.json", {"sheets": {"data": [s["uid"] for s in sheets], "graphs": ["G0"]}})
        ds_by_uid = {}
        for idx, s in enumerate(sheets):
            x_uid, y_uid = s["x_uid"], s["y_uid"]
            table_uid = s["table_uid"]
            write_json(f"data/sheets/{s['uid']}/sheet.json", {
                "uid": s["uid"],
                "fenID": s["fenID"],
                "title": s["title"],
                "table": {
                    "uid": table_uid,
                    "format": "xy",
                    "xFormat": "numbers",
                    "dataFormat": "y_single",
                    "xDataSet": x_uid,
                    "dataSets": [y_uid],
                },
            })
            write_json(f"data/sets/{x_uid}.json", {"uid": x_uid, "fenID": s["x_fen"], "title": s.get("x_title", "Tempo"), "dataType": "real"})
            write_json(f"data/sets/{y_uid}.json", {"uid": y_uid, "fenID": s["y_fen"], "title": s.get("y_title", "Risposta"), "dataType": "real"})
            rows = s["rows"]
            write_json(f"data/tables/{table_uid}/content.json", {"numberOfRows": len(rows), "numberOfColumns": 2})
            csv_lines = [f"{'' if x is None else x},{'' if y is None else y}" for x, y in rows]
            archive.writestr(f"data/tables/{table_uid}/data.csv", "\n".join(csv_lines) + "\n")
            ds_by_uid[y_uid] = s["y_fen"]

        input_ids = input_ids_override if input_ids_override is not None else [item["y_uid"] for item in series_order]
        write_json("graphs/G0/sheet.json", {"uid": "G0", "fenID": 0, "title": graph_title, "inputDataSets": input_ids})

        owner_fens = sheet_fens_override if sheet_fens_override is not None else [s["fenID"] for s in sheets if any(it["y_uid"] == s["y_uid"] for it in series_order)]
        bin_specs = [
            (it["key"], ds_by_uid.get(it["y_uid"], it.get("y_fen", 99)), it["marker"], it["size"], it["color"], it["extents"])
            for it in series_order
        ]
        archive.writestr(
            "graphs/G0/data.bin",
            _graph_binary(owner_fens, bin_specs, title=graph_title, xlabel=xlabel, ylabel=ylabel,
                          xlim=xlim, ylim=ylim, ansi=ansi),
        )


def _plotted(project, title="Prima"):
    run = next((r for r in project.runs if r.method == XY_METHOD and (r.title == title or r.name == title)), None)
    assert run is not None
    res = compute(run, project.tables[run.title].frame(mask_excluded=True), xy_sources=project.xy_sources_snapshot(run))
    return run, res


def _finite_points(line):
    return [
        [int(x) if float(x).is_integer() else float(x), int(y) if float(y).is_integer() else float(y)]
        for x, y in line.get_xydata()
        if np.isfinite(x) and np.isfinite(y)
    ]


class LegacyZipMultiSheetXYTests(unittest.TestCase):
    def _two_sheet_fixture(self, path, *, ansi=True, input_ids_override=None, second_extents=(1.0, 9.0, 20.0, 37.0),
                           second_rows=None):
        s_rows = [(1, 20), (3, None), (5, 28), (8, 33), (9, 37)] if second_rows is None else second_rows
        sheets = [
            {"uid": "S0", "fenID": 0, "title": "Prima", "table_uid": "T0", "x_uid": "X0", "y_uid": "Y0",
             "x_fen": 0, "y_fen": 1, "rows": [(0, 2), (2, 6), (4, 10), (6, 14)]},
            {"uid": "S1", "fenID": 1, "title": "Seconda", "table_uid": "T1", "x_uid": "X1", "y_uid": "Y1",
             "x_fen": 2, "y_fen": 3, "rows": s_rows},
        ]
        order = [
            {"key": 1, "y_uid": "Y1", "marker": 2, "size": 4, "color": "#123456", "extents": second_extents},
            {"key": 0, "y_uid": "Y0", "marker": 1, "size": 4, "color": "#000000", "extents": (0.0, 6.0, 2.0, 14.0)},
        ]
        _write_xy_pzt(path, sheets, order, ansi=ansi, input_ids_override=input_ids_override)

    def test_single_series_simple_xy_restores_native_linked_graph(self):
        with TemporaryDirectory() as td:
            pzt = Path(td) / "single.pzt"
            sheets = [
                {"uid": "S0", "fenID": 0, "title": "Prima", "table_uid": "T0", "x_uid": "X0", "y_uid": "Y0",
                 "x_fen": 0, "y_fen": 1, "rows": [(0, 2), (2, 6), (4, 10), (6, 14)]},
                {"uid": "S1", "fenID": 1, "title": "Seconda", "table_uid": "T1", "x_uid": "X1", "y_uid": "Y1",
                 "x_fen": 2, "y_fen": 3, "rows": [(1, 20), (3, None)]},
            ]
            order = [{"key": 0, "y_uid": "Y0", "marker": 1, "size": 4, "color": "#000000", "extents": (0.0, 6.0, 2.0, 14.0)}]
            _write_xy_pzt(pzt, sheets, order, xlim=(0.0, 8.0), ylim=(0.0, 15.0), ansi=False)

            project = Project()
            project.load(pzt)
            self.assertEqual(list(project.tables), ["Prima", "Seconda"])
            self.assertEqual(len(project.runs), 1)
            run, res = _plotted(project, "Prima")
            entries = run.options[SERIES_SOURCES]
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["sheet_name"], "Prima")
            self.assertEqual(entries[0]["sheet_id"], project.tables["Prima"].uid)
            ax = res.figure.axes[0]
            self.assertEqual([_finite_points(ax.lines[0])], [[[0, 2], [2, 6], [4, 10], [6, 14]]])
            self.assertEqual(ax.lines[0].get_marker(), "s")
            self.assertEqual(ax.lines[0].get_markersize(), 4.0)
            self.assertEqual(ax.get_xlim(), (0.0, 8.0))
            self.assertEqual(ax.get_ylim(), (0.0, 15.0))
            self.assertEqual((ax.get_title(), ax.get_xlabel(), ax.get_ylabel()), ("Prima", "Tempo", "Risposta"))

    def test_multi_sheet_homonymous_series_blanks_order_and_mutations(self):
        with TemporaryDirectory() as td:
            pzt = Path(td) / "due-fogli.pzt"
            self._two_sheet_fixture(pzt, ansi=True)

            project = Project()
            project.load(pzt)
            self.assertEqual(list(project.tables), ["Prima", "Seconda"])
            self.assertFalse(any(r.method == "Imported XY graph" for r in project.runs))
            run, res = _plotted(project, "Prima")
            entries = run.options[SERIES_SOURCES]
            self.assertEqual([e["sheet_name"] for e in entries], ["Seconda", "Prima"])
            self.assertTrue(all(e["sheet_id"] == project.tables[e["sheet_name"]].uid for e in entries))
            self.assertIn(COLUMN_IDS, project.tables["Prima"].raw.attrs)
            self.assertIn(COLUMN_IDS, project.tables["Seconda"].raw.attrs)

            ax = res.figure.axes[0]
            self.assertEqual(_finite_points(ax.lines[0]), [[1, 20], [5, 28], [8, 33], [9, 37]])
            self.assertEqual(_finite_points(ax.lines[1]), [[0, 2], [2, 6], [4, 10], [6, 14]])
            self.assertEqual([line.get_marker() for line in ax.lines], ["^", "s"])
            self.assertEqual([line.get_color() for line in ax.lines], ["#123456", "#000000"])
            legends = [t.get_text() for t in ax.get_legend().get_texts()]
            self.assertEqual(len(set(legends)), 2)
            self.assertIn("Seconda", legends[0])
            self.assertIn("Prima", legends[1])

            # 1. Cell edit 20 -> 41 on Seconda updates only Seconda without creating extra analyses
            runs_before = len(project.runs)
            affected = project.edit_cell("Seconda", 0, 1, "41")
            self.assertEqual(len(project.runs), runs_before)
            self.assertEqual([r.uid for r in affected], [run.uid])
            _, res_edit = _plotted(project, "Prima")
            self.assertEqual(_finite_points(res_edit.figure.axes[0].lines[0]), [[1, 41], [5, 28], [8, 33], [9, 37]])
            self.assertEqual(_finite_points(res_edit.figure.axes[0].lines[1]), [[0, 2], [2, 6], [4, 10], [6, 14]])

            # Undo back to 20, then test exclusion of x=8 (row 3 in Seconda)
            project.undo()
            project.toggle_exclusion("Seconda", [(3, 1)])
            _, res_excl = _plotted(project, "Prima")
            self.assertEqual(_finite_points(res_excl.figure.axes[0].lines[0]), [[1, 20], [5, 28], [9, 37]])
            self.assertEqual(_finite_points(res_excl.figure.axes[0].lines[1]), [[0, 2], [2, 6], [4, 10], [6, 14]])

            # Undo exclusion, then rename sheet & column and verify points + labels update
            project.undo()
            project.rename_sheet(("data", "Seconda"), "Seconda rinominata")
            project.rename_column("Seconda rinominata", 0, "Ora")
            _, res_ren = _plotted(project, "Prima")
            self.assertEqual(_finite_points(res_ren.figure.axes[0].lines[0]), [[1, 20], [5, 28], [8, 33], [9, 37]])
            ren_legends = [t.get_text() for t in res_ren.figure.axes[0].get_legend().get_texts()]
            self.assertIn("Seconda rinominata", ren_legends[0])
            self.assertIn("Ora", ren_legends[0])

            # Save .alab, reopen, edit cell, export SVG & PDF
            alab = Path(td) / "saved.alab"
            project.save(alab)
            reopened = Project()
            reopened.load(alab)
            reopened.edit_cell("Seconda rinominata", 0, 1, "42")
            _, res_reopen = _plotted(reopened, "Prima")
            self.assertEqual(_finite_points(res_reopen.figure.axes[0].lines[0]), [[1, 42], [5, 28], [8, 33], [9, 37]])
            svg_buf = BytesIO()
            res_reopen.figure.savefig(svg_buf, format="svg")
            self.assertIn("Seconda rinominata", svg_buf.getvalue().decode("utf-8"))
            pdf_path = Path(td) / "out.pdf"
            with PdfPages(pdf_path) as pdf:
                pdf.savefig(res_reopen.figure)
            self.assertGreater(pdf_path.stat().st_size, 1000)

            # Deleting column removes/warns only that series while keeping the rest intact
            project.delete_columns("Seconda rinominata", [1])
            _, res_del = _plotted(project, "Prima")
            self.assertEqual(len(res_del.figure.axes[0].lines), 1)
            self.assertEqual(_finite_points(res_del.figure.axes[0].lines[0]), [[0, 2], [2, 6], [4, 10], [6, 14]])

    def test_second_source_with_empty_y_is_linked_and_reactive(self):
        with TemporaryDirectory() as td:
            pzt = Path(td) / "empty-second.pzt"
            self._two_sheet_fixture(
                pzt, ansi=False,
                second_rows=[(1, None), (3, None)],
                second_extents=(0.0, 0.0, 0.0, 0.0),
            )
            project = Project()
            project.load(pzt)
            run, res = _plotted(project, "Prima")
            self.assertEqual([e["sheet_name"] for e in run.options[SERIES_SOURCES]], ["Seconda", "Prima"])
            self.assertEqual(_finite_points(res.figure.axes[0].lines[0]), [])
            self.assertEqual(_finite_points(res.figure.axes[0].lines[1]), [[0, 2], [2, 6], [4, 10], [6, 14]])
            project.edit_cell("Seconda", 0, 1, "19")
            _, res2 = _plotted(project, "Prima")
            self.assertEqual(_finite_points(res2.figure.axes[0].lines[0]), [[1, 19]])

    def test_duplicate_missing_and_mismatched_coordinates_keep_saved_snapshot(self):
        with TemporaryDirectory() as td:
            dup = Path(td) / "dup.pzt"
            self._two_sheet_fixture(dup, input_ids_override=["Y1", "Y1"])
            p_dup = Project()
            p_dup.load(dup)
            self.assertFalse(any(r.method == XY_METHOD for r in p_dup.runs))

            missing = Path(td) / "missing.pzt"
            self._two_sheet_fixture(missing, input_ids_override=["Y1", "MISSING_UID"])
            p_missing = Project()
            p_missing.load(missing)
            self.assertFalse(any(r.method == XY_METHOD for r in p_missing.runs))

            mismatch = Path(td) / "mismatch.pzt"
            self._two_sheet_fixture(mismatch, second_extents=(99.0, 199.0, 299.0, 399.0))
            p_mis = Project()
            p_mis.load(mismatch)
            self.assertFalse(any(r.method == XY_METHOD for r in p_mis.runs))
            self.assertTrue(any(r.method == "Imported XY graph" and "Prima" in r.title for r in p_mis.runs))

    def test_four_series_50k_rows_reopen_and_update_benchmark(self):
        with TemporaryDirectory() as td:
            n = 50_000
            pzt = Path(td) / "big4x50k.pzt"
            xs = np.arange(n, dtype=float)
            sheets, order = [], []
            for idx in range(4):
                ys = xs * (idx + 1) + 0.5
                sheets.append({
                    "uid": f"S{idx}", "fenID": idx, "title": f"Sheet{idx + 1}",
                    "table_uid": f"T{idx}", "x_uid": f"X{idx}", "y_uid": f"Y{idx}",
                    "x_fen": idx * 2, "y_fen": idx * 2 + 1,
                    "rows": list(zip(xs.tolist(), ys.tolist())),
                })
                order.append({
                    "key": idx, "y_uid": f"Y{idx}", "marker": 1, "size": 4, "color": "#000000",
                    "extents": (0.0, float(n - 1), float(ys[0]), float(ys[-1])),
                })
            _write_xy_pzt(pzt, sheets, order, graph_title="Sheet1", xlim=(0.0, float(n)), ylim=(0.0, float(n * 4)))

            p = Project()
            p.load(pzt)
            alab = Path(td) / "big4x50k.alab"
            p.save(alab)

            tracemalloc.start()
            t0 = time.perf_counter()
            reopened = Project()
            reopened.load(alab)
            r = reopened.runs[0]
            res1 = compute(r, reopened.tables[r.title].frame(mask_excluded=True),
                           xy_sources=reopened.xy_sources_snapshot(r))
            reopen_s = time.perf_counter() - t0
            _, peak_reopen = tracemalloc.get_traced_memory()

            tracemalloc.reset_peak()
            t1 = time.perf_counter()
            aff = reopened.edit_cell("Sheet2", 0, 1, "41.5")
            res2 = compute(aff[0], reopened.tables[aff[0].title].frame(mask_excluded=True),
                           xy_sources=reopened.xy_sources_snapshot(aff[0]))
            update_s = time.perf_counter() - t1
            _, peak_update = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            self.assertEqual(len(res1.tables["Series values"]), 4 * n)
            self.assertAlmostEqual(float(res2.figure.axes[0].lines[1].get_ydata()[0]), 41.5)
            self.assertLess(reopen_s, 15.0)
            self.assertLess(update_s, 10.0)
            self.assertLess(peak_reopen, 250 * 1024 * 1024)
            self.assertLess(peak_update, 250 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
