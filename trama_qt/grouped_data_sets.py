"""Select, show, reorder, and format boundaries between data sets of a grouped graph."""
from math import isfinite

from matplotlib.colors import is_color_like
from PySide6.QtCore import QLocale, QSignalBlocker, QTimer, Qt
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QRadioButton,
                               QVBoxLayout, QWidget)

from analisi.category_graphs import (AS_GRAPH, BARS as GROUPED_BARS, DEFAULT_DIVIDER_STYLE, DIVIDER_STYLES,
                                     GAP_BEFORE, NEW_BLOCK, OVERLAY_PREVIOUS, SIDE_BY_SIDE)
from analisi.data import decimal_comma
from analisi.i18n import active_language, tr
from .strings import qt


DIVIDER_STYLE_LABELS = {
    "solid": "axis_guides.style.solid",
    "dashed": "axis_guides.style.dashed",
    "dotted": "axis_guides.style.dotted",
    "dash-dot": "axis_guides.style.dash_dot",
}


def _format_width(value):
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        text = f"{float(value):g}"
        return text.replace(".", ",") if active_language() == "it" else text
    return str(value)


class GroupedDataSets(QWidget):
    def __init__(self, dialog, appearance):
        super().__init__()
        from .graph_format import Choice, _color_button

        self.dialog = dialog
        self._loading_boundary = False
        self._active_boundary_name = None
        self._spacing_drafts = {name: float(val) for name, val in dialog.grouped_boundary_spacing.items()}
        self._divider_drafts = {
            name: {
                "color": str(cfg.get("color", "")),
                "width": _format_width(cfg.get("width")),
                "line_style": cfg.get("line_style", DEFAULT_DIVIDER_STYLE),
            }
            for name, cfg in dialog.grouped_dividers.items()
        }
        self.list = QListWidget()
        self.list.setAccessibleName(tr("grouped_bar.datasets"))
        self.edit = QPushButton(tr("grouped_bar.edit_series"))
        self.edit.setAutoDefault(False)
        self.edit.clicked.connect(lambda: dialog.tabs.setCurrentWidget(appearance))
        self.list.itemActivated.connect(lambda _: self.edit.click())

        self.columns = QHBoxLayout(self)
        layout = QVBoxLayout()
        self.columns.addLayout(layout, 3)
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        row.addWidget(self.list, 1)
        self.buttons = {}
        order = dialog.grouped_order
        handles = (dialog.grouped_meta or {}).get("handles", {})
        names = {id(handle): name for name, handle in handles.items()}
        self.series_items = []
        self.order_items = {}
        for index, series in enumerate(dialog.series):
            item = QListWidgetItem(dialog.selector.itemText(index))
            item.setData(Qt.ItemDataRole.UserRole, index)
            if "visible" in series.fields:
                shown = dialog.series_values.get(series.key, {}).get("visible", True)
                item.setCheckState(Qt.CheckState.Checked if shown else Qt.CheckState.Unchecked)
            self.series_items.append(item)
            name = names.get(id(series.artist), series.name)
            if name in order and name not in self.order_items:
                self.order_items[name] = item
        for name in order:
            if name not in self.order_items:
                self.order_items[name] = QListWidgetItem(name)
            self.list.addItem(self.order_items[name])
        for item in self.series_items:
            if item.listWidget() is None:
                self.list.addItem(item)
        self._item_names = {id(item): name for name, item in self.order_items.items()}

        if dialog.grouped is not None and len(order) > 1:
            controls = QVBoxLayout()
            row.addLayout(controls)
            for key in ("top", "up", "reverse", "down", "bottom"):
                button = QPushButton(qt("qt.series_order_" + key))
                button.setAutoDefault(False)
                button.clicked.connect(lambda checked=False, command=key: self.reorder(command))
                controls.addWidget(button)
                self.buttons[key] = button
            controls.addStretch()

        self.boundary_group = QGroupBox(tr("grouped.boundary.title"))
        self.boundary_group.setObjectName("groupedBoundarySpacing")
        boundary_layout = QVBoxLayout(self.boundary_group)
        boundary_layout.setSpacing(6)

        spacing_row = QHBoxLayout()
        self.spacing_normal = QRadioButton(tr("grouped.boundary.normal"))
        self.spacing_normal.setObjectName("boundarySpacingNormal")
        self.spacing_custom = QRadioButton(tr("grouped.boundary.custom"))
        self.spacing_custom.setObjectName("boundarySpacingCustom")
        self.spacing_percent = QDoubleSpinBox()
        self.spacing_percent.setObjectName("boundarySpacingPercent")
        self.spacing_percent.setAccessibleName(tr("grouped.boundary.percent"))
        self.spacing_percent.setLocale(QLocale(active_language()))
        self.spacing_percent.setDecimals(2)
        self.spacing_percent.setRange(0.0, 500.0)
        self.spacing_percent.setSuffix(" %")
        self.spacing_percent.setKeyboardTracking(False)
        spacing_row.addWidget(self.spacing_normal)
        spacing_row.addWidget(self.spacing_custom)
        spacing_row.addWidget(self.spacing_percent)
        spacing_row.addStretch(1)
        boundary_layout.addLayout(spacing_row)

        self.divider_enabled = QCheckBox(tr("grouped.boundary.show_divider"))
        self.divider_enabled.setObjectName("boundaryShowDivider")
        boundary_layout.addWidget(self.divider_enabled)

        divider_form = QFormLayout()
        divider_form.setContentsMargins(0, 0, 0, 0)
        divider_form.setVerticalSpacing(4)
        self.divider_color = QLineEdit()
        self.divider_color.setObjectName("boundaryDividerColor")
        self.divider_color.setAccessibleName(tr("grouped.boundary.divider_color"))
        self.divider_color.setPlaceholderText(tr("grouped.boundary.color_hint"))
        self.divider_color_button = _color_button(self.divider_color)
        self.divider_color_button.setAutoDefault(False)
        color_caption = tr("grouped.boundary.divider_color")
        pick_desc = f"{color_caption} · {self.divider_color_button.text()}"
        self.divider_color_button.setAccessibleName(pick_desc)
        self.divider_color_button.setToolTip(pick_desc)
        color_row = QHBoxLayout()
        color_row.setContentsMargins(0, 0, 0, 0)
        color_row.addWidget(self.divider_color, 1)
        color_row.addWidget(self.divider_color_button)
        divider_form.addRow(color_caption, color_row)

        self.divider_width = QLineEdit()
        self.divider_width.setObjectName("boundaryDividerWidth")
        self.divider_width.setAccessibleName(tr("grouped.boundary.divider_width"))
        self.divider_width.setPlaceholderText(tr("grouped.boundary.width_hint"))
        divider_form.addRow(tr("grouped.boundary.divider_width"), self.divider_width)

        self.divider_style = Choice(DIVIDER_STYLES, DIVIDER_STYLE_LABELS, DEFAULT_DIVIDER_STYLE)
        self.divider_style.setObjectName("boundaryDividerStyle")
        self.divider_style.setAccessibleName(tr("grouped.boundary.divider_style"))
        divider_form.addRow(tr("grouped.boundary.divider_style"), self.divider_style)
        boundary_layout.addLayout(divider_form)

        self.boundary_note = QLabel()
        self.boundary_note.setObjectName("infoBanner")
        self.boundary_note.setWordWrap(True)
        self.boundary_note.setVisible(False)
        boundary_layout.addWidget(self.boundary_note)

        layout.addWidget(self.boundary_group)
        layout.addWidget(self.edit)

        order_widgets = [self.list, *(self.buttons[k] for k in ("top", "up", "reverse", "down", "bottom") if k in self.buttons)]
        chain = [
            *order_widgets,
            self.spacing_normal,
            self.spacing_custom,
            self.spacing_percent,
            self.divider_enabled,
            self.divider_color,
            self.divider_color_button,
            self.divider_width,
            self.divider_style,
            self.edit,
        ]
        for first_w, second_w in zip(chain[:-1], chain[1:], strict=True):
            QWidget.setTabOrder(first_w, second_w)

        self._boundary_timer = QTimer(self)
        self._boundary_timer.setInterval(120)
        self._boundary_timer.setSingleShot(True)
        self._boundary_timer.timeout.connect(self._apply_boundary_preview)

        self.spacing_normal.toggled.connect(self._on_spacing_mode_toggled)
        self.spacing_custom.toggled.connect(self._on_spacing_mode_toggled)
        self.spacing_percent.valueChanged.connect(lambda _: self._schedule_boundary_preview())
        self.divider_enabled.toggled.connect(self._on_divider_toggled)
        self.divider_color.editingFinished.connect(self._apply_boundary_preview)
        self.divider_color_button.clicked.connect(self._apply_boundary_preview)
        self.divider_width.editingFinished.connect(self._apply_boundary_preview)
        self.divider_style.currentIndexChanged.connect(self._apply_boundary_preview)

        self.list.itemChanged.connect(self.change_visible)
        self.list.currentRowChanged.connect(self.select_series)
        dialog.selector.currentIndexChanged.connect(self.select_item)
        dialog.series_fields["visible"].toggled.connect(self.reflect_visible)
        if dialog.grouped_place is not None:
            dialog.grouped_place.currentIndexChanged.connect(self.refresh_boundary)
        self.select_item(dialog.selector.currentIndex())
        self.refresh_buttons()
        self.refresh_boundary()

    def _current_series_name(self):
        item = self.list.currentItem()
        if item is not None:
            name = self._item_names.get(id(item))
            if name is not None:
                return name
        row = self.list.currentRow()
        if 0 <= row < len(self.dialog.grouped_order):
            return self.dialog.grouped_order[row]
        return None

    def boundary_disable_reason(self, name):
        if name is None or self.dialog._grouped_global_style != GROUPED_BARS:
            return "not_bars"
        if self.dialog._grouped_stacked:
            return "stacked"
        order = self.dialog.grouped_order
        if name not in order:
            return "not_bars"
        idx = order.index(name)
        if idx == 0:
            return "first"
        mode = self.dialog.grouped_placement_map.get(name, AS_GRAPH)
        if mode == AS_GRAPH:
            mode = OVERLAY_PREVIOUS if self.dialog._grouped_layout == "Superimposed" else SIDE_BY_SIDE
        if mode == NEW_BLOCK:
            return "block"
        if mode not in (SIDE_BY_SIDE, GAP_BEFORE):
            return "shared"
        return None

    def _schedule_boundary_preview(self):
        if not self._loading_boundary:
            self._boundary_timer.start()

    def _on_spacing_mode_toggled(self, *_):
        if self._loading_boundary:
            return
        name = self._active_boundary_name
        enabled = name is not None and self.boundary_disable_reason(name) is None
        self.spacing_percent.setEnabled(enabled and self.spacing_custom.isChecked())
        self._apply_boundary_preview()

    def _on_divider_toggled(self, checked):
        if self._loading_boundary:
            return
        name = self._active_boundary_name
        enabled = name is not None and self.boundary_disable_reason(name) is None
        fields_enabled = enabled and checked
        for widget in (self.divider_color, self.divider_color_button, self.divider_width, self.divider_style):
            widget.setEnabled(fields_enabled)
        self._apply_boundary_preview()

    def _apply_boundary_preview(self):
        if self._loading_boundary:
            return
        self.store_boundary()
        self.dialog._update_grouped_preview()

    def store_boundary(self):
        name = self._active_boundary_name
        if name is None or self._loading_boundary or not self.spacing_normal.isEnabled():
            return
        self.spacing_percent.interpretText()
        pct = float(self.spacing_percent.value())
        self._spacing_drafts[name] = pct
        if self.spacing_custom.isChecked():
            self.dialog.grouped_boundary_spacing[name] = pct
        else:
            self.dialog.grouped_boundary_spacing.pop(name, None)

        color_text = self.divider_color.text().strip()
        width_text = self.divider_width.text().strip()
        style_val = self.divider_style.value() or DEFAULT_DIVIDER_STYLE
        self._divider_drafts[name] = {"color": color_text, "width": width_text, "line_style": style_val}
        if self.divider_enabled.isChecked():
            draft = {}
            if color_text:
                draft["color"] = color_text
            if width_text:
                draft["width"] = width_text
            if style_val != DEFAULT_DIVIDER_STYLE:
                draft["line_style"] = style_val
            self.dialog.grouped_dividers[name] = draft
        else:
            self.dialog.grouped_dividers.pop(name, None)

    def refresh_boundary(self, *_):
        name = self._current_series_name()
        self._loading_boundary = True
        try:
            reason = self.boundary_disable_reason(name)
            enabled = reason is None
            is_custom = name is not None and name in self.dialog.grouped_boundary_spacing
            pct = (self.dialog.grouped_boundary_spacing.get(name, self._spacing_drafts.get(name, 100.0))
                   if name is not None else 100.0)
            show_div = name is not None and name in self.dialog.grouped_dividers
            saved_div = self.dialog.grouped_dividers.get(name, {}) if name is not None else {}
            draft = self._divider_drafts.get(name, {}) if name is not None else {}
            color_text = draft.get("color", str(saved_div.get("color", "")))
            width_text = draft.get("width", _format_width(saved_div.get("width")))
            style_val = draft.get("line_style", saved_div.get("line_style", DEFAULT_DIVIDER_STYLE))

            with QSignalBlocker(self.spacing_normal), QSignalBlocker(self.spacing_custom), QSignalBlocker(self.spacing_percent):
                (self.spacing_custom if is_custom else self.spacing_normal).setChecked(True)
                self.spacing_percent.setValue(pct)
            with (QSignalBlocker(self.divider_enabled), QSignalBlocker(self.divider_color),
                  QSignalBlocker(self.divider_width), QSignalBlocker(self.divider_style)):
                self.divider_enabled.setChecked(show_div)
                self.divider_color.setText(color_text)
                self.divider_width.setText(width_text)
                self.divider_style.set(style_val)

            self.spacing_normal.setEnabled(enabled)
            self.spacing_custom.setEnabled(enabled)
            self.spacing_percent.setEnabled(enabled and is_custom)
            self.divider_enabled.setEnabled(enabled)
            div_fields_enabled = enabled and show_div
            for widget in (self.divider_color, self.divider_color_button, self.divider_width, self.divider_style):
                widget.setEnabled(div_fields_enabled)

            if reason is not None:
                self.boundary_note.setText(tr(f"grouped.boundary.reason_{reason}"))
                self.boundary_note.setVisible(True)
            else:
                self.boundary_note.clear()
                self.boundary_note.setVisible(False)
            self._active_boundary_name = name
        finally:
            self._loading_boundary = False

    def _focus_series_field(self, name, widget):
        item = self.order_items.get(name)
        if item is not None:
            self.list.setCurrentItem(item)
        target = widget if widget.isEnabled() else self.list
        self.dialog._focus(self, target)

    def read_dividers(self):
        self.store_boundary()
        parsed = {}
        for name, draft in self.dialog.grouped_dividers.items():
            entry = {}
            color = str(draft.get("color", "")).strip()
            if color:
                if len(color) > 40 or color.lower() == "none" or not is_color_like(color):
                    self._focus_series_field(name, self.divider_color)
                    raise ValueError(tr("grouped.boundary.error_color"))
                entry["color"] = color
            raw_width = draft.get("width", "")
            if isinstance(raw_width, str):
                text = raw_width.strip()
                if text:
                    try:
                        width = float(decimal_comma(text)) if "_" not in text else float("nan")
                    except ValueError:
                        width = float("nan")
                    if not isfinite(width) or not 0.1 <= width <= 72:
                        self._focus_series_field(name, self.divider_width)
                        raise ValueError(tr("grouped.boundary.error_width"))
                    entry["width"] = width
            elif isinstance(raw_width, (int, float)):
                width = float(raw_width)
                if not isfinite(width) or not 0.1 <= width <= 72:
                    self._focus_series_field(name, self.divider_width)
                    raise ValueError(tr("grouped.boundary.error_width"))
                entry["width"] = width
            line_style = draft.get("line_style", DEFAULT_DIVIDER_STYLE)
            if line_style not in DIVIDER_STYLES:
                self._focus_series_field(name, self.divider_style)
                raise ValueError(tr("grouped.boundary.error_style"))
            if line_style != DEFAULT_DIVIDER_STYLE:
                entry["line_style"] = line_style
            parsed[name] = entry
        return parsed

    def select_item(self, index):
        if 0 <= index < len(self.series_items):
            self.list.setCurrentItem(self.series_items[index])

    def select_series(self):
        self.store_boundary()
        item = self.list.currentItem()
        index = item.data(Qt.ItemDataRole.UserRole) if item else None
        if index is not None:
            self.dialog.selector.setCurrentIndex(index)
        self.refresh_buttons()
        self.refresh_boundary()

    def refresh_buttons(self):
        row = self.list.currentRow()
        size = len(self.dialog.grouped_order)
        earlier = 0 < row < size
        later = 0 <= row < size - 1
        states = {"top": earlier, "up": earlier, "reverse": 0 <= row < size,
                  "down": later, "bottom": later}
        for key, button in self.buttons.items():
            button.setEnabled(states[key])
        item = self.list.currentItem()
        self.edit.setEnabled(item is not None and item.data(Qt.ItemDataRole.UserRole) is not None)

    def reorder(self, command):
        self.store_boundary()
        order = self.dialog.grouped_order
        row = self.list.currentRow()
        current = self.list.currentItem()
        if not 0 <= row < len(order):
            return
        if command == "reverse":
            order.reverse()
        else:
            target = {"top": 0, "up": row - 1, "down": row + 1, "bottom": len(order) - 1}[command]
            if not 0 <= target < len(order) or target == row:
                return
            order.insert(target, order.pop(row))
        with QSignalBlocker(self.list):
            for i, name in enumerate(order):
                item = self.order_items[name]
                if self.list.row(item) != i:
                    self.list.insertItem(i, self.list.takeItem(self.list.row(item)))
            self.list.setCurrentItem(current)
        self.refresh_buttons()
        self.refresh_boundary()
        self.dialog._update_grouped_preview()

    def reflect_visible(self, checked):
        index = self.dialog.selector.currentIndex()
        if index >= 0 and "visible" in self.dialog.series[index].fields:
            with QSignalBlocker(self.list):
                self.series_items[index].setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def change_visible(self, item):
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None:
            return
        checked = item.checkState() == Qt.CheckState.Checked
        self.dialog.selector.setCurrentIndex(index)
        self.dialog.series_fields["visible"].setChecked(checked)
        self.dialog._update_grouped_preview()
