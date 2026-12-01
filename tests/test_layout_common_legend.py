"""Engine, vector export, space reservation, and mutation tests for AGY-02 common layout legend."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

import pandas as pd
import pypdfium2 as pdfium

from analisi.data import LAYOUT_COMMON_LEGEND_VERSION, XY_MULTI_SHEET_VERSION, load_workspace
from analisi.family_workflow import duplicate_family
from analisi.figure_export import export_pdf_bundle
from analisi.graph_legend import visible_legends
from analisi.i18n import active_language, set_language
from analisi.layout_arrangement import PanelArrangement
from analisi.layout_geometry import TITLE_H, page_size
from analisi.layout_legend import (CommonLegendArtist, appearance_differences, build_default_entries,
                                   legend_box_inches, legend_reserve_inches, legend_space_problem,
                                   measure_common_legend, resolve_common_legend)
from analisi.layout_panels import EMPTY_PANEL, plan_panels
from analisi.layout_svg import export_layout_svg
from analisi.linked_tables import ORIENTATIONS, HEADERS, Resolved, TableSpec
from analisi.presentation import Layout, compose_layout
from analisi.xy_series import XY_METHOD
from trama_qt.project import Project, compute


def _xy_table(vals):
    return pd.DataFrame({"Tempo": [0.0, 1.0, 2.0], "Control": vals[0], vals[2]: vals[1]})


def _build_three_panel_project():
    p = Project()
    p.add_tables({
        "A": _xy_table(([1.0, 2.0, 3.0], [2.0, 4.0, 6.0], "Treatment")),
        "B": _xy_table(([1.5, 2.5, 3.5], [3.0, 5.0, 7.0], "Treatment")),
        "C": _xy_table(([2.0, 3.0, 4.0], [5.0, 6.0, 8.0], "Reference")),
    })
    styles = {
        "A": {"series": {"xy:1:Control": {"color": "#216994"}, "xy:1:Treatment": {"color": "#cc6840"}}},
        "B": {"series": {"xy:1:Control": {"color": "#216994"}, "xy:1:Treatment": {"color": "#cc6840"}}},
        "C": {"series": {"xy:1:Control": {"color": "#885b9e"}, "xy:1:Reference": {"color": "#25805d"}}},
    }
    second_y = {"A": "Treatment", "B": "Treatment", "C": "Reference"}
    for title in ("A", "B", "C"):
        ds = p.tables[title]
        ds.analyses.append((XY_METHOD, {"X": "Tempo", "Y columns": ["Control", second_y[title]]}))
        ds.graph_styles[0] = styles[title]
        runs = p.runs_for(title, ds)
        p.runs.extend(runs)
        for run in runs:
            run.result = compute(run, ds.frame(mask_excluded=True))
    p.put_layout(Layout("Three panels", 2, [("A", 0), ("B", 0), ("C", 0)]))
    return p


class LayoutCommonLegendTests(unittest.TestCase):
    def test_default_layout_has_no_common_legend_and_keeps_legacy_compatibility(self):
        p = _build_three_panel_project()
        self.assertIsNone(p.layouts[0].legend)
        with TemporaryDirectory() as td:
            alab = Path(td) / "legacy.alab"
            p.save(alab)
            doc = json.loads(alab.read_text(encoding="utf-8"))
            self.assertLessEqual(doc["version"], XY_MULTI_SHEET_VERSION)
            self.assertNotIn("legend", doc["layouts"][0])
            reopened = Project()
            reopened.load(alab)
            self.assertIsNone(reopened.layouts[0].legend)

            # A saved file claiming an older version while containing "legend" is cleanly rejected.
            doc["layouts"][0]["legend"] = {"enabled": True, "placement": "bottom",
                                           "orientation": "horizontal", "columns": 2, "entries": []}
            old_alab = Path(td) / "bad_old.alab"
            old_alab.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_workspace(old_alab)

            # Saving with an active common legend uses LAYOUT_COMMON_LEGEND_VERSION (31).
            doc["version"] = LAYOUT_COMMON_LEGEND_VERSION
            v31_alab = Path(td) / "v31.alab"
            v31_alab.write_text(json.dumps(doc), encoding="utf-8")
            _tables, v31_layouts = load_workspace(v31_alab)
            self.assertTrue(v31_layouts[0].legend["enabled"])

    def test_identical_text_never_auto_merges_and_space_checks_block_overflow(self):
        prev = active_language()
        self.addCleanup(set_language, prev)
        set_language("it")
        p = _build_three_panel_project()
        layout = p.layouts[0]
        figs = p.layout_figures(layout)
        entries = build_default_entries(layout.panels, figs)
        self.assertEqual(len(entries), 6)
        self.assertEqual(
            [e["label"] for e in entries],
            ["Control", "Treatment", "Control", "Treatment", "Control", "Reference"],
        )

        # Narrow 1-column Automatic page (4.2 in wide) with 4 long columns must warn for width overflow.
        long_entries = [
            {**e, "label": f"Very Long Condition Series Name {idx}"}
            for idx, e in enumerate(entries[:4])
        ]
        wide_legend = {
            "enabled": True, "placement": "bottom", "orientation": "horizontal",
            "columns": 4, "entries": long_entries,
        }
        resolved_wide = resolve_common_legend(wide_legend, layout.panels, figs)
        problem_w = legend_space_problem(1, 3, "Automatic", resolved_wide)
        self.assertIsNotNone(problem_w)
        self.assertIn("larghezza", problem_w.lower())

        # Fixed A4 portrait with too many vertical rows crushes panel height below MIN_PANEL_CELL_H.
        tall_entries = [
            {"id": f"e{i}", "label": f"Series {i}", "members": [entries[0]["members"][0]]}
            for i in range(45)
        ]
        tall_legend = {
            "enabled": True, "placement": "bottom", "orientation": "vertical",
            "columns": 1, "entries": tall_entries,
        }
        resolved_tall = resolve_common_legend(tall_legend, layout.panels, figs)
        problem_h = legend_space_problem(2, 10, "A4 portrait", resolved_tall)
        self.assertIsNotNone(problem_h)
        self.assertIn("spazio verticale", problem_h.lower())

    def test_top_and_bottom_space_reservation_and_panel_independence(self):
        p = _build_three_panel_project()
        # Add 4th independent sheet D whose panel legend must remain visible when excluded from common legend.
        ds_d = p.add_tables({"D": _xy_table(([1.0, 2.0, 3.0], [8.0, 7.0, 6.0], "Extra"))})
        d = p.tables["D"]
        d.analyses.append((XY_METHOD, {"X": "Tempo", "Y columns": ["Control", "Extra"]}))
        runs_d = p.runs_for("D", d)
        p.runs.extend(runs_d)
        runs_d[0].result = compute(runs_d[0], d.frame(mask_excluded=True))

        figs4 = p.layout_figures(Layout("Four", 2, [("A", 0), ("B", 0), ("C", 0), ("D", 0)]))
        base_entries = build_default_entries([("A", 0), ("B", 0), ("C", 0), ("D", 0)], figs4)
        # Keep only A, B, C merged entries; exclude D (rows 6, 7) and keep an EMPTY_PANEL slot too.
        legend = {
            "enabled": True,
            "placement": "bottom",
            "orientation": "horizontal",
            "columns": 2,
            "entries": [
                {"id": "c_ab", "label": "Control A/B", "members": [base_entries[0]["members"][0], base_entries[2]["members"][0]]},
                {"id": "trt", "label": "Treatment", "members": [base_entries[1]["members"][0], base_entries[3]["members"][0]]},
                base_entries[4],
                base_entries[5],
            ],
        }
        panel_refs = (("A", 0), ("B", 0), ("C", 0), ("D", 0), None)
        figs5 = (*figs4, EMPTY_PANEL)
        resolved = resolve_common_legend(legend, panel_refs, figs5)
        self.assertEqual(resolved.hidden_slots, frozenset({0, 1, 2}))

        for placement in ("top", "bottom"):
            spec = {**legend, "placement": placement}
            res_p = resolve_common_legend(spec, panel_refs, figs5)
            plan = measure_common_legend(res_p)
            reserve = legend_reserve_inches(res_p, plan)
            pw, ph = page_size(2, len(figs5), legend_reserve=reserve)
            leg_left, leg_top, leg_w, leg_h = legend_box_inches(res_p, plan, pw, ph)
            placed = plan_panels(2, figs5, legend_reserve=reserve, hidden_legend_slots=res_p.hidden_slots)
            if placement == "top":
                self.assertGreaterEqual(leg_top, TITLE_H)
                self.assertLessEqual(leg_top + leg_h, placed[0].box[1])
            else:
                last_bottom = max(pl.box[1] + pl.oriented_size[1] * pl.box[2] for pl in placed)
                self.assertGreaterEqual(leg_top, last_bottom - 1e-6)
                self.assertLessEqual(leg_top + leg_h, ph)

        # Source graph figures MUST remain untouched (still keep their own legends).
        for run in p.runs:
            self.assertEqual(len(visible_legends(run.result.figure)), 1)

        # Export SVG with literal title and confirm D keeps its independent legend text ("Extra") while A/B/C are consolidated.
        spec_lit = {**legend, "entries": [*legend["entries"][:3], {**legend["entries"][3], "label": "Segnale µM · confronto $B$"}]}
        with TemporaryDirectory() as td:
            svg_path = Path(td) / "mixed.svg"
            export_layout_svg("Mixed Layout", 2, figs5, svg_path, {"format": "svg", "svg_text": "text"},
                              legend=spec_lit, panel_refs=panel_refs)
            svg_txt = svg_path.read_text(encoding="utf-8")
            self.assertIn("layout-common-legend", svg_txt)
            self.assertIn("Segnale µM · confronto $B$", svg_txt)
            self.assertIn("Extra", svg_txt)

    def test_mutations_reorder_rename_duplicate_color_change_remove_save_undo_pdf(self):
        p = _build_three_panel_project()
        figs = p.layout_figures(p.layouts[0])
        base = build_default_entries(p.layouts[0].panels, figs)
        common = {
            "enabled": True,
            "placement": "bottom",
            "orientation": "horizontal",
            "columns": 2,
            "entries": [
                {"id": "c_ab", "label": "Control A/B", "members": [base[0]["members"][0], base[2]["members"][0]]},
                {"id": "trt", "label": "Treatment", "members": [base[1]["members"][0], base[3]["members"][0]]},
                {**base[4], "label": "Control C"},
                {**base[5], "label": "Segnale µM · confronto $B$"},
            ],
        }
        p.put_layout(replace(p.layouts[0], legend=common), 0)

        # Duplicate layout preserves common legend
        _, copy_key = p.duplicate_sheet(("layout", 0))
        self.assertEqual(p.layouts[copy_key].legend, common)

        # Duplicate family remaps panel references to copied sheet titles
        bundle = duplicate_family(p.tables, p.layouts, tuple(p.info_sheets.values()), ("layout", 0), name="Copy")
        self.assertEqual(len(bundle.layouts), 1)
        dup_members = [m["panel"][0] for e in bundle.layouts[0].legend["entries"] for m in e["members"]]
        self.assertTrue(all(t != "A" and t != "B" and t != "C" for t in dup_members))

        # Reorder panels C, B, A -> common legend order & 4 items stay invariant
        p.put_layout(replace(p.layouts[0], panels=[("C", 0), ("B", 0), ("A", 0)]), 0)
        res_reord = resolve_common_legend(p.layouts[0].legend, p.layout_panel_refs(p.layouts[0]), p.layout_figures(p.layouts[0]))
        self.assertEqual([i.label for i in res_reord.items], ["Control A/B", "Treatment", "Control C", "Segnale µM · confronto $B$"])

        # Rename sheet C -> "Panel C2" updates references cleanly
        p.rename_sheet(("data", "C"), "Panel C2")
        res_ren = resolve_common_legend(p.layouts[0].legend, p.layout_panel_refs(p.layouts[0]), p.layout_figures(p.layouts[0]))
        self.assertEqual(len(res_ren.items), 4)
        self.assertEqual(res_ren.items[2].members[0].panel, ("Panel C2", 0))

        # Change color of Control in B only -> flags divergence in merged Control A/B cleanly
        b_run = next(r for r in p.runs if r.title == "B")
        b_run.style = {**b_run.style, "series": {**b_run.style["series"], "xy:1:Control": {"color": "#11aa22"}}}
        b_run.result = compute(b_run, p.tables["B"].frame(mask_excluded=True))
        res_div = resolve_common_legend(p.layouts[0].legend, p.layout_panel_refs(p.layouts[0]), p.layout_figures(p.layouts[0]))
        self.assertIn("color", res_div.items[0].conflicts)

        # Save .alab -> reopen preserves common legend & PNG + multi-page PDF export work vectorially
        with TemporaryDirectory() as td:
            alab = Path(td) / "full.alab"
            p.save(alab)
            reopened = Project()
            reopened.load(alab)
            for run in reopened.runs:
                run.result = compute(run, reopened.tables[run.title].frame(mask_excluded=True))
            self.assertIsNotNone(reopened.layouts[0].legend)
            pdf_out = Path(td) / "bundle.pdf"
            export_pdf_bundle([reopened.runs[0].result.figure, reopened.layout_pdf_page(reopened.layouts[0])], pdf_out, {"format": "pdf"})
            with pdfium.PdfDocument(pdf_out) as doc:
                self.assertEqual(len(doc), 2)
                page_txt = doc[1].get_textpage().get_text_range()
                self.assertIn("Control A/B", page_txt)
                self.assertIn("Segnale µM · confronto $B$", page_txt)
            png_out = Path(td) / "page.png"
            reopened.export_layout(reopened.layouts[0], png_out)
            self.assertGreater(png_out.stat().st_size, 1000)

        # Remove Panel C2 from layout -> 2 active items, 2 repairable unresolvable items
        p.put_layout(replace(p.layouts[0], panels=[("B", 0), ("A", 0)]), 0)
        res_rem = resolve_common_legend(p.layouts[0].legend, p.layout_panel_refs(p.layouts[0]), p.layout_figures(p.layouts[0]))
        self.assertEqual([i.label for i in res_rem.items], ["Control A/B", "Treatment"])
        self.assertEqual(len(res_rem.unresolvable), 2)
        self.assertEqual(len(p.layouts[0].legend["entries"]), 4)
        # Re-add Panel C2 -> repairs all 4 items automatically
        p.put_layout(replace(p.layouts[0], panels=[("B", 0), ("A", 0), ("Panel C2", 0)]), 0)
        res_rep = resolve_common_legend(p.layouts[0].legend, p.layout_panel_refs(p.layouts[0]), p.layout_figures(p.layouts[0]))
        self.assertEqual(len(res_rep.items), 4)
        self.assertEqual(len(res_rep.unresolvable), 0)

        # Undo back to initial no-legend layout restores 3 independent panel legends
        p_undo = _build_three_panel_project()
        figs_u = p_undo.layout_figures(p_undo.layouts[0])
        base_u = build_default_entries(p_undo.layouts[0].panels, figs_u)
        p_undo.put_layout(replace(p_undo.layouts[0], legend={**common, "entries": base_u}), 0)
        self.assertIsNotNone(p_undo.layouts[0].legend)
        self.assertTrue(p_undo.undo())
        self.assertIsNone(p_undo.layouts[0].legend)
        for run in p_undo.runs:
            self.assertEqual(len(visible_legends(run.result.figure)), 1)

    def test_symbol_difference_table_collision_vertical_dark_and_picture_panel(self):
        # Identical color but differing symbols ("o" vs "s") must be flagged distinct
        p = _build_three_panel_project()
        figs = p.layout_figures(p.layouts[0])
        base = build_default_entries(p.layouts[0].panels, figs)
        a_app = base[0]["members"][0]["appearance"]
        diff_sym = {**a_app, "marker": "s"}
        self.assertEqual(appearance_differences(a_app, diff_sym), ("symbol",))

        # Vertical orientation, 2 columns, dark page background
        legend_v = {
            "enabled": True, "placement": "top", "orientation": "vertical", "columns": 2,
            "entries": base[:4],
        }
        resolved_v = resolve_common_legend(legend_v, p.layouts[0].panels, figs)
        plan_v = measure_common_legend(resolved_v)
        self.assertEqual((plan_v.ncols, plan_v.nrows), (2, 2))
        self.assertEqual([(c.column, c.row) for c in plan_v.cells], [(0, 0), (0, 1), (1, 0), (1, 1)])
        fig_dark = compose_layout("Dark", 2, figs, background="#18202c", legend=legend_v,
                                  panel_refs=p.layout_panel_refs(p.layouts[0]))
        self.assertTrue(any(isinstance(a, CommonLegendArtist) for a in fig_dark.artists))

        # Linked table placed right in the top legend zone blocks confirmation
        top_table = TableSpec(
            {
                "id": str(uuid4()),
                "mode": "linked",
                "position": [0.4, 0.08],
                "size": 10.0,
                "headers": HEADERS[0],
                "orientation": ORIENTATIONS[0],
                "grid": True,
                "source": {"kind": "data", "sheet": "A", "top": 0, "left": 0, "bottom": 0, "right": 0},
            },
            Resolved(state="ok", row_labels=("r1",), column_labels=("c1",), cells=(("1.0",),)),
        )
        table_problem = legend_space_problem(2, 3, "Automatic", resolved_v, tables=(top_table,))
        self.assertIsNotNone(table_problem)

        # Picture slot stays independent (not in hidden_slots)
        from analisi.layout_picture import picture_figure, capture_picture
        pic = capture_picture(figs[2])
        pic_fig = picture_figure(pic)
        res_pic = resolve_common_legend(
            {**legend_v, "entries": base[:2]},
            (("A", 0), None),
            (figs[0], pic_fig),
        )
        self.assertEqual(res_pic.hidden_slots, frozenset({0}))


if __name__ == "__main__":
    unittest.main()
