"""Comprehensive engine, artist-extractor, and Classic Qt tests for Parallel coordinates."""
from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "QtAgg")

import numpy as np
import pandas as pd
from matplotlib.backend_bases import KeyEvent, MouseEvent
from matplotlib.collections import LineCollection, PathCollection

try:
    from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
except ImportError:  # pragma: no cover
    QApplication = None

from analisi import parallel_coordinates as pc
from analisi.data import Dataset
from analisi.i18n import active_language, set_language
from analisi.presentation import Layout, compose_layout, graph_groups
from analisi.processing import FieldError
from analisi.workbench import GRAPH_METHODS, GROUPS, analyse
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.classic_bar import MENUS, command_submenu
from trama_qt.command_search import CommandSearchDialog
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.inspector import GraphInspector
from trama_qt.parallel_coordinates import AxisOrderTable
from trama_qt.project import Project, compute
from trama_qt.window import GRAPHING, MainWindow, export_graph


def extract_parallel_coordinates_snapshot(result) -> dict:
    """Extract limits, per-row normalized coordinates, segments, and skipped rows
    from BOTH Trama report tables and the real plotted Matplotlib artists.

    Verifies 1-to-1 structural consistency between report rows and plotted
    ``LineCollection`` / ``PathCollection`` artists so geometry regressions in
    either layer fail immediately.
    """
    limits_df = result.tables[pc.LIMITS_SHEET]
    data_df = result.tables[pc.DATA_SHEET]
    skipped_df = result.tables[pc.SKIPPED_SHEET]
    axes = result.figure.axes[0]

    ordered_vars = [str(v) for v in limits_df["Variable"].tolist()]
    k = len(ordered_vars)
    var_to_idx = {name: idx for idx, name in enumerate(ordered_vars)}

    limiti = {
        str(row["Variable"]): [float(row["Minimum"]), float(row["Maximum"])]
        for _, row in limits_df.iterrows()
    }

    # Index actual plotted LineCollection segments and PathCollection isolated offsets by group gid.
    plotted_segs_by_group: dict[str, list[tuple[int, float, float]]] = {}
    plotted_iso_by_group: dict[str, list[tuple[int, float]]] = {}
    for col in axes.collections:
        gid = col.get_gid() or ""
        if isinstance(col, LineCollection) and gid.startswith("parallel:group:"):
            tok = gid[len("parallel:group:"):]
            bucket: list[tuple[int, float, float]] = []
            for seg in col.get_segments():
                assert len(seg) == 2, f"Expected 2-point segment, got {seg!r}"
                x0, y0 = float(seg[0][0]), float(seg[0][1])
                x1, y1 = float(seg[1][0]), float(seg[1][1])
                ax0 = int(round(x0))
                ax1 = int(round(x1))
                assert math.isclose(x0, float(ax0), abs_tol=1e-12), x0
                assert math.isclose(x1, float(ax1), abs_tol=1e-12), x1
                assert ax1 == ax0 + 1, f"Non-adjacent bridge drawn: {ax0}->{ax1}"
                bucket.append((ax0, y0, y1))
            plotted_segs_by_group[tok] = bucket
        elif isinstance(col, PathCollection) and gid.startswith("parallel:isolated:"):
            tok = gid[len("parallel:isolated:"):]
            offsets = col.get_offsets()
            pts = [(int(round(float(xy[0]))), float(xy[1])) for xy in offsets]
            for xy, (ax_idx, _) in zip(offsets, pts, strict=True):
                assert math.isclose(float(xy[0]), float(ax_idx), abs_tol=1e-12)
            plotted_iso_by_group[tok] = pts

    # Reconstruct plotted rows directly from metadata + report to cross-check artists.
    meta = getattr(result.figure, pc.ATTR_DATA)
    scale_mode = meta["scale_mode"]
    has_id = "ID" in data_df.columns
    has_group = "Group" in data_df.columns

    # Map each group display label to its group collection token (or "all" when ungrouped).
    if has_group:
        grp_label_to_token: dict[str, str] = {}
        for grp in graph_groups(axes):
            if grp.key.startswith("parallel:"):
                grp_label_to_token[grp.name] = grp.key[len("parallel:"):]
    else:
        grp_label_to_token = {"": "all"}

    expected_segs_by_group: dict[str, list[tuple[int, float, float]]] = {tok: [] for tok in plotted_segs_by_group}
    expected_iso_by_group: dict[str, list[tuple[int, float]]] = {tok: [] for tok in plotted_segs_by_group}

    righe = []
    for src_row, grp_df in data_df.groupby("Source row", sort=False):
        grp_sorted = grp_df.sort_values("Axis order")
        punti: list[float | None] = [None] * k
        plot_y: list[float | None] = [None] * k
        for _, rec in grp_sorted.iterrows():
            j = var_to_idx[str(rec["Variable"])]
            val = float(rec["Normalized position"])
            punti[j] = None if not math.isfinite(val) else val
            if scale_mode == "common" and "Plotted Y" in grp_sorted.columns:
                py = float(rec["Plotted Y"])
                plot_y[j] = None if not math.isfinite(py) else py
            else:
                plot_y[j] = punti[j]

        segmenti = [
            [j, j + 1]
            for j in range(k - 1)
            if punti[j] is not None and punti[j + 1] is not None
        ]
        id_val = str(grp_sorted["ID"].iloc[0]) if has_id else ""
        grp_val = str(grp_sorted["Group"].iloc[0]) if has_group else ""
        is_plotted = bool(grp_sorted["Plotted"].iloc[0])

        if is_plotted:
            tok = grp_label_to_token.get(grp_val, "all")
            for a, b in segmenti:
                assert plot_y[a] is not None and plot_y[b] is not None
                expected_segs_by_group.setdefault(tok, []).append((a, plot_y[a], plot_y[b]))
            for j in range(k):
                if plot_y[j] is not None:
                    left_ok = j > 0 and plot_y[j - 1] is not None
                    right_ok = j + 1 < k and plot_y[j + 1] is not None
                    if not left_ok and not right_ok:
                        expected_iso_by_group.setdefault(tok, []).append((j, plot_y[j]))

        row_entry = {
            "riga": int(src_row),
            "ID": id_val,
            "gruppo": grp_val,
            "punti": punti,
            "segmenti": segmenti,
        }
        righe.append(row_entry)

    # Verify artist collections match expected segments and isolated points 1-to-1!
    for tok, actual_segs in plotted_segs_by_group.items():
        exp_segs = sorted(expected_segs_by_group.get(tok, []))
        act_segs = sorted(actual_segs)
        assert len(act_segs) == len(exp_segs), (tok, len(act_segs), len(exp_segs))
        for (ea, ey0, ey1), (aa, ay0, ay1) in zip(exp_segs, act_segs, strict=True):
            assert ea == aa, (ea, aa)
            assert math.isclose(ey0, ay0, rel_tol=1e-10, abs_tol=1e-10), (ey0, ay0)
            assert math.isclose(ey1, ay1, rel_tol=1e-10, abs_tol=1e-10), (ey1, ay1)

        exp_iso = sorted(expected_iso_by_group.get(tok, []))
        act_iso = sorted(plotted_iso_by_group.get(tok, []))
        assert len(act_iso) == len(exp_iso), (tok, len(act_iso), len(exp_iso))
        for (ex, ey), (ax_i, ay_i) in zip(exp_iso, act_iso, strict=True):
            assert ex == ax_i, (ex, ax_i)
            assert math.isclose(ey, ay_i, rel_tol=1e-10, abs_tol=1e-10), (ey, ay_i)

    # Verify plotted axis tick labels match limits in minmax mode.
    if scale_mode == "minmax":
        for j, var_name in enumerate(ordered_vars):
            lo, hi = limiti[var_name]
            texts = [
                txt.get_text()
                for txt in axes.texts
                if txt.get_gid() == f"parallel:tick:{j}"
            ]
            if lo == hi:
                assert len(texts) == 1, (var_name, texts)
            else:
                assert len(texts) == 5, (var_name, texts)
                assert pc._format_tick(lo) in texts and pc._format_tick(hi) in texts, (var_name, texts, lo, hi)

    scartate = sorted(int(r) for r in skipped_df["Source row"].tolist())
    return {"limiti": limiti, "righe": righe, "scartate": scartate}


def _seven_row_dataset(*, exclude_row5: bool = True) -> Dataset:
    raw = pd.DataFrame({
        "riga": [1, 2, 3, 4, 5, 6, 7],
        "ID": ["A", "A", "B", "C", "D", "E", "F"],
        "gruppo": ["A", "B", "A", "B", "C", "C", "A"],
        "P": [10.0, 10.0, 20.0, 30.0, 500.0, np.nan, 40.0],
        "Q": [5.0, np.nan, 10.0, 7.5, 500.0, 12.0, 15.0],
        "R": [300.0, 200.0, 300.0, np.nan, 500.0, np.nan, 100.0],
        "S": [10.0, 20.0, 40.0, 25.0, 7.0, np.nan, 10.0],
    })
    excluded: set[tuple[int, int]] = set()
    if exclude_row5:
        excluded = {(4, col_idx) for col_idx in range(len(raw.columns))}
    return Dataset(raw, excluded=excluded)


def _qt_app():
    app = QApplication.instance() or QApplication(["trama-qt-parallel-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


class ParallelCoordinatesEngineTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_minmax_inversion_gaps_isolated_excluded_and_duplicate_ids(self):
        ds = _seven_row_dataset(exclude_row5=True)
        frame = ds.frame(mask_excluded=True)
        before = frame.copy(deep=True)

        opts = {
            pc.VARIABLES: ["P", "Q", "R", "S"],
            pc.INVERTED: ["R"],
            pc.ID_COLUMN: "ID",
            pc.GROUP: "gruppo",
            pc.SCALE_MODE: pc.SCALE_MINMAX,
            pc.DISPLAY_LIMIT: 2000,
        }
        result = analyse(pc.METHOD, frame, opts)
        pd.testing.assert_frame_equal(frame, before)

        snap = extract_parallel_coordinates_snapshot(result)
        self.assertEqual(snap["limiti"], {
            "P": [10.0, 40.0],
            "Q": [5.0, 15.0],
            "R": [100.0, 300.0],
            "S": [10.0, 40.0],
        })
        self.assertEqual(snap["scartate"], [5, 6])

        by_row = {row["riga"]: row for row in snap["righe"]}
        self.assertEqual(sorted(by_row.keys()), [1, 2, 3, 4, 7])
        # Duplicate visual ID "A" kept distinct across physical rows 1 and 2.
        self.assertEqual(by_row[1]["ID"], "A")
        self.assertEqual(by_row[2]["ID"], "A")
        self.assertEqual(by_row[1]["segmenti"], [[0, 1], [1, 2], [2, 3]])
        self.assertEqual(by_row[2]["segmenti"], [[2, 3]])  # Q missing -> P isolated, R->S connected
        self.assertEqual(by_row[3]["segmenti"], [[0, 1], [1, 2], [2, 3]])
        self.assertEqual(by_row[4]["segmenti"], [[0, 1]])  # R missing -> P->Q connected, S isolated
        self.assertEqual(by_row[7]["segmenti"], [[0, 1], [1, 2], [2, 3]])

        expected_punti = {
            1: [0.0, 0.0, 0.0, 0.0],
            2: [0.0, None, 0.5, 1.0 / 3.0],
            3: [1.0 / 3.0, 0.5, 0.0, 1.0],
            4: [2.0 / 3.0, 0.25, None, 0.5],
            7: [1.0, 1.0, 1.0, 0.0],
        }
        for row_num, exp_pts in expected_punti.items():
            got_pts = by_row[row_num]["punti"]
            for g, e in zip(got_pts, exp_pts, strict=True):
                if e is None:
                    self.assertIsNone(g)
                else:
                    self.assertIsNotNone(g)
                    self.assertAlmostEqual(g, e, places=12)

        # Verify isolated scatter collections contain (0, 0.0) from row 2 and (3, 0.5) from row 4.
        axes = result.figure.axes[0]
        iso_pts = sorted(
            (round(float(x), 6), round(float(y), 6))
            for col in axes.collections
            if isinstance(col, PathCollection) and (col.get_gid() or "").startswith("parallel:isolated:")
            for x, y in col.get_offsets()
        )
        self.assertEqual(iso_pts, [(0.0, 0.0), (3.0, 0.5)])

        skipped = result.tables[pc.SKIPPED_SHEET].set_index("Source row")
        self.assertEqual(int(skipped.loc[5, "Excluded cells"]), 4)
        self.assertEqual(int(skipped.loc[5, "Valid values"]), 0)
        self.assertEqual(int(skipped.loc[6, "Valid values"]), 1)

        settings = result.tables[pc.SETTINGS_SHEET]["Value"]
        self.assertEqual(int(settings["Segments drawn"]), 11)
        self.assertEqual(int(settings["Isolated points drawn"]), 2)
        self.assertEqual(settings["Display truncated"], "No")

    def test_axis_reordering_double_inversion_constant_column_and_common_scale(self):
        ds = _seven_row_dataset(exclude_row5=True)
        frame = ds.frame(mask_excluded=True)

        # Reorder to [S, R, Q, P] with R inverted.
        reordered = analyse(
            pc.METHOD,
            frame,
            {
                pc.VARIABLES: ["S", "R", "Q", "P"],
                pc.INVERTED: ["R"],
                pc.ID_COLUMN: "ID",
                pc.GROUP: "gruppo",
            },
        )
        snap_re = extract_parallel_coordinates_snapshot(reordered)
        self.assertEqual(list(snap_re["limiti"].keys()), ["S", "R", "Q", "P"])
        row2_re = next(r for r in snap_re["righe"] if r["riga"] == 2)
        # Order S(1/3), R(0.5), Q(None), P(0.0) -> segment [0, 1] only, P at axis 3 isolated.
        self.assertEqual(row2_re["segmenti"], [[0, 1]])
        self.assertAlmostEqual(row2_re["punti"][0], 1.0 / 3.0, places=12)
        self.assertIsNone(row2_re["punti"][2])

        # Double inversion of R matches non-inverted result identically.
        base_res = analyse(pc.METHOD, frame, {pc.VARIABLES: ["P", "Q", "R", "S"], pc.INVERTED: []})
        # Flip inverted flag twice via normalize_options.
        twice_opts = pc.normalize_options({pc.VARIABLES: ["P", "Q", "R", "S"], pc.INVERTED: ["R"]})
        twice_opts[pc.INVERTED] = []
        twice_res = analyse(pc.METHOD, frame, twice_opts)
        pd.testing.assert_frame_equal(
            base_res.tables[pc.DATA_SHEET],
            twice_res.tables[pc.DATA_SHEET],
        )

        # Constant column -> normalized 0.5 + single tick label.
        const_df = pd.DataFrame({
            "A": [1.0, 2.0, 3.0, 4.0],
            "Const": [5.0, 5.0, np.nan, 5.0],
        })
        const_res = analyse(pc.METHOD, const_df, {pc.VARIABLES: ["A", "Const"]})
        const_snap = extract_parallel_coordinates_snapshot(const_res)
        self.assertEqual(const_snap["limiti"]["Const"], [5.0, 5.0])
        for row in const_snap["righe"]:
            if row["punti"][1] is not None:
                self.assertAlmostEqual(row["punti"][1], 0.5, places=12)
        const_ticks = [
            txt.get_text()
            for txt in const_res.figure.axes[0].texts
            if txt.get_gid() == "parallel:tick:1"
        ]
        self.assertEqual(const_ticks, ["5"])

        # Common scale mode (original units).
        common_res = analyse(
            pc.METHOD,
            frame,
            {
                pc.VARIABLES: ["P", "Q", "R", "S"],
                pc.INVERTED: ["R"],
                pc.SCALE_MODE: pc.SCALE_COMMON,
            },
        )
        common_snap = extract_parallel_coordinates_snapshot(common_res)
        self.assertIn("Plotted Y", common_res.tables[pc.DATA_SHEET].columns)
        axes_c = common_res.figure.axes[0]
        self.assertLessEqual(axes_c.get_ylim()[0], 5.0)
        self.assertGreaterEqual(axes_c.get_ylim()[1], 300.0)
        inv_ticks = [txt.get_text() for txt in axes_c.texts if txt.get_gid() == "parallel:tick:2"]
        self.assertEqual(len(inv_ticks), 5)
        self.assertIn("5", inv_ticks)
        self.assertIn("300", inv_ticks)
        # Verify common scale annotation is shown on figure.
        subtitle = next(t.get_text() for t in axes_c.texts if t.get_gid() == "parallel:subtitle")
        self.assertIn("Common scale", subtitle)
        self.assertEqual(common_snap["scartate"], [5, 6])

    def test_validation_rejects_invalid_inputs_and_all_empty_columns(self):
        frame = pd.DataFrame({
            "A": [1.0, 2.0, 3.0],
            "B": [4.0, 5.0, 6.0],
            "Empty": [np.nan, np.nan, np.nan],
            "Text": ["x", "y", "z"],
            "Flag": [True, False, True],
            "InfCol": [1.0, np.inf, 2.0],
        })
        with self.assertRaises(FieldError) as ctx:
            pc.check_options(frame, {pc.VARIABLES: ["A"]})
        self.assertEqual(ctx.exception.field, pc.VARIABLES)

        too_many = pd.DataFrame({f"V{i}": [1.0, 2.0, 3.0] for i in range(13)})
        with self.assertRaises(FieldError):
            pc.check_options(too_many, {pc.VARIABLES: list(too_many.columns)})

        for bad_col in ("Empty", "Text", "Flag", "InfCol"):
            with self.assertRaises(FieldError, msg=bad_col):
                pc.check_options(frame, {pc.VARIABLES: ["A", bad_col]})

        for bad_limit in (0, -3, "abc", 100_001, True):
            with self.assertRaises(FieldError, msg=repr(bad_limit)):
                pc.check_options(frame, {pc.VARIABLES: ["A", "B"], pc.DISPLAY_LIMIT: bad_limit})

        too_many_groups = pd.DataFrame({
            "A": np.arange(70, dtype=float),
            "B": np.arange(70, dtype=float) * 2.0,
            "G": [f"G{i}" for i in range(70)],
        })
        with self.assertRaises(FieldError) as grp_ctx:
            pc.check_options(too_many_groups, {pc.VARIABLES: ["A", "B"], pc.GROUP: "G"})
        self.assertEqual(grp_ctx.exception.field, pc.GROUP)

        # Exclusion making all cells of one variable empty fails validation cleanly.
        ds = Dataset(pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]}), excluded={(0, 1), (1, 1)})
        with self.assertRaises(FieldError):
            pc.check_options(ds.frame(mask_excluded=True), {pc.VARIABLES: ["A", "B"]})

    def test_display_limit_truncation_group_representation_and_svg_legend_count(self):
        rng = np.random.default_rng(7)
        n = 300
        groups = (["Alpha", "Beta", "Dose $"] * 100)[:n]
        df = pd.DataFrame({
            "ID": [f"R{i:03d}" for i in range(n)],
            "Group": groups,
            "V1": rng.normal(10.0, 2.0, n),
            "V2": rng.uniform(0.0, 50.0, n),
            "V3": rng.normal(-3.0, 1.5, n),
        })
        res = analyse(
            pc.METHOD,
            df,
            {
                pc.VARIABLES: ["V1", "V2", "V3"],
                pc.ID_COLUMN: "ID",
                pc.GROUP: "Group",
                pc.DISPLAY_LIMIT: 25,
            },
        )
        data_df = res.tables[pc.DATA_SHEET]
        self.assertEqual(len(data_df), n * 3)
        plotted_rows = data_df.groupby("Source row")["Plotted"].first()
        self.assertEqual(int(plotted_rows.sum()), 25)
        plotted_groups = set(data_df[data_df["Plotted"]]["Group"].unique().tolist())
        self.assertEqual(plotted_groups, {"Alpha", "Beta", "Dose $"})

        subtitle = next(t.get_text() for t in res.figure.axes[0].texts if t.get_gid() == "parallel:subtitle")
        self.assertIn("25", subtitle)
        self.assertIn("300", subtitle)

        # Render SVG and confirm legend only contains 3 group entries, never 25 or 300.
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "parallel.svg"
            export_graph(res.figure, svg_path)
            root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
            legend_elems = [el for el in root.iter() if (el.attrib.get("id") or "").startswith("legend_")]
            self.assertEqual(len(legend_elems), 1)
            legend = res.figure.axes[0].get_legend()
            self.assertEqual([t.get_text() for t in legend.get_texts()], ["Alpha", "Beta", "Dose $"])
            line_colls = [
                el for el in root.iter()
                if (el.attrib.get("id") or "").startswith("parallel:group:")
            ]
            self.assertEqual(len(line_colls), 3)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtParallelCoordinatesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _qt_app()

    def setUp(self):
        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("en")
        theme.set_mode("light")

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data_path = Path(self.tmp.name) / "sample.csv"
        _seven_row_dataset(exclude_row5=False).raw.to_csv(self.data_path, index=False)

        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.addCleanup(self._cleanup_window)
        self.window.open_path(self.data_path)
        self.settle()
        title = next(iter(self.window.project.tables))
        self.window.show_sheet("data", title)
        self.settle()

    def _cleanup_window(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def settle(self):
        for _ in range(6):
            self.app.processEvents()

    def wait_for_idle(self):
        deadline = time.monotonic() + 15.0
        while self.window.job is not None and time.monotonic() < deadline:
            self.app.processEvents()
        self.settle()

    def test_discovery_menus_new_graph_command_search_gallery_and_languages(self):
        self.assertIn(pc.METHOD, GROUPS["Graphing"])
        self.assertIn(pc.METHOD, GRAPHING)
        self.assertIn(pc.METHOD, GRAPH_METHODS)
        insert_keys = dict(MENUS)["Insert"]
        # Sheet creation commands stay together. This graph starts the dedicated plot group.
        index = insert_keys.index("parallel_coordinates")
        self.assertEqual(insert_keys[index - 1:index + 2], ("|", "parallel_coordinates", "waterfall_plot"))
        self.assertLess(insert_keys.index("new_graph"), index)

        for lang, expected_action, search_query in (
            ("en", "Parallel coordinates…", "parallel"),
            ("it", "Coordinate parallele…", "parallele"),
        ):
            set_language(lang)
            win = self.window if lang == "en" else MainWindow()
            try:
                if win is not self.window:
                    win.open_path(self.data_path)
                    self.settle()
                    win.show_sheet("data", next(iter(win.project.tables)))
                    self.settle()

                graphs = command_submenu(win, "Insert", "qt.menu_graphs")
                insert_texts = [a.text() for a in graphs.actions()]
                self.assertEqual(insert_texts.count(expected_action), 1)

                win.actions["search"].trigger()
                search_dlg = win.search_dialog
                self.assertIsInstance(search_dlg, CommandSearchDialog)
                search_dlg.query.setText(search_query)
                self.settle()
                found_keys = [
                    search_dlg.results.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                    for i in range(search_dlg.results.topLevelItemCount())
                ]
                self.assertIn("parallel_coordinates", found_keys)
                search_dlg.close()
            finally:
                if win is not self.window:
                    for session in win.sessions:
                        session.project.dirty = False
                    win.close()
                    win.deleteLater()
                    self.settle()

        # Verify reachable from Ctrl+G (new_graph) dialog method list and runs into Gallery.
        set_language("en")

        def choose_parallel_via_new_graph():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, AnalysisDialog)
                found_item = None
                for i in range(dlg.methods.topLevelItemCount()):
                    folder = dlg.methods.topLevelItem(i)
                    for j in range(folder.childCount()):
                        child = folder.child(j)
                        if child.data(0, Qt.ItemDataRole.UserRole) == pc.METHOD:
                            found_item = child
                            break
                    if found_item is not None:
                        break
                self.assertIsNotNone(found_item)
                dlg.methods.setCurrentItem(found_item)
                self.settle()
                picker = dlg.controls[pc.VARIABLES][1]
                self.assertIsInstance(picker, AxisOrderTable)
                picker.set_axes(["P", "Q", "R", "S"], inverted=["R"])
                dlg.accept()
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, choose_parallel_via_new_graph)
        self.window.actions["new_graph"].trigger()
        self.wait_for_idle()
        self.assertEqual(len(self.window.project.runs), 1)
        self.assertEqual(self.window.project.runs[0].method, pc.METHOD)

        # Gallery shows the created Parallel coordinates card cleanly.
        self.window.open_gallery()
        self.settle()
        self.assertIsNotNone(self.window.gallery)
        model = self.window.gallery.model
        titles = [model.index(i).data(Qt.ItemDataRole.DisplayRole) for i in range(model.rowCount())]
        self.assertTrue(any("Parallel coordinates" in str(t) for t in titles), titles)
        self.window.close_gallery()
        self.settle()

    def test_dialog_keyboard_focus_f1_alt_arrows_enter_esc_fit_and_themes(self):
        for lang in ("it", "en"):
            for mode, w_size, h_size in (("light", 1024, 768), ("dark", 1600, 1000)):
                set_language(lang)
                theme.set_mode(mode)
                self.window.resize(w_size, h_size)
                self.settle()

                frame = self.window.project.tables[next(iter(self.window.project.tables))].frame(mask_excluded=True)
                dlg = AnalysisDialog(self.window, frame, only=list(GRAPHING), current=(pc.METHOD, {}))
                dlg.show()
                self.settle()
                try:
                    self.assertLessEqual(dlg.width(), w_size)
                    self.assertLessEqual(dlg.height(), h_size)
                    picker = dlg.controls[pc.VARIABLES][1]
                    self.assertIsInstance(picker, AxisOrderTable)
                    for btn in (picker.up, picker.down, picker.select_all, picker.clear_all):
                        self.assertFalse(btn.autoDefault())

                    # Alt+Down / Alt+Up reorder axes.
                    before = picker.values()
                    self.assertGreaterEqual(len(before), 4)
                    picker.table.setCurrentCell(0, 0)
                    picker.table.setFocus()
                    self.settle()
                    QTest.keyClick(picker.table, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
                    self.settle()
                    after_down = picker.values()
                    self.assertEqual(after_down[:2], [before[1], before[0]])
                    QTest.keyClick(picker.table, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
                    self.settle()
                    self.assertEqual(picker.values(), before)

                    # Tab exits the axis table rather than getting trapped across table cells.
                    picker.table.setFocus()
                    self.settle()
                    QTest.keyClick(picker.table, Qt.Key.Key_Tab)
                    self.settle()
                    self.assertIsNot(self.app.focusWidget(), picker.table)

                    # F1 triggers show_shortcuts while Esc discards dialog.
                    picker.table.setFocus()
                    self.settle()
                    with mock.patch.object(self.window, "show_shortcuts") as help_mock:
                        QTest.keyClick(picker.table, Qt.Key.Key_F1)
                        self.settle()
                        help_mock.assert_called_once()

                    QTest.keyClick(picker.table, Qt.Key.Key_Escape)
                    self.settle()
                    self.assertIsNone(dlg.result)
                finally:
                    dlg.deleteLater()

        # Verify empty/single-variable validation stays open with banner and Enter submits valid state.
        frame = self.window.project.tables[next(iter(self.window.project.tables))].frame(mask_excluded=True)
        set_language("it")
        dlg_v = AnalysisDialog(self.window, frame, only=[pc.METHOD], current=(pc.METHOD, {}))
        dlg_v.show()
        self.settle()
        try:
            picker = dlg_v.controls[pc.VARIABLES][1]
            picker.set_axes(["P"], inverted=[])
            dlg_v.accept()
            self.assertIsNone(dlg_v.result)
            self.assertTrue(dlg_v.banner.isVisible())
            self.assertEqual(dlg_v.error_field, pc.VARIABLES)

            picker.set_axes(["P", "Q", "R", "S"], inverted=["R"])
            picker.table.setFocus()
            self.settle()
            QTest.keyClick(picker.table, Qt.Key.Key_Return)
            self.settle()
            self.assertIsNotNone(dlg_v.result)
            _, opts = dlg_v.result
            self.assertEqual(opts[pc.VARIABLES], ["P", "Q", "R", "S"])
            self.assertEqual(opts[pc.INVERTED], ["R"])
        finally:
            dlg_v.deleteLater()

    def test_scaled_dpi_150_percent_fits_1024_768(self):
        script = (
            "import os, pandas as pd\n"
            "from PySide6.QtWidgets import QApplication\n"
            "from trama_qt import theme\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            "from analisi import parallel_coordinates as pc\n"
            "app = QApplication(['scale-test', '-platform', 'offscreen'])\n"
            "theme.load_fonts(); theme.apply(app)\n"
            "df = pd.DataFrame({'A': [1., 2., 3.], 'B': [4., 5., 6.], 'C': [7., 8., 9.], 'ID': ['x','y','z']})\n"
            "dlg = AnalysisDialog(None, df, only=[pc.METHOD], current=(pc.METHOD, {}))\n"
            "dlg.show(); app.processEvents()\n"
            "assert dlg.width() <= 1024 and dlg.height() <= 768, (dlg.width(), dlg.height())\n"
            "dlg.close()\n"
        )
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "MPLBACKEND": "QtAgg", "QT_SCALE_FACTOR": "1.5"}
        proc = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_interactive_highlight_inspector_edit_undo_redo_layout_exports_and_alab(self):
        w = self.window
        title = next(iter(w.project.tables))
        # Replace ID row 3 with "Dose $" to verify literal math-safe rendering, and exclude row 5 (usa=500 row).
        w.sheet.select_block(4, 0, 4, 6)
        w.toggle_exclusion()
        self.settle()
        w.project.tables[title].raw.loc[2, "ID"] = "Dose $"

        def configure_parallel():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, AnalysisDialog)
                picker = dlg.controls[pc.VARIABLES][1]
                picker.set_axes(["P", "Q", "R", "S"], inverted=["R"])
                id_combo = dlg.controls[pc.ID_COLUMN][1]
                id_combo.setCurrentIndex(id_combo.findData("ID"))
                grp_combo = dlg.controls[pc.GROUP][1]
                grp_combo.setCurrentIndex(grp_combo.findData("gruppo"))
                dlg.accept()
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, configure_parallel)
        w.actions["parallel_coordinates"].trigger()
        self.wait_for_idle()
        self.assertEqual(len(w.project.runs), 1)
        run = w.project.runs[0]

        # Switch to graph view and verify interactive selector + canvas click without recalculation.
        w.show_sheet("graph", 0)
        self.settle()
        axes = run.result.figure.axes[0]
        ylim_before = axes.get_ylim()
        limits_before = run.result.tables[pc.LIMITS_SHEET].copy()
        self.assertTrue(hasattr(w.page, "parallel_obs_combo"))
        self.assertTrue(hasattr(w.page, "parallel_detail_banner"))

        with mock.patch("analisi.workbench.parallel_coordinates", side_effect=AssertionError("Must not recalculate")) :
            # 1. Select via observation combobox (obs 2 -> source row 3, ID "Dose $").
            idx_row3 = w.page.parallel_obs_combo.findData(2)
            self.assertGreater(idx_row3, 0)
            w.page.parallel_obs_combo.setCurrentIndex(idx_row3)
            self.settle()
            self.assertEqual(axes.get_ylim(), ylim_before)
            self.assertIn("Dose $", w.page.parallel_detail_banner.text())
            self.assertIn("20", w.page.parallel_detail_banner.text())
            self.assertIsNotNone(getattr(axes, "_tramastat_parallel_hi_lc", None))

            # 2. Simulate canvas mouse click near row 2's isolated point P=(0, 0.0) in pixels!
            w.page.parallel_obs_combo.setCurrentIndex(0)
            self.settle()
            sheet_canvas = w.page.figure_view.canvas
            sheet_canvas.draw()
            self.settle()
            px, py = axes.transData.transform((0.0, 0.0))
            press_evt = MouseEvent("button_press_event", sheet_canvas, int(round(px)), int(round(py)), button=1)
            sheet_canvas.callbacks.process("button_press_event", press_evt)
            self.settle()
            selected_obs = w.page.parallel_obs_combo.currentData()
            self.assertIn(selected_obs, (0, 1))
            self.assertIn("P = 10", w.page.parallel_detail_banner.text())

            # 3. Esc clears highlight cleanly.
            key_evt = KeyEvent("key_press_event", sheet_canvas, "escape", int(round(px)), int(round(py)))
            sheet_canvas.callbacks.process("key_press_event", key_evt)
            self.settle()
            self.assertIsNone(w.page.parallel_obs_combo.currentData())
            self.assertIsNone(getattr(axes, "_tramastat_parallel_hi_lc", None))

        pd.testing.assert_frame_equal(run.result.tables[pc.LIMITS_SHEET], limits_before)

        # GraphInspector group recolor must NOT recompute the analysis result!
        res_identity = run.result
        inspector = GraphInspector(
            run, w.page.figure_view.canvas,
            confirmed=lambda: run.style or {},
            commit=lambda style: (setattr(run, "style", style), w.project.tables[title].graph_styles.__setitem__(run.slot, style)),
            closed=lambda: None,
        )
        self.assertTrue(inspector.select_group("parallel:str:A"))
        inspector.fields["color"].setText("#2b8a73")
        inspector.fields["color"].editingFinished.emit()
        self.assertTrue(inspector.apply())
        inspector.deleteLater()
        self.assertIs(run.result, res_identity)

        # Data edit on worksheet updates extrema; Undo restores old extrema; Redo reapplies.
        w.show_sheet("data", title)
        self.settle()
        w.paste_cells(0, 3, [["100"]], label="Update Pmax")
        self.wait_for_idle()
        p_lim = w.project.runs[0].result.tables[pc.LIMITS_SHEET].set_index("Variable").loc["P"]
        self.assertEqual(float(p_lim["Maximum"]), 100.0)

        w.undo()
        self.wait_for_idle()
        p_lim_undo = w.project.runs[0].result.tables[pc.LIMITS_SHEET].set_index("Variable").loc["P"]
        self.assertEqual(float(p_lim_undo["Maximum"]), 40.0)

        w.actions["redo"].trigger()
        self.wait_for_idle()
        p_lim_redo = w.project.runs[0].result.tables[pc.LIMITS_SHEET].set_index("Variable").loc["P"]
        self.assertEqual(float(p_lim_redo["Maximum"]), 100.0)
        w.undo()
        self.wait_for_idle()

        # Full-precision CSV export check.
        csv_out = Path(self.tmp.name) / "parallel_long.csv"
        w.project.runs[0].result.tables[pc.DATA_SHEET].to_csv(csv_out, index=False)
        with csv_out.open(encoding="utf-8") as f:
            csv_rows = list(csv.DictReader(f))
        r2_s = next(r for r in csv_rows if int(r["Source row"]) == 2 and r["Variable"] == "S")
        self.assertTrue(math.isclose(float(r2_s["Normalized position"]), 1.0 / 3.0, abs_tol=1e-14))

        # Export the vector graph directly (verifying compact SVG legend with 2 groups) AND test Layout export.
        graph_svg = Path(self.tmp.name) / "graph.svg"
        export_graph(w.project.runs[0].result.figure, graph_svg)
        svg_root = ET.fromstring(graph_svg.read_text(encoding="utf-8"))
        svg_legends = [el for el in svg_root.iter() if (el.attrib.get("id") or "").startswith("legend_")]
        self.assertEqual(len(svg_legends), 1)
        self.assertEqual(len(w.project.runs[0].result.figure.axes[0].get_legend().get_texts()), 2)

        layout_spec = Layout("Parallel Layout", 1, [w.project.runs[0].reference])
        layout_idx = w.project.put_layout(layout_spec)
        w.show_sheet("layout", layout_idx)
        self.settle()
        layout_fig = w.project.layout_figure(w.project.layouts[layout_idx])
        self.assertIsNotNone(layout_fig)
        for ext in ("png", "svg", "pdf"):
            out_path = Path(self.tmp.name) / f"layout.{ext}"
            export_graph(layout_fig, out_path)
            self.assertTrue(out_path.is_file() and out_path.stat().st_size > 200, ext)

        # Save .alab, reopen in IT MainWindow for localized result tabs, then Dark+EN Project & MainWindow.
        alab_path = Path(self.tmp.name) / "parallel.alab"
        w.project.save(alab_path)
        w.close_project()
        self.settle()

        set_language("it")
        win_it = MainWindow()
        try:
            win_it.open_path(alab_path)
            deadline = time.monotonic() + 15.0
            while win_it.job is not None and time.monotonic() < deadline:
                self.app.processEvents()
            self.settle()
            win_it.open_sheet(("result", 0))
            deadline = time.monotonic() + 15.0
            while win_it.job is not None and time.monotonic() < deadline:
                self.app.processEvents()
            self.settle()
            self.assertIsNotNone(win_it.result_tabs)
            tab_names = [win_it.result_tabs.tabText(i) for i in range(win_it.result_tabs.count())]
            self.assertEqual(tab_names, ["Dati coordinate parallele", "Limiti degli assi", "Righe scartate", "Impostazioni"])
        finally:
            for session in win_it.sessions:
                session.project.dirty = False
            win_it.close()
            win_it.deleteLater()
            self.settle()

        set_language("en")
        theme.set_mode("dark")
        reopened_proj = Project()
        reopened_proj.load(alab_path)
        self.assertEqual(len(reopened_proj.runs), 1)
        self.assertEqual(reopened_proj.runs[0].method, pc.METHOD)
        self.assertEqual(reopened_proj.runs[0].options[pc.VARIABLES], ["P", "Q", "R", "S"])
        self.assertEqual(reopened_proj.runs[0].options[pc.INVERTED], ["R"])

        w.open_path(alab_path)
        self.wait_for_idle()
        w.open_sheet(("graph", 0))
        self.wait_for_idle()
        self.assertTrue(hasattr(w.page, "parallel_obs_combo"))
        grp_a = graph_groups(w.project.runs[0].result.figure.axes[0])[0]
        rgba = grp_a.artists[0][0].get_colors()[0]
        self.assertAlmostEqual(float(rgba[0]), 0x2B / 255.0, places=2)

        # Verify committed docs/examples/Coordinate-parallele.alab opens cleanly too.
        example_alab = Path(__file__).resolve().parent.parent / "docs" / "examples" / "Coordinate-parallele.alab"
        if example_alab.is_file():
            w.open_path(example_alab)
            self.wait_for_idle()
            w.open_sheet(("graph", 0))
            self.wait_for_idle()
            self.assertEqual(w.project.runs[0].method, pc.METHOD)
            self.assertTrue(hasattr(w.page, "parallel_obs_combo"))


if __name__ == "__main__":
    unittest.main()
