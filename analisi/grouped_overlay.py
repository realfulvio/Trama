"""Paint bars from independent value axes in series order within shared slots."""
from matplotlib.axes import Axes
from matplotlib.transforms import BboxBase


class GroupedOverlayAxes(Axes):
    """Keep data artists on their value axis while composing the shared drawing."""

    def draw(self, renderer):
        self._composing_overlay = True
        try:
            super().draw(renderer)
        finally:
            self._composing_overlay = False

    def get_children(self):
        children = super().get_children()
        if getattr(self, "_composing_overlay", False):
            deferred = getattr(self, "_overlay_deferred", ())
            return [child for child in children if child not in deferred] + getattr(self, "_overlay_received", [])
        return children


class _BarClip(BboxBase):
    """Intersect the axes clip with a value boundary at the current zoom/DPI."""

    def __init__(self, patch, boundary, end):
        super().__init__()
        self.base = patch.axes.bbox
        self.transform = patch.axes.get_yaxis_transform()
        self.boundary = boundary
        self.end = end
        self.set_children(self.base, self.transform)

    def get_points(self):
        points = self.base.get_points().copy()
        boundary, end = self.transform.transform([(0., self.boundary), (0., self.end)])[:, 1]
        cut = min(max(boundary, points[0, 1]), points[1, 1])
        if boundary == end:
            points[:, 1] = cut
        elif end > boundary:
            points[0, 1] = cut
        else:
            points[1, 1] = cut
        return points


def compose_dual_bars(handles, layers, primary, right, baseline):
    """Clip shorter-bar overlaps per scale, then paint across scales in series order."""
    slots = {}
    marked = set()
    for name, handle in handles.items():
        for patch in getattr(handle, "patches", ()):
            location = patch.get_x()
            slots.setdefault(location, []).append(patch)
            if name in layers:
                marked.add(location)
    mixed = {x for x in marked if len({bar.axes for bar in slots[x]}) > 1}
    if not mixed:
        return

    forwarded = []
    for location in mixed:
        bars = slots[location]
        bands = {}
        for order, patch in enumerate(bars):
            axis = patch.axes
            origin = (baseline or 1.) if axis.get_yscale() == "log" else baseline
            ends = (patch.get_y(), patch.get_y() + patch.get_height())
            start, end = sorted(ends, key=lambda value: abs(value - origin))
            bands.setdefault((axis, end >= origin), []).append((abs(end - origin), order, start, end, patch))
            patch.set_zorder(2.5 + .4 * (len(bars) - order) / len(bars))
            patch._tramastat_overlay_host = primary
            if axis is right:
                forwarded.append(patch)
        for (_, positive), records in bands.items():
            previous = None
            for _, _, start, end, patch in sorted(records):
                if previous is not None and (previous > start if positive else previous < start):
                    patch.set_clip_box(_BarClip(patch, previous, end))
                previous = end

    # Intervals and observations use their own transforms above both sets of fills.
    for index, handle in enumerate(handles.values()):
        series = handle._tramastat_grouped_series
        error = series["errorbar"]
        if error is not None:
            for artist in error.get_children():
                artist.set_zorder(3 + .4 * (len(handles) - index) / len(handles))
                if artist.axes is right:
                    forwarded.append(artist)
        points = series["points"]
        if points is not None and points.axes is right:
            forwarded.append(points)
    right._overlay_deferred = set(forwarded)
    primary._overlay_received = forwarded
