"""Interactive preview for File → Export multiple figures…, isolated from the published figures.

The preview renders the *real* exporter at a resolution bounded by the preview widget and its device pixel
ratio.  Graphs and layouts are rendered through their existing export paths (``export_figure`` and
``Project.export_layout``), with every live figure state saved and restored around the call, into a private
temporary folder that is always removed.  Nothing is written to the destination folder and the project,
figures, selection and export validation are never changed by the preview.

The panel groups rapid changes with a short timer and a request id; a response that belongs to an older
request or to a closed dialog is discarded.  Requests are cached in memory with a byte limit and keys that
include content, final dimensions, preview resolution and relevant options.  Rendering runs on the GUI
thread (Matplotlib figures belong to it), so no Matplotlib object is shared with a worker.
"""
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import math
import shutil
import tempfile
import time
from pathlib import Path

from matplotlib.figure import Figure
from PySide6.QtCore import QEvent, QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from analisi import figure_export as fe
from analisi.i18n import active_language, ui

from . import theme
from .theme import fit_dialog

# The export entry points used by the preview are captured once.  Patching the dialog's exporter in a test
# (for example to simulate an export failure) must not change how the preview draws itself.
_PREVIEW_EXPORT_FIGURE = fe.export_figure

PREVIEW_DELAY_MS = 60
MAX_PREVIEW_SIDE = 1600
MAX_PREVIEW_PIXELS = 2_500_000
CACHE_BYTE_LIMIT = 24 * 1024 * 1024
MIN_PREVIEW_DPI = 72
MAX_PREVIEW_DPI = 1200
CHECKER_SIZE = 8

_TEXT = {
    "preview": ("Preview", "Anteprima"),
    "name": ("Figure", "Figura"),
    "title": ("Figure title: {title}", "Titolo della figura: {title}"),
    "meta": ("{kind} · {format} · {selection}", "{kind} · {format} · {selection}"),
    "kind_graph": ("Graph", "Grafico"), "kind_layout": ("Layout", "Layout"),
    "selected": ("Included in the batch", "Inclusa nel lotto"),
    "unselected": ("Not included", "Esclusa dal lotto"),
    "unavailable": ("Not exportable", "Non esportabile"),
    "size_png": ("{width:.1f} × {height:.1f} mm · {pw} × {ph} px",
                 "{width:.1f} × {height:.1f} mm · {pw} × {ph} px"),
    "size_vector": ("{width:.1f} × {height:.1f} mm", "{width:.1f} × {height:.1f} mm"),
    "size_none": ("—", "—"),
    "fit": ("Fit", "Adatta"), "zoom": ("Zoom", "Ingrandisci"),
    "fit_tip": ("Fit the preview to the panel, keeping the aspect ratio.",
                "Adatta l'anteprima al pannello mantenendo le proporzioni."),
    "zoom_tip": ("Open the enlarged preview; closing returns to the same row and focus.",
                 "Apri l'anteprima ingrandita; alla chiusura torni alla stessa riga e al focus."),
    "zoom_title": ("Enlarged preview — {name}", "Anteprima ingrandita — {name}"),
    "reduce": ("Reduce", "Riduci"),
    "close": ("Close", "Chiudi"),
    "updating": ("Updating preview…", "Aggiornamento dell'anteprima…"),
    "no_preview": ("No preview for this figure.", "Nessuna anteprima per questa figura."),
    "preview_error": ("Preview could not be drawn: {error}",
                      "Impossibile disegnare l'anteprima: {error}"),
    "zoom_error": ("The enlarged preview could not be drawn: {error}",
                   "Impossibile disegnare l'anteprima ingrandita: {error}"),
    "raster_preview": ("Raster preview; export remains vector. Pixel dimensions do not apply.",
                       "Anteprima raster; l'esportazione resta vettoriale. Le misure in pixel non si applicano."),
    "checker_note": ("The checkerboard marks transparency and is not part of the exported file.",
                     "Il controllo a scacchi indica la trasparenza e non fa parte del file esportato."),
    "size_note": ("Final size of the exported file.", "Dimensione finale del file esportato."),
    "preview_accessible": ("Preview of {name}", "Anteprima di {name}"),
    "zoom_accessible": ("Enlarged preview of {name}", "Anteprima ingrandita di {name}"),
    "image_note": ("Rendered at {width} × {height} px for this panel; the export uses its own resolution.",
                   "Disegnata a {width} × {height} px per questo pannello; l'esportazione usa la propria risoluzione."),
    "preview_panel_accessible": ("Preview and final measurements", "Anteprima e misure finali"),
    "message_accessible": ("Preview message", "Messaggio dell'anteprima"),
    "dimensions_accessible": ("Final measurements", "Misure finali"),
    "zoom_body": ("Enlarged preview of the current row. Closing returns to the same row and focus.",
                  "Anteprima ingrandita della riga corrente. Alla chiusura torni alla stessa riga e al focus."),
}


def text(key, **values):
    english, italian = _TEXT[key]
    value = italian if active_language() == "it" else english
    return value.format(**values) if values else value


def format_label(value):
    return {"png": "PNG", "svg": "SVG", "pdf": "PDF"}.get(str(value).lower(), str(value).upper())


def kind_label(row):
    return text("kind_graph") if row.kind == "Graph" else text("kind_layout")


def figure_title(project, row):
    """The title shown inside the figure; falls back to the sheet name when the figure carries none."""
    kind, key = row.ref
    try:
        if kind == "graph":
            run = project.runs[key]
            figure = None if run.result is None else run.result.figure
        else:
            # The layout page title is the layout name; composing the page just to read it would
            # temporarily reflow the live panels (and must stay inside isolated_figures).
            figure = None
    except Exception:
        figure = None
    if figure is not None:
        title = (figure.get_suptitle() or "").strip()
        if not title:
            for axes in figure.axes:
                candidate = (axes.get_title() or "").strip()
                if candidate:
                    title = candidate
                    break
        if title:
            return title
    return row.name


def _array_digest(digest, values):
    try:
        import numpy as np
        array = np.asarray(values)
        if array.dtype == object:
            digest.update(repr(array.tolist()).encode("utf-8", "replace"))
        else:
            digest.update(repr((array.shape, array.dtype.str)).encode())
            digest.update(np.ascontiguousarray(array).view("uint8"))
    except Exception:
        digest.update(repr(values).encode("utf-8", "replace")[:4096])


def figure_signature(figure):
    """Cheap content signature of a graph: artists, data, labels, limits and size."""
    digest = hashlib.blake2b(digest_size=16)
    digest.update(repr(tuple(float(v) for v in figure.get_size_inches())).encode())
    digest.update(repr(getattr(figure, "_suptitle", None).get_text() if getattr(figure, "_suptitle", None) else "").encode("utf-8", "replace"))
    digest.update(str(len(figure.axes)).encode())
    for axes in figure.axes[:12]:
        digest.update(repr((axes.get_title(), axes.get_xlabel(), axes.get_ylabel(), axes.get_xscale(),
                            axes.get_yscale())).encode("utf-8", "replace"))
        digest.update(repr((tuple(float(v) for v in axes.get_xlim()), tuple(float(v) for v in axes.get_ylim()))).encode())
        digest.update(repr((axes.axison, axes.get_visible())).encode())
        digest.update(repr((len(axes.lines), len(axes.collections), len(axes.patches), len(axes.texts),
                            len(axes.images))).encode())
        for line in axes.lines[:40]:
            digest.update(repr((line.get_visible(), line.get_label(), line.get_color(), line.get_linestyle(),
                                line.get_linewidth(), line.get_marker())).encode("utf-8", "replace"))
            _array_digest(digest, line.get_xdata(orig=False))
            _array_digest(digest, line.get_ydata(orig=False))
        for collection in axes.collections:
            digest.update(repr((collection.get_visible(), type(collection).__name__)).encode())
            # A scatter can change its appearance without changing offsets or
            # scalar data. Include all points, even when NumPy abbreviates repr.
            for field in ("offsets", "array", "facecolors", "edgecolors", "linewidths", "sizes"):
                getter = getattr(collection, "get_" + field, None)
                if getter is not None:
                    digest.update(field.encode())
                    _array_digest(digest, getter())
        for patch in axes.patches[:20]:
            digest.update(repr((type(patch).__name__, patch.get_visible(), patch.get_facecolor(),
                                patch.get_edgecolor(), patch.get_hatch(), patch.get_alpha())).encode("utf-8", "replace"))
            try:
                digest.update(repr(tuple(float(v) for v in patch.get_height()) if hasattr(patch, "get_height") else patch.get_xy()).encode())
            except Exception:
                pass
        for artist in axes.texts[:20]:
            digest.update(repr((artist.get_text(), artist.get_visible(), artist.get_position())).encode("utf-8", "replace"))
        legend = axes.get_legend()
        if legend is not None:
            digest.update(b"legend")
            for item in [legend.get_title(), *legend.get_texts()]:
                digest.update(repr((item.get_text(), item.get_visible())).encode("utf-8", "replace"))
    return digest.hexdigest()


def layout_signature(project, layout):
    digest = hashlib.blake2b(digest_size=16)
    digest.update(repr((layout.name, layout.columns, tuple(layout.panels), layout.paper, layout.background,
                        layout.panel_size, layout.axis_alignment, layout.arrangement, layout.legend,
                        len(layout.tables), project.layout_panel_refs(layout))).encode("utf-8", "replace"))
    try:
        figures = project.layout_figures(layout)
    except Exception:
        figures = None
    if figures is not None:
        for index, figure in enumerate(figures):
            digest.update(str(index).encode())
            if isinstance(figure, Figure):
                digest.update(figure_signature(figure).encode())
            else:
                digest.update(repr(type(figure).__name__).encode())
    try:
        digest.update(repr(project.table_specs(layout.tables)).encode("utf-8", "replace"))
    except Exception:
        digest.update(b"tables")
    return digest.hexdigest()


def content_signature(project, row):
    """Identity and content of the preview subject: never by title, always by type and key."""
    kind, key = row.ref
    digest = hashlib.blake2b(digest_size=16)
    digest.update(repr((kind, key, row.kind, row.name, tuple(float(v) for v in row.size), project.revision)).encode("utf-8", "replace"))
    try:
        if kind == "graph":
            run = project.runs[key]
            figure = None if run.result is None else run.result.figure
            if figure is not None:
                digest.update(figure_signature(figure).encode())
            else:
                digest.update(b"missing-figure")
        elif kind == "layout":
            digest.update(layout_signature(project, project.layouts[key]).encode())
    except Exception:
        digest.update(f"fallback-{id(kind)}-{key}".encode())
    return digest.hexdigest()


def plan_signature(plan, settings):
    return (plan["format"], float(plan["width_mm"]), float(plan["height_mm"]), plan["dpi"],
            tuple(plan["pixels"]) if plan["pixels"] else None, bool(plan["transparent"]),
            (settings or {}).get("svg_text"))


# -- isolated figure state ---------------------------------------------------------------------------

def save_figure_state(figure):
    """State the export paths may touch: size, DPI, canvas, layout engine, subplot grid and axes geometry."""
    axes = []
    for axes_obj in figure.axes:
        axes.append((axes_obj, tuple(float(v) for v in axes_obj.get_position(original=True).bounds),
                     tuple(float(v) for v in axes_obj.get_position().bounds), axes_obj.get_in_layout(),
                     tuple(float(v) for v in axes_obj.get_xlim()), tuple(float(v) for v in axes_obj.get_ylim()),
                     bool(axes_obj.get_autoscalex_on()), bool(axes_obj.get_autoscaley_on())))
    subplot = {name: getattr(figure.subplotpars, name) for name in ("left", "right", "bottom", "top", "wspace", "hspace")}
    return {"size": tuple(float(v) for v in figure.get_size_inches()), "dpi": figure.dpi, "canvas": figure.canvas,
            "engine": figure.get_layout_engine(), "subplot": subplot, "axes": axes}


def restore_figure_state(figure, state):
    if figure.get_layout_engine() is not state["engine"]:
        figure.set_layout_engine(state["engine"])
    figure.set_size_inches(state["size"], forward=False)
    figure.dpi = state["dpi"]
    figure.set_canvas(state["canvas"])
    figure.subplotpars.update(**state["subplot"])
    for axes_obj, original, active, in_layout, xlim, ylim, auto_x, auto_y in state["axes"]:
        axes_obj.set_position(original, which="original")
        axes_obj.set_position(active, which="active")
        axes_obj.set_in_layout(in_layout)
        if tuple(float(v) for v in axes_obj.get_xlim()) != xlim:
            axes_obj.set_xlim(xlim, emit=False, auto=None)
        if tuple(float(v) for v in axes_obj.get_ylim()) != ylim:
            axes_obj.set_ylim(ylim, emit=False, auto=None)
        axes_obj.set_autoscalex_on(auto_x)
        axes_obj.set_autoscaley_on(auto_y)


@contextmanager
def isolated_figures(figures):
    """Save and restore every live figure the real exporter touches, even when it raises."""
    unique = []
    seen = set()
    for figure in figures:
        if isinstance(figure, Figure) and id(figure) not in seen:
            seen.add(id(figure))
            unique.append(figure)
    states = [(figure, save_figure_state(figure)) for figure in unique]
    try:
        yield
    finally:
        for figure, state in states:
            restore_figure_state(figure, state)


# -- preview image resolution and scaling ------------------------------------------------------------

def fit_rect(bounds, aspect):
    """Largest rectangle of ``aspect`` (width / height) centred in ``bounds``, preserving proportions."""
    width, height = max(1, bounds.width()), max(1, bounds.height())
    if aspect <= 0:
        return QRect(bounds.x(), bounds.y(), width, height)
    if width / height > aspect:
        w = max(1, int(round(height * aspect)))
        return QRect(bounds.x() + (width - w) // 2, bounds.y(), w, height)
    h = max(1, int(round(width / aspect)))
    return QRect(bounds.x(), bounds.y() + (height - h) // 2, width, h)


def preview_target(plan, image_width, image_height, dpr=1.0):
    """Physical pixels for the preview raster: bounded by the image area and DPR, never by the final DPI."""
    aspect = plan["width_mm"] / plan["height_mm"] if plan["height_mm"] else 1.0
    physical_w = max(1, int(round(max(1, image_width) * dpr)))
    physical_h = max(1, int(round(max(1, image_height) * dpr)))
    if physical_w / physical_h > aspect:
        target_w = int(round(physical_h * aspect))
    else:
        target_w = physical_w
    target_w = max(1, min(MAX_PREVIEW_SIDE, target_w))
    target_h = max(1, int(round(target_w / aspect)))
    if target_h > MAX_PREVIEW_SIDE:
        target_h = MAX_PREVIEW_SIDE
        target_w = max(1, int(round(target_h * aspect)))
    if target_w * target_h > MAX_PREVIEW_PIXELS:
        scale = (MAX_PREVIEW_PIXELS / float(target_w * target_h)) ** 0.5
        target_w = max(1, int(target_w * scale))
        target_h = max(1, int(round(target_w / aspect)))
    dpi = int(round(target_w / (plan["width_mm"] / fe.MM)))
    dpi = max(MIN_PREVIEW_DPI, min(MAX_PREVIEW_DPI, dpi))
    # Rounding to an integer DPI can grow the raster past either bound.
    # Test the actual pixel counts with the same rounding as plan_export.
    for dpi in range(dpi, MIN_PREVIEW_DPI - 1, -1):
        pixels = [math.floor(plan[side] * dpi / fe.MM + .5) for side in ("width_mm", "height_mm")]
        if max(pixels) <= MAX_PREVIEW_SIDE and pixels[0] * pixels[1] <= MAX_PREVIEW_PIXELS:
            break
    return {"target_px": (target_w, target_h), "dpi": dpi, "pixels": pixels}


def preview_settings(plan, target):
    """Settings that make the real exporter draw the preview at the bounded resolution."""
    return {"format": "png", "width_mm": plan["width_mm"], "dpi": target["dpi"],
            "transparent": bool(plan["transparent"])}


@dataclass
class PreviewRender:
    image: QImage
    metrics: dict = field(default_factory=dict)
    elapsed_ms: float = 0.0
    preview_dpi: int = 0
    target_px: tuple = (0, 0)


def _content_metrics(image):
    """Actual content area in the raster (non-transparent or non-background pixels), not the container."""
    try:
        import numpy as np
        rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
        width, height = rgba.width(), rgba.height()
        raw = np.frombuffer(rgba.constBits(), dtype=np.uint8).reshape((height, rgba.bytesPerLine()))[:, :width * 4]
        pixels = raw.reshape((height, width, 4))
        if int(pixels[..., 3].min()) < 250:
            mask = pixels[..., 3] > 8
        else:
            background = pixels[0, 0, :3].astype(np.int16)
            mask = np.abs(pixels[..., :3].astype(np.int16) - background).max(axis=2) > 8
        count = int(mask.sum())
        if count == 0:
            return {"content_bbox_px": None, "content_pixels": 0, "content_bbox_area_px": 0}
        ys, xs = np.where(mask)
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        return {"content_bbox_px": [x0, y0, x1 - x0, y1 - y0], "content_pixels": count,
                "content_bbox_area_px": (x1 - x0) * (y1 - y0)}
    except Exception:
        return {"content_bbox_px": None, "content_pixels": 0, "content_bbox_area_px": 0}


def _plot_metrics(project, row, plan, target):
    """Axes rectangle of a graph at the preview size, measured on an isolated copy (never the live figure)."""
    if row.kind != "Graph":
        return {}
    kind, key = row.ref
    try:
        import copy
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        run = project.runs[key]
        figure = run.result.figure
        clone = copy.deepcopy(figure, {id(figure.canvas): None})
        FigureCanvasAgg(clone)
        clone.set_size_inches(plan["width_mm"] / fe.MM, plan["height_mm"] / fe.MM, forward=False)
        clone.set_dpi(target["dpi"])
        clone.canvas.draw()
        renderer = clone.canvas.get_renderer()
        height = int(round(plan["height_mm"] * target["dpi"] / fe.MM))
        panels = []
        for axes in clone.axes:
            if not axes.get_visible() or getattr(axes, "_trama_inset", False):
                continue
            try:
                box = axes.get_window_extent(renderer)
            except Exception:
                continue
            x0, y0 = float(box.x0), height - float(box.y1)
            w, h = float(box.width), float(box.height)
            panels.append([int(round(x0)), int(round(y0)), int(round(w)), int(round(h))])
        if not panels:
            return {}
        total = sum(panel[2] * panel[3] for panel in panels)
        return {"plot_bboxes_px": panels, "plot_area_px": total}
    except Exception:
        return {}


def render_preview(project, row, plan, image_width, image_height, dpr=1.0, *, zoom=False):
    """Render the real exporter into a private temporary folder and return the raw preview raster.

    The live figure state is restored in ``finally`` and the private folder is removed even on error.
    Raises on any export/render failure so the caller can show an explicit preview error without touching
    batch validation.
    """
    target = preview_target(plan, image_width, image_height, dpr)
    settings = preview_settings(plan, target)
    kind, key = row.ref
    started = time.perf_counter()
    temp_root = Path(tempfile.mkdtemp(prefix="trama-batch-preview-"))
    try:
        path = temp_root / "preview.png"
        if kind == "graph":
            run = project.runs[key]
            figure = None if run.result is None else run.result.figure
            if figure is None:
                raise ValueError("The figure is not available.")
            with isolated_figures([figure]):
                _PREVIEW_EXPORT_FIGURE(figure, path, settings)
            area = {"plot_bboxes_px": None, "plot_area_px": None}
        elif kind == "layout":
            layout = project.layouts[key]
            figures = project.layout_figures(layout)
            if figures is None:
                raise ValueError(ui("Recalculate the layout panels before exporting the layout."))
            live = [figure for figure in figures if isinstance(figure, Figure)]
            with isolated_figures(live):
                project.export_layout(layout, path, settings)
            area = {"plot_bboxes_px": None, "plot_area_px": None}
        else:
            raise ValueError("This kind of figure has no preview.")
        data = path.read_bytes()
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
    elapsed = (time.perf_counter() - started) * 1000.0
    image = QImage.fromData(data, "PNG")
    if image.isNull():
        raise ValueError("The exporter did not produce a readable preview image.")
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    metrics = {
        "raster_px": [image.width(), image.height()],
        "target_px": list(target["target_px"]),
        "preview_dpi": target["dpi"],
        "plan_pixels": list(plan["pixels"]) if plan["pixels"] else None,
        "plan_mm": [round(plan["width_mm"], 6), round(plan["height_mm"], 6)],
        "transparent": bool(plan["transparent"]),
        "zoom": bool(zoom),
        "render_ms": round(elapsed, 3),
        "plot_area_px": None,
        "plot_bboxes_px": None,
    }
    metrics.update(_content_metrics(image))
    metrics.update(_plot_metrics(project, row, plan, target))
    return PreviewRender(image=image, metrics=metrics, elapsed_ms=elapsed, preview_dpi=target["dpi"],
                         target_px=target["target_px"])


# -- widgets -----------------------------------------------------------------------------------------

class BatchPreviewCanvas(QWidget):
    """Paints the raw preview raster fitted in the widget, with a subtle checkerboard only for transparency.

    ``image()`` returns the raw raster without checkerboard, frame or outside text, which is what automated
    visual checks inspect.
    """

    resized = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._image = None
        self._transparent = False
        self._message = ""
        self.setMinimumSize(220, 96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAccessibleName(text("preview"))

    def sizeHint(self):
        return QSize(460, 300)

    def image(self):
        return self._image

    def raster(self):
        return self._image

    def set_image(self, image, transparent=False):
        self._image = image
        self._transparent = bool(transparent)
        self.update()

    def clear(self):
        self._image = None
        self._message = ""
        self.update()

    def image_rect(self):
        """The rectangle in widget coordinates where the fitted image is actually drawn."""
        return self.fit_rect()

    def fit_rect(self):
        if self._image is None or self._image.isNull():
            return self.rect()
        bounds = self.rect().adjusted(8, 8, -8, -8)
        if bounds.width() <= 0 or bounds.height() <= 0:
            bounds = self.rect()
        aspect = self._image.width() / max(1, self._image.height())
        return fit_rect(bounds, aspect)

    def _paint_checker(self, painter, rect):
        painter.save()
        painter.setClipRect(rect)
        # The transparency grid represents the empty (transparent) area, not a UI surface: exported graphs
        # and layouts carry dark ink on transparency, so the grid stays light and discreet even in the dark
        # theme; the surrounding frame still uses the active theme tokens.
        light = QColor(theme.LIGHT["panel"])
        dark = QColor(theme.LIGHT["hover"])
        for row, y in enumerate(range(rect.top(), rect.bottom() + 1, CHECKER_SIZE)):
            for column, x in enumerate(range(rect.left(), rect.right() + 1, CHECKER_SIZE)):
                painter.fillRect(x, y, CHECKER_SIZE, CHECKER_SIZE, light if (row + column) % 2 == 0 else dark)
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme.T["panel2"]))
        image = self._image
        if image is None or image.isNull():
            painter.setPen(QColor(theme.T["text2"]))
            painter.drawText(self.rect().adjusted(12, 12, -12, -12),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._message)
            painter.end()
            return
        rect = self.fit_rect()
        if self._transparent:
            self._paint_checker(painter, rect)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(rect, image)
        painter.setPen(QColor(theme.T["border"]))
        painter.drawRect(rect.adjusted(0, 0, -1, -1))
        painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class BatchPreviewZoomDialog(QDialog):
    """Enlarged view of the current preview; closing returns to the same row and focus in the batch dialog."""

    def __init__(self, parent, panel, *, name, title, meta, size_text, note, image, transparent):
        super().__init__(parent)
        self.panel = panel
        self.ref = panel.current_ref()
        self.zoom_ready = False
        self.zoom_error = ""
        self.last_metrics = None
        self.setWindowTitle(text("zoom_title", name=name))
        self.setAccessibleName(text("zoom_accessible", name=name))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        self.name_label = QLabel(name)
        self.name_label.setWordWrap(True)
        self.name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = self.name_label.font()
        font.setBold(True)
        self.name_label.setFont(font)
        layout.addWidget(self.name_label)
        self.title_label = QLabel(text("title", title=title))
        self.title_label.setWordWrap(True)
        self.title_label.setObjectName("muted")
        layout.addWidget(self.title_label)
        self.meta_label = QLabel(meta)
        self.meta_label.setWordWrap(True)
        self.meta_label.setObjectName("muted")
        layout.addWidget(self.meta_label)
        self.canvas = BatchPreviewCanvas(self)
        self.canvas.setAccessibleName(text("zoom_accessible", name=name))
        self.canvas.setAccessibleDescription(text("zoom_body"))
        self.canvas.set_image(image, transparent)
        self._transparent = bool(transparent)
        self.canvas.message = ""
        layout.addWidget(self.canvas, 1)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setObjectName("errorBanner")
        self.message.setVisible(False)
        layout.addWidget(self.message)
        self.note = QLabel(note)
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.note.setVisible(bool(note))
        layout.addWidget(self.note)
        self.size_label = QLabel(size_text)
        self.size_label.setWordWrap(True)
        layout.addWidget(self.size_label)
        footer = QHBoxLayout()
        footer.addStretch(1)
        self.fit_button = QPushButton(text("fit"))
        self.fit_button.setObjectName("previewFit")
        self.fit_button.setToolTip(text("fit_tip"))
        self.fit_button.setAutoDefault(False)
        self.fit_button.clicked.connect(self._fit)
        footer.addWidget(self.fit_button)
        self.close_button = QPushButton(text("reduce"))
        self.close_button.setObjectName("primary")
        self.close_button.setToolTip(text("zoom_tip"))
        self.close_button.setDefault(True)
        self.close_button.clicked.connect(self.reject)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        for button in self.findChildren(QPushButton):
            if button is not self.close_button:
                button.setAutoDefault(False)
        parent_window = parent
        while parent_window is not None and not callable(getattr(parent_window, "show_shortcuts", None)):
            parent_window = parent_window.parentWidget()
        if parent_window is not None:
            QShortcut(QKeySequence("F1"), self, parent_window.show_shortcuts)
        fit_dialog(self, 1180, 820)

    def _fit(self):
        self.canvas.update()
        self.canvas.setFocus()

    def set_image(self, image, metrics=None):
        self.canvas.set_image(image, self._transparent)
        if metrics is not None:
            self.last_metrics = dict(metrics)
        self.zoom_ready = True
        self.zoom_error = ""
        self.message.setVisible(False)
        self.canvas.update()

    def set_error(self, message):
        self.zoom_error = message
        self.message.setText(message)
        self.message.setVisible(True)
        self.zoom_ready = True

    def raster(self):
        return self.canvas.image()

    def image(self):
        return self.canvas.image()

    def reject(self):
        self.panel._zoom_closed(self)
        super().reject()

    def closeEvent(self, event):
        self.panel._zoom_closed(self)
        super().closeEvent(event)


class BatchPreviewPanel(QFrame):
    """Preview of the current row, its metadata and the Fit/Zoom controls.

    The dialog calls ``set_target`` with the current row, the parsed settings, the export plan (or the
    translated problem).  The panel debounces and renders the real exporter; switching checks, folder or
    file names never triggers a new render.
    """

    rendered = Signal(str)
    failed = Signal(str)
    zoomClosed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAccessibleName(text("preview_panel_accessible"))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._closed = False
        self._active = True
        self._project = None
        self._row = None
        self._settings = None
        self._fmt = "png"
        self._plan = None
        self._problem = ""
        self._problem_kind = ""
        self._checked = False
        self._content_sig = ""
        self._request_id = 0
        self._pending = None
        self._state = "empty"
        self._image = None
        self._image_key = None
        self._shown_ref = None
        self._last_render = None
        self._last_target = None
        self._render_count = 0
        self._cache_hits = 0
        self._cache = OrderedDict()
        self._cache_bytes = 0
        self.cache_limit_bytes = CACHE_BYTE_LIMIT
        self._zoom_dialog = None
        self._zoom_ref = None
        self._zoom_request_id = 0
        self._zoom_timer = QTimer(self)
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.timeout.connect(self._render_zoom_pending)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(PREVIEW_DELAY_MS)
        self._timer.timeout.connect(self._render_pending)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(5)
        header = QHBoxLayout()
        self.name_label = QLabel()
        self.name_label.setWordWrap(True)
        self.name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = self.name_label.font()
        font.setBold(True)
        self.name_label.setFont(font)
        self.name_label.setObjectName("previewName")
        header.addWidget(self.name_label, 1)
        self.fit_button = QPushButton(text("fit"))
        self.fit_button.setObjectName("previewFit")
        self.fit_button.setAccessibleName(text("fit"))
        self.fit_button.setToolTip(text("fit_tip"))
        self.fit_button.setAutoDefault(False)
        self.fit_button.clicked.connect(self.fit)
        header.addWidget(self.fit_button)
        self.zoom_button = QPushButton(text("zoom"))
        self.zoom_button.setObjectName("previewZoom")
        self.zoom_button.setAccessibleName(text("zoom"))
        self.zoom_button.setToolTip(text("zoom_tip"))
        self.zoom_button.setAutoDefault(False)
        self.zoom_button.clicked.connect(self.open_zoom)
        header.addWidget(self.zoom_button)
        layout.addLayout(header)
        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        self.title_label.setObjectName("muted")
        layout.addWidget(self.title_label)
        self.meta_label = QLabel()
        self.meta_label.setWordWrap(True)
        self.meta_label.setObjectName("muted")
        layout.addWidget(self.meta_label)
        self.size_label = QLabel()
        self.size_label.setWordWrap(True)
        self.size_label.setObjectName("previewSize")
        self.size_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.size_label)
        self.stack = QStackedWidget()
        self.stack.setObjectName("previewStack")
        self.canvas = BatchPreviewCanvas(self)
        self.canvas.setAccessibleName(text("preview"))
        self.canvas.resized.connect(self._on_canvas_resized)
        self.stack.addWidget(self.canvas)
        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.message_label.setAccessibleName(text("message_accessible"))
        self.message_label.setContentsMargins(10, 10, 10, 10)
        self.stack.addWidget(self.message_label)
        self.stack.setMinimumHeight(96)
        layout.addWidget(self.stack, 1)
        self.note_label = QLabel()
        self.note_label.setWordWrap(True)
        self.note_label.setObjectName("muted")
        self.note_label.setVisible(False)
        layout.addWidget(self.note_label)
        self._theme_connected = False
        try:
            theme.SIGNALS.changed.connect(self._theme_changed)
            self._theme_connected = True
        except Exception:
            self._theme_connected = False
        self._reset_labels()

    # -- public state --------------------------------------------------------------------------------
    def current_ref(self):
        return None if self._row is None else self._row.ref

    def shown_ref(self):
        return self._shown_ref

    def image(self):
        return self._image

    def raster(self):
        if self._zoom_dialog is not None and self._zoom_dialog.isVisible():
            return self._zoom_dialog.raster()
        return self._image

    def has_image(self):
        return self._image is not None and not self._image.isNull()

    def is_pending(self):
        return bool(self._timer.isActive()) or (self._state == "pending" and not self._closed and self._active)

    def is_rendered(self):
        return self._state == "ready" and self.has_image() and self._shown_ref == self.current_ref()

    def size_text(self):
        return self.size_label.text()

    def message_text(self):
        return self.message_label.text() if self.message_label.isVisible() else ""

    def pixels(self):
        return tuple(self._plan["pixels"]) if self._plan and self._plan["pixels"] else None

    def plan(self):
        return dict(self._plan) if self._plan else None

    def info(self):
        return {
            "current_ref": self.current_ref(), "shown_ref": self.shown_ref(), "has_image": self.has_image(),
            "rendered": self.is_rendered(), "pending": self.is_pending(), "state": self._state,
            "name": self.name_label.text(), "title": self.title_label.text(), "meta": self.meta_label.text(),
            "size_text": self.size_text(), "pixels": self.pixels(), "message": self.message_text(),
            "note": self.note_label.text() if self.note_label.isVisible() else "",
            "checked": self._checked, "render_count": self._render_count, "cache_hits": self._cache_hits,
            "cache_bytes": self._cache_bytes, "cache_limit_bytes": self.cache_limit_bytes,
            "last_metrics": self.metrics(), "zoom_open": self._zoom_dialog is not None,
        }

    @property
    def render_count(self):
        return self._render_count

    @property
    def cache_hits(self):
        return self._cache_hits

    @property
    def cache_bytes(self):
        return self._cache_bytes

    @property
    def zoom_dialog(self):
        return self._zoom_dialog

    def metrics(self):
        image = self._image
        rect = self.canvas.image_rect() if image is not None else QRect()
        data = dict(self._last_render.metrics) if self._last_render is not None else {}
        data.update({
            "widget_px": [self.canvas.width(), self.canvas.height()],
            "image_rect_px": [rect.x(), rect.y(), rect.width(), rect.height()],
            "image_display_area_px": rect.width() * rect.height(),
            "widget_area_px": self.canvas.width() * self.canvas.height(),
            "dpr": self.canvas.devicePixelRatioF(),
            "zoom_open": self._zoom_dialog is not None,
        })
        return data

    def set_cache_limit(self, limit):
        self.cache_limit_bytes = max(0, int(limit))
        self._trim_cache()

    # -- presentation --------------------------------------------------------------------------------
    def _reset_labels(self):
        self.name_label.setText("")
        self.title_label.setText("")
        self.meta_label.setText("")
        self.size_label.setText(text("size_none"))
        self.note_label.setVisible(False)
        self.message_label.setText("")
        self.message_label.setVisible(False)
        self.stack.setCurrentWidget(self.canvas)
        self.zoom_button.setEnabled(False)

    def _set_message(self, message, kind):
        self.canvas.clear()
        self._image = None
        self._image_key = None
        self._shown_ref = None
        self._last_render = None
        self._state = {"error": "error", "info": "info", "pending": "pending"}.get(kind, "info")
        self.message_label.setText(message)
        object_name = {"error": "errorBanner", "info": "infoBanner", "pending": "muted"}.get(kind, "muted")
        self.message_label.setObjectName(object_name)
        self.message_label.style().unpolish(self.message_label)
        self.message_label.style().polish(self.message_label)
        self.message_label.setVisible(True)
        self.stack.setCurrentWidget(self.message_label)
        self.zoom_button.setEnabled(False)
        self.zoom_button.setToolTip(text("zoom_tip"))
        name = "" if self._row is None else self._row.name
        self.canvas.setAccessibleName(text("preview_accessible", name=name) if name else text("preview"))
        self.canvas.setAccessibleDescription(message)

    def _show_image(self, image, transparent):
        self._image = image
        self.canvas.set_image(image, transparent)
        self.stack.setCurrentWidget(self.canvas)
        self.message_label.setVisible(False)
        self._state = "ready"
        name = "" if self._row is None else self._row.name
        self.canvas.setAccessibleName(text("preview_accessible", name=name) if name else text("preview"))
        description = self.size_label.text()
        if self.note_label.isVisible():
            description = f"{description}. {self.note_label.text()}"
        self.canvas.setAccessibleDescription(description)
        self.zoom_button.setEnabled(True)

    def _update_labels(self):
        row = self._row
        if row is None:
            self._reset_labels()
            return
        name = row.name
        self.name_label.setText(name)
        self.name_label.setToolTip(name)
        self.name_label.setAccessibleName(text("preview_accessible", name=name))
        title = figure_title(self._project, row) if self._project is not None else name
        self.title_label.setText(text("title", title=title))
        selection = text("unavailable") if not row.ready else (text("selected") if self._checked else text("unselected"))
        self.meta_label.setText(text("meta", kind=kind_label(row), format=format_label(self._fmt), selection=selection))
        if self._plan is not None:
            if self._plan["pixels"] is not None:
                self.size_label.setText(text("size_png", width=self._plan["width_mm"], height=self._plan["height_mm"],
                                              pw=self._plan["pixels"][0], ph=self._plan["pixels"][1]))
            else:
                self.size_label.setText(text("size_vector", width=self._plan["width_mm"],
                                             height=self._plan["height_mm"]))
            self.size_label.setToolTip(text("size_note"))
        else:
            self.size_label.setText(text("size_none"))
            self.size_label.setToolTip("")
        notes = []
        fmt = self._fmt
        if self._plan is not None:
            if fmt in ("svg", "pdf"):
                notes.append(text("raster_preview"))
            elif self._plan["transparent"]:
                notes.append(text("checker_note"))
        self.note_label.setText("\n".join(notes))
        self.note_label.setVisible(bool(notes))
        self.fit_button.setEnabled(True)
        if self._state != "ready":
            self.zoom_button.setEnabled(False)
        self.setAccessibleName(f"{text('preview_panel_accessible')}: {name}")
        desc = f"{name}. {self.title_label.text()}. {self.meta_label.text()}. {self.size_label.text()}"
        if notes:
            desc = f"{desc}. {' '.join(notes)}"
        self.setAccessibleDescription(desc)

    def _theme_changed(self):
        if self._closed:
            return
        self.canvas.update()
        if self._zoom_dialog is not None:
            self._zoom_dialog.canvas.update()
            self._zoom_dialog.update()

    # -- target, debounce and cache -------------------------------------------------------------------
    def set_target(self, project, row, settings, plan, *, problem=None, problem_kind="", checked=False, fmt="png"):
        """Set the row/settings to preview; render only when the subject, dimensions or options changed."""
        if self._closed or not self._active:
            return
        self._project, self._row = project, row
        self._settings = dict(settings) if settings is not None else None
        self._plan = dict(plan) if plan is not None else None
        self._problem = problem or ""
        self._problem_kind = problem_kind or ""
        self._checked = bool(checked)
        self._fmt = fmt or "png"
        if row is None:
            self._timer.stop()
            self._request_id += 1
            self._reset_labels()
            return
        if self._problem or self._plan is None:
            self._timer.stop()
            self._request_id += 1
            self._pending = None
            self._update_labels()
            self._set_message(self._problem or text("no_preview"), self._problem_kind or "info")
            return
        self._content_sig = content_signature(project, row)
        target = preview_target(self._plan, self.stack.width(), self.stack.height(), self.stack.devicePixelRatioF())
        key = self._make_key(row, self._plan, target)
        self._last_target = (target, key)
        if self._state == "ready" and self._image_key == key:
            self._update_labels()
            return
        cached = self._cache.get(key)
        if cached is not None:
            self._timer.stop()
            self._request_id += 1
            self._pending = None
            self._cache.move_to_end(key)
            self._cache_hits += 1
            self._image_key = key
            self._shown_ref = row.ref
            self._last_render = cached
            self._update_labels()
            self._show_image(cached.image, bool(self._plan["transparent"]))
            self.rendered.emit(str(row.ref))
            return
        pending_same = self._pending is not None and self._pending["key"] == key
        if not pending_same:
            self._request_id += 1
            self._pending = {"request_id": self._request_id, "key": key, "row": row, "plan": dict(self._plan),
                             "settings": dict(self._settings), "target": target}
            self._update_labels()
            self._set_message(text("updating"), "pending")
            if self.isVisible():
                self._timer.start(PREVIEW_DELAY_MS)
        else:
            self._update_labels()
            if self.isVisible() and not self._timer.isActive():
                self._timer.start(PREVIEW_DELAY_MS)

    def _make_key(self, row, plan, target):
        # Two different widget sizes that resolve to the same rendered pixels reuse the same raster.
        return (row.ref, row.kind, self._content_sig, plan_signature(plan, self._settings),
                tuple(target["pixels"]), target["dpi"])

    def showEvent(self, event):
        super().showEvent(event)
        if (not self._closed and self._active and self._pending is not None and self._state == "pending"
                and not self._timer.isActive()):
            self._timer.start(PREVIEW_DELAY_MS)

    def hideEvent(self, event):
        super().hideEvent(event)
        if not self._closed:
            self._timer.stop()

    def _on_canvas_resized(self):
        if self._closed or not self._active or self._row is None:
            return
        if self._problem or self._plan is None:
            return
        target = preview_target(self._plan, self.stack.width(), self.stack.height(), self.stack.devicePixelRatioF())
        key = self._make_key(self._row, self._plan, target)
        if key == self._image_key and self._state == "ready":
            return
        if self._pending is not None and self._pending["key"] == key and self._timer.isActive():
            return
        self.set_target(self._project, self._row, self._settings, self._plan, problem=self._problem,
                        problem_kind=self._problem_kind, checked=self._checked, fmt=self._fmt)

    def _render_pending(self):
        pending = self._pending
        if self._closed or not self._active or pending is None:
            return
        if pending["request_id"] != self._request_id or pending["row"] is not self._row:
            return
        if self.isVisible() and (self.stack.width() <= 220 or self.stack.height() <= 96):
            # The dialog has not been laid out yet: waiting for the first real size avoids drawing at the
            # placeholder size and then drawing again at the real one.  The image stack (not the canvas,
            # which is not the current page while the message is shown) carries the final preview area.
            self._timer.start(25)
            return
        row, plan = pending["row"], pending["plan"]
        # The debounce may fire after a resize: render at the widget's current size, not a stale one.
        target = preview_target(plan, self.stack.width(), self.stack.height(), self.stack.devicePixelRatioF())
        key = (row.ref, row.kind, self._content_sig, plan_signature(plan, self._settings),
               tuple(target["pixels"]), target["dpi"])
        try:
            rendered = render_preview(self._project, row, plan, self.stack.width(), self.stack.height(),
                                      self.stack.devicePixelRatioF())
        except Exception as error:
            if self._closed or not self._active or pending["request_id"] != self._request_id:
                return
            self._pending = None
            self._update_labels()
            message = text("preview_error", error=ui(str(error)) or type(error).__name__)
            self._set_message(message, "error")
            self.failed.emit(message)
            return
        if self._closed or not self._active or pending["request_id"] != self._request_id or pending["row"] is not self._row:
            return  # stale response: the row/settings/close moved on while rendering
        self._pending = None
        self._render_count += 1
        self._last_render = rendered
        self._cache_put(key, rendered)
        self._image_key = key
        self._shown_ref = row.ref
        self._update_labels()
        self._show_image(rendered.image, bool(plan["transparent"]))
        self.rendered.emit(str(row.ref))

    def _cache_put(self, key, rendered):
        image = rendered.image
        size = int(image.sizeInBytes())
        if key in self._cache:
            self._cache_bytes -= int(self._cache[key].image.sizeInBytes())
            del self._cache[key]
        if size > self.cache_limit_bytes:
            return
        self._cache[key] = rendered
        self._cache_bytes += size
        self._trim_cache()

    def _trim_cache(self):
        while self._cache and self._cache_bytes > self.cache_limit_bytes:
            _old_key, old = self._cache.popitem(last=False)
            self._cache_bytes -= int(old.image.sizeInBytes())
        self._cache_bytes = max(0, self._cache_bytes)

    # -- Fit and Zoom -------------------------------------------------------------------------------
    def fit(self):
        """Keep the image fitted with its proportions; refresh at the current panel size."""
        if self._closed:
            return
        self.canvas.update()
        self._on_canvas_resized()
        self.canvas.setFocus()

    def open_zoom(self):
        if self._closed or not self._active or self._image is None or self._state != "ready":
            return False
        if self._zoom_dialog is not None:
            self._zoom_dialog.raise_()
            self._zoom_dialog.activateWindow()
            return True
        name = self._row.name if self._row is not None else ""
        title = figure_title(self._project, self._row) if self._row is not None else name
        meta = self.meta_label.text()
        note = self.note_label.text() if self.note_label.isVisible() else ""
        zoom = BatchPreviewZoomDialog(self, self, name=name, title=title, meta=meta, size_text=self.size_text(),
                                      note=note, image=self._image, transparent=bool(self._plan and self._plan["transparent"]))
        self._zoom_dialog = zoom
        self._zoom_ref = self._row.ref if self._row is not None else None
        self._zoom_request_id += 1
        zoom.finished.connect(lambda _result, dialog=zoom: self._zoom_finished(dialog))
        zoom.open()
        self._zoom_timer.start(10)
        return True

    def _zoom_finished(self, dialog):
        if dialog is not self._zoom_dialog:
            return
        self._zoom_timer.stop()
        self._zoom_request_id += 1
        ref = self._zoom_ref
        self._zoom_dialog = None
        self._zoom_ref = None
        try:
            dialog.deleteLater()
        except Exception:
            pass
        self.zoomClosed.emit(ref)

    def _zoom_closed(self, dialog):
        # Called from reject/closeEvent before ``finished``: keep the callback idempotent.
        if dialog is not self._zoom_dialog:
            return

    def _render_zoom_pending(self):
        zoom = self._zoom_dialog
        if self._closed or zoom is None or not zoom.isVisible() or self._row is None or self._plan is None:
            return
        request = self._zoom_request_id
        row = self._row
        plan = dict(self._plan)
        dpr = zoom.canvas.devicePixelRatioF()
        try:
            target = preview_target(plan, zoom.canvas.width(), zoom.canvas.height(), dpr)
        except Exception:
            return
        key = (row.ref, row.kind, self._content_sig, plan_signature(plan, self._settings),
               tuple(target["pixels"]), target["dpi"])
        if key in self._cache:
            cached = self._cache[key]
            self._cache.move_to_end(key)
            self._cache_hits += 1
            self._zoom_request_id += 1  # one application per zoom open
            if zoom is self._zoom_dialog and self._zoom_ref == row.ref:
                zoom.set_image(cached.image, metrics=cached.metrics)
                zoom.raise_()
            return
        try:
            rendered = render_preview(self._project, row, plan, zoom.canvas.width(), zoom.canvas.height(), dpr, zoom=True)
        except Exception as error:
            if zoom is self._zoom_dialog and request == self._zoom_request_id and self._zoom_ref == row.ref:
                zoom.set_error(text("zoom_error", error=ui(str(error)) or type(error).__name__))
            return
        if self._closed or zoom is not self._zoom_dialog or request != self._zoom_request_id or self._zoom_ref != row.ref:
            return  # closed or superseded while rendering
        self._cache_put(key, rendered)
        self._last_render = rendered if self._shown_ref == row.ref else self._last_render
        zoom.set_image(rendered.image, metrics=rendered.metrics)
        zoom.raise_()

    # -- lifecycle -----------------------------------------------------------------------------------
    def set_active(self, active):
        self._active = bool(active)
        if not self._active:
            self._timer.stop()
            self._request_id += 1
            self._pending = None
            if self._zoom_dialog is not None:
                self._zoom_timer.stop()
                zoom = self._zoom_dialog
                zoom.blockSignals(True)
                zoom.reject()
                zoom.deleteLater()
                self._zoom_dialog = None
                self._zoom_ref = None

    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        self._active = False
        self._request_id += 1
        self._zoom_request_id += 1
        self._timer.stop()
        self._zoom_timer.stop()
        if self._zoom_dialog is not None:
            zoom = self._zoom_dialog
            self._zoom_dialog = None
            self._zoom_ref = None
            try:
                zoom.blockSignals(True)
                zoom.reject()
                zoom.deleteLater()
            except Exception:
                pass
        if self._theme_connected:
            try:
                theme.SIGNALS.changed.disconnect(self._theme_changed)
            except Exception:
                pass
            self._theme_connected = False
        self._pending = None
        self._cache.clear()
        self._cache_bytes = 0
        self._image = None
        self.canvas.clear()
        self._last_render = None
        self._row = None
        self._project = None
        self._plan = None
        self._shown_ref = None
        self._image_key = None
