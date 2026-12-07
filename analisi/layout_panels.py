"""Plan the size and position of native layout panels for both raster and vector output."""
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, replace
from math import ceil, cos, floor, isclose, radians, sin

from matplotlib.figure import Figure, SubFigure

from .figure_export import MM
from .layout_arrangement import EMPTY_CROP, PanelArrangement, positioned, valid_crop
from .layout_geometry import AUTO_PAPER, PT, page_size, panel_boxes, panel_cells


# Explicit empty slot passed to the renderers. A missing figure still signals an error.
EMPTY_PANEL = object()


def rotation_bounds(width, height, angle):
    """Bounds and rotation coefficients in top-left page coordinates."""
    square_turns = {0: (1., 0.), 90: (0., 1.), 180: (-1., 0.), 270: (0., -1.)}
    turn = angle % 360
    c, s = square_turns[turn] if turn in square_turns else (cos(radians(turn)), sin(radians(turn)))
    left = min(0., c * width) + min(0., -s * height)
    top = min(0., s * width) + min(0., c * height)
    return left, top, abs(c) * width + abs(s) * height, abs(s) * width + abs(c) * height, c, s


@contextmanager
def panel_legend(figure, hide):
    """Temporarily hide panel legends when the panel participates in a common layout legend."""
    if not hide or figure is None:
        yield
        return
    from .graph_legend import visible_legends

    legends = list(visible_legends(figure))
    try:
        for legend in legends:
            legend.set_visible(False)
        yield
    finally:
        for legend in legends:
            legend.set_visible(True)


@contextmanager
def panel_background(figure, clear):
    """Hide the graph's background surfaces for one drawing and restore them afterwards."""
    if not clear:
        yield
        return
    patches = [figure.patch, *(axis.patch for axis in figure.axes),
               *(subfigure.patch for subfigure in figure.findobj(SubFigure))]
    visible = [patch.get_visible() for patch in patches]
    try:
        for patch in patches:
            patch.set_visible(False)
        yield
    finally:
        for patch, original in zip(patches, visible, strict=True):
            patch.set_visible(original)


@contextmanager
def _panel_figure(figure, size, axes=(), bounds=None, *, measuring=False):
    """Temporarily reflow a source figure, restoring its canvas and axes geometry afterwards."""
    original_size = tuple(figure.get_size_inches())
    if not measuring and size == original_size and bounds is None:
        yield figure
        return
    original_canvas, original_engine, original_dpi = figure.canvas, figure.get_layout_engine(), figure.dpi
    subplot_params = {key: getattr(figure.subplotpars, key)
                      for key in ("left", "right", "bottom", "top", "wspace", "hspace")}
    axis_views = [(axis, axis.get_xlim(), axis.get_ylim()) for axis in figure.axes]
    original_axes = [(axis, axis.get_position(original=True).frozen(), axis.get_position().frozen(),
                      axis.get_in_layout()) for axis in figure.axes]
    try:
        if size != original_size:
            figure.set_size_inches(size, forward=False)
        if bounds is not None:
            if original_engine is not None:
                figure.set_layout_engine("none")
            for axis in axes:
                axis.set_position(bounds)
        yield figure
    finally:
        if figure.get_layout_engine() is not original_engine:
            figure.set_layout_engine(original_engine)
        figure.set_size_inches(original_size, forward=False)
        figure.dpi = original_dpi
        figure.set_canvas(original_canvas)
        figure.subplotpars.update(**subplot_params)
        for axis, original, active, in_layout in original_axes:
            axis.set_position(original, which="original")
            axis.set_position(active, which="active")
            axis.set_in_layout(in_layout)
        for axis, xlim, ylim in axis_views:
            if axis.get_xlim() != xlim:
                axis.set_xlim(xlim, emit=False, auto=None)
            if axis.get_ylim() != ylim:
                axis.set_ylim(ylim, emit=False, auto=None)


@dataclass(frozen=True)
class LayoutPanel:
    figure: Figure | None
    size: tuple
    box: tuple                  # left, top, scale in the layout page
    axes: tuple = ()
    bounds: tuple | None = None  # target axes position relative to the panel

    angle: int = 0  # Clockwise, as seen on the page.
    border: tuple[float, str, str] | None = None
    crop: tuple[float, float, float, float] = EMPTY_CROP
    clear_background: bool = False
    hide_legend: bool = False

    @property
    def crop_bounds(self):
        width, height = self.size
        left, top, right, bottom = self.crop
        return left * width, top * height, (1 - right) * width, (1 - bottom) * height

    @property
    def cropped_size(self):
        left, top, right, bottom = self.crop_bounds
        return right - left, bottom - top

    @property
    def oriented_size(self):
        return rotation_bounds(*self.cropped_size, self.angle)[2:4]

    def crop_pixels(self, width, height):
        left, top, right, bottom = self.crop
        x, y = round(left * width), round(top * height)
        return x, y, max(x + 1, round((1 - right) * width)), max(y + 1, round((1 - bottom) * height))

    @contextmanager
    def render(self):
        with (_panel_figure(self.figure, self.size, self.axes, self.bounds) as figure,
              panel_background(figure, self.clear_background),
              panel_legend(figure, self.hide_legend)):
            yield figure


def _plot_bounds(panel):
    if panel.angle:
        return None
    axes = tuple(axis for axis in panel.figure.axes
                 if axis.get_visible() and not getattr(axis, "_trama_inset", False))
    if not axes or any(not axis.axison or axis.name != "rectilinear" or axis.get_aspect() != "auto"
                       or axis.get_box_aspect() is not None or axis.get_axes_locator() is not None for axis in axes):
        return None
    with _panel_figure(panel.figure, panel.size, measuring=True) as figure:
        figure.draw_without_rendering()
        bounds = axes[0].get_position().bounds
        if not all(all(isclose(a, b, abs_tol=1e-7) for a, b in zip(bounds, axis.get_position().bounds, strict=True))
                   for axis in axes[1:]):
            return None
    return axes, bounds


def _align_panels(panels, columns, alignment, measurements):
    # Work in page inches so the axes line up even when the source figure sizes and cell scales differ.
    rows, cols, bounds = defaultdict(list), defaultdict(list), {}
    for index, (panel, measured) in enumerate(zip(panels, measurements, strict=True)):
        if measured is None:
            continue
        axes, (left, bottom, width, height) = measured
        x, y, scale = panel.box
        w, h = (length * scale for length in panel.size)
        crop_l, crop_t, crop_r, crop_b = panel.crop_bounds
        origin_x, origin_y = x - crop_l * scale, y - crop_t * scale
        edges = (origin_x + left * w, origin_y + (1 - bottom) * h,
                 origin_x + (left + width) * w, origin_y + (1 - bottom - height) * h)
        if x <= edges[0] <= origin_x + crop_r * scale and y <= edges[1] <= origin_y + crop_b * scale:
            bounds[index] = (edges, axes)
        row, col = divmod(index, columns)
        rows[row].append(index)
        cols[col].append(index)

    left_by_index, bottom_by_index = {}, {}
    if alignment in ("y", "both"):
        for indices in cols.values():
            if len(indices) > 1:
                left = max(bounds[index][0][0] for index in indices)
                if left < min(bounds[index][0][2] for index in indices):
                    left_by_index.update(dict.fromkeys(indices, left))
    if alignment in ("x", "both"):
        for indices in rows.values():
            if len(indices) > 1:
                bottom = min(bounds[index][0][1] for index in indices)
                if bottom > max(bounds[index][0][3] for index in indices):
                    bottom_by_index.update(dict.fromkeys(indices, bottom))

    for index in left_by_index.keys() | bottom_by_index.keys():
        panel = panels[index]
        (left, bottom, right, top), axes = bounds[index]
        target_left = left_by_index.get(index, left)
        target_bottom = bottom_by_index.get(index, bottom)
        # Freeze every participating axes after measuring it. Renderers can otherwise rerun
        # constrained layout at a different DPI and introduce new offsets.
        x, y, scale = panel.box
        w, h = (length * scale for length in panel.size)
        crop_l, crop_t, _, _ = panel.crop_bounds
        x, y = x - crop_l * scale, y - crop_t * scale
        position = (max(0., (target_left - x) / w), min(1., 1 - (target_bottom - y) / h),
                    (right - target_left) / w, (target_bottom - top) / h)
        panels[index] = replace(panel, axes=axes, bounds=position)
    return panels


def panel_plan_steps(columns, figures, paper=AUTO_PAPER, *, panel_size="original", axis_alignment="none",
                     arrangement=PanelArrangement(), legend_reserve=(0.0, 0.0), hidden_legend_slots=()):
    """Match panel sizes and axes, yielding after each measured graph for the gallery."""

    figures = tuple(figures)
    empty_sizes = {index: tuple(size) for index, *size in arrangement.empty_sizes}
    sizes = [(empty_sizes.get(index, ())[:2] or None) if figure is EMPTY_PANEL else tuple(figure.get_size_inches())
             for index, figure in enumerate(figures)]
    fixed_sizes = [getattr(figure, "_trama_layout_picture_size", empty_sizes.get(index, ())[2:] or None)
                   for index, figure in enumerate(figures)]
    fitted_sizes = [fixed or size for fixed, size in zip(fixed_sizes, sizes, strict=True)]
    populated = [size for size in fitted_sizes if size is not None]
    if populated and panel_size == "both":
        # Reflow the graphs onto a common canvas, including any measured size retained by clearing a graph.
        common_size = tuple(max(values) for values in zip(*populated, strict=True))
        fitted_sizes = [common_size if size is not None else None for size in fitted_sizes]
        sizes = [fitted if fixed is None else size
                 for fixed, size, fitted in zip(fixed_sizes, sizes, fitted_sizes, strict=True)]
    boxes = panel_boxes(columns, fitted_sizes, paper, panel_size=panel_size, legend_reserve=legend_reserve)
    _, _, width, height = panel_cells(columns, len(sizes), paper, legend_reserve=legend_reserve)
    hidden_set = set(hidden_legend_slots)
    panels = [LayoutPanel(None if figure is EMPTY_PANEL else figure, size or (width, height), box,
                          hide_legend=(index in hidden_set))
              for index, (figure, size, box) in enumerate(zip(figures, sizes, boxes, strict=True))]
    for index, angle in arrangement.rotations:
        panels[index] = replace(panels[index], angle=angle)
    for index, *border in arrangement.borders:
        panels[index] = replace(panels[index], border=tuple(border))
    for index, *crop in arrangement.crops:
        panels[index] = replace(panels[index], crop=tuple(crop))
    for index in arrangement.clear_backgrounds:
        panels[index] = replace(panels[index], clear_background=True)
    if axis_alignment != "none" and len(panels) > 1:
        measurements = []
        for panel in panels:
            measurements.append(_plot_bounds(panel) if panel.figure is not None else None)
            yield
        panels = _align_panels(panels, columns, axis_alignment, measurements)
    width, height = page_size(columns, len(panels), paper, legend_reserve=legend_reserve)
    for index, dx, dy in arrangement.offsets:
        panel = panels[index]
        x, y, scale = panel.box
        panels[index] = replace(panel, box=(x + dx * width, y + dy * height, scale))
    for index, factor in arrangement.scales:
        panel = panels[index]
        x, y, scale = panel.box
        panels[index] = replace(panel, box=(x, y, scale * factor))
    return panels


def plan_panels(columns, figures, paper=AUTO_PAPER, *, panel_size="original", axis_alignment="none",
                arrangement=PanelArrangement(), legend_reserve=(0.0, 0.0), hidden_legend_slots=()):
    steps = panel_plan_steps(columns, figures, paper, panel_size=panel_size, axis_alignment=axis_alignment,
                             arrangement=arrangement, legend_reserve=legend_reserve,
                             hidden_legend_slots=hidden_legend_slots)
    try:
        while True:
            next(steps)
    except StopIteration as finished:
        return finished.value


def panel_rectangle(panel):
    """The graph's outer rectangle in page inches, with the origin at the top left."""
    x, y, scale = panel.box
    w, h = panel.oriented_size
    return x, y, x + w * scale, y + h * scale


def layout_labels(panels, order):
    """Use the foreground label when two panel corners coincide on the page."""
    labels = set()
    occupied = []
    for index in reversed(order):
        if panels[index].figure is None:
            continue
        x, y, _ = panels[index].box
        if not any(abs(x - left) * PT < 1 and abs(y - top) * PT < 1 for left, top in occupied):
            labels.add(index)
            occupied.append((x, y))
    return labels


def enclosing_rectangle(panels, indices):
    corners = [panel_rectangle(panels[index]) for index in indices]
    return (min(r[0] for r in corners), min(r[1] for r in corners),
            max(r[2] for r in corners), max(r[3] for r in corners))


def bounded_translation(rect, shift, page):
    """Constrain movement so the selection fits without increasing any existing overflow."""
    x, y, right, bottom = rect
    dx, dy = shift
    width, height = page
    return (min(max(dx, min(0., -x)), max(0., width - right)),
            min(max(dy, min(0., -y)), max(0., height - bottom)))


def center_on_page(panels, indices, page):
    left, top, right, bottom = enclosing_rectangle(panels, indices)
    shift = ((page[0] - left - right) / 2, (page[1] - top - bottom) / 2)
    shift = bounded_translation((left, top, right, bottom), shift, page)
    return {index: shift for index in indices}


def copy_layout_panels(layout, panels, indices):
    """Append copies in the foreground, keeping the original panel rectangles in page inches."""
    count = len(panels)
    indices = sorted(indices)
    copies = {index: count + offset for offset, index in enumerate(indices)}
    figures = [panel.figure if panel.figure is not None else EMPTY_PANEL for panel in panels]
    arrangement = layout.arrangement

    new_count = count + len(indices)
    page = page_size(layout.columns, new_count, layout.paper)
    new_empty_size = panel_cells(layout.columns, new_count, layout.paper)[2:]
    retained = {index for index, *_ in arrangement.empty_sizes}
    old_empty = [index for index, panel in enumerate(panels)
                 if panel.figure is None and index not in retained and panel.size != new_empty_size]
    if old_empty:
        # A fixed-size page can gain a row. Keep the old empty rectangles without
        # introducing larger fitting dimensions into the common-width/height calculation.
        fit_sizes = [getattr(figure, "_trama_layout_picture_size", tuple(figure.get_size_inches()))
                     for figure in figures if figure is not EMPTY_PANEL]
        fit_sizes.extend(size[2:] or size[:2] for _, *size in arrangement.empty_sizes)
        fit_size = tuple(map(float, fit_sizes[0] if fit_sizes else panels[old_empty[0]].size))
        arrangement = replace(arrangement, empty_sizes=arrangement.empty_sizes + tuple(
            (index, *map(float, panels[index].size), *fit_size) for index in old_empty))

    arrangement = arrangement.append_copies(copies)
    planned = plan_panels(layout.columns, figures + [figures[index] for index in indices], layout.paper,
                          panel_size=layout.panel_size, axis_alignment=layout.axis_alignment,
                          arrangement=arrangement)
    rect = enclosing_rectangle(panels, indices)
    step = .16
    requested = (step if rect[2] + step <= page[0] else -step,
                 step if rect[3] + step <= page[1] else -step)
    dx, dy = bounded_translation(rect, requested, page)
    targets = {index: panel.box for index, panel in enumerate(panels)}
    for index, copy in copies.items():
        x, y, scale = panels[index].box
        targets[copy] = x + dx, y + dy, scale
    arrangement = positioned(arrangement, planned, targets, page)
    links = layout.graph_links + tuple((copies[index], link) for index, link in layout.graph_links
                                      if index in copies)
    return replace(layout, panels=[*layout.panels, *(layout.panels[index] for index in indices)],
                   arrangement=arrangement, graph_links=links)


def _axis_anchor(panel, axis):
    if panel.bounds is None and panel.figure is None:
        return None
    measured = (panel.axes, panel.bounds) if panel.bounds is not None else _plot_bounds(panel)
    if measured is None:
        return None
    left, top, right, bottom = panel_rectangle(panel)
    _, (axis_x, axis_y, _, _) = measured
    crop_l, crop_t, _, _ = panel.crop_bounds
    scale = panel.box[2]
    if axis == "x":
        anchor = top + scale * (panel.size[1] * (1 - axis_y) - crop_t)
        return anchor if top <= anchor <= bottom else None
    anchor = left + scale * (panel.size[0] * axis_x - crop_l)
    return anchor if left <= anchor <= right else None


class PanelAlignmentError(ValueError):
    """The selected objects cannot be arranged with the requested operation."""


def layout_shifts(panels, objects, command):
    """Compute one page translation per selected panel, with axis positions measured from its graph."""
    boxes = [enclosing_rectangle(panels, obj) for obj in objects]
    direction = {
        "left": 0, "center": 0, "right": 0, "top": 1, "middle": 1, "bottom": 1,
        "align_x": 1, "align_y": 0, "distribute_x": 0, "distribute_y": 1,
    }[command]
    lows, highs = [box[direction] for box in boxes], [box[direction + 2] for box in boxes]
    if command.startswith("align_"):
        anchors = [_axis_anchor(panels[obj[0]], command[-1]) if len(obj) == 1 else None for obj in objects]
        if None in anchors:
            raise PanelAlignmentError("axes")
        target = max(anchors) if command == "align_x" else min(anchors)
        deltas = [target - anchor for anchor in anchors]
    elif command.startswith("distribute_"):
        gap = (max(highs) - min(lows) - sum(high - low for low, high in zip(lows, highs, strict=True)))
        if gap < -1e-8:
            raise PanelAlignmentError("space")
        gap = max(0., gap) / (len(objects) - 1)
        cursor = min(lows)
        deltas = [0.] * len(objects)
        for index in sorted(range(len(lows)), key=lows.__getitem__):
            deltas[index] = cursor - lows[index]
            cursor += highs[index] - lows[index] + gap
    elif command in {"left", "top"}:
        deltas = [min(lows) - low for low in lows]
    elif command in {"right", "bottom"}:
        deltas = [max(highs) - high for high in highs]
    else:
        center = (min(lows) + max(highs)) / 2
        deltas = [center - (low + high) / 2 for low, high in zip(lows, highs, strict=True)]
    return {index: (0., delta) if direction else (delta, 0.)
            for delta, members in zip(deltas, objects, strict=True) for index in members}


def replacement_geometry(old, replacement, page):
    """Keep the anchor, drawing scale and physical trim distances when assigning a different graph."""
    x, y, scale = old.box
    _, _, old_right, old_bottom = panel_rectangle(old)
    crop_inches = tuple(value * size * scale for value, size in zip(old.crop, old.size * 2, strict=True))
    left, top, right, bottom = crop_inches
    trim_w, trim_h = left + right, top + bottom
    _, _, width, height, c, s = rotation_bounds(*replacement.size, old.angle)
    trim_w, trim_h = abs(c) * trim_w + abs(s) * trim_h, abs(s) * trim_w + abs(c) * trim_h
    # Keep graphs on the page without increasing any existing overflow.
    scale = min(scale, (max(page[0], old_right) - x + trim_w) / width,
                (max(page[1], old_bottom) - y + trim_h) / height)
    if not scale > 0:
        raise ValueError("The replacement graph does not fit the layout.")
    crop = tuple(float(distance / (size * scale))
                 for distance, size in zip(crop_inches, replacement.size * 2, strict=True))
    if not valid_crop(crop):
        raise ValueError("The panel crop would hide the replacement graph.")
    return (x, y, scale), crop


def rotation_target(panel, box, angle, page, *, fixed):
    """Keep the center on each untouched axis and stay inside the page when possible."""
    if angle == panel.angle:
        return box
    x, y, scale = box
    width, height = (value * scale for value in panel.oriented_size)
    new_width, new_height = (value * scale for value in rotation_bounds(*panel.cropped_size, angle)[2:4])
    if not fixed[0]:
        x = min(max(0., x + (width - new_width) / 2), max(0., page[0] - new_width))
    if not fixed[1]:
        y = min(max(0., y + (height - new_height) / 2), max(0., page[1] - new_height))
    return x, y, scale


def targets_fit(panels, targets, page, *, sizes=None):
    """Check page limits without imposing the preview's pixel precision on saved values."""
    width, height = page
    for index, (x, y, scale) in targets.items():
        panel = panels[index]
        w, h = sizes.get(index, panel.oriented_size) if sizes else panel.oriented_size
        current = panel_rectangle(panel)
        if (scale <= 0 or x < min(0., current[0]) - 1e-8 or y < min(0., current[1]) - 1e-8
                or x + w * scale > max(width, current[2]) + 1e-8
                or y + h * scale > max(height, current[3]) + 1e-8):
            return False
    return True


def resized_panels(panels, indices, anchor, factor):
    """Scale a group about its opposite corner, preserving relative panel positions."""
    left, top = anchor
    targets = {}
    for index in indices:
        x, y, scale = panels[index].box
        targets[index] = left + (x - left) * factor, top + (y - top) * factor, scale * factor
    return targets


def resize_factor(anchor, corner, cursor, page):
    """Project the pointer onto the diagonal, stopping before either edge of the page."""
    x, y = anchor
    dx, dy = corner[0] - x, corner[1] - y
    if not (dx or dy):
        return 1.
    u, v = cursor[0] - x, cursor[1] - y
    result = (dx * u + dy * v) / (dx * dx + dy * dy)
    limits = [(edge - start) / delta if delta > 0 else -start / delta
              for start, delta, edge in zip(anchor, (dx, dy), page, strict=True) if delta]
    limit = max(1e-8, min(limits))
    return max(min(.05, limit), min(result, max(1., limit)))


GRID_STEP_MM = 5
SNAP_GRID_STEP = GRID_STEP_MM / MM
SNAP_TOLERANCE_PX = 6


def _landmarks(start, end):
    return start, (start + end) / 2, end


def _snap_axis(bounds, length, motion, threshold, references, *, snap_grid, snap_objects, grid_step):
    start, end = bounds
    low = min(0., -start)
    high = max(0., length - end)
    motion = min(max(motion, low), high)
    if threshold <= 0 or not (snap_grid or snap_objects):
        return motion, None
    anchors = _landmarks(start + motion, end + motion)
    eps = 1e-11
    groups = []
    if snap_objects:
        groups.append((0, references))
    if snap_grid and grid_step > 0:
        max_index = floor(length / grid_step + 1e-9)
        seen = set()
        grid_targets = []
        for anchor in anchors:
            k_low = max(0, floor((anchor - threshold - 1e-9) / grid_step))
            k_high = min(max_index, ceil((anchor + threshold + 1e-9) / grid_step))
            for k in range(k_low, k_high + 1):
                if k not in seen:
                    seen.add(k)
                    value = k * grid_step
                    grid_targets.append(length if value > length else value)
        groups.append((1, grid_targets))

    best = None
    for priority, targets in groups:
        for target in targets:
            for anchor in anchors:
                adjustment = target - anchor
                distance = abs(adjustment)
                if distance > threshold + eps:
                    continue
                proposed = motion + adjustment
                if -eps <= start + proposed and end + proposed <= length + eps:
                    if best is None:
                        best = (distance, priority, target, proposed)
                    else:
                        b_dist, b_prio, b_target, b_prop = best
                        if distance < b_dist - eps:
                            best = (distance, priority, target, proposed)
                        elif distance <= b_dist + eps:
                            if (priority < b_prio
                                    or (priority == b_prio and (target < b_target - eps
                                                               or (target <= b_target + eps and proposed < b_prop)))):
                                best = (distance, priority, target, proposed)
    if best is None:
        return motion, None
    _, _, target, proposed = best
    return min(max(proposed, low), high), target


def snap_box(rect, references, shift, page, *, tolerance=(0., 0.), snap_grid=False, snap_objects=False,
             grid_step=0.):
    """Snap a bounding box translation on X and Y independently without exceeding page bounds."""
    tol_x, tol_y = (tolerance, tolerance) if isinstance(tolerance, (int, float)) else tolerance
    width, height = page
    refs_x = (*_landmarks(0., width),
              *(coord for box in references for coord in _landmarks(box[0], box[2]))) if snap_objects else ()
    refs_y = (*_landmarks(0., height),
              *(coord for box in references for coord in _landmarks(box[1], box[3]))) if snap_objects else ()
    dx, guide_x = _snap_axis((rect[0], rect[2]), width, shift[0], tol_x, refs_x,
                             snap_grid=snap_grid, snap_objects=snap_objects, grid_step=grid_step)
    dy, guide_y = _snap_axis((rect[1], rect[3]), height, shift[1], tol_y, refs_y,
                             snap_grid=snap_grid, snap_objects=snap_objects, grid_step=grid_step)
    return (dx, dy), (guide_x, guide_y)


def snap_translation(panels, selected, shift, page, *, tolerance=(0., 0.), snap_grid=False, snap_objects=False,
                     grid_step=SNAP_GRID_STEP):
    """Snap the selected panels' enclosing box against the 5 mm grid, page, and non-selected panels."""
    if not selected:
        return (0., 0.), (None, None)
    selected = set(selected)
    rect = enclosing_rectangle(panels, selected)
    if not (snap_grid or snap_objects):
        return bounded_translation(rect, shift, page), (None, None)
    references = [panel_rectangle(panel) for index, panel in enumerate(panels) if index not in selected]
    return snap_box(rect, references, shift, page, tolerance=tolerance,
                    snap_grid=snap_grid, snap_objects=snap_objects, grid_step=grid_step)
