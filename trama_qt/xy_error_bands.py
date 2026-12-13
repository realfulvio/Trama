"""Qt controls and warning helpers for continuous XY Y-interval bands."""
from __future__ import annotations

from math import isfinite

from matplotlib.colors import is_color_like, to_hex
from PySide6.QtCore import QLocale, QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QLabel

from analisi.i18n import active_language
from analisi.xy_error_bands import (
    BAND_STATUS_ATTR,
    BAND_STYLE,
    BAND_WARNINGS_ATTR,
    BARS_STYLE,
    DEFAULT_BAND_ALPHA,
    INTERVAL_BAND_ALPHA,
    INTERVAL_BAND_COLOR,
    INTERVAL_STYLE,
    INTERVAL_STYLES,
    MAX_BAND_ALPHA,
    MIN_BAND_ALPHA,
    clean_band_options,
    has_y_intervals,
    series_incompatibility,
)

from .bubble_style import ColorField
from .strings import qt


def band_reason_text(code: str, params: dict | None = None) -> str:
    """Return the localized explanation for a band incompatibility/validation code."""
    params = dict(params or {})
    x_val = params.get("x")
    if isinstance(x_val, (int, float)) and isfinite(x_val):
        text = f"{x_val:g}"
        if active_language() == "it":
            text = text.replace(".", ",")
        params["x"] = text
    key = f"qt.xy_band_reason.{code}"
    return qt(key, **params)


def translate_band_error(error) -> str:
    """Translate an ``analisi.xy_error_bands`` validation error into the active language."""
    code = getattr(error, "code", None)
    if code:
        return band_reason_text(code, getattr(error, "params", None))
    text = str(error)
    if text == "Enter a band opacity between 0.01 and 1.":
        return qt("qt.xy_band_alpha_invalid")
    if text == "Choose bars or band for interval display.":
        return qt("qt.xy_interval_style")
    return text


def xy_bands_warning(figure, style=None) -> str | None:
    """Return a user-facing notice when saved XY error bands are suspended on ``figure``."""
    if figure is None or not figure.axes:
        return None
    axes = figure.axes[0]
    warnings = getattr(axes, BAND_WARNINGS_ATTR, ())
    if not warnings:
        return None
    parts = []
    for _key, name, code, params in warnings:
        reason = band_reason_text(code, params)
        parts.append(qt("qt.xy_band_suspended", series=name, reason=reason))
    return " ".join(parts)


def series_default_color(series, options=None) -> str:
    """Best-effort hex color representing the series's active color (for band swatch default)."""
    if isinstance(options, dict):
        chosen = options.get("color")
        if isinstance(chosen, str) and chosen.strip() and is_color_like(chosen.strip()):
            try:
                return to_hex(chosen.strip(), keep_alpha=False)
            except ValueError:
                pass
    artist = getattr(series, "artist", None)
    if artist is not None:
        line = artist.lines[0] if hasattr(artist, "lines") and artist.lines else artist
        getter = getattr(line, "get_color", None)
        if callable(getter):
            try:
                return to_hex(getter(), keep_alpha=False)
            except (TypeError, ValueError):
                pass
    return "#1f77b4"


class XYBandControls(QGroupBox):
    """Per-series Intervals group: Bars/Band selector, color swatch, opacity, and status banner."""

    def __init__(self, on_change, *, compact: bool = False, parent=None):
        super().__init__(qt("qt.xy_intervals_group"), parent)
        self.setObjectName("xyIntervalsGroup")
        self._on_change = on_change
        self._default_color = "#1f77b4"
        self._loading = False

        form = QFormLayout(self)
        if compact:
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)

        self.mode = QComboBox()
        self.mode.setObjectName("xyIntervalStyle")
        self.mode.setAccessibleName(qt("qt.xy_interval_style"))
        self.mode.addItem(qt("qt.xy_interval_bars"), BARS_STYLE)
        self.mode.addItem(qt("qt.xy_interval_band"), BAND_STYLE)
        form.addRow(qt("qt.xy_interval_style"), self.mode)

        self.color = ColorField("")
        self.color.setObjectName("xyBandColor")
        self.color.edit.setObjectName("xyBandColorEdit")
        self.color.edit.setAccessibleName(qt("qt.xy_band_color"))
        self.color.edit.setToolTip(qt("qt.xy_band_color_hint"))
        self.color.pick.setAutoDefault(False)
        self.color.pick.setMinimumWidth(84)
        self.color.pick.setMaximumWidth(120)
        form.addRow(qt("qt.xy_band_color"), self.color)

        self.alpha = QDoubleSpinBox()
        self.alpha.setObjectName("xyBandAlpha")
        self.alpha.setAccessibleName(qt("qt.xy_band_alpha"))
        self.alpha.setToolTip(qt("qt.xy_band_alpha_hint"))
        self.alpha.setLocale(QLocale(active_language()))
        self.alpha.setDecimals(2)
        self.alpha.setRange(MIN_BAND_ALPHA, MAX_BAND_ALPHA)
        self.alpha.setSingleStep(0.05)
        self.alpha.setKeyboardTracking(False)
        self.alpha.setValue(DEFAULT_BAND_ALPHA)
        form.addRow(qt("qt.xy_band_alpha"), self.alpha)

        self.note = QLabel()
        self.note.setObjectName("infoBanner")
        self.note.setWordWrap(True)
        self.note.setVisible(False)
        form.addRow(self.note)

        self.mode.currentIndexChanged.connect(self._changed)
        self.color.changed.connect(self._color_changed)
        self.color.edit.editingFinished.connect(self._changed)
        self.color.pick.clicked.connect(self._changed)
        self.alpha.valueChanged.connect(self._changed)

    def _paint_default_swatch(self) -> None:
        text = self.color.text()
        if not text and is_color_like(self._default_color):
            qcol = QColor(to_hex(self._default_color, keep_alpha=False))
            fg = "#111111" if qcol.lightnessF() > 0.56 else "#ffffff"
            self.color.pick.setStyleSheet(f"background: {qcol.name()}; color: {fg};")

    def _color_changed(self) -> None:
        self._paint_default_swatch()
        if not self._loading:
            self._on_change()

    def _changed(self, *_args) -> None:
        if self._loading:
            return
        self._sync_subcontrols()
        self._on_change()

    def _sync_subcontrols(self) -> None:
        is_band = self.mode.currentData() == BAND_STYLE
        can_edit = self.mode.isEnabled() and is_band
        self.color.setEnabled(can_edit)
        self.alpha.setEnabled(can_edit)

    def load(self, options: dict, default_color: str) -> None:
        self._loading = True
        try:
            self._default_color = default_color or "#1f77b4"
            mode = options.get(INTERVAL_STYLE, BARS_STYLE)
            if mode not in INTERVAL_STYLES:
                mode = BARS_STYLE
            with QSignalBlocker(self.mode), QSignalBlocker(self.color), QSignalBlocker(self.alpha):
                idx = self.mode.findData(mode)
                self.mode.setCurrentIndex(idx if idx >= 0 else 0)
                self.color.edit.setPlaceholderText(self._default_color)
                self.color.setText(str(options.get(INTERVAL_BAND_COLOR, "")))
                self._paint_default_swatch()
                raw_alpha = options.get(INTERVAL_BAND_ALPHA, DEFAULT_BAND_ALPHA)
                try:
                    alpha_val = float(str(raw_alpha).replace(",", "."))
                except (TypeError, ValueError):
                    alpha_val = DEFAULT_BAND_ALPHA
                self.alpha.setValue(max(MIN_BAND_ALPHA, min(MAX_BAND_ALPHA, alpha_val)))
            self._sync_subcontrols()
        finally:
            self._loading = False

    def apply_to(self, options: dict) -> dict:
        """Return updated copy of ``options`` with band keys persisted only when needed."""
        updated = dict(options)
        mode = self.mode.currentData() or BARS_STYLE
        if mode != BAND_STYLE:
            updated.pop(INTERVAL_STYLE, None)
            updated.pop(INTERVAL_BAND_COLOR, None)
            updated.pop(INTERVAL_BAND_ALPHA, None)
            return updated
        updated[INTERVAL_STYLE] = BAND_STYLE
        color = self.color.text()
        if color:
            updated[INTERVAL_BAND_COLOR] = color
        else:
            updated.pop(INTERVAL_BAND_COLOR, None)
        alpha = round(float(self.alpha.value()), 4)
        if abs(alpha - DEFAULT_BAND_ALPHA) >= 1e-9:
            updated[INTERVAL_BAND_ALPHA] = alpha
        else:
            updated.pop(INTERVAL_BAND_ALPHA, None)
        return clean_band_options(updated)

    def refresh_state(
        self,
        axes,
        series,
        style: dict,
        *,
        scales: dict | None = None,
        draw_style: str | None = None,
        side: str | None = None,
        default_color: str | None = None,
    ) -> None:
        if default_color:
            self._default_color = default_color
            self.color.edit.setPlaceholderText(self._default_color)
            self._paint_default_swatch()
        if series is None:
            self.setVisible(False)
            return
        saved_band = self.mode.currentData() == BAND_STYLE
        has_int = has_y_intervals(series)
        if not has_int and not saved_band:
            self.setVisible(False)
            return
        self.setVisible(True)
        problem = series_incompatibility(
            axes,
            series,
            style,
            scales=scales,
            draw_style=draw_style,
            side=side,
        )
        # Keep the mode selector enabled when Band is already saved so the user can switch back to Bars,
        # or when there is an X-order issue so confirmation can report it cleanly.
        if problem is None:
            self.mode.setEnabled(True)
            statuses = getattr(axes, BAND_STATUS_ATTR, {}) or {}
            status = statuses.get(series.key)
            if saved_band and status is not None and status.log_split:
                self.note.setText(qt("qt.xy_band_log_split"))
                self.note.setVisible(True)
            else:
                self.note.clear()
                self.note.setVisible(False)
        else:
            code, params = problem
            allow_toggle = saved_band or code in {"duplicate_x", "non_increasing_x"}
            self.mode.setEnabled(allow_toggle)
            self.note.setText(band_reason_text(code, params))
            self.note.setVisible(True)
        self._sync_subcontrols()
