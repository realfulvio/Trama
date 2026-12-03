"""Mosaic plot binding for the Classica Qt analysis dialog and canvas hover/a11y."""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QToolTip

from analisi.i18n import tr, translate_message
from analisi.mosaic_plot import (
    ATTR_DATA,
    CATEGORY_X,
    CATEGORY_Y,
    COLOR_MODE,
    COUNT,
    ERROR_PREFIX,
    METHOD,
    TILE_VALUES,
    check_options,
    format_accessible_summary,
    format_tile_tooltip,
    normalize_options,
)

from .labels import field_label


class MosaicPlotBinding:
    """Manage defaults, canonical option normalization, pre-flight checks, and EN/IT error wording."""

    def __init__(self, dialog, saved):
        self.dialog = dialog
        self.x_box = dialog.controls[CATEGORY_X][1]
        self.y_box = dialog.controls[CATEGORY_Y][1]
        self.count_box = dialog.controls[COUNT][1]
        self.color_box = dialog.controls[COLOR_MODE][1]
        self.values_box = dialog.controls[TILE_VALUES][1]

        for field in (CATEGORY_X, TILE_VALUES):
            dialog.rows[field][2].setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for box in (self.x_box, self.y_box, self.count_box, self.color_box, self.values_box):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        if not saved:
            self._choose_default_categories()

        note = QLabel(tr("mosaic.help.text"))
        note.setObjectName("muted")
        note.setWordWrap(True)
        _, _, options_form = dialog.rows[TILE_VALUES]
        options_form.addRow(QLabel(tr("mosaic.help.caption")), note)

        for field_name, signal in (
            (CATEGORY_X, self.x_box.currentIndexChanged),
            (CATEGORY_Y, self.y_box.currentIndexChanged),
            (COUNT, self.count_box.currentIndexChanged),
            (COLOR_MODE, self.color_box.currentIndexChanged),
            (TILE_VALUES, self.values_box.currentIndexChanged),
        ):
            signal.connect(lambda _v=None, name=field_name: dialog.clear_field_error(name))

    def _choose_default_categories(self) -> None:
        frame = self.dialog.data
        cols = [str(col) for col in frame.columns]
        if len(cols) < 2:
            return
        cat_cols = [col for col in cols if not pd.api.types.is_numeric_dtype(frame[col])]
        if len(cat_cols) >= 2:
            x_col, y_col = cat_cols[0], cat_cols[1]
        elif len(cat_cols) == 1:
            x_col = cat_cols[0]
            y_col = next((col for col in cols if col != x_col), cols[1])
        else:
            x_col, y_col = cols[0], cols[1]
        ix = self.x_box.findData(x_col)
        iy = self.y_box.findData(y_col)
        if ix >= 0:
            self.x_box.setCurrentIndex(ix)
        if iy >= 0:
            self.y_box.setCurrentIndex(iy)

    def canonical(self, options):
        return normalize_options(options)

    def check(self, options):
        check_options(self.dialog.data, options)

    def message(self, error):
        return translate_message(str(error), ERROR_PREFIX, convert={"field": field_label})


def attach(dialog, saved):
    """Attach the Mosaic plot binding when ``dialog.method`` is ``Mosaic plot``."""
    return MosaicPlotBinding(dialog, saved) if dialog.method == METHOD else None


def _tile_at(meta: dict, x: float, y: float) -> dict | None:
    for tile in meta.get("tiles", ()):
        x0, y0, w, h = tile["x0"], tile["y0"], tile["w"], tile["h"]
        if x0 <= x <= x0 + w and y0 <= y <= y0 + h:
            return tile
    return None


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Attach hover tooltips and rich accessible descriptions for Mosaic plot tiles."""
    figure = canvas.figure
    meta = getattr(figure, ATTR_DATA, None)
    if not meta or not figure.axes:
        return

    axes = figure.axes[0]
    default_a11y = format_accessible_summary(meta)
    canvas.setAccessibleDescription(default_a11y)
    page.mosaic_last_tile = None

    def active() -> bool:
        return (
            window.page is page
            and window.selected is not None
            and window.selected[0] == "graph"
            and 0 <= window.selected[1] < len(window.project.runs)
            and window.project.runs[window.selected[1]] is run
            and window.gallery is None
            and window.job is None
            and not window.table_move.active
            and (window.plot_tools is None or not window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
        )

    def on_motion(event) -> None:
        if not active():
            return
        if event.inaxes is not axes or event.xdata is None or event.ydata is None:
            if page.mosaic_last_tile is not None:
                page.mosaic_last_tile = None
                canvas.setToolTip("")
                canvas.setAccessibleDescription(default_a11y)
                QToolTip.hideText()
            return
        hit = _tile_at(meta, float(event.xdata), float(event.ydata))
        if hit is None:
            if page.mosaic_last_tile is not None:
                page.mosaic_last_tile = None
                canvas.setToolTip("")
                canvas.setAccessibleDescription(default_a11y)
                QToolTip.hideText()
            return
        key = (hit["i"], hit["j"])
        tip = format_tile_tooltip(hit)
        if page.mosaic_last_tile != key or canvas.toolTip() != tip:
            page.mosaic_last_tile = key
            canvas.setToolTip(tip)
            canvas.setAccessibleDescription(format_accessible_summary(meta, active_tile=hit))
        gui = getattr(event, "guiEvent", None)
        if gui is not None and hasattr(gui, "globalPosition"):
            global_pos = gui.globalPosition().toPoint()
        else:
            dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
            lx = int(round(float(event.x) / dpr)) if event.x is not None else 0
            ly = int(round(canvas.height() - (float(event.y) / dpr))) if event.y is not None else 0
            global_pos = canvas.mapToGlobal(QPoint(lx, ly))
        QToolTip.showText(global_pos, tip, canvas)

    motion_cid = canvas.mpl_connect("motion_notify_event", on_motion)
    callbacks = canvas.figure._canvas_callbacks
    canvas.destroyed.connect(lambda: callbacks.disconnect(motion_cid))
