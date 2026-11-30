from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backend_bases import MouseEvent
from matplotlib.colors import to_rgba
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.figure import Figure
import pypdfium2 as pdfium

from analisi import axis_breaks as ab
from analisi.axis_breaks import (
    AXIS_BREAKS,
    MARKER_PREFIX,
    axis_breaks_problem,
    axis_breaks_reason,
    normalise_axis_breaks,
    segment_axes,
    suggest_axis_breaks,
)
from analisi.category_graphs import (
    BAR_BASELINE,
    BAR_DIRECTION,
    BARS,
    DISTANCES,
    HORIZONTAL_BARS,
    INTERLEAVED,
    PERCENT_STACKED,
    RANGE,
    RIGHT_SIDE,
    SERIES_SIDE,
    STACKED,
    SUMMARIES,
    SUPERIMPOSED,
    category_graph,
    grouped_graph_metadata,
)
from analisi.data import Dataset, load_workspace, save_project
from analisi.figure_export import export_figure
from analisi.grouped_bar_style import BAR_STYLES, apply_bar_styles, bars_at, grouped_bars
from analisi.layout_svg import export_layout_svg
from analisi.presentation import apply_style
from analisi.workbench import analyse

ORACLE_FRAME = pd.DataFrame({
    "Categoria": ["Prima", "Seconda", "Terza"],
    "A [Mean]": [8.0, 100.0, 58.0],
    "A [Minus]": [2.0, 5.0, 32.0],
    "A [Plus]": [2.0, 5.0, 32.0],
    "A [N]": [4, 4, 4],
    "B [Mean]": [11.0, 60.0, 105.0],
    "B [Minus]": [3.0, 2.0, 4.0],
    "B [Plus]": [3.0, 2.0, 4.0],
    "B [N]": [4, 4, 4],
})

ORACLE_OPTIONS = {
    "Input": SUMMARIES,
    "Variables": [col for col in ORACLE_FRAME.columns if col != "Categoria"],
    "Row titles": "Categoria",
    "Graph style": BARS,
    "Summary error": DISTANCES,
    "Placement of groups": INTERLEAVED,
}

ORACLE_BREAKS = {
    "axis": "y",
    "gap": 0.05,
    "segments": [
        {"low": 0.0, "high": 12.0, "share": 60.0, "major_step": 4.0, "major_origin": 0.0},
        {"low": 85.0, "high": 120.0, "share": 40.0, "major_step": 10.0, "major_origin": 90.0},
    ],
}


def _draw(figure):
    canvas = FigureCanvasAgg(figure)
    canvas.draw()
    return canvas


def _visible_bars_on_panel(panel):
    low, high = sorted(panel.get_ylim())
    found = []
    seen_patches = set()
    for container in panel.containers:
        if isinstance(container, BarContainer):
            for patch in container.patches:
                seen_patches.add(patch)
                found.append(patch)
    for patch in panel.patches:
        if patch not in seen_patches and str(patch.get_gid() or "").startswith(f"{ab.GID_PREFIX}bar:"):
            found.append(patch)
    intervals = []
    for patch in found:
        if not patch.get_visible():
            continue
        y0 = float(min(patch.get_y(), patch.get_y() + patch.get_height()))
        y1 = float(max(patch.get_y(), patch.get_y() + patch.get_height()))
        if y1 > low and y0 < high:
            cx = float(patch.get_x() + patch.get_width() / 2.0)
            intervals.append((round(cx, 6), [max(y0, low), min(y1, high)], patch))
        elif y0 == y1 and low <= y0 <= high:
            cx = float(patch.get_x() + patch.get_width() / 2.0)
            intervals.append((round(cx, 6), [y0, y1], patch))
    intervals.sort(key=lambda item: item[0])
    return intervals


def _visible_error_intervals_on_panel(panel):
    low, high = sorted(panel.get_ylim())
    whiskers = []
    caps = []
    for col in panel.collections:
        gid = str(col.get_gid() or "")
        in_eb = any(isinstance(c, ErrorbarContainer) and col in c.lines[2] for c in panel.containers)
        if in_eb or gid.startswith(f"{ab.GID_PREFIX}eb-whisker:"):
            for seg in col.get_segments():
                if len(seg) != 2:
                    continue
                x = float(seg[0][0])
                y0, y1 = float(min(seg[0][1], seg[1][1])), float(max(seg[0][1], seg[1][1]))
                if y1 > low and y0 < high:
                    whiskers.append((round(x, 6), [max(y0, low), min(y1, high)]))
    for line in panel.lines:
        if line.get_linestyle() not in ab._NO_LINE:
            continue
        gid = str(line.get_gid() or "")
        in_eb = any(isinstance(c, ErrorbarContainer) and line in c.lines[1] for c in panel.containers)
        is_cap = in_eb or gid.startswith(f"{ab.GID_PREFIX}eb-cap:") or (
            isinstance(line, ab._EdgeMarkers) and ":eb-cap:" in gid
        )
        if not is_cap or not line.get_visible():
            continue
        xs = np.asarray(line.get_xdata(orig=False), dtype=float)
        ys = np.asarray(line.get_ydata(orig=False), dtype=float)
        for x, y in zip(xs, ys, strict=True):
            if np.isfinite(x) and np.isfinite(y) and low - 1e-9 <= y <= high + 1e-9:
                caps.append((round(float(x), 6), float(y)))
    return whiskers, caps


class CategoryBarAxisBreaksTests(unittest.TestCase):
    def test_casi_json_grouped_bars_y_break_oracle(self):
        result = category_graph(Dataset(ORACLE_FRAME).frame(), ORACLE_OPTIONS, grouped=True)
        figure = result.figure
        apply_style(figure, {AXIS_BREAKS: deepcopy(ORACLE_BREAKS)})
        _draw(figure)

        self.assertIsNone(axis_breaks_reason(figure))
        panels = segment_axes(figure)
        self.assertEqual(len(panels), 2)
        self.assertEqual(panels[0].get_ylim(), (0.0, 12.0))
        self.assertEqual(panels[1].get_ylim(), (85.0, 120.0))

        # Relative panel heights: [0.57, 0.38] within the band (gap = 0.05)
        b0, b1 = panels[0].get_position(), panels[1].get_position()
        band_height = max(b0.y1, b1.y1) - min(b0.y0, b1.y0)
        self.assertAlmostEqual(b0.height / band_height, 0.57, places=2)
        self.assertAlmostEqual(b1.height / band_height, 0.38, places=2)

        # Major ticks on lower and upper panels
        self.assertEqual(list(panels[0].get_yticks()), [0.0, 4.0, 8.0, 12.0])
        self.assertEqual(list(panels[1].get_yticks()), [90.0, 100.0, 110.0, 120.0])

        # X centers of Prima/A, Prima/B, Seconda/A, Seconda/B, Terza/A, Terza/B
        handles = grouped_graph_metadata(figure.axes[0])["handles"]
        expected_x = []
        for cat_idx in range(3):
            for name in ("A", "B"):
                p = handles[name].patches[cat_idx]
                expected_x.append((f"{['Prima', 'Seconda', 'Terza'][cat_idx]}/{name}", round(float(p.get_x() + p.get_width() / 2), 6)))
        x_to_name = {cx: label for label, cx in expected_x}

        low_bars = {x_to_name[cx]: iv for cx, iv, _ in _visible_bars_on_panel(panels[0])}
        high_bars = {x_to_name[cx]: iv for cx, iv, _ in _visible_bars_on_panel(panels[1])}
        expected_bars = {
            "Prima/A": ([0.0, 8.0], None),
            "Prima/B": ([0.0, 11.0], None),
            "Seconda/A": ([0.0, 12.0], [85.0, 100.0]),
            "Seconda/B": ([0.0, 12.0], None),
            "Terza/A": ([0.0, 12.0], None),
            "Terza/B": ([0.0, 12.0], [85.0, 105.0]),
        }
        for name, (lo_iv, hi_iv) in expected_bars.items():
            self.assertEqual(low_bars.get(name), lo_iv, name)
            self.assertEqual(high_bars.get(name), hi_iv, name)

        # Error bars and caps only at true visible endpoints
        low_w, low_caps = _visible_error_intervals_on_panel(panels[0])
        high_w, high_caps = _visible_error_intervals_on_panel(panels[1])
        low_w_map = {x_to_name[cx]: iv for cx, iv in low_w}
        high_w_map = {x_to_name[cx]: iv for cx, iv in high_w}
        low_caps_map = {}
        for cx, y in low_caps:
            low_caps_map.setdefault(x_to_name[cx], []).append(y)
        high_caps_map = {}
        for cx, y in high_caps:
            high_caps_map.setdefault(x_to_name[cx], []).append(y)

        self.assertEqual(low_w_map, {"Prima/A": [6.0, 10.0], "Prima/B": [8.0, 12.0]})
        self.assertEqual(high_w_map, {"Seconda/A": [95.0, 105.0], "Terza/A": [85.0, 90.0], "Terza/B": [101.0, 109.0]})
        self.assertEqual(sorted(low_caps_map["Prima/A"]), [6.0, 10.0])
        self.assertEqual(sorted(low_caps_map["Prima/B"]), [8.0])
        self.assertNotIn("Seconda/B", low_caps_map)
        self.assertNotIn("Seconda/B", high_caps_map)
        self.assertEqual(sorted(high_caps_map["Terza/A"]), [90.0])
        self.assertEqual(sorted(high_caps_map["Seconda/A"]), [95.0, 105.0])
        self.assertEqual(sorted(high_caps_map["Terza/B"]), [101.0, 109.0])

        # Single legend for whole figure and break markers present
        legends = [panel.get_legend() for panel in panels if panel.get_legend() is not None]
        self.assertEqual(len(legends), 1)
        marker_gids = {a.get_gid() for panel in panels for a in panel.get_children()
                       if str(a.get_gid() or "").startswith(MARKER_PREFIX)}
        self.assertTrue(any(g.startswith(f"{MARKER_PREFIX}y1-before-") for g in marker_gids))
        self.assertTrue(any(g.startswith(f"{MARKER_PREFIX}y1-after-") for g in marker_gids))

        # Vector SVG export without rasterized bars and with unique SVG IDs
        with TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "grouped_break.svg"
            export_figure(figure, svg_path, {"format": "svg", "width_mm": 120.0, "svg_text": "text"})
            root = ET.parse(svg_path).getroot()
            self.assertFalse(list(root.iter("{http://www.w3.org/2000/svg}image")))
            ids = [el.get("id") for el in root.iter() if el.get("id") is not None]
            self.assertEqual(len(ids), len(set(ids)))

    def test_simple_column_bars_three_segments_and_suggest_from_data(self):
        frame = Dataset(pd.DataFrame({
            "C1": [4.0, 5.0, 6.0],
            "C2": [14.0, 15.0, 16.0],
            "C3": [88.0, 90.0, 92.0],
        })).frame()
        res = analyse("Column graph", frame, {"Variables": ["C1", "C2", "C3"], "Graph style": BARS, "Interval": "SD"})
        suggested = suggest_axis_breaks(res.figure.axes[0], "y", 3)
        self.assertIsNotNone(suggested)
        apply_style(res.figure, {AXIS_BREAKS: suggested})
        _draw(res.figure)
        self.assertIsNone(axis_breaks_reason(res.figure))
        self.assertEqual(len(segment_axes(res.figure)), 3)

        three = {
            "axis": "y",
            "gap": 0.04,
            "segments": [
                {"low": 0.0, "high": 8.0, "share": 30.0, "major_step": 4.0},
                {"low": 12.0, "high": 20.0, "share": 30.0, "major_step": 4.0},
                {"low": 84.0, "high": 96.0, "share": 40.0, "major_step": 4.0},
            ],
        }
        apply_style(res.figure, {AXIS_BREAKS: three})
        _draw(res.figure)
        panels = segment_axes(res.figure)
        self.assertEqual(len(panels), 3)
        # C1 in panel 0 only; C2 in 0 and 1; C3 in 0, 1 and 2
        self.assertEqual(len(_visible_bars_on_panel(panels[0])), 3)
        self.assertEqual(len(_visible_bars_on_panel(panels[1])), 2)
        self.assertEqual(len(_visible_bars_on_panel(panels[2])), 1)

    def test_column_range_and_negative_baseline_and_superimposed(self):
        # Negative baseline and downward bars in grouped/column
        df = Dataset(pd.DataFrame({
            "Cat": ["Lo", "Hi"],
            "A": [-18.0, -2.0],
            "B": [-100.0, -4.0],
        })).frame()
        res = category_graph(df, {"Variables": ["A", "B"], "Row titles": "Cat",
                                  "Graph style": BARS, "Placement of groups": SUPERIMPOSED,
                                  BAR_BASELINE: -1.0}, grouped=True)
        neg_breaks = {
            "axis": "y",
            "gap": 0.05,
            "segments": [
                {"low": -105.0, "high": -90.0, "share": 40.0, "major_step": 5.0},
                {"low": -20.0, "high": 0.0, "share": 60.0, "major_step": 10.0},
            ],
        }
        apply_style(res.figure, {AXIS_BREAKS: neg_breaks})
        _draw(res.figure)
        self.assertIsNone(axis_breaks_reason(res.figure))
        panels = segment_axes(res.figure)
        self.assertEqual(len(panels), 2)
        # Only Lo/B (-100..-1) enters the bottom [-105, -90] segment
        self.assertEqual(len(_visible_bars_on_panel(panels[0])), 1)
        self.assertEqual(len(_visible_bars_on_panel(panels[1])), 4)

    def test_individual_bar_styles_patterns_and_hit_testing_across_panels(self):
        res = category_graph(Dataset(ORACLE_FRAME).frame(), ORACLE_OPTIONS, grouped=True)
        fig = res.figure
        target = next(b for b in grouped_bars(fig) if b.series == "A" and b.category == "Seconda")
        record = target.record({"fill": "#ff6600", "border": "#112233", "width": 2.5, "pattern": "cross",
                                "pattern_color": "#ffffff"})
        apply_style(fig, {AXIS_BREAKS: deepcopy(ORACLE_BREAKS), BAR_STYLES: [record]})
        canvas = _draw(fig)
        panels = segment_axes(fig)
        # Upper clone must also inherit the individual style and hatch
        upper_patch = next(iv[2] for iv in _visible_bars_on_panel(panels[1])
                           if abs(iv[0] - (target.patch.get_x() + target.patch.get_width() / 2)) < 1e-6)
        self.assertEqual(upper_patch.get_facecolor(), to_rgba("#ff6600"))
        self.assertEqual(upper_patch.get_edgecolor(), to_rgba("#112233"))
        self.assertEqual(upper_patch.get_hatch(), "xx")
        self.assertEqual(upper_patch.get_linewidth(), 2.5)

        # Clicking the bar in the upper panel should hit-test the Bar via bars_at
        px, py = upper_patch.axes.transData.transform((target.patch.get_x() + target.patch.get_width() / 2, 95.0))
        hits = bars_at(MouseEvent("button_press_event", canvas, px, py, button=3))
        self.assertIn(target, hits)

        # Re-previewing via apply_bar_styles updates and restores both lower & upper panels
        alt = target.record({"fill": "#00aa88"})
        apply_bar_styles(fig, [alt])
        self.assertEqual(upper_patch.get_facecolor(), to_rgba("#00aa88"))
        apply_bar_styles(fig, [record])
        self.assertEqual(upper_patch.get_facecolor(), to_rgba("#ff6600"))

        with TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "hatch.svg"
            export_figure(fig, svg_path, {"format": "svg", "width_mm": 120.0})
            root = ET.parse(svg_path).getroot()
            self.assertIn(b"<pattern", svg_path.read_bytes())
            self.assertFalse(list(root.iter("{http://www.w3.org/2000/svg}image")))
            ids = [el.get("id") for el in root.iter() if el.get("id") is not None]
            self.assertEqual(len(ids), len(set(ids)))

    def test_overlays_in_data_coords_work_and_plot_fractions_refused(self):
        res = category_graph(Dataset(ORACLE_FRAME).frame(), ORACLE_OPTIONS, grouped=True)
        fig = res.figure
        style = {
            AXIS_BREAKS: deepcopy(ORACLE_BREAKS),
            "reference_lines": [{"axis": "y", "value": 95.0, "label": "Soglia"}],
            "axis_bands": [{"id": "a0000000-0000-4000-8000-000000000031", "axis": "y",
                            "lower": 88.0, "upper": 108.0, "color": "#88aacc", "alpha": 0.2}],
            "annotations": [{"text": "Picco", "position": [1.0, 108.0], "units": "data", "align": "center", "size": 9, "color": "#000000"}],
        }
        apply_style(fig, style)
        _draw(fig)
        panels = segment_axes(fig)
        self.assertEqual(len(panels), 2)
        self.assertTrue(any(t.get_text() == "Picco" for t in panels[1].texts))

        bad_note = {"text": "x", "position": [0.5, 0.5], "units": "axes", "align": "left", "size": 9, "color": "#000000"}
        with self.assertRaises(ValueError):
            apply_style(fig, {AXIS_BREAKS: deepcopy(ORACLE_BREAKS), "annotations": [bad_note]})

    def test_out_of_scope_cases_preserve_whole_figure_with_clear_reason(self):
        frame = Dataset(ORACLE_FRAME).frame()
        horiz = category_graph(frame, {**ORACLE_OPTIONS, BAR_DIRECTION: HORIZONTAL_BARS}, grouped=True).figure
        apply_style(horiz, {AXIS_BREAKS: {**deepcopy(ORACLE_BREAKS), "axis": "x"}})
        self.assertEqual(segment_axes(horiz), [])
        self.assertEqual(len(horiz.axes), 1)
        self.assertIn("vertical", (axis_breaks_reason(horiz) or "").lower())

        stacked = category_graph(frame, {**ORACLE_OPTIONS, "Placement of groups": STACKED, "Summary error": "None"},
                                 grouped=True).figure
        apply_style(stacked, {AXIS_BREAKS: deepcopy(ORACLE_BREAKS)})
        self.assertEqual(segment_axes(stacked), [])
        self.assertEqual(len(stacked.axes), 1)
        self.assertIn("stacked", (axis_breaks_reason(stacked) or "").lower())

        pct = category_graph(frame, {**ORACLE_OPTIONS, "Placement of groups": PERCENT_STACKED, "Summary error": "None"},
                             grouped=True).figure
        apply_style(pct, {AXIS_BREAKS: deepcopy(ORACLE_BREAKS)})
        self.assertEqual(segment_axes(pct), [])
        self.assertIn("stacked", (axis_breaks_reason(pct) or "").lower())

        right = category_graph(frame, {**ORACLE_OPTIONS, SERIES_SIDE: {"B": RIGHT_SIDE}}, grouped=True).figure
        apply_style(right, {AXIS_BREAKS: deepcopy(ORACLE_BREAKS)})
        self.assertEqual(segment_axes(right), [])
        self.assertEqual(len(right.axes), 2)
        self.assertIn("right y axis", (axis_breaks_reason(right) or "").lower())

        # Breaking categorical X on vertical bar graph is refused
        vert = category_graph(frame, ORACLE_OPTIONS, grouped=True).figure
        x_prob = axis_breaks_problem(vert.axes[0], normalise_axis_breaks({
            "axis": "x", "gap": 0.05,
            "segments": [{"low": 0.0, "high": 1.0, "share": 50.0, "major_step": 1.0},
                         {"low": 1.5, "high": 2.5, "share": 50.0, "major_step": 1.0}],
        }))
        self.assertIsNotNone(x_prob)

        # Imported non-native picture stays untouched
        pic = Figure(layout="constrained").add_subplot()
        pic.imshow(np.zeros((2, 2)))
        pic._tramastat_non_native = True
        self.assertIn("native", axis_breaks_problem(pic, normalise_axis_breaks(ORACLE_BREAKS)).lower())

    def test_layout_svg_and_pdf_with_normal_and_broken_bar_graphs(self):
        df = Dataset(ORACLE_FRAME)
        r_norm = category_graph(df.frame(), ORACLE_OPTIONS, grouped=True)
        r_brk = category_graph(df.frame(), ORACLE_OPTIONS, grouped=True)
        apply_style(r_norm.figure, {"title": "Normale"})
        apply_style(r_brk.figure, {"title": "Interrotto", AXIS_BREAKS: deepcopy(ORACLE_BREAKS)})
        with TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            svg_path = tmp_dir / "layout.svg"
            export_layout_svg("Confronto", 2, [r_norm.figure, r_brk.figure], svg_path, {"format": "svg", "width_mm": 220.0})
            root = ET.parse(svg_path).getroot()
            self.assertFalse(list(root.iter("{http://www.w3.org/2000/svg}image")))
            ids = [el.get("id") for el in root.iter() if el.get("id") is not None]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(any(f"{MARKER_PREFIX}y1-before-" in item for item in ids))

            pdf_path = tmp_dir / "broken.pdf"
            export_figure(r_brk.figure, pdf_path, {"format": "pdf", "width_mm": 140.0})
            doc = pdfium.PdfDocument(str(pdf_path))
            try:
                self.assertEqual(len(doc), 1)
                self.assertIn("100", doc[0].get_textpage().get_text_range())
            finally:
                doc.close()


if __name__ == "__main__":
    unittest.main()
