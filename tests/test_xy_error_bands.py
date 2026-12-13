"""Unit and integration tests for continuous XY Y-interval bands."""
from __future__ import annotations

from io import StringIO
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use("Agg")
from matplotlib.colors import to_hex, to_rgba
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image
import pypdfium2 as pdfium

from analisi.axis_breaks import AXIS_BREAKS
from analisi.data import Dataset, load_workspace, save_project
from analisi.field_error import FieldError
from analisi.figure_export import export_figure, export_pdf_bundle
from analisi.layout_pdf import PdfLayoutPage
from analisi.layout_svg import export_layout_svg
from analisi.plot_insets import PLOT_INSETS
from analisi.presentation import apply_style, graph_series, validate_graph_style
from analisi.workbench import analyse
from analisi.xy_error_bands import (
    BAND_GID_PREFIX,
    BAND_STATUS_ATTR,
    BAND_STYLE,
    BAND_WARNINGS_ATTR,
    BARS_STYLE,
    DEFAULT_BAND_ALPHA,
    INTERVAL_BAND_ALPHA,
    INTERVAL_BAND_COLOR,
    INTERVAL_STYLE,
    XY_Y_INTERVALS_ATTR,
    XYVerticalIntervals,
    band_artists,
    clean_band_options,
    extract_band_geometry,
    series_incompatibility,
    validate_band_confirmation,
    visible_y_bar_artists,
)
from analisi.xy_series import style_after_parameter_change


ORACLE_CSV = """X,Y,E_meno,E_piu
1,10,1,2
2,12,2,1
3,15,,2
4,16,1,3
5,20,3,2
6,17,1,2
7,19,2,2
"""

TWO_SERIES_CSV = """X,Y,E_meno,E_piu,X_err,Gruppo
1,10,1,2,0.2,Controllo
2,12,1.5,1.5,0.2,Controllo
3,15,2,1,0.3,Controllo
4,18,1,2,0.2,Controllo
1,11,1.2,1.8,0.2,Trattato
2,13.5,1.4,1.6,0.2,Trattato
3,16,1.5,2.0,0.3,Trattato
4,19.5,2.0,1.5,0.2,Trattato
"""


class XYErrorBandsEngineTests(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def _oracle_frame(self):
        df = pd.read_csv(StringIO(ORACLE_CSV))
        ds = Dataset(df)
        for col in range(len(df.columns)):
            ds.excluded.add((5, col))  # Exclude row 6 (0-based 5)
        return ds.frame(mask_excluded=True)

    def test_oracle_segments_exclusion_gap_isolated_and_bars_restore(self):
        frame = self._oracle_frame()
        opts = {
            "X": "X", "Y": "Y",
            "Y lower error": "E_meno", "Y upper error": "E_piu",
            "Y error values": "Distances",
        }
        res = analyse("XY error bars", frame, opts)
        fig = res.figure
        ax = fig.axes[0]
        base_xlim, base_ylim = ax.get_xlim(), ax.get_ylim()

        # Default mode is Bars: no band artists, Y bars visible.
        self.assertEqual(len(band_artists(fig)), 0)
        self.assertGreater(visible_y_bar_artists(fig), 0)

        # Switch to Band with line + symbols and legend.
        style = {
            "legend": "best",
            "series": {
                "errorbar:1:All": {
                    "line_style": "solid",
                    INTERVAL_STYLE: BAND_STYLE,
                }
            },
        }
        apply_style(fig, style)

        bands = band_artists(fig)
        self.assertEqual(len(bands), 1)
        self.assertEqual(visible_y_bar_artists(fig), 0)
        self.assertEqual(len(ax.get_legend().get_texts()), 1)

        # Band sits behind the center line.
        center_line = ax.containers[0].lines[0]
        self.assertLess(bands[0].get_zorder(), center_line.get_zorder())

        # Data limits are preserved.
        np.testing.assert_allclose(ax.get_xlim(), base_xlim, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(ax.get_ylim(), base_ylim, rtol=1e-12, atol=1e-12)

        # Exact segments match oracle (X 1-2 and 4-5; row 3 breaks; row 6 excluded breaks; row 7 isolated).
        tratti = extract_band_geometry(fig)
        self.assertEqual(tratti, [
            {"x": [1.0, 2.0], "inferiore": [9.0, 10.0], "superiore": [12.0, 13.0]},
            {"x": [4.0, 5.0], "inferiore": [15.0, 17.0], "superiore": [19.0, 22.0]},
        ])

        # Default band color follows series color with DEFAULT_BAND_ALPHA.
        expected_rgba = to_rgba(center_line.get_color(), DEFAULT_BAND_ALPHA)
        np.testing.assert_allclose(bands[0].get_facecolors()[0], expected_rgba, atol=1e-6)

        # Switching back to Bars restores original vertical bars and removes band artist.
        apply_style(fig, {"legend": "best", "series": {"errorbar:1:All": {"line_style": "solid"}}})
        self.assertEqual(len(band_artists(fig)), 0)
        self.assertGreater(visible_y_bar_artists(fig), 0)

    def test_two_series_similar_colors_horizontal_x_errors_and_custom_color_alpha(self):
        df = pd.read_csv(StringIO(TWO_SERIES_CSV))
        opts = {
            "X": "X", "Y": "Y", "Group": "Gruppo",
            "X error distance": "X_err",
            "Y lower error": "E_meno", "Y upper error": "E_piu",
            "Y error values": "Distances",
        }
        res = analyse("XY error bars", df, opts)
        fig = res.figure
        ax = fig.axes[0]
        data_lim_before = ax.dataLim.extents.copy()

        style = {
            "series": {
                "errorbar:1:Controllo": {
                    "color": "#2060a0",
                    "line_style": "solid",
                    INTERVAL_STYLE: BAND_STYLE,
                    INTERVAL_BAND_COLOR: "#2060a0",
                    INTERVAL_BAND_ALPHA: 0.18,
                },
                "errorbar:1:Trattato": {
                    "color": "#2c78b8",
                    "line_style": "dashed",
                    INTERVAL_STYLE: BAND_STYLE,
                    INTERVAL_BAND_COLOR: "#c0392b",
                    INTERVAL_BAND_ALPHA: 0.32,
                },
            }
        }
        apply_style(fig, style)

        # One PolyCollection per band series; strictly 2 legend entries.
        bands = band_artists(fig)
        self.assertEqual(len(bands), 2)
        self.assertEqual(len(ax.get_legend().get_texts()), 2)
        self.assertEqual(visible_y_bar_artists(fig), 0)

        # Horizontal X error bars remain visible and data limits (including X errors) stay intact.
        for container in ax.containers:
            intervals = getattr(container, XY_Y_INTERVALS_ATTR)
            self.assertTrue(intervals.x_whiskers)
            self.assertTrue(all(w.get_visible() for w in intervals.x_whiskers))
            self.assertTrue(all(c.get_visible() for c in intervals.x_caps))
        np.testing.assert_allclose(ax.dataLim.extents, data_lim_before, atol=1e-12)

        # Verify distinct custom colors and alphas.
        by_key = {b._trama_xy_band_series: b for b in bands}
        np.testing.assert_allclose(by_key["errorbar:1:Controllo"].get_facecolors()[0], to_rgba("#2060a0", 0.18), atol=1e-6)
        np.testing.assert_allclose(by_key["errorbar:1:Trattato"].get_facecolors()[0], to_rgba("#c0392b", 0.32), atol=1e-6)

        # Per-series restore: revert only Trattato to Bars while Controllo stays Band.
        style["series"]["errorbar:1:Trattato"].pop(INTERVAL_STYLE)
        style["series"]["errorbar:1:Trattato"].pop(INTERVAL_BAND_COLOR)
        style["series"]["errorbar:1:Trattato"].pop(INTERVAL_BAND_ALPHA)
        apply_style(fig, style)
        self.assertEqual(len(band_artists(fig)), 1)
        self.assertEqual(visible_y_bar_artists(fig, "errorbar:1:Controllo"), 0)
        self.assertGreater(visible_y_bar_artists(fig, "errorbar:1:Trattato"), 0)

    def test_endpoints_and_unilateral_directions(self):
        df = pd.DataFrame({
            "X": [1.0, 2.0, 3.0],
            "Y": [10.0, 12.0, 15.0],
            "Lo": [8.5, 11.0, 13.0],
            "Hi": [12.5, 14.0, 18.0],
        })
        opts = {
            "X": "X", "Y": "Y",
            "Y lower error": "Lo", "Y upper error": "Hi",
            "Y error values": "Endpoints",
            "Y error direction": "Positive only",
        }
        res = analyse("XY error bars", df, opts)
        apply_style(res.figure, {"series": {"errorbar:1:All": {INTERVAL_STYLE: BAND_STYLE}}})
        tratti = extract_band_geometry(res.figure)
        self.assertEqual(tratti, [{
            "x": [1.0, 2.0, 3.0],
            "inferiore": [10.0, 12.0, 15.0],
            "superiore": [12.5, 14.0, 18.0],
        }])

    def test_duplicate_and_non_increasing_x_block_confirm_and_suspend_on_edit(self):
        dup_df = pd.DataFrame({"X": [1.0, 2.0, 2.0, 4.0], "Y": [10.0, 12.0, 13.0, 16.0], "E": [1.0, 1.0, 1.0, 1.0]})
        inv_df = pd.DataFrame({"X": [1.0, 3.0, 2.0, 4.0], "Y": [10.0, 12.0, 13.0, 16.0], "E": [1.0, 1.0, 1.0, 1.0]})
        opts = {"X": "X", "Y": "Y", "Y lower error": "E", "Y error values": "Distances"}
        band_style = {"series": {"errorbar:1:All": {INTERVAL_STYLE: BAND_STYLE}}}

        for code, frame in (("duplicate_x", dup_df), ("non_increasing_x", inv_df)):
            with self.subTest(code=code):
                res = analyse("XY error bars", frame, opts)
                ax = res.figure.axes[0]
                with self.assertRaises(FieldError) as ctx:
                    validate_band_confirmation(ax, band_style)
                self.assertEqual(ctx.exception.code, code)
                self.assertEqual(ctx.exception.series_key, "errorbar:1:All")

                # Applying saved style after data edit must suspend cleanly instead of crashing.
                apply_style(res.figure, band_style)
                self.assertEqual(len(band_artists(res.figure)), 0)
                self.assertGreater(visible_y_bar_artists(res.figure), 0)
                warnings = getattr(ax, BAND_WARNINGS_ATTR)
                self.assertEqual(len(warnings), 1)
                self.assertEqual(warnings[0][2], code)
                plt.close(res.figure)

    def test_logarithmic_axes_split_out_of_domain_without_clamping_to_zero(self):
        # Row 3 (X=3) has Y=1, E_meno=2 -> lower=-1 <= 0 (must split on log Y, never clamp to 0!).
        df = pd.DataFrame({
            "X": [1.0, 2.0, 3.0, 4.0, 5.0],
            "Y": [10.0, 12.0, 1.0, 16.0, 20.0],
            "Em": [1.0, 2.0, 2.0, 1.0, 3.0],
            "Ep": [2.0, 1.0, 1.0, 3.0, 2.0],
        })
        opts = {"X": "X", "Y": "Y", "Y lower error": "Em", "Y upper error": "Ep", "Y error values": "Distances"}
        res = analyse("XY error bars", df, opts)
        style = {
            "yscale": "log",
            "series": {"errorbar:1:All": {"line_style": "solid", INTERVAL_STYLE: BAND_STYLE}},
        }
        validate_graph_style(res.figure.axes[0], style)
        apply_style(res.figure, style)
        tratti = extract_band_geometry(res.figure)
        self.assertEqual(tratti, [
            {"x": [1.0, 2.0], "inferiore": [9.0, 10.0], "superiore": [12.0, 13.0]},
            {"x": [4.0, 5.0], "inferiore": [15.0, 17.0], "superiore": [19.0, 22.0]},
        ])
        for seg in tratti:
            self.assertTrue(all(v > 0 for v in seg["inferiore"]))
            self.assertTrue(all(v > 0 for v in seg["superiore"]))
        status = getattr(res.figure.axes[0], BAND_STATUS_ATTR)["errorbar:1:All"]
        self.assertTrue(status.active and status.log_split)

        # Log X axis: X <= 0 splits band cleanly without clamping to 0.
        df_x = pd.DataFrame({
            "X": [-2.0, -1.0, 0.0, 1.0, 2.0],
            "Y": [5.0, 6.0, 7.0, 8.0, 9.0],
            "E": [0.5, 0.5, 0.5, 0.5, 0.5],
        })
        res_x = analyse("XY error bars", df_x, {"X": "X", "Y": "Y", "Y lower error": "E"})
        apply_style(res_x.figure, {"xscale": "log", "series": {"errorbar:1:All": {INTERVAL_STYLE: BAND_STYLE}}})
        self.assertEqual(extract_band_geometry(res_x.figure), [
            {"x": [1.0, 2.0], "inferiore": [7.5, 8.5], "superiore": [8.5, 9.5]},
        ])

    def test_incompatible_configurations_suspend_and_recover_style(self):
        df = pd.read_csv(StringIO(TWO_SERIES_CSV))
        opts = {"X": "X", "Y": "Y", "Group": "Gruppo", "Y lower error": "E_meno", "Y upper error": "E_piu"}
        res = analyse("XY error bars", df, opts)
        fig = res.figure
        base_series = {
            "errorbar:1:Controllo": {
                "line_style": "solid",
                INTERVAL_STYLE: BAND_STYLE,
                INTERVAL_BAND_COLOR: "#1b7837",
                INTERVAL_BAND_ALPHA: 0.30,
            }
        }
        apply_style(fig, {"series": base_series})
        self.assertEqual(len(band_artists(fig)), 1)

        # 1. Axis breaks suspend band while keeping saved band style recoverable.
        with_breaks = {
            "series": base_series,
            AXIS_BREAKS: {
                "axis": "x",
                "gap": 0.04,
                "segments": [
                    {"low": 0.5, "high": 2.2, "share": 50},
                    {"low": 2.8, "high": 4.5, "share": 50},
                ],
            },
        }
        apply_style(fig, with_breaks)
        self.assertEqual(len(band_artists(fig)), 0)
        self.assertEqual(getattr(fig.axes[0], BAND_WARNINGS_ATTR)[0][2], "axis_breaks")

        # 2. Plot insets suspend band while keeping saved band style recoverable.
        with_insets = {
            "series": base_series,
            PLOT_INSETS: [{"id": "z1", "x": [1.0, 2.5], "y": [8.0, 16.0], "box": [0.55, 0.12, 0.35, 0.35]}],
        }
        apply_style(fig, with_insets)
        self.assertEqual(len(band_artists(fig)), 0)
        self.assertEqual(getattr(fig.axes[0], BAND_WARNINGS_ATTR)[0][2], "plot_insets")

        # 3. Removing incompatible overlay restores band with saved color and opacity.
        apply_style(fig, {"series": base_series})
        bands = band_artists(fig)
        self.assertEqual(len(bands), 1)
        np.testing.assert_allclose(bands[0].get_facecolors()[0], to_rgba("#1b7837", 0.30), atol=1e-6)

        # 4. XY series draw styles (Bars, Step) and secondary Y report incompatibility cleanly.
        xy_df = pd.DataFrame({"X": [1.0, 2.0, 3.0], "A": [2.0, 4.0, 6.0], "B": [3.0, 5.0, 7.0]})
        xy_res = analyse("XY series", xy_df, {
            "X": "X", "Y columns": ["A", "B"],
            "Series style": {"A": "Bars", "B": "Step"},
            "Series side": {"A": "Left", "B": "Right"},
        })
        xy_ax = xy_res.figure.axes[0]
        xy_ser = graph_series(xy_ax)
        self.assertEqual(series_incompatibility(xy_ax, xy_ser[0], draw_style="Bars", side="Left")[0], "secondary_y")
        # Single-axis Bars / Step incompatibility
        xy_single = analyse("XY series", xy_df, {
            "X": "X", "Y columns": ["A", "B"],
            "Series style": {"A": "Bars", "B": "Step"},
        })
        s_ax = xy_single.figure.axes[0]
        s_ser = graph_series(s_ax)
        self.assertEqual(series_incompatibility(s_ax, s_ser[0], draw_style="Bars", side="Left")[0], "bars_draw")
        self.assertEqual(series_incompatibility(s_ax, s_ser[1], draw_style="Step", side="Left")[0], "step_draw")

    def test_minimal_persistence_rename_reorder_and_alab_roundtrip(self):
        self.assertEqual(clean_band_options({"interval_style": "bars", "interval_band_color": "#ff0000", "interval_band_alpha": 0.5}), {})
        self.assertEqual(clean_band_options({"interval_style": "band", "interval_band_color": "", "interval_band_alpha": DEFAULT_BAND_ALPHA}),
                         {"interval_style": "band"})
        self.assertEqual(clean_band_options({"interval_style": "band", "interval_band_color": "#2866ae", "interval_band_alpha": 0.35}),
                         {"interval_style": "band", "interval_band_color": "#2866ae", "interval_band_alpha": 0.35})

        # XY series style key preservation through style_after_parameter_change
        xy_style = {
            "series": {
                "xy:1:s_1": {INTERVAL_STYLE: BAND_STYLE, INTERVAL_BAND_COLOR: "#2866ae", INTERVAL_BAND_ALPHA: 0.3},
                "xy:1:s_old": {INTERVAL_STYLE: BAND_STYLE},
            }
        }
        kept = style_after_parameter_change(xy_style, {"Series sources": [{"id": "s_1"}]})
        self.assertIn("xy:1:s_1", kept["series"])
        self.assertNotIn("xy:1:s_old", kept["series"])
        self.assertEqual(kept["series"]["xy:1:s_1"][INTERVAL_BAND_ALPHA], 0.3)

        # Group reorder & legend rename preserve errorbar:1:<group> style key + .alab roundtrip
        df = pd.read_csv(StringIO(TWO_SERIES_CSV))
        reordered_df = pd.concat([df[df["Gruppo"] == "Trattato"], df[df["Gruppo"] == "Controllo"]], ignore_index=True)
        opts = {"X": "X", "Y": "Y", "Group": "Gruppo", "Y lower error": "E_meno", "Y upper error": "E_piu"}
        style = {
            "series": {
                "errorbar:1:Controllo": {
                    "label": "Controllo rinominato",
                    "line_style": "solid",
                    INTERVAL_STYLE: BAND_STYLE,
                    INTERVAL_BAND_COLOR: "#0072b2",
                    INTERVAL_BAND_ALPHA: 0.28,
                }
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bands.alab"
            ds = Dataset(reordered_df, analyses=[("XY error bars", opts)], graph_styles={0: style})
            # Also exclude a grouped row so StringDtype + pd.NA is exercised on reload.
            for col in range(len(reordered_df.columns)):
                ds.excluded.add((2, col))
            save_project(path, {"Dati": ds})
            loaded, _ = load_workspace(path)
            restored = loaded["Dati"]
            self.assertEqual(restored.graph_styles[0], style)
            res = analyse("XY error bars", restored.frame(mask_excluded=True), restored.analyses[0][1])
            apply_style(res.figure, restored.graph_styles[0])
            bands = band_artists(res.figure)
            self.assertEqual(len(bands), 1)
            self.assertEqual(bands[0]._trama_xy_band_series, "errorbar:1:Controllo")
            self.assertIn("Controllo rinominato", [t.get_text() for t in res.figure.axes[0].get_legend().get_texts()])
            plt.close(res.figure)

    def test_vector_svg_pdf_png_and_linked_layout_export_match(self):
        frame = self._oracle_frame()
        opts = {"X": "X", "Y": "Y", "Y lower error": "E_meno", "Y upper error": "E_piu", "Y error values": "Distances"}
        res = analyse("XY error bars", frame, opts)
        apply_style(res.figure, {
            "legend": "best",
            "series": {
                "errorbar:1:All": {
                    "line_style": "solid",
                    INTERVAL_STYLE: BAND_STYLE,
                    INTERVAL_BAND_COLOR: "#2866ae",
                    INTERVAL_BAND_ALPHA: 0.28,
                }
            },
        })
        expected_gid = f"{BAND_GID_PREFIX}errorbar:1:All"

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            svg_path = folder / "band.svg"
            pdf_path = folder / "band.pdf"
            png_path = folder / "band.png"
            layout_svg = folder / "layout.svg"
            layout_pdf = folder / "layout.pdf"

            export_figure(res.figure, svg_path, {"format": "svg", "width_mm": 120.0, "svg_text": "text"})
            export_figure(res.figure, pdf_path, {"format": "pdf", "width_mm": 120.0})
            export_figure(res.figure, png_path, {"format": "png", "width_mm": 120.0, "dpi": 120})
            export_layout_svg("Layout Fasce", 1, [res.figure], layout_svg, {"svg_text": "text"})
            export_pdf_bundle([PdfLayoutPage("Layout Fasce", 1, (res.figure,))], layout_pdf, {})

            # Standalone SVG: strictly vector (no raster <image>), contains band <g> with two <path> polygons.
            svg_root = ET.parse(svg_path).getroot()
            self.assertFalse(any(el.tag.endswith("}image") for el in svg_root.iter()))
            band_groups = [el for el in svg_root.iter() if el.get("id") == expected_gid]
            self.assertEqual(len(band_groups), 1)
            band_paths = [el for el in band_groups[0].iter() if el.tag.endswith("}path")]
            self.assertEqual(len(band_paths), 2)

            # Linked layout SVG: also strictly vector with the same band group and two <path> polygons.
            l_root = ET.parse(layout_svg).getroot()
            self.assertFalse(any(el.tag.endswith("}image") for el in l_root.iter()))
            l_band_groups = [el for el in l_root.iter() if (el.get("id") or "").endswith(expected_gid)]
            self.assertEqual(len(l_band_groups), 1)
            l_band_paths = [el for el in l_band_groups[0].iter() if el.tag.endswith("}path")]
            self.assertEqual(len(l_band_paths), 2)
            # Standalone and linked layout SVG emit the same closed polygon structure (same vertex count and normalized ratios).
            def _path_points(d_attr):
                tokens = d_attr.replace("M", " ").replace("L", " ").replace("z", " ").split()
                coords = [float(t) for t in tokens]
                return np.asarray(coords, dtype=float).reshape(-1, 2)

            for standalone_p, layout_p in zip(band_paths, l_band_paths, strict=True):
                pts_a = _path_points(standalone_p.get("d"))
                pts_b = _path_points(layout_p.get("d"))
                self.assertEqual(pts_a.shape, pts_b.shape)
                norm_a = (pts_a - pts_a.min(axis=0)) / np.ptp(pts_a, axis=0)
                norm_b = (pts_b - pts_b.min(axis=0)) / np.ptp(pts_b, axis=0)
                np.testing.assert_allclose(norm_a, norm_b, atol=1e-4)

            # PNG valid non-empty image.
            with Image.open(png_path) as img:
                self.assertGreater(img.width, 100)
                self.assertGreater(img.height, 100)

            # Standalone PDF and Layout PDF render valid non-blank vector pages.
            for pdf_file in (pdf_path, layout_pdf):
                doc = pdfium.PdfDocument(str(pdf_file))
                try:
                    self.assertEqual(len(doc), 1)
                    page = doc[0]
                    try:
                        bitmap = page.render(scale=1.0).to_pil()
                        arr = np.asarray(bitmap.convert("RGB"))
                        self.assertGreater(int(arr.max()) - int(arr.min()), 20)
                    finally:
                        page.close()
                finally:
                    doc.close()


if __name__ == "__main__":
    unittest.main()
