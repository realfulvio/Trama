from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from matplotlib.figure import Figure

from analisi.layout_panels import layout_shifts, panel_rectangle, plan_panels
from analisi.layout_svg import SVG, export_layout_svg


def figures():
    result = []
    sizes = ((8, 4), (3, 6), (7, 5), (4, 4))
    axes = ((.12, .10, .80, .75), (.25, .20, .66, .72), (.24, .12, .68, .68), (.15, .16, .79, .58))
    for size, rect in zip(sizes, axes, strict=True):
        figure = Figure(figsize=size)
        axis = figure.add_axes(rect)
        axis.plot([0, 1, 2], [1, 3, 5])
        for edge in ("left", "bottom"):
            axis.spines[edge].set_gid(f"axis-{edge}")
        result.append(figure)
    return result


def figure_state(figure):
    return (tuple(figure.get_size_inches()), figure.dpi, figure.canvas, figure.get_layout_engine(),
            tuple((axis.get_position(original=True).bounds, axis.get_position().bounds, axis.get_in_layout(),
                   tuple(axis.get_xlim()), tuple(axis.get_ylim())) for axis in figure.axes))


class LayoutArrangementTests(unittest.TestCase):
    def test_resize_projection_respects_page_edges_for_horizontal_and_vertical_lines(self):
        from analisi.layout_panels import resize_factor

        self.assertEqual(resize_factor((2, 0), (4, 0), (5, 0), (8, 10)), 1.5)
        self.assertEqual(resize_factor((0, 2), (0, 4), (0, 6), (8, 5)), 1.5)

    def test_retained_empty_size_preserves_geometry_and_survives_reorder(self):
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_panels import EMPTY_PANEL
        from analisi.presentation import Layout

        graphs = figures()
        for option in ("original", "width", "height", "both"):
            with self.subTest(option=option):
                initial = plan_panels(2, graphs, panel_size=option)
                arrangement = PanelArrangement(empty_sizes=((1, *map(float, initial[1].size)),))
                cleared = plan_panels(2, (graphs[0], EMPTY_PANEL, *graphs[2:]), panel_size=option,
                                      arrangement=arrangement)
                self.assertIsNone(cleared[1].figure)
                self.assertEqual(list(map(panel_rectangle, initial)), list(map(panel_rectangle, cleared)))
                reordered = arrangement.remap([1, 0, 3])
                self.assertEqual(reordered.empty_sizes, ((0, *initial[1].size),))
                self.assertFalse(arrangement.remap([0, 2, 3]).empty_sizes)
                with self.assertRaisesRegex(ValueError, "requires an empty panel"):
                    Layout("Invalid", 2, [("Data", 0)] * 4, arrangement=arrangement)

    def test_equalizes_width_height_or_both(self):
        graphs = figures()
        for option in ("original", "width", "height", "both"):
            with self.subTest(option=option):
                panels = plan_panels(2, graphs, "A4 portrait", panel_size=option)
                widths = {round(panel.size[0] * panel.box[2], 8) for panel in panels}
                heights = {round(panel.size[1] * panel.box[2], 8) for panel in panels}
                self.assertEqual(len(widths) == 1, option in ("width", "both"))
                self.assertEqual(len(heights) == 1, option in ("height", "both"))
                if option != "both":
                    self.assertEqual([panel.size for panel in panels],
                                     [tuple(graph.get_size_inches()) for graph in graphs])

    def test_clearing_a_resized_picture_keeps_both_rectangles(self):
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_panels import EMPTY_PANEL
        from analisi.layout_picture import capture_picture, picture_figure, source_size

        graph, neighbor, *_ = figures()
        _, _, payload = capture_picture(graph)
        picture = picture_figure((6., 2., payload))
        arrangement = PanelArrangement(empty_sizes=((0, 6., 2., *source_size(payload)),))
        for option in ("original", "width", "height", "both"):
            with self.subTest(option=option):
                initial = plan_panels(2, (picture, neighbor), panel_size=option)
                cleared = plan_panels(2, (EMPTY_PANEL, neighbor), panel_size=option, arrangement=arrangement)
                self.assertEqual(list(map(panel_rectangle, initial)), list(map(panel_rectangle, cleared)))

    def test_distributing_three_selected_panels_keeps_the_outside_edges(self):
        graphs = figures()
        panels = plan_panels(4, graphs)
        initial = [panel_rectangle(panel) for panel in panels]
        objects = [(0,), (1,), (2,)]
        offsets = layout_shifts(panels, objects, "distribute_x")
        final = [(x + offsets[index][0], right + offsets[index][0])
                 for index, (x, _, right, _) in enumerate(initial[:3])]
        self.assertAlmostEqual(final[0][0], initial[0][0])
        self.assertAlmostEqual(final[2][1], initial[2][2])
        self.assertAlmostEqual(final[1][0] - final[0][1], final[2][0] - final[1][1])
        self.assertNotIn(3, offsets)
        self.assertEqual([panel_rectangle(panel) for panel in panels], initial)

    def test_duplicate_group_preserves_rectangles_and_appearance_on_fixed_paper(self):
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_panels import EMPTY_PANEL, copy_layout_panels
        from analisi.presentation import Layout

        graph, *_ = figures()
        arrangement = PanelArrangement(groups=((0, 1),), locked=(0,), layers=(1, 0), scales=((0, .85),),
                                       rotations=((0, 90),), crops=((0, .12, .08, 0., 0.),),
                                       borders=((0, 1.2, "#c62510", "dashed"),), clear_backgrounds=(0,))
        layout = Layout("Plate", 2, [("Data", 0), None], "A4 landscape", panel_size="both",
                        arrangement=arrangement)
        planned = plan_panels(layout.columns, (graph, EMPTY_PANEL), layout.paper, panel_size=layout.panel_size,
                              arrangement=arrangement)
        copied = copy_layout_panels(layout, planned, (0, 1))
        after = plan_panels(layout.columns, (graph, EMPTY_PANEL, graph, EMPTY_PANEL), layout.paper,
                            panel_size=layout.panel_size, arrangement=copied.arrangement)

        self.assertEqual(copied.panels, [("Data", 0), None, ("Data", 0), None])
        self.assertEqual(copied.arrangement.groups, ((0, 1), (2, 3)))
        self.assertEqual(copied.arrangement.layers, (1, 0, 3, 2))
        self.assertEqual(copied.arrangement.locked, (0,))
        self.assertEqual(copied.arrangement.clear_backgrounds, (0, 2))
        for index, original in enumerate(planned):
            for actual, expected in zip(panel_rectangle(after[index]), panel_rectangle(original), strict=True):
                self.assertAlmostEqual(actual, expected)
            self.assertEqual(after[index + 2].size, original.size)
            self.assertAlmostEqual(after[index + 2].box[2], original.box[2])
            self.assertEqual(after[index + 2].crop, original.crop)
            self.assertEqual(after[index + 2].border, original.border)
            self.assertEqual(after[index + 2].angle, original.angle)
        deltas = [tuple(after[i + 2].box[j] - after[i].box[j] for j in (0, 1)) for i in (0, 1)]
        for a, b in zip(*deltas, strict=True):
            self.assertAlmostEqual(a, b)

    def test_duplicate_retains_link_and_independent_picture(self):
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_graph_link import LayoutGraphLink
        from analisi.layout_panels import copy_layout_panels
        from analisi.layout_picture import capture_picture, picture_figure
        from analisi.presentation import Layout

        graph, *_ = figures()
        picture = capture_picture(graph)
        figure = picture_figure(picture)
        link = LayoutGraphLink("/tmp/reference.alab", "Data", 0, "Linear regression")
        arrangement = PanelArrangement(pictures=((0, *picture), (1, *picture)), clear_backgrounds=(0,))
        layout = Layout("Plate", 2, [None, None], arrangement=arrangement, graph_links=((0, link),))
        planned = plan_panels(2, (figure, figure), arrangement=layout.arrangement)
        new = copy_layout_panels(layout, planned, (0, 1))
        self.assertEqual(new.graph_links, ((0, link), (2, link)))
        self.assertEqual(new.arrangement.clear_backgrounds, (0, 2))
        self.assertEqual(new.arrangement.picture(2), picture)
        self.assertEqual(new.arrangement.picture(3), picture)

    def test_scaled_stacking_order_is_drawn_in_raster_and_vector_pdf(self):
        import pypdfium2 as pdfium
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        from analisi.figure_export import export_pdf_bundle
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_pdf import PdfLayoutPage
        from analisi.presentation import compose_layout

        graphs = (Figure(figsize=(4, 3), facecolor="#e02020"), Figure(figsize=(4, 3), facecolor="#2040e0"))
        original_sizes = [tuple(graph.get_size_inches()) for graph in graphs]
        arrangement = PanelArrangement(offsets=((1, -.5, 0),), scales=((0, .5),), layers=(1, 0))
        page = PdfLayoutPage("Layers", 2, graphs, arrangement=arrangement)
        left, top, right, bottom = panel_rectangle(page.placements[0])
        x, y = left + .2 * (right - left), top + .2 * (bottom - top)
        outside = right + .2 * (right - left), y
        layout = compose_layout("Layers", 2, graphs, arrangement=arrangement)
        canvas = FigureCanvasAgg(layout)
        canvas.draw()
        raster = canvas.buffer_rgba()
        width, height = page.size

        def coordinates(px, py, point):
            return round(px * point[0] / width), round(py * point[1] / height)

        from PIL import Image
        preview = Image.frombuffer("RGBA", canvas.get_width_height(), raster).convert("RGB")
        expected = [(224, 32, 32), (32, 64, 224)]
        self.assertEqual([preview.getpixel(coordinates(*preview.size, point))
                          for point in ((x, y), outside)], expected)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "layers.pdf"
            export_pdf_bundle([page], target, {"format": "pdf"})
            with pdfium.PdfDocument(str(target)) as document:
                bitmap = document[0].render(scale=2).to_pil().convert("RGB")
                self.assertEqual([bitmap.getpixel(coordinates(*bitmap.size, point))
                                  for point in ((x, y), outside)], expected)
        self.assertEqual([tuple(graph.get_size_inches()) for graph in graphs], original_sizes)

    def test_clear_background_keeps_lower_artwork_visible_in_preview_and_exports(self):
        import pypdfium2 as pdfium
        from PIL import Image
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        from analisi.figure_export import export_pdf_bundle
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_pdf import PdfLayoutPage
        from analisi.layout_picture import capture_picture, picture_figure
        from analisi.presentation import compose_layout

        back = Figure(figsize=(4, 3), facecolor="#e02020")
        front = Figure(figsize=(4, 3), facecolor="#2040e0")
        axis = front.add_axes((.2, .2, .6, .6), facecolor="#40c020")
        axis.plot([0, 1], [.2, .2], color="#101010", gid="native-line")
        axis.set(xlim=(0, 1), ylim=(0, 1))
        axis.set_xticks([])
        axis.set_yticks([])
        graphs = (back, front)
        arrangement = PanelArrangement(offsets=((1, -.5, 0),), clear_backgrounds=(1,))
        self.assertEqual(arrangement.remap((1, 0)).clear_backgrounds, (0,))
        self.assertEqual(arrangement.remap((0,)).clear_backgrounds, ())
        original = figure_state(front)
        page = PdfLayoutPage("Overlap", 2, graphs, arrangement=arrangement)
        left, top, right, bottom = panel_rectangle(page.placements[1])
        points = ((left + .11 * (right - left), top + .1 * (bottom - top)),
                  ((left + right) / 2, (top + bottom) / 2))
        red = (224, 32, 32)

        def pixel(image, point):
            return image.getpixel((round(image.width * point[0] / page.size[0]),
                                   round(image.height * point[1] / page.size[1])))

        canvas = FigureCanvasAgg(compose_layout("Overlap", 2, graphs, arrangement=arrangement))
        canvas.draw()
        preview = Image.frombuffer("RGBA", canvas.get_width_height(), canvas.buffer_rgba()).convert("RGB")
        self.assertEqual([pixel(preview, point) for point in points], [red, red])

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "panel.pdf"
            export_pdf_bundle([page], target, {"format": "pdf"})
            with pdfium.PdfDocument(str(target)) as document:
                sheet = document[0]
                bitmap = sheet.render(scale=2)
                try:
                    self.assertEqual([pixel(bitmap.to_pil().convert("RGB"), point) for point in points],
                                     [red, red])
                finally:
                    bitmap.close()
                    sheet.close()
            target = target.with_suffix(".svg")
            export_layout_svg("Overlap", 2, graphs, target, {"format": "svg"}, arrangement=arrangement)
            output = target.read_text(encoding="utf-8")
            self.assertIn("native-line", output)
            self.assertIn("#e02020", output)
            self.assertNotIn("#2040e0", output)
            self.assertNotIn("#40c020", output)
            self.assertNotIn("<image", output)

        snapshot = capture_picture(front, clear_background=True)
        fallback = picture_figure(snapshot, transparent=True)
        self.assertEqual(fallback.axes[0].images[0].get_array()[0, 0, 3], 0)
        self.assertEqual(figure_state(front), original)
        self.assertTrue(front.patch.get_visible())
        self.assertTrue(axis.patch.get_visible())

    def test_rotated_graph_and_dashed_border_stay_vector_in_exports(self):
        import pypdfium2 as pdfium
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.patches import Rectangle
        from PIL import Image

        from analisi.figure_export import export_pdf_bundle
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_pdf import PdfLayoutPage
        from analisi.presentation import compose_layout

        graph = Figure(figsize=(4, 2), facecolor="#e02020")
        graph.add_artist(Rectangle((0, .5), 1, .5, transform=graph.transFigure, color="#2040e0"))
        before = figure_state(graph)
        for angle, colors in ((90, [(224, 32, 32), (32, 64, 224)]),
                              (-90, [(32, 64, 224), (224, 32, 32)])):
            with self.subTest(angle=angle), tempfile.TemporaryDirectory() as folder:
                arrangement = PanelArrangement(scales=((0, .45),), rotations=((0, angle),),
                                               borders=((0, 3., "#008000", "dashed"),))
                page = PdfLayoutPage("Turned", 1, (graph,), arrangement=arrangement)
                left, top, right, bottom = panel_rectangle(page.placements[0])
                self.assertAlmostEqual(bottom - top, 2 * (right - left))
                points = [(left + fraction * (right - left), (top + bottom) / 2) for fraction in (.25, .75)]

                def drawing(image):
                    scale_x = image.width / page.size[0]
                    scale_y = image.height / page.size[1]
                    self.assertEqual([image.getpixel((round(x * scale_x), round(y * scale_y)))
                                      for x, y in points], colors)
                    edge = [image.getpixel((round(left * scale_x), y))
                            for y in range(round((top + .07) * scale_y), round((bottom - .07) * scale_y))]
                    self.assertIn((0, 128, 0), edge)
                    self.assertTrue(any(pixel[0] > 170 or pixel[2] > 170 for pixel in edge))

                layout = compose_layout("Turned", 1, (graph,), arrangement=arrangement)
                canvas = FigureCanvasAgg(layout)
                canvas.draw()
                drawing(Image.frombuffer("RGBA", canvas.get_width_height(), canvas.buffer_rgba()).convert("RGB"))

                pdf = Path(folder) / "rotated.pdf"
                export_pdf_bundle([page], pdf, {"format": "pdf"})
                with pdfium.PdfDocument(pdf) as document:
                    pdf_page = document[0]
                    drawing(pdf_page.render(scale=3).to_pil().convert("RGB"))
                    pdf_page.close()

                svg = Path(folder) / "rotated.svg"
                export_layout_svg("Turned", 1, (graph,), svg, {"format": "svg"}, arrangement=arrangement)
                root = ET.parse(svg).getroot()
                self.assertFalse(root.findall(f".//{SVG}image"))
                panel = root.find(f"{SVG}g[@id='panel1']")
                self.assertTrue(panel.get("transform").endswith(f"rotate({angle})"))
                border = root.find(f"{SVG}rect[@id='panel1-border']")
                self.assertEqual(border.get("stroke-dasharray"), "11.1 4.8")
                self.assertAlmostEqual(float(border.get("height")) / float(border.get("width")), 2, places=5)
        self.assertEqual(figure_state(graph), before)

    def test_signed_crop_clips_content_before_rotation_without_rasterizing_vectors(self):
        import pypdfium2 as pdfium
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.patches import Rectangle
        from PIL import Image

        from analisi.figure_export import export_pdf_bundle
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_pdf import PdfLayoutPage
        from analisi.presentation import compose_layout

        graph = Figure(figsize=(4, 2), facecolor="#e02020")
        graph.add_artist(Rectangle((.5, 0), .5, 1, transform=graph.transFigure, color="#2040e0"))
        before = figure_state(graph)
        for angle in (0, 90, -90):
            with self.subTest(angle=angle), tempfile.TemporaryDirectory() as folder:
                arrangement = PanelArrangement(scales=((0, .45),), rotations=((0, angle),) if angle else (),
                                               crops=((0, .25, .25, -.25, 0.),))
                page = PdfLayoutPage("Cropped", 1, (graph,), background="#eaeadd", arrangement=arrangement)
                panel = page.placements[0]
                self.assertEqual(panel.cropped_size, (4., 1.5))
                left, top, right, bottom = panel_rectangle(panel)
                points = []
                for x in (.12, .48, .90):
                    u, v = (0.5, x) if angle == 90 else (0.5, 1-x) if angle == -90 else (x, .5)
                    points.append((left + u * (right-left), top + v * (bottom-top)))

                def drawing(image):
                    scale_x = image.width / page.size[0]
                    scale_y = image.height / page.size[1]
                    self.assertEqual([image.getpixel((round(x * scale_x), round(y * scale_y)))
                                      for x, y in points], [(224, 32, 32), (32, 64, 224), (234, 234, 221)])

                layout = compose_layout("Cropped", 1, (graph,), background=page.background, arrangement=arrangement)
                canvas = FigureCanvasAgg(layout)
                canvas.draw()
                drawing(Image.frombuffer("RGBA", canvas.get_width_height(), canvas.buffer_rgba()).convert("RGB"))

                pdf = Path(folder) / "crop.pdf"
                export_pdf_bundle([page], pdf, {"format": "pdf"})
                with pdfium.PdfDocument(pdf) as document:
                    pdf_page = document[0]
                    drawing(pdf_page.render(scale=3).to_pil().convert("RGB"))
                    pdf_page.close()

                svg = Path(folder) / "crop.svg"
                export_layout_svg("Cropped", 1, (graph,), svg, {"format": "svg"}, arrangement=arrangement)
                root = ET.parse(svg).getroot()
                self.assertFalse(root.findall(f".//{SVG}image"))
                crop = root.find(f".//{SVG}clipPath[@id='panel1-viewport']/{SVG}rect")
                self.assertEqual((float(crop.get("width")), float(crop.get("height"))), (288, 108))
                source = root.find(f".//{SVG}g[@clip-path='url(#panel1-source)']")
                self.assertEqual(source.get("transform"), "translate(-72.0000 -36.0000)")
        self.assertEqual(figure_state(graph), before)

    def test_replacing_a_wider_graph_scales_to_page_with_trim_unchanged(self):
        from analisi.layout_panels import LayoutPanel, replacement_geometry

        old = LayoutPanel(Figure(), (4., 2.), (3., 1., 1.), crop=(.15, 0., -.05, 0.))
        replacement = LayoutPanel(Figure(), (6., 3.), (0., 0., 1.))
        (x, y, scale), crop = replacement_geometry(old, replacement, (8., 4.))
        self.assertEqual((x, y), (3., 1.))
        self.assertAlmostEqual(scale, .9)
        self.assertAlmostEqual(crop[0] * replacement.size[0] * scale, .6)
        self.assertAlmostEqual(crop[2] * replacement.size[0] * scale, -.2)
        self.assertAlmostEqual(x + (1 - crop[0] - crop[2]) * replacement.size[0] * scale, 8.)
        with self.assertRaises(ValueError):
            replacement_geometry(old, LayoutPanel(Figure(), (.5, 1.), (0., 0., 1.)), (8., 4.))

    def test_coincident_corners_use_only_the_visible_panel_letter(self):
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_panels import layout_labels

        graph = Figure(figsize=(4, 2))
        arrangement = PanelArrangement(offsets=((1, -.5, 0),))
        panels = plan_panels(2, (graph, graph), arrangement=arrangement)
        self.assertEqual(layout_labels(panels, (0, 1)), {1})
        self.assertEqual(layout_labels(panels, (1, 0)), {0})

    def test_aligns_actual_axis_edges_in_svg_and_keeps_source_geometry(self):
        graphs = figures()
        original = [figure_state(graph) for graph in graphs]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "panel-layout.svg"
            export_layout_svg("Layout", 2, graphs, target, {"format": "svg"},
                              panel_size="both", axis_alignment="both")
            root = ET.parse(target).getroot()
        lefts, bottoms = [], []
        for i in range(1, 5):
            panel = root.find(f".//{SVG}g[@id='panel{i}']")
            x, y, scale = map(float, re.fullmatch(r"translate\((\S+) (\S+)\) scale\((\S+)\)",
                                                 panel.get("transform")).groups())
            left_path = panel.find(f".//{SVG}g[@id='panel{i}-axis-left']/{SVG}path")
            bottom_path = panel.find(f".//{SVG}g[@id='panel{i}-axis-bottom']/{SVG}path")
            _, left, *_ = left_path.get("d").split()
            _, _, bottom, *_ = bottom_path.get("d").split()
            lefts.append(x + scale * float(left))
            bottoms.append(y + scale * float(bottom))
        self.assertAlmostEqual(lefts[0], lefts[2], places=3)
        self.assertAlmostEqual(lefts[1], lefts[3], places=3)
        self.assertAlmostEqual(bottoms[0], bottoms[1], places=3)
        self.assertAlmostEqual(bottoms[2], bottoms[3], places=3)
        self.assertEqual([figure_state(graph) for graph in graphs], original)
        self.assertFalse(root.findall(f".//{SVG}image"))

    def test_multiple_subplots_and_fixed_aspect_keep_their_positions(self):
        graphs = figures()
        graphs[0].add_axes((.1, .1, .2, .2))
        graphs[1].axes[0].set_aspect("equal")
        panels = plan_panels(2, graphs, axis_alignment="both")
        self.assertIsNone(panels[0].bounds)
        self.assertIsNone(panels[1].bounds)
        self.assertIsNotNone(panels[2].bounds)
        self.assertIsNotNone(panels[3].bounds)

    def test_render_error_restores_figure_geometry(self):
        graphs = figures()
        graphs[0].set_layout_engine("tight")
        # A subplot gives the tight layout engine real geometry to recalculate.
        graphs[0].axes[0].remove()
        graphs[0].add_subplot(111).set_xlabel("An axis with a long label")
        original = [figure_state(graph) for graph in graphs]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "panel-layout.svg"
            with patch.object(graphs[1], "savefig", side_effect=OSError("test render failure")):
                with self.assertRaisesRegex(OSError, "test render failure"):
                    export_layout_svg("Layout", 2, graphs, target, {"format": "svg"},
                                      panel_size="both", axis_alignment="both")
            self.assertFalse(target.exists())
        self.assertEqual([figure_state(graph) for graph in graphs], original)


class StepLayeredArrangementTests(unittest.TestCase):
    def test_single_panel_steps_forward_and_backward_and_normalizes_default_layers(self):
        from analisi.layout_arrangement import PanelArrangement, step_layered, step_layered_status

        arrangement = PanelArrangement()
        forward, reason = step_layered_status(arrangement, {1}, 4, forward=True)
        self.assertEqual(reason, "")
        self.assertIsNotNone(forward)
        self.assertEqual(forward.paint_order(4), (0, 2, 1, 3))

        back_to_default, reason = step_layered_status(forward, {1}, 4, forward=False)
        self.assertEqual(reason, "")
        self.assertEqual(back_to_default.layers, ())
        self.assertEqual(back_to_default.paint_order(4), (0, 1, 2, 3))
        self.assertIsNone(step_layered(arrangement, {3}, 4, forward=True))
        self.assertEqual(step_layered_status(arrangement, {3}, 4, forward=True), (None, "at_front"))
        self.assertEqual(step_layered_status(arrangement, {0}, 4, forward=False), (None, "at_back"))

    def test_contiguous_group_moves_across_single_panel_and_adjacent_group(self):
        from analisi.layout_arrangement import PanelArrangement, step_layered_status

        arrangement = PanelArrangement(groups=((0, 1), (2, 3)), layers=(0, 1, 4, 2, 3))
        over_single, reason = step_layered_status(arrangement, {1}, 5, forward=True)
        self.assertEqual(reason, "")
        self.assertEqual(over_single.paint_order(5), (4, 0, 1, 2, 3))

        over_group, reason = step_layered_status(over_single, {0}, 5, forward=True)
        self.assertEqual(reason, "")
        self.assertEqual(over_group.paint_order(5), (4, 2, 3, 0, 1))

        back_over_group, reason = step_layered_status(over_group, {0, 1}, 5, forward=False)
        self.assertEqual(reason, "")
        self.assertEqual(back_over_group.paint_order(5), (4, 0, 1, 2, 3))

    def test_step_layered_rejects_empty_multi_and_split_groups(self):
        from analisi.layout_arrangement import PanelArrangement, step_layered, step_layered_status

        arrangement = PanelArrangement(groups=((0, 2), (1, 3)), layers=(0, 1, 2, 3, 4))
        self.assertEqual(step_layered_status(arrangement, set(), 5, forward=True), (None, "selection"))
        self.assertEqual(step_layered_status(arrangement, {0}, 1, forward=True), (None, "selection"))
        self.assertEqual(step_layered_status(arrangement, {0, 4}, 5, forward=True), (None, "multi"))
        self.assertEqual(step_layered_status(arrangement, {0}, 5, forward=True), (None, "split_group"))

        neighbor_split = PanelArrangement(groups=((1, 3),), layers=(0, 1, 2, 3))
        self.assertEqual(
            step_layered_status(neighbor_split, {0}, 4, forward=True),
            (None, "split_neighbor_group"),
        )
        self.assertEqual(
            step_layered_status(neighbor_split, {2}, 4, forward=False),
            (None, "split_neighbor_group"),
        )
        self.assertIsNone(step_layered(neighbor_split, {0}, 4, forward=True))
