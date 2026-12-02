"""Vector tiles for grouped bars and their legend keys (dimensions in points)."""
from functools import lru_cache

import numpy as np
from matplotlib.path import Path
from matplotlib.patheffects import AbstractPathEffect
from matplotlib.transforms import Affine2D, Bbox, IdentityTransform


@lru_cache(maxsize=24)
def tile_path(name):
    y, x = np.indices((8, 8))
    if name == "checker":
        mask = (x // 4 + y // 4) % 2 == 0
    elif name in ("brick", "dark_brick"):
        mortar = (y % 4 == 0) | ((x + 4 * (y // 4)) % 8 == 0)
        mask = mortar if name == "brick" else ~mortar
    elif name == "weave":
        mask = ((x + y) % 8 < 2) | ((x - y) % 8 < 2)
    elif name == "flecks":
        mask = ((x + y) % 4 == 0) & (y % 4 < 2)
    elif name == "sprigs":
        mask = ((x % 4 == 0) & (y % 4 < 3)) | ((y % 4 == 2) & (x % 4 < 3))
    elif name == "bands_down":
        mask = (x + y) % 8 < 3
    elif name == "bands_up":
        mask = (x - y) % 8 < 3
    elif name == "bands_vertical":
        mask = x % 8 < 4
    elif name == "bands_horizontal":
        mask = y % 8 < 4
    elif name == "blocks":
        mask = (x % 8 < 6) & (y % 8 < 6)
    else:
        raise ValueError(f"Unknown bar pattern {name}")
    # Join adjacent ink pixels into strips. One cached vector tile is repeated by the backend.
    strips = []
    for row, values in enumerate(mask):
        edges = np.flatnonzero(np.diff(values, prepend=False, append=False))
        for left, right in edges.reshape(-1, 2):
            strips.append([(left, row), (right, row), (right, row + 1), (left, row + 1)])
    return Path.make_compound_path_from_polys(np.asarray(strips, dtype=float))


class BarTile(AbstractPathEffect):
    def __init__(self, name, color):
        self.name = name
        self.color = color

    def draw_path(self, renderer, gc, tpath, affine, rgbFace=None):
        box = tpath.get_extents(affine)
        clip = gc.get_clip_rectangle()
        if clip is not None:
            box = Bbox.intersection(box, clip)
        if box is None or box.width <= 0 or box.height <= 0:
            return
        if not self.color[3]:
            renderer.draw_path(gc, tpath, affine, rgbFace)
            return
        if rgbFace is not None:
            face = renderer.new_gc()
            try:
                face.copy_properties(gc)
                face.set_linewidth(0)
                renderer.draw_path(face, tpath, affine, rgbFace)
            finally:
                face.restore()
        unit = renderer.points_to_pixels(0.85)
        pitch = 8 * unit
        xs = np.arange(np.floor(box.x0 / pitch), np.ceil(box.x1 / pitch)) * pitch
        ys = np.arange(np.floor(box.y0 / pitch), np.ceil(box.y1 / pitch)) * pitch
        positions = Path(np.stack(np.meshgrid(xs, ys), axis=-1).reshape(-1, 2))
        ink = renderer.new_gc()
        try:
            ink.copy_properties(gc)
            ink.set_clip_rectangle(box)
            ink.set_linewidth(0)
            ink.set_antialiased(False)
            renderer.draw_markers(ink, tile_path(self.name), Affine2D().scale(unit),
                                  positions, IdentityTransform(), self.color)
        finally:
            ink.restore()
        if gc.get_linewidth():
            renderer.draw_path(gc, tpath, affine)
