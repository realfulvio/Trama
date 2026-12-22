"""Faithful legend samples and the isolated legend preview used by the Qt editor."""
from math import isfinite
import unicodedata
import warnings

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_hex, to_rgba
from matplotlib.figure import Figure
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme


def normalize_search(text):
    """Unicode-normalized, case-insensitive text used by the entry filter."""
    return unicodedata.normalize("NFKC", text).casefold()


def figure_background(figure, fallback="panel"):
    """The figure paper colour, falling back to an interface token when it is transparent."""
    try:
        rgba = to_rgba(figure.get_facecolor())
    except (AttributeError, TypeError, ValueError, OverflowError):
        rgba = to_rgba(theme.T[fallback])
    if len(rgba) != 4 or not isfinite(rgba[3]) or rgba[3] <= 0.05:
        rgba = to_rgba(theme.T[fallback])
    colour = QColor()
    colour.setRgbF(float(rgba[0]), float(rgba[1]), float(rgba[2]), float(rgba[3]))
    return colour


def _image_from_figure(figure):
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    width, height = renderer.width, renderer.height
    data = bytes(figure.canvas.buffer_rgba())
    return QImage(data, width, height, width * 4, QImage.Format.Format_RGBA8888).copy()


def _has_visible_pixels(image):
    if image is None or image.isNull() or image.width() == 0 or image.height() == 0:
        return False
    for y in range(image.height()):
        for x in range(image.width()):
            if image.pixelColor(x, y).alpha() > 0:
                return True
    return False


def describe_handle(proxy):
    """A short, deterministic description of the real handle style for checks and diagnostics."""
    if isinstance(proxy, Line2D):
        color = proxy.get_color()
        if isinstance(color, (tuple, list)):
            color = to_hex(tuple(color), keep_alpha=True)
        return "line:{color}:{style}:{marker}:{size:g}:{alpha}".format(
            color=color, style=proxy.get_linestyle(), marker=proxy.get_marker(),
            size=float(proxy.get_markersize()), alpha=proxy.get_alpha())
    if isinstance(proxy, Patch):
        face = proxy.get_facecolor()
        edge = proxy.get_edgecolor()
        try:
            face = to_hex(tuple(face), keep_alpha=True)
        except (TypeError, ValueError):
            face = str(face)
        try:
            edge = to_hex(tuple(edge), keep_alpha=True)
        except (TypeError, ValueError):
            edge = str(edge)
        return "patch:{face}:{edge}:{lw:g}:{hatch}:{alpha}".format(
            face=face, edge=edge, lw=float(proxy.get_linewidth()), hatch=proxy.get_hatch(),
            alpha=proxy.get_alpha())
    if isinstance(proxy, (tuple, list)):
        return "tuple:" + "|".join(describe_handle(item) for item in proxy)
    faces = getattr(proxy, "get_facecolor", None)
    edges = getattr(proxy, "get_edgecolor", None)
    if callable(faces) or callable(edges):
        face = faces() if callable(faces) else ()
        edge = edges() if callable(edges) else ()
        return "artist:{name}:{face}:{edge}".format(
            name=type(proxy).__name__, face=repr(face), edge=repr(edge))
    return "artist:" + type(proxy).__name__


def _legend_fonts(source_legend):
    texts = source_legend.get_texts()
    title = source_legend.get_title()
    text_font = (texts[0].get_fontproperties().copy() if texts else title.get_fontproperties().copy())
    title_font = title.get_fontproperties().copy()
    text_colour = texts[0].get_color() if texts else title.get_color()
    title_colour = title.get_color()
    return text_font, title_font, text_colour, title_colour


def _legend_parameters(source_legend, snapshot, options, title, *, handletextpad=None):
    markerfirst = bool(snapshot["entries"][0]["markerfirst"]) if snapshot["entries"] else True
    mode = getattr(source_legend, "_mode", None)
    if mode not in {"fixed", "expand"}:
        mode = "fixed"
    alignment = getattr(source_legend, "_alignment", "center")
    if alignment not in {"left", "center", "right"}:
        alignment = "center"
    text_font, title_font, text_colour, _ = _legend_fonts(source_legend)
    ncols = int(options.get("columns", snapshot["ncols"]))
    frameon = bool(options.get("frame", snapshot["frameon"]))
    facecolor = options.get("facecolor", snapshot["facecolor"])
    edgecolor = options.get("edgecolor", snapshot["edgecolor"])
    width = float(options.get("width", snapshot["linewidth"]))
    alpha = options.get("alpha", snapshot["alpha"])
    return {
        "ncols": ncols, "loc": "center", "frameon": frameon,
        "fancybox": bool(getattr(source_legend, "fancybox", False)),
        "shadow": bool(getattr(source_legend, "shadow", False)),
        "borderpad": float(getattr(source_legend, "borderpad", 0.4)),
        "labelspacing": float(getattr(source_legend, "labelspacing", 0.5)),
        "handlelength": float(getattr(source_legend, "handlelength", 2.0)),
        "handleheight": float(getattr(source_legend, "handleheight", 0.7)),
        "handletextpad": float(handletextpad if handletextpad is not None
                               else getattr(source_legend, "handletextpad", 0.8)),
        "borderaxespad": 0.0,
        "columnspacing": float(getattr(source_legend, "columnspacing", 2.0)),
        "markerscale": float(getattr(source_legend, "markerscale", 1.0)),
        "markerfirst": markerfirst, "mode": mode, "alignment": alignment,
        "prop": text_font, "title_fontproperties": title_font,
        "title": title, "labelcolor": text_colour,
        "facecolor": facecolor, "edgecolor": edgecolor, "linewidth": width,
        "handler_map": getattr(source_legend, "_handler_map", None) or None,
        "_alpha": alpha,
    }


def _add_legend(figure, handles, labels, parameters, options, snapshot, source_legend):
    params = dict(parameters)
    alpha = params.pop("_alpha")
    legend = Legend(figure, handles, labels, **params)
    figure.legends.append(legend)
    legend.get_title().set_parse_math(False if "title" in options else bool(snapshot["title_parse_math"]))
    frame = legend.get_frame()
    if alpha is None:
        frame.set_alpha(None)
        frame.set_facecolor(params["facecolor"])
        frame.set_edgecolor(params["edgecolor"])
    else:
        frame.set_facecolor(params["facecolor"])
        frame.set_edgecolor(params["edgecolor"])
        frame.set_alpha(alpha)
    frame.set_linewidth(params["linewidth"])
    text_font, title_font, text_colour, title_colour = _legend_fonts(source_legend)
    for text in legend.get_texts():
        text.set_parse_math(False)
        text.set_fontproperties(text_font.copy())
        text.set_color(text_colour)
    title = legend.get_title()
    title.set_fontproperties(title_font.copy())
    title.set_color(title_colour)
    return legend


def _preview_guess(source_legend, snapshot, ordered_items, options, title, dpi, pad):
    """A generous first-pass canvas; an underestimated one simply falls back to exact sizing."""
    ncols = max(1, int(options.get("columns", snapshot["ncols"])))
    try:
        font_size = float(source_legend.get_texts()[0].get_fontsize())
    except (AttributeError, IndexError):
        font_size = 10.0
    font_px = max(8.0, font_size * dpi / 72.0)
    rows = max(1, (len(ordered_items) + ncols - 1) // ncols)
    longest = max([len(str(item["label"])) for item in ordered_items] + [len(str(title))] + [1])
    text_width = longest * font_px * 0.78
    handle_px = float(getattr(source_legend, "handlelength", 2.0)) * font_px
    gap_px = float(getattr(source_legend, "handletextpad", 0.8)) * font_px
    col_px = float(getattr(source_legend, "columnspacing", 2.0)) * font_px
    label_gap = float(getattr(source_legend, "labelspacing", 0.5)) * font_size * dpi / 72.0
    pad_px = float(getattr(source_legend, "borderpad", 0.4)) * font_size * dpi / 72.0
    width = ncols * (handle_px + gap_px + text_width + col_px) + 2 * pad_px + 4 * pad
    height = rows * (font_px * 1.25 + label_gap) + (font_px * 1.5 if title else 0.0) + 2 * pad_px + 4 * pad
    return max(64.0, width), max(48.0, height)


def render_legend_image(source_legend, snapshot, ordered_items, options, *, dpi=110.0, pad=10.0):
    """Render one legend in isolation, with the same handles and style as the live figure."""
    handles = [item["proxy"] for item in ordered_items]
    labels = [item["label"] for item in ordered_items]
    title = options.get("title", snapshot["title"])
    parameters = _legend_parameters(source_legend, snapshot, options, title)
    guess_w, guess_h = _preview_guess(source_legend, snapshot, ordered_items, options, title, dpi, pad)
    figure = Figure(figsize=(guess_w / dpi, guess_h / dpi), dpi=dpi)
    FigureCanvasAgg(figure)
    figure.patch.set_alpha(0)
    legend = _add_legend(figure, handles, labels, parameters, options, snapshot, source_legend)
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    bbox = legend.get_window_extent(renderer)
    image = _image_from_figure(figure)
    inside = (bbox.x0 >= -0.5 and bbox.y0 >= -0.5 and bbox.x1 <= renderer.width + 0.5
              and bbox.y1 <= renderer.height + 0.5 and bbox.width > 0 and bbox.height > 0)
    if inside:
        x0 = max(0, int(bbox.x0 - pad))
        y0 = max(0, int(renderer.height - bbox.y1 - pad))
        x1 = min(renderer.width, int(bbox.x1 + pad + 0.999))
        y1 = min(renderer.height, int(renderer.height - bbox.y0 + pad + 0.999))
        if x1 > x0 and y1 > y0:
            return image.copy(x0, y0, x1 - x0, y1 - y0)
    width = max(8.0, bbox.width) + 2 * pad
    height = max(8.0, bbox.height) + 2 * pad
    exact = Figure(figsize=(width / dpi, height / dpi), dpi=dpi)
    FigureCanvasAgg(exact)
    exact.patch.set_alpha(0)
    _add_legend(exact, handles, labels, parameters, options, snapshot, source_legend)
    return _image_from_figure(exact)


def render_handle_sample(source_legend, snapshot, proxy, background, *, dpi=144.0, pad=2.0):
    """Render a single legend handle with the source legend's real handler; None when unsupported."""
    text_font, title_font, text_colour, _ = _legend_fonts(source_legend)
    markerfirst = bool(snapshot["entries"][0]["markerfirst"]) if snapshot["entries"] else True
    mode = getattr(source_legend, "_mode", None)
    if mode not in {"fixed", "expand"}:
        mode = "fixed"
    alignment = getattr(source_legend, "_alignment", "center")
    if alignment not in {"left", "center", "right"}:
        alignment = "center"
    parameters = {
        "ncols": 1, "loc": "center", "frameon": False, "fancybox": False, "shadow": False,
        "borderpad": 0.0, "labelspacing": 0.0, "handlelength": float(getattr(source_legend, "handlelength", 2.0)),
        "handleheight": float(getattr(source_legend, "handleheight", 0.7)), "handletextpad": 0.0,
        "borderaxespad": 0.0, "columnspacing": 0.0, "markerscale": float(getattr(source_legend, "markerscale", 1.0)),
        "markerfirst": markerfirst, "mode": mode, "alignment": alignment, "prop": text_font,
        "title_fontproperties": title_font, "title": None, "labelcolor": text_colour,
        "handler_map": getattr(source_legend, "_handler_map", None) or None,
    }
    rgba = to_rgba(background) if not isinstance(background, QColor) else tuple(background.getRgbF())
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            measure_figure = Figure(figsize=(1, 1), dpi=dpi)
            FigureCanvasAgg(measure_figure)
            measure_figure.patch.set_facecolor(rgba)
            measure_figure.patch.set_alpha(1.0)
            legend = _add_legend(measure_figure, [proxy], [""], {**parameters, "facecolor": rgba,
                                                                 "edgecolor": rgba, "linewidth": 0.0,
                                                                 "title": None, "_alpha": 1.0},
                                 {}, {"title_parse_math": False, "entries": snapshot["entries"]}, source_legend)
            measure_figure.canvas.draw()
            bbox = legend.get_window_extent(measure_figure.canvas.get_renderer())
            width = max(4.0, bbox.width) + 2 * pad
            height = max(4.0, bbox.height) + 2 * pad
            figure = Figure(figsize=(width / dpi, height / dpi), dpi=dpi)
            FigureCanvasAgg(figure)
            figure.patch.set_facecolor(rgba)
            figure.patch.set_alpha(1.0)
            legend = _add_legend(figure, [proxy], [""], {**parameters, "facecolor": rgba, "edgecolor": rgba,
                                                        "linewidth": 0.0, "title": None, "_alpha": 1.0},
                                 {}, {"title_parse_math": False, "entries": snapshot["entries"]}, source_legend)
            image = _image_from_figure(figure)
            unsupported = any("does not support handles" in str(warning.message) for warning in caught)
            boxes = _handle_boxes(legend, figure.canvas.get_renderer())
            return image if not unsupported and boxes and _has_visible_pixels(image) else None
    except Exception:  # noqa: BLE001 - any unsupported handler gets the neutral indicator instead.
        return None


def _handle_boxes(legend, renderer):
    from matplotlib.offsetbox import DrawingArea
    boxes = []

    def walk(box):
        if isinstance(box, DrawingArea):
            boxes.append(box.get_window_extent(renderer))
            return
        for child in getattr(box, "get_children", lambda: ())():
            walk(child)

    walk(legend._legend_handle_box)
    return boxes


def render_handle_samples(source_legend, snapshot, proxies, background, *, dpi=144.0, pad=2.0):
    """Render all handle samples of one legend in a single pass; None means fall back one by one."""
    if not proxies:
        return []
    text_font, title_font, text_colour, _ = _legend_fonts(source_legend)
    markerfirst = bool(snapshot["entries"][0]["markerfirst"]) if snapshot["entries"] else True
    mode = getattr(source_legend, "_mode", None)
    if mode not in {"fixed", "expand"}:
        mode = "fixed"
    alignment = getattr(source_legend, "_alignment", "center")
    if alignment not in {"left", "center", "right"}:
        alignment = "center"
    rgba = to_rgba(background) if not isinstance(background, QColor) else tuple(background.getRgbF())
    parameters = {
        "ncols": 1, "loc": "center", "frameon": False, "fancybox": False, "shadow": False,
        "borderpad": 0.0, "labelspacing": 0.15, "handlelength": float(getattr(source_legend, "handlelength", 2.0)),
        "handleheight": float(getattr(source_legend, "handleheight", 0.7)), "handletextpad": 0.0,
        "borderaxespad": 0.0, "columnspacing": 0.0, "markerscale": float(getattr(source_legend, "markerscale", 1.0)),
        "markerfirst": markerfirst, "mode": mode, "alignment": alignment, "prop": text_font,
        "title_fontproperties": title_font, "title": None, "labelcolor": text_colour,
        "facecolor": rgba, "edgecolor": rgba, "linewidth": 0.0, "handler_map":
            getattr(source_legend, "_handler_map", None) or None,
    }
    labels = [""] * len(proxies)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            measure = Figure(figsize=(1, 1), dpi=dpi)
            FigureCanvasAgg(measure)
            measure.patch.set_facecolor(rgba)
            measure.patch.set_alpha(1.0)
            legend = _add_legend(measure, proxies, labels, {**parameters, "_alpha": 1.0}, {}, snapshot,
                                 source_legend)
            measure.canvas.draw()
            bbox = legend.get_window_extent(measure.canvas.get_renderer())
            width = max(4.0, bbox.width) + 2 * pad
            height = max(4.0, bbox.height) + 2 * pad
            figure = Figure(figsize=(width / dpi, height / dpi), dpi=dpi)
            FigureCanvasAgg(figure)
            figure.patch.set_facecolor(rgba)
            figure.patch.set_alpha(1.0)
            legend = _add_legend(figure, proxies, labels, {**parameters, "_alpha": 1.0}, {}, snapshot,
                                 source_legend)
            image = _image_from_figure(figure)
            unsupported = any("does not support handles" in str(warning.message) for warning in caught)
            if unsupported:
                return None
            renderer = figure.canvas.get_renderer()
            boxes = _handle_boxes(legend, renderer)
            if len(boxes) != len(proxies):
                return None
            samples = []
            for box in boxes:
                x0 = max(0, int(box.x0 - pad))
                y0 = max(0, int(renderer.height - box.y1 - pad))
                x1 = min(renderer.width, int(box.x1 + pad + 0.999))
                y1 = min(renderer.height, int(renderer.height - box.y0 + pad + 0.999))
                if x1 <= x0 or y1 <= y0:
                    return None
                sample = image.copy(x0, y0, x1 - x0, y1 - y0)
                if not _has_visible_pixels(sample):
                    return None
                samples.append(sample)
            return samples
    except Exception:  # noqa: BLE001 - fall back to the individual renderer.
        return None


def neutral_handle():
    """The same neutral indicator in the isolated preview legend; it invents no series style."""
    return Line2D([], [], linestyle=":", marker="s", markersize=5, markerfacecolor="none",
                  markeredgecolor=theme.T["text2"], color=theme.T["text2"])


def neutral_sample(background, dpr=1.0):
    """A neutral, explained placeholder that does not pretend to be a series style."""
    width, height = 48, 24
    image = QImage(max(1, round(width * dpr)), max(1, round(height * dpr)), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        border = QPen(theme.color("field_hover"))
        border.setWidth(1)
        painter.setPen(border)
        painter.setBrush(theme.color("panel2"))
        painter.drawRect(QRectF(1.5, 2.5, width - 3, height - 5))
        painter.setPen(theme.color("text2"))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(0, 0, width, height), Qt.AlignmentFlag.AlignCenter, "?")
    finally:
        painter.end()
    return image


class LegendPreview(QWidget):
    """Paint one or more isolated legend images on the figure paper colour."""

    MARGIN = 8
    GAP = 10
    CAPTION = 18

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("legendPreviewCanvas")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._legends = []
        self._background = theme.color("panel")
        self._message = ""
        self._placements = []
        self._content_height = 140
        self.setMinimumHeight(self._content_height)

    @property
    def legends(self):
        return tuple(self._legends)

    def message(self):
        return self._message

    def set_content(self, legends, background, message=""):
        self._legends = [(caption, QImage(image)) for caption, image in legends if not image.isNull()]
        self._background = background
        self._message = message
        self._relayout()

    def _relayout(self):
        available = max(1.0, float(self.width() - 2 * self.MARGIN))
        placements = []
        y = float(self.MARGIN)
        for caption, image in self._legends:
            caption_height = self.CAPTION if caption else 0
            if caption:
                y += caption_height
            ratio = image.devicePixelRatio() or 1.0
            logical_w = image.width() / ratio
            logical_h = image.height() / ratio
            scale = min(1.0, available / logical_w) if logical_w > 0 else 1.0
            target_w = max(1.0, logical_w * scale)
            target_h = max(1.0, logical_h * scale)
            x = (self.width() - target_w) / 2.0
            placements.append((caption, image, QRectF(x, y, target_w, target_h), caption_height))
            y += target_h + self.GAP
        self._placements = placements
        self._content_height = max(140, int(y + self.MARGIN) if self._legends else 140)
        self.setMinimumHeight(self._content_height)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        return QSize(360, self._content_height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()

    def paintEvent(self, _event):
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), theme.color("panel"))
            if not self._legends:
                painter.setPen(theme.color("text2"))
                text = self._message or ""
                painter.drawText(self.rect().adjusted(self.MARGIN, self.MARGIN, -self.MARGIN, -self.MARGIN),
                                 int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), text)
                return
            painter.fillRect(self.rect(), self._background)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            for caption, image, target, caption_height in self._placements:
                if caption:
                    painter.setPen(theme.color("text2"))
                    painter.drawText(QRectF(self.MARGIN, target.top() - caption_height, self.width() - 2 * self.MARGIN,
                                            caption_height), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                                     caption)
                painter.drawImage(target, image)
        finally:
            painter.end()
