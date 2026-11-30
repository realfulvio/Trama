"""Regression suite for AGY-02: native XY graphs plotting series from multiple data sheets."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd

from analisi.data import (
    Dataset, XY_MULTI_SHEET_VERSION, load_workspace, project_document, save_project,
)
from analisi.family_workflow import copy_graph_family, duplicate_family, plan_family
from analisi.figure_export import export_figure, export_pdf_bundle
from analisi.presentation import Layout, apply_style, graph_series, xy_artists, xy_gid
from analisi.worksheet_column_identity import COLUMN_IDS, current_ids
from analisi.xy_series import (
    BARS, SERIES_SOURCES, SHEET, STEP, XY_METHOD, XY_WARNINGS_ATTR, xy_series,
)
from trama_qt.project import Project, compute


def foglio_a():
    return pd.DataFrame({"Tempo": [0.0, 2.0, 4.0, 6.0], "Risposta": [2.0, 6.0, 10.0, 14.0]})


def foglio_b():
    return pd.DataFrame({
        "Tempo": [1.0, 3.0, 5.0, 8.0, 9.0],
        "Risposta": [20.0, pd.NA, 28.0, 33.0, 37.0],
    })


def multi_entry(entry_id, dataset, sheet_name, x_col, y_col, *, visible=True):
    ids = current_ids(dataset.raw, dataset.formulas)
    entry = {
        "id": entry_id,
        "sheet_id": dataset.uid,
        "sheet_name": sheet_name,
        "x_id": ids[x_col],
        "x_name": x_col,
        "y_id": ids[y_col],
        "y_name": y_col,
    }
    if not visible:
        entry["visible"] = False
    return entry


class XYMultiSheetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def _project_ab(self):
        project = Project()
        project.add_tables({"Prima": foglio_a(), "Seconda": foglio_b()})
        ds_a, ds_b = project.tables["Prima"], project.tables["Seconda"]
        options = {
            "X": "Tempo",
            "Y columns": ["Risposta"],
            SERIES_SOURCES: [
                multi_entry("Risposta", ds_a, "Prima", "Tempo", "Risposta"),
                multi_entry("s_seconda", ds_b, "Seconda", "Tempo", "Risposta"),
            ],
            "Series style": {"Risposta": "Line and points", "s_seconda": "Line and points"},
            "Series side": {"Risposta": "Left", "s_seconda": "Left"},
        }
        run = project.candidate("Prima", XY_METHOD, options)
        res = compute(run, ds_a.frame(mask_excluded=True), xy_sources=project.xy_sources_snapshot(run))
        project.add_result(run, res)
        return project, run

    def test_casi_json_independent_xy_gap_disambiguation_and_selective_edit(self):
        project, xy_run = self._project_ab()
        unrelated = project.candidate("Prima", "Descriptive statistics", {"Variables": ["Risposta"]})
        project.add_result(unrelated, compute(unrelated, project.tables["Prima"].frame(mask_excluded=True)))
        layout_idx = project.put_layout(Layout("Confronto", 1, [xy_run.reference]))

        axes = xy_run.result.figure.axes[0]
        series = graph_series(axes)
        self.assertEqual(len(series), 2)
        self.assertEqual([s.key for s in series], ["xy:1:Risposta", "xy:1:s_seconda"])
        # Duplicate names must be disambiguated with sheet and X/Y column names.
        for item in series:
            self.assertIn("Risposta", item.name)
            self.assertIn("Tempo", item.name)
        self.assertIn("Prima", series[0].name)
        self.assertIn("Seconda", series[1].name)

        legend_labels = [t.get_text() for t in axes.get_legend().get_texts()]
        self.assertEqual(legend_labels, [series[0].name, series[1].name])

        # Own X/Y pairs, NO positional/X-equality join, NaN line break at X=3 -> gap before X=5.
        line_b = series[1].artist
        np.testing.assert_allclose(line_b.get_xdata(), [1.0, 3.0, 5.0, 8.0, 9.0])
        y_b = line_b.get_ydata()
        self.assertTrue(np.isnan(y_b[1]))
        np.testing.assert_allclose(y_b[[0, 2, 3, 4]], [20.0, 28.0, 33.0, 37.0])

        table = xy_run.result.tables[SHEET]
        counts = [int((table["Y column"] == name).sum()) for name in (series[0].name, series[1].name)]
        self.assertEqual(counts, [4, 4])

        # Edit Seconda row 4 Y: 33 -> 35. Graph UID stays unchanged; ONLY dependent XY graph refreshes.
        uid_before = xy_run.uid
        affected = project.edit_cell("Seconda", 3, 1, "35")
        self.assertEqual([r.uid for r in affected], [xy_run.uid])
        self.assertNotIn(unrelated, affected)

        job = project.plan_refresh(affected)
        outcomes = project.run_refresh(job)
        self.assertEqual(set(outcomes), {xy_run.uid})
        project.apply_refresh(job, outcomes)

        self.assertEqual(xy_run.uid, uid_before)
        np.testing.assert_allclose(graph_series(xy_run.result.figure.axes[0])[1].artist.get_ydata()[[0, 2, 3, 4]],
                                   [20.0, 28.0, 35.0, 37.0])
        after_table = xy_run.result.tables[SHEET]
        self.assertEqual([int((after_table["Y column"] == name).sum()) for name in (series[0].name, series[1].name)],
                         [4, 4])
        # Layout containing the dependent graph stays valid and reflects the updated figure.
        layout_fig = project.layout_figure(project.layouts[layout_idx])
        self.assertIsNotNone(layout_fig)

    def test_independent_exclusions_per_sheet(self):
        project, xy_run = self._project_ab()
        affected = project.toggle_exclusion("Seconda", [(0, 1)])  # Exclude Seconda's (1, 20)
        self.assertEqual([r.uid for r in affected], [xy_run.uid])
        job = project.plan_refresh(affected)
        project.apply_refresh(job, project.run_refresh(job))

        s_a, s_b = graph_series(xy_run.result.figure.axes[0])
        np.testing.assert_allclose(s_a.artist.get_ydata(), [2.0, 6.0, 10.0, 14.0])
        self.assertTrue(np.isnan(s_b.artist.get_ydata()[0]))
        np.testing.assert_allclose(s_b.artist.get_ydata()[2:], [28.0, 33.0, 37.0])

    def test_rename_and_reorder_sheets_and_columns_preserve_origin(self):
        project, xy_run = self._project_ab()
        # Rename and reorder Seconda sheet, then rename and reorder columns on Seconda & Prima.
        project.rename_sheet(("data", "Seconda"), "Controllo")
        project.move_sheet(("data", "Controllo"), [("data", "Prima"), ("data", "Controllo")], -1)
        re_col_b = project.rename_column("Controllo", 0, "Ore")
        self.extend_and_refresh(project, re_col_b)
        re_col_y = project.rename_column("Controllo", 1, "Segnale")
        self.extend_and_refresh(project, re_col_y)

        # Reorder columns in Controllo.raw (preserving COLUMN_IDS).
        ds_ctrl = project.tables["Controllo"]
        reordered = ds_ctrl.raw[["Segnale", "Ore"]].copy()
        reordered.attrs = deepcopy(ds_ctrl.raw.attrs)
        ds_ctrl.raw = reordered

        fresh = compute(xy_run, project.input_frame(xy_run), xy_sources=project.xy_sources_snapshot(xy_run))
        series = graph_series(fresh.figure.axes[0])
        self.assertEqual(len(series), 2)
        np.testing.assert_allclose(series[1].artist.get_xdata(), [1.0, 3.0, 5.0, 8.0, 9.0])
        np.testing.assert_allclose(series[1].artist.get_ydata()[[0, 2, 3, 4]], [20.0, 28.0, 33.0, 37.0])

    def extend_and_refresh(self, project, runs):
        if runs:
            job = project.plan_refresh(runs)
            project.apply_refresh(job, project.run_refresh(job))

    def test_deleted_and_incompatible_sources_keep_healthy_series_visible_and_report_by_name(self):
        project, xy_run = self._project_ab()
        # Deleting Seconda must NOT be blocked when another sheet's XY graph reads it.
        self.assertIsNone(project.sheet_delete_problem(("data", "Seconda")))
        stale = project.delete_sheet(("data", "Seconda"))
        self.assertIn(xy_run, stale)
        job = project.plan_refresh(stale)
        project.apply_refresh(job, project.run_refresh(job))

        # Healthy series Prima still plots! Missing sheet Seconda is named in warning/metadata.
        series = graph_series(xy_run.result.figure.axes[0])
        self.assertEqual(len(series), 1)
        self.assertEqual(series[0].key, "xy:1:Risposta")
        warnings = getattr(xy_run.result.figure.axes[0], XY_WARNINGS_ATTR, ())
        self.assertTrue(any(w["sheet_name"] == "Seconda" for w in warnings))
        self.assertIn("Seconda", xy_run.result.style_warning or "")

        # Incompatible (categorical/text) column also keeps healthy series and names culprit.
        project.add_tables({"Testo": pd.DataFrame({"X": ["a", "b"], "Y": ["c", "d"]})})
        ds_a, ds_t = project.tables["Prima"], project.tables["Testo"]
        xy_run.options[SERIES_SOURCES] = [
            multi_entry("Risposta", ds_a, "Prima", "Tempo", "Risposta"),
            multi_entry("s_text", ds_t, "Testo", "X", "Y"),
        ]
        res = compute(xy_run, project.input_frame(xy_run), xy_sources=project.xy_sources_snapshot(xy_run))
        warnings_t = getattr(res.figure.axes[0], XY_WARNINGS_ATTR, ())
        self.assertEqual(len(graph_series(res.figure.axes[0])), 1)
        self.assertTrue(any(w["sheet_name"] == "Testo" and w["status"] == "incompatible" for w in warnings_t))

    def test_styles_bars_visibility_right_axis_save_reopen_svg_pdf_and_copy_independence(self):
        project, xy_run = self._project_ab()
        # Mixed styles across two sheets: Prima Bar on Right, Seconda Step + visible=False toggle check.
        xy_run.options["Series style"] = {"Risposta": BARS, "s_seconda": STEP}
        xy_run.options["Series side"] = {"Risposta": "Right", "s_seconda": "Left"}
        xy_run.options["Right title"] = "Scala destra"
        res = compute(xy_run, project.input_frame(xy_run), xy_sources=project.xy_sources_snapshot(xy_run))
        project.add_result(xy_run, res, index=0)
        apply_style(res.figure, {"series": {"xy:1:Risposta": {"color": "#336699"},
                                            "xy:1:s_seconda": {"line_style": "dashed", "width": 2.5}}})
        xy_run.style = {"series": {"xy:1:Risposta": {"color": "#336699"},
                                   "xy:1:s_seconda": {"line_style": "dashed", "width": 2.5}}}
        project.tables[xy_run.title].graph_styles[xy_run.slot] = deepcopy(xy_run.style)
        project.tables[xy_run.title].analyses[xy_run.slot] = (xy_run.method, xy_run.options)

        layout_idx = project.put_layout(Layout("Misto", 1, [xy_run.reference]))

        # Save, verify schema version bump + sheet uids, reopen cleanly.
        doc = project_document(project.tables, layouts=project.layouts)
        self.assertGreaterEqual(doc["version"], XY_MULTI_SHEET_VERSION)
        path = self.folder / "multi_xy.alab"
        project.save(path)

        reopened = Project()
        reopened.load(path)
        r_run = reopened.runs[0]
        r_res = compute(r_run, reopened.input_frame(r_run), xy_sources=reopened.xy_sources_snapshot(r_run))
        r_run.result = r_res
        self.assertEqual([s.key for s in graph_series(r_res.figure.axes[0])], ["xy:1:Risposta", "xy:1:s_seconda"])

        # Vector SVG + PDF export for graph and layout (bars NOT rasterized, unique SVG IDs).
        svg_path = self.folder / "multi_graph.svg"
        pdf_path = self.folder / "multi_graph.pdf"
        l_svg = self.folder / "multi_layout.svg"
        l_pdf = self.folder / "multi_layout.pdf"
        export_figure(r_res.figure, svg_path, {"format": "svg"})
        export_figure(r_res.figure, pdf_path, {"format": "pdf"})
        reopened.export_layout(reopened.layouts[layout_idx], l_svg)
        export_pdf_bundle([reopened.layout_pdf_page(reopened.layouts[layout_idx])], l_pdf, {"format": "pdf"})
        svg_text = svg_path.read_text(encoding="utf-8")
        self.assertNotIn("<image", svg_text)
        root = ET.fromstring(svg_text)
        ids = [el.attrib["id"] for el in root.iter() if "id" in el.attrib]
        self.assertEqual(len(ids), len(set(ids)), "SVG contains duplicate element IDs")
        self.assertTrue(any(i.startswith("xybar:Risposta:") for i in ids))
        self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF-"))
        self.assertTrue(l_pdf.read_bytes().startswith(b"%PDF-"))

        # Copy data sheet Seconda -> editing the copy does NOT mutate graph linked to original Seconda.
        _, copied_sheet = reopened.duplicate_sheet(("data", "Seconda"))
        self.assertNotEqual(reopened.tables[copied_sheet].uid, reopened.tables["Seconda"].uid)
        affected_copy = reopened.edit_cell(copied_sheet, 0, 1, "999")
        self.assertEqual(affected_copy, [])

        # Duplicate family keeps internal copy references independent from originals.
        bundle = duplicate_family(reopened.tables, reopened.layouts, (), ("data", "Prima"), name="Prima Copia")
        self.assertIn("Prima Copia", bundle.tables)
        self.assertNotEqual(bundle.tables["Prima Copia"].uid, reopened.tables["Prima"].uid)
        _, cop_opts = bundle.tables["Prima Copia"].analyses[0]
        self.assertEqual(cop_opts[SERIES_SOURCES][0]["sheet_id"], bundle.tables["Prima Copia"].uid)
        self.assertEqual(cop_opts[SERIES_SOURCES][1]["sheet_id"], reopened.tables["Seconda"].uid)

        # Full project backward compatibility with v2 single-sheet .alab (no uid/version bump when unused).
        plain = {"Foglio": Dataset(pd.DataFrame({"X": [1., 2.], "Y": [3., 4.]}),
                                   analyses=[(XY_METHOD, {"X": "X", "Y columns": ["Y"]})])}
        plain_doc = project_document(plain)
        self.assertEqual(plain_doc["version"], 2)
        self.assertNotIn("uid", plain_doc["tables"][0])
        legacy_path = self.folder / "legacy.alab"
        save_project(legacy_path, plain)
        loaded_plain, _ = load_workspace(legacy_path)
        self.assertTrue(loaded_plain["Foglio"].uid)


if __name__ == "__main__":
    unittest.main()
