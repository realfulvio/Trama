"""Engine tests for plot insets in native single-panel XY graphs."""
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from analisi.axis_breaks import AXIS_BREAKS
from analisi.category_graphs import GROUPED_GRAPH, category_graph
from analisi.data import Dataset, load_workspace, save_project
from analisi.figure_export import export_figure, export_pdf_bundle
from analisi.graph_legend import _figure_legends
from analisi.layout_arrangement import PanelArrangement
from analisi.layout_panels import EMPTY_PANEL, _plot_bounds, plan_panels
from analisi.layout_pdf import PdfLayoutPage
from analisi.layout_svg import export_layout_svg
from analisi.linked_axes import _plot_panels
from analisi.plot_insets import (
    INSET_AXES_GID_PREFIX,
    INSET_CONNECTOR_GID_PREFIX,
    INSET_GID_PREFIX,
    INSET_SOURCE_GID_PREFIX,
    MAX_INSETS,
    PLOT_INSETS,
    PlotInsetError,
    inset_axes,
    inset_metadata,
    insets_problem,
    insets_reason,
    mark_insets_supported,
    normalise_plot_insets,
    renew_inset_ids,
    xy_options_insets_problem,
)
from analisi.presentation import apply_style, compose_layout, graph_series
from analisi.xy_errors import XY_ERRORS, xy_errors
from analisi.xy_series import SERIES_SOURCES, XY_METHOD, xy_series


SERIE_XY_CSV = (
    "Tempo,Controllo,Trattamento\n"
    "1,20,19\n"
    "2,25,26\n"
    "3,30,31\n"
    "4,33,35\n"
    "5,36,39\n"
    "6,45,46\n"
    "7,51,52\n"
    "8,60,64\n"
)


def _sample_xy_frame():
    return pd.DataFrame({
        "X": [1.0, 2.0, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 7.0],
        "Controllo": [5.0, 8.0, 12.0, 14.0, 16.0, 19.0, 22.0, 25.0, 28.0],
        "Trattamento": [6.0, 11.0, 30.0, 33.0, 35.0, 37.0, 40.0, 18.0, 15.0],
    })


def _xy_result(frame=None, options=None, left_scale="linear"):
    df = _sample_xy_frame() if frame is None else frame
    opts = options or {
        "X": "X",
        "Y columns": ["Controllo", "Trattamento"],
        "Style": "Points & lines",
    }
    return xy_series(df, opts, left_scale=left_scale)


class PlotInsetsValidationTests(unittest.TestCase):
    def test_normalises_defaults_order_and_limits_up_to_four(self):
        records = [
            {
                "id": f"inset-{i}",
                "x": [1.0 + i, 3.0 + i],
                "y": [10.0, 20.0],
                "box": [0.1 * i, 0.1, 0.25, 0.25],
            }
            for i in range(1, MAX_INSETS + 1)
        ]
        norm = normalise_plot_insets(records)
        self.assertEqual([r["id"] for r in norm], ["inset-1", "inset-2", "inset-3", "inset-4"])
        for rec in norm:
            # Optional defaults are omitted to keep metadata compact unless non-default.
            self.assertNotIn("legend_visible", rec)
            self.assertNotIn("highlight_source", rec)

        with self.assertRaises(PlotInsetError):
            normalise_plot_insets([*records, {"id": "inset-5", "x": [1, 2], "y": [3, 4], "box": [0.5, 0.5, 0.2, 0.2]}])

    def test_rejects_invalid_limits_log_nonpositive_and_bad_boxes(self):
        base = {"id": "inset-1", "x": [2.0, 6.0], "y": [5.0, 15.0], "box": [0.55, 0.14, 0.35, 0.35]}
        # Reversed / non-finite / duplicate IDs
        with self.assertRaises(PlotInsetError):
            normalise_plot_insets([{**base, "x": [6.0, 2.0]}])
        with self.assertRaises(PlotInsetError):
            normalise_plot_insets([{**base, "y": [float("nan"), 10.0]}])
        with self.assertRaises(PlotInsetError):
            normalise_plot_insets([base, base])

        # Log scales reject <= 0
        with self.assertRaises(PlotInsetError):
            normalise_plot_insets([{**base, "x": [0.0, 6.0]}], xscale="log")
        with self.assertRaises(PlotInsetError):
            normalise_plot_insets([{**base, "y": [-1.0, 10.0]}], yscale="log")
        ok = normalise_plot_insets([base], xscale="log", yscale="log")
        self.assertEqual(ok[0]["x"], [2.0, 6.0])

        # Empty / too small / outside plot area boxes
        for bad_box in (
            [0.5, 0.5, 0.0, 0.3],
            [0.5, 0.5, 0.02, 0.3],
            [0.8, 0.2, 0.3, 0.3],   # left + width > 1
            [0.2, 0.8, 0.3, 0.3],   # top + height > 1
            [-0.1, 0.2, 0.3, 0.3],
        ):
            with self.assertRaises(PlotInsetError):
                normalise_plot_insets([{**base, "box": bad_box}])


class PlotInsetsRenderingAndScopeTests(unittest.TestCase):
    def test_xy_inset_renders_distinct_artists_clipped_and_no_duplicates_on_restyle(self):
        res = _xy_result()
        fig = res.figure
        primary = fig.axes[0]
        style = {
            "legend": "upper left",
            PLOT_INSETS: [{
                "id": "inset-1",
                "x": [3.0, 5.0],
                "y": [29.0, 41.0],
                "box": [0.57, 0.14, 0.37, 0.38],
            }],
        }
        apply_style(fig, style)
        apply_style(fig, style)  # Second pass must not duplicate inset axes or guides.

        insets = inset_axes(fig)
        self.assertEqual(len(insets), 1)
        inset_ax = insets[0]
        self.assertEqual(inset_ax.get_gid(), f"{INSET_AXES_GID_PREFIX}inset-1")
        self.assertEqual(inset_ax.get_xlim(), (3.0, 5.0))
        self.assertEqual(inset_ax.get_ylim(), (29.0, 41.0))

        # No artist is shared/reattached between primary and inset axes.
        primary_ids = {id(a) for a in (*primary.lines, *primary.collections, *primary.patches)}
        inset_data = [a for a in (*inset_ax.lines, *inset_ax.collections, *inset_ax.patches)
                      if str(a.get_gid() or "").startswith(INSET_GID_PREFIX)]
        self.assertTrue(inset_data)
        self.assertTrue(primary_ids.isdisjoint({id(a) for a in inset_data}))
        for artist in inset_data:
            self.assertTrue(artist.get_clip_on())
            self.assertIs(artist.axes, inset_ax)

        # Second legend is off by default -> 1 legend only.
        self.assertEqual(len(_figure_legends(fig)), 1)
        self.assertIsNone(inset_ax.get_legend())

        # Linked-axes & layout helpers still see only the primary axis.
        self.assertEqual(_plot_panels(fig, primary), ([], []))
        placements = plan_panels(2, (fig, EMPTY_PANEL))
        self.assertTrue(_plot_bounds(placements[0]))

        # Enable second legend -> distinct from main legend, while primary legend helpers keep seeing only main legend.
        style[PLOT_INSETS][0]["legend_visible"] = True
        apply_style(fig, style)
        inset_leg = inset_axes(fig)[0].get_legend()
        self.assertIsNotNone(inset_leg)
        self.assertIsNot(inset_leg, primary.get_legend())
        self.assertEqual(len(_figure_legends(fig)), 1)

        # Resolved series style color reaches the inset clone cleanly.
        first_key = graph_series(primary)[0].key
        style["series"] = {first_key: {"color": "#cc3311"}}
        apply_style(fig, style)
        self.assertEqual(inset_axes(fig)[0].lines[0].get_color(), "#cc3311")

        # Series visibility toggle (XY SERIES_SOURCES visible=False) hides cloned series too.
        df = _sample_xy_frame()
        hidden_res = xy_series(
            df,
            {
                SERIES_SOURCES: [
                    {"id": "s1", "sheet_name": "Data", "x_name": "X", "y_name": "Controllo", "visible": False},
                    {"id": "s2", "sheet_name": "Data", "x_name": "X", "y_name": "Trattamento", "visible": True},
                ],
                "Style": "Points & lines",
            },
            sources={"sheets": {"Data": {"frame": df}}},
        )
        apply_style(hidden_res.figure, {PLOT_INSETS: style[PLOT_INSETS]})
        visible_inset_lines = [l for l in inset_axes(hidden_res.figure)[0].lines if l.get_visible()]
        self.assertEqual(len(visible_inset_lines), 1)
        plt.close(hidden_res.figure)
        plt.close(fig)

    def test_pan_and_zoom_primary_keeps_inset_limits_and_adapts_source_guides(self):
        res = _xy_result()
        fig = res.figure
        primary = fig.axes[0]
        apply_style(fig, {
            PLOT_INSETS: [{
                "id": "inset-1",
                "x": [3.0, 5.0],
                "y": [29.0, 41.0],
                "box": [0.57, 0.14, 0.37, 0.38],
            }],
        })
        fig.canvas.draw()
        # Pan primary horizontally past part of the inset x range [3, 5] -> [4, 7].
        primary.set_xlim(4.0, 7.0)
        fig.canvas.draw()

        inset_ax = inset_axes(fig)[0]
        self.assertEqual(inset_ax.get_xlim(), (3.0, 5.0))
        self.assertEqual(inset_ax.get_ylim(), (29.0, 41.0))

        src_rect = next(p for p in primary.patches if p.get_gid() == f"{INSET_SOURCE_GID_PREFIX}inset-1")
        self.assertTrue(src_rect.get_visible())
        self.assertAlmostEqual(src_rect.get_x(), 4.0)
        self.assertAlmostEqual(src_rect.get_width(), 1.0)

        # Pan completely outside [3, 5] -> source rectangle and connectors hide cleanly.
        primary.set_xlim(6.0, 8.0)
        fig.canvas.draw()
        self.assertFalse(src_rect.get_visible())
        connectors = [l for l in primary.lines if (l.get_gid() or "").startswith(INSET_CONNECTOR_GID_PREFIX)]
        self.assertEqual(len(connectors), 2)
        self.assertTrue(all(not c.get_visible() for c in connectors))
        plt.close(fig)

    def test_xy_error_bars_supported_and_replicates_preserved(self):
        df = pd.DataFrame({
            "X": [1.0, 2.0, 3.0, 4.0],
            "X err": [0.1, 0.1, 0.1, 0.1],
            "Y": [10.0, 20.0, 30.0, 40.0],
            "Y err": [1.5, 2.0, 2.5, 1.0],
        })
        res = xy_errors(df, {"X": "X", "X lower error": "X err", "Y": "Y", "Y lower error": "Y err"})
        apply_style(res.figure, {
            PLOT_INSETS: [{"id": "inset-1", "x": [1.5, 3.5], "y": [15.0, 35.0], "box": [0.55, 0.14, 0.35, 0.35]}],
        })
        insets = inset_axes(res.figure)
        self.assertEqual(len(insets), 1)
        self.assertTrue(insets[0].collections)  # Error bar whiskers cloned.
        plt.close(res.figure)

    def test_out_of_scope_combinations_detected_and_suspended_safely(self):
        # 1. Axis breaks
        res = _xy_result()
        fig = res.figure
        style = {
            AXIS_BREAKS: {"axis": "y", "gap": 0.04, "segments": [{"low": 0, "high": 15, "share": 50},
                                                                {"low": 25, "high": 45, "share": 50}]},
            PLOT_INSETS: [{"id": "inset-1", "x": [3.0, 5.0], "y": [29.0, 41.0], "box": [0.55, 0.14, 0.35, 0.35]}],
        }
        apply_style(fig, style)
        self.assertEqual(inset_axes(fig), ())
        self.assertIsNotNone(insets_reason(fig))
        plt.close(fig)

        # 2. Additional independent right axis
        right_opts = {
            "X": "X",
            "Y columns": ["Controllo", "Trattamento"],
            "Series side": {"Controllo": "Left", "Trattamento": "Right"},
            "Style": "Points & lines",
        }
        res_r = xy_series(_sample_xy_frame(), right_opts)
        self.assertIsNotNone(xy_options_insets_problem(XY_METHOD, right_opts))
        self.assertIsNotNone(insets_problem(res_r.figure.axes[0]))
        apply_style(res_r.figure, {
            PLOT_INSETS: [{"id": "inset-1", "x": [3.0, 5.0], "y": [29.0, 41.0], "box": [0.55, 0.14, 0.35, 0.35]}],
        })
        self.assertEqual(inset_axes(res_r.figure), ())
        plt.close(res_r.figure)

        # 3. Multi-panel figure
        multi_fig = plt.figure()
        ax1 = multi_fig.add_subplot(121)
        multi_fig.add_subplot(122)
        mark_insets_supported(ax1)
        self.assertIsNotNone(insets_problem(ax1))
        plt.close(multi_fig)

        # 4. Non-XY Grouped graph
        grp = category_graph(
            pd.DataFrame({"G": ["A", "B"], "Y": [1.0, 2.0]}),
            {"Variables": ["Y"], "Group": "G"},
            grouped=True,
        )
        self.assertIsNotNone(insets_problem(grp.figure.axes[0]))
        self.assertIsNotNone(xy_options_insets_problem(GROUPED_GRAPH, {}))
        plt.close(grp.figure)


class PlotInsetsPersistenceExportAndRegressionTests(unittest.TestCase):
    def test_vector_svg_pdf_png_layout_crop_alab_and_duplication(self):
        df = pd.read_csv(StringIO(SERIE_XY_CSV))
        res = xy_series(df, {
            "X": "Tempo",
            "Y columns": ["Controllo", "Trattamento"],
            "Style": "Points & lines",
        })
        inset_spec = [{
            "id": "inset-1",
            "x": [3.0, 5.0],
            "y": [29.0, 41.0],
            "box": [0.57, 0.14, 0.37, 0.38],
        }]
        style = {PLOT_INSETS: inset_spec}
        apply_style(res.figure, style)

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / "graph.svg"
            pdf_path = root / "graph.pdf"
            png_path = root / "graph.png"
            export_figure(res.figure, svg_path, {"format": "svg"})
            export_figure(res.figure, pdf_path, {"format": "pdf"})
            export_figure(res.figure, png_path, {"format": "png", "dpi": 120})

            svg_text = svg_path.read_text(encoding="utf-8")
            self.assertIn('id="trama-inset:inset-1"', svg_text)
            self.assertIn("<path", svg_text)
            self.assertNotIn("data:image/png;base64", svg_text)
            # Parse XML cleanly to ensure unique IDs in exported SVG.
            tree = ET.fromstring(svg_text)
            ids = [el.attrib["id"] for el in tree.iter() if "id" in el.attrib]
            self.assertEqual(ids.count("trama-inset:inset-1"), 1)

            pdf_bytes = pdf_path.read_bytes()
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
            self.assertTrue(png_path.stat().st_size > 1000)

            # Layout + panel crop + axis alignment
            arrangement = PanelArrangement(
                crops=((0, 0.05, 0.05, 0.05, 0.05),),
            )
            composed = compose_layout(
                "Layout 1", 2, (res.figure, EMPTY_PANEL),
                axis_alignment="both", arrangement=arrangement,
            )
            self.assertEqual(len(composed.axes), 1)
            layout_svg = root / "layout.svg"
            export_layout_svg(
                "Layout 1", 2, (res.figure, EMPTY_PANEL), layout_svg, {},
                axis_alignment="both", arrangement=arrangement,
            )
            self.assertIn("trama-inset:inset-1", layout_svg.read_text(encoding="utf-8"))
            layout_pdf = root / "layout.pdf"
            export_pdf_bundle(
                [PdfLayoutPage("Layout 1", 2, (res.figure, EMPTY_PANEL),
                               axis_alignment="both", arrangement=arrangement)],
                layout_pdf, {},
            )
            self.assertTrue(layout_pdf.read_bytes().startswith(b"%PDF-"))
            plt.close(composed)

            # .alab save & reload preserves metadata without duplicating figures/data
            ds = Dataset(df, graph_styles={0: style}, analyses=[(XY_METHOD, {
                "X": "Tempo", "Y columns": ["Controllo", "Trattamento"], "Style": "Points & lines",
            })])
            proj_path = root / "sample.alab"
            save_project(proj_path, {"Serie": ds})
            raw_doc = json.loads(proj_path.read_text(encoding="utf-8"))
            self.assertEqual(len(raw_doc["tables"]), 1)
            self.assertNotIn("figure", json.dumps(raw_doc).lower())
            loaded, _ = load_workspace(proj_path)
            saved_style = loaded["Serie"].graph_styles[0]
            self.assertEqual(saved_style[PLOT_INSETS], normalise_plot_insets(inset_spec))

            # Duplication renews persistent inset IDs cleanly
            dup = renew_inset_ids(saved_style)
            self.assertNotEqual(dup[PLOT_INSETS][0]["id"], saved_style[PLOT_INSETS][0]["id"])
            self.assertEqual(dup[PLOT_INSETS][0]["x"], [3.0, 5.0])

        plt.close(res.figure)

    def test_regression_saved_inset_renders_on_xy_figure_and_exports_svg_id(self):
        """Regression test that fails on base commit 723a86c7de9a4e54a5dd9f59287d07cf587a262e."""
        res = _xy_result()
        style = {
            PLOT_INSETS: [{"id": "inset-1", "x": [3.0, 5.0], "y": [29.0, 41.0], "box": [0.57, 0.14, 0.37, 0.38]}],
        }
        apply_style(res.figure, style)
        meta = inset_metadata(res.figure)
        self.assertEqual(len(meta), 1)
        self.assertEqual(len(res.figure.axes[0].child_axes), 1)
        buf = BytesIO()
        res.figure.savefig(buf, format="svg")
        self.assertIn("trama-inset:inset-1", buf.getvalue().decode("utf-8"))
        plt.close(res.figure)


if __name__ == "__main__":
    unittest.main()
