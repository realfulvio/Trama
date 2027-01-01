"""Axis guides (extra ticks, labels, grid lines) and shaded bands on Qt.

Same records and validation as ``analisi.axis_guides``; the captions are the catalog keys of the classic
dialog (``analisi.axis_guides_dialog`` needs Tk, so its label tables are repeated here).
"""
from copy import deepcopy
from math import isfinite

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from analisi.axis_guides import (BAND_HATCHES, DEFAULT_BAND_ALPHA, DEFAULT_GUIDE_COLOR, DEFAULT_GUIDE_SIDE,
                                 DEFAULT_GUIDE_STYLE, DEFAULT_GUIDE_WIDTH, GUIDE_AXES, GUIDE_SIDES, GUIDE_STYLES,
                                 MAX_BANDS, MAX_GUIDES_TOTAL, axis_supports_guides, is_native_plot_axes,
                                 new_guide_id, normalise_bands, normalise_guides, validate_axis_guides_domain)
from analisi.data import decimal_comma
from analisi.i18n import tr, translate_message

from . import theme
from .axis_guides_preview import AxisGuidesPreview, format_number
from .graph_format import Choice, _color_button

AXIS_LABELS = {"x": "axis_guides.axis.x", "y": "axis_guides.axis.y"}
STYLE_LABELS = {"-": "axis_guides.style.solid", "--": "axis_guides.style.dashed", ":": "axis_guides.style.dotted",
                "-.": "axis_guides.style.dash_dot"}
SIDE_LABELS = {"primary": "axis_guides.side.primary", "opposite": "axis_guides.side.opposite"}
HATCH_LABELS = {"": "axis_guides.hatch.none", "/": "axis_guides.hatch.slash", "\\": "axis_guides.hatch.backslash",
                "|": "axis_guides.hatch.pipe", "-": "axis_guides.hatch.dash", "+": "axis_guides.hatch.plus",
                "x": "axis_guides.hatch.cross", ".": "axis_guides.hatch.dot", "o": "axis_guides.hatch.circle"}


def translate_guide_error(error):
    text = str(error)
    translated = translate_message(text, "axis_guides.error.")
    return translated if translated != text else translate_message(text, "graph.error.")


def _num(value):
    return format_number(value)


def _install_help_shortcut(widget):
    """Route F1 to the window shortcut list when this dialog is nested inside it."""
    target = None
    node = widget.parentWidget()
    while node is not None:
        if hasattr(node, "show_shortcuts"):
            target = node.show_shortcuts
            break
        node = node.parentWidget()
    if target is None:
        return None
    shortcut = QShortcut(QKeySequence("F1"), widget)
    shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
    shortcut.activated.connect(target)
    return shortcut


def _float(text, message):
    cleaned = text.strip()
    try:
        value = float(decimal_comma(cleaned))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(message) from None
    if not cleaned or "_" in cleaned or not isfinite(value):
        raise ValueError(message)
    return value


def _scale(axes, overrides, dimension):
    return (overrides or {}).get(dimension) or getattr(axes, dimension + "axis").get_scale()


def _scales(axes, overrides):
    return {"xscale": _scale(axes, overrides, "x"), "yscale": _scale(axes, overrides, "y")}


def _default_axis(axes, overrides):
    for dimension in GUIDE_AXES:
        if axis_supports_guides(axes, dimension, (overrides or {}).get(dimension)):
            return dimension
    return "y"


class _RecordEditor(QDialog):
    """A form for one guide or band; ``result`` is the canonical record after OK."""

    def __init__(self, parent, axes, title, overrides):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.axes, self.overrides, self.result = axes, overrides, None
        self.form = QFormLayout(self)
        self.fields = {}

    def choice(self, key, values, labels, value):
        self.fields[key] = Choice(values, labels, value)
        self.form.addRow(tr(f"axis_guides.field.{key}"), self.fields[key])

    def entry(self, key, value):
        self.fields[key] = QLineEdit(value)
        self.form.addRow(tr(f"axis_guides.field.{key}"), self.fields[key])

    def color(self, key, value):
        self.fields[key] = QLineEdit(value)
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.fields[key], 1)
        line.addWidget(_color_button(self.fields[key]))
        self.form.addRow(tr(f"axis_guides.field.{key}"), row)

    def check(self, key, value):
        self.fields[key] = QCheckBox(tr(f"axis_guides.field.{key}"))
        self.fields[key].setChecked(bool(value))
        self.form.addRow(self.fields[key])

    def finish(self):
        hint = QLabel(tr("axis_guides.note.decimal_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.form.addRow(hint)
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.setVisible(False)
        self.form.addRow(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("axis_guides.btn.ok"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("axis_guides.btn.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)
        self.help_shortcut = _install_help_shortcut(self)

    def text(self, key):
        return self.fields[key].text()

    def accept(self):
        try:
            self.result = self.read_record()
        except ValueError as error:
            self.problem.setText(translate_guide_error(error))
            self.problem.setVisible(True)
            return
        super().accept()


class GuideEditor(_RecordEditor):
    def __init__(self, parent, axes, record=None, overrides=None):
        super().__init__(parent, axes, tr("axis_guides.guide.edit_title" if record else "axis_guides.guide.add_title"),
                         overrides)
        axis = _default_axis(axes, overrides)
        self.record = deepcopy(record) if record else {
            "id": new_guide_id(), "axis": axis, "value": 1.0 if _scale(axes, overrides, axis) == "log" else 0.0,
            "tick": False, "line": True, "label": "", "color": DEFAULT_GUIDE_COLOR, "width": DEFAULT_GUIDE_WIDTH,
            "style": DEFAULT_GUIDE_STYLE, "visible": True}
        r = self.record
        self.choice("axis", GUIDE_AXES, AXIS_LABELS, r["axis"])
        self.entry("value", _num(r["value"]))
        for key, default in (("tick", False), ("line", True), ("visible", True)):
            self.check(key, r.get(key, default))
        self.entry("label", r.get("label", ""))
        self.color("color", r.get("color", DEFAULT_GUIDE_COLOR))
        self.entry("width", _num(r.get("width", DEFAULT_GUIDE_WIDTH)))
        self.choice("style", GUIDE_STYLES, STYLE_LABELS, r.get("style", DEFAULT_GUIDE_STYLE))
        self.choice("side", GUIDE_SIDES, SIDE_LABELS, r.get("side", DEFAULT_GUIDE_SIDE))
        self.color("label_color", r.get("label_color", ""))
        self.entry("font_size", "" if r.get("font_size") is None else _num(r["font_size"]))
        self.finish()

    def read_record(self):
        raw = {"id": self.record["id"], "axis": self.fields["axis"].value(),
               "value": _float(self.text("value"), tr("axis_guides.error.guide_value")),
               "tick": self.fields["tick"].isChecked(), "line": self.fields["line"].isChecked(),
               "visible": self.fields["visible"].isChecked(), "label": self.text("label"),
               "color": self.text("color").strip(),
               "width": _float(self.text("width"), tr("axis_guides.error.guide_width")),
               "style": self.fields["style"].value()}
        side = self.fields["side"].value()
        if side != DEFAULT_GUIDE_SIDE or "side" in self.record:
            raw["side"] = side
        if self.text("label_color").strip():
            raw["label_color"] = self.text("label_color").strip()
        if self.text("font_size").strip():
            raw["font_size"] = _float(self.text("font_size"), tr("axis_guides.error.guide_font_size"))
        record = normalise_guides([raw])[0]
        validate_axis_guides_domain(self.axes, [record], (), **_scales(self.axes, self.overrides))
        return record


class BandEditor(_RecordEditor):
    def __init__(self, parent, axes, record=None, overrides=None):
        super().__init__(parent, axes, tr("axis_guides.band.edit_title" if record else "axis_guides.band.add_title"),
                         overrides)
        axis = _default_axis(axes, overrides)
        log = _scale(axes, overrides, axis) == "log"
        self.record = deepcopy(record) if record else {
            "id": new_guide_id(), "axis": axis, "lower": 1.0 if log else 0.0, "upper": 10.0 if log else 1.0,
            "color": "#ccddee", "alpha": DEFAULT_BAND_ALPHA, "hatch": "", "visible": True}
        r = self.record
        self.choice("axis", GUIDE_AXES, AXIS_LABELS, r["axis"])
        self.entry("lower", _num(r["lower"]))
        self.entry("upper", _num(r["upper"]))
        self.color("color", r["color"])
        self.entry("alpha", _num(r.get("alpha", DEFAULT_BAND_ALPHA)))
        self.choice("hatch", BAND_HATCHES, HATCH_LABELS, r.get("hatch", ""))
        self.check("visible", r.get("visible", True))
        self.finish()

    def read_record(self):
        bounds = tr("axis_guides.error.band_bounds")
        raw = {"id": self.record["id"], "axis": self.fields["axis"].value(),
               "lower": _float(self.text("lower"), bounds), "upper": _float(self.text("upper"), bounds),
               "color": self.text("color").strip(),
               "alpha": _float(self.text("alpha"), tr("axis_guides.error.band_alpha")),
               "hatch": self.fields["hatch"].value(), "visible": self.fields["visible"].isChecked()}
        record = normalise_bands([raw])[0]
        validate_axis_guides_domain(self.axes, (), [record], **_scales(self.axes, self.overrides))
        return record


class _ListDialog(QDialog):
    """Guides or bands of one graph with an isolated interactive preview.

    ``records`` is the local draft; moving an item touches only that draft.  ``result`` is the validated list
    after Apply.  Existing constructors, commands and table columns are preserved; numeric position fields
    and the preview are added beside them.
    """

    limit, editor, columns, title = 0, None, (), ""
    kind = "guides"
    field_specs = ()

    def __init__(self, parent, axes, records, overrides=None):
        super().__init__(parent)
        self.setWindowTitle(tr(self.title))
        self.axes, self.overrides = axes, dict(overrides or {})
        self.records, self.result = deepcopy(list(records or [])), None
        self._syncing = False
        self._syncing_fields = False
        self._wide = None
        self._focus_set = False
        self._cleaned = False
        self.hint_text = tr("axis_guides.preview.status_hint")
        self.help_shortcut = None
        outer = QVBoxLayout(self)
        supported, note = self._support()
        self.supported = supported
        if note:
            label = QLabel(note)
            label.setObjectName("muted" if supported else "errorBanner")
            label.setWordWrap(True)
            outer.addWidget(label)
            self.support_note = label
        else:
            self.support_note = None

        self.preview = AxisGuidesPreview(self, kind=self.kind, axes=self.axes, records=self.records,
                                         overrides=self.overrides)
        self.preview_widget = self.preview

        self.fields_panel = QWidget()
        fields_layout = QVBoxLayout(self.fields_panel)
        fields_layout.setContentsMargins(0, 0, 0, 0)
        fields_layout.setSpacing(6)
        self.table = QTableWidget(0, len(self.columns))
        self.table.setHorizontalHeaderLabels([tr(key) for key in self.columns])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setTabKeyNavigation(False)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit())
        self.table.itemSelectionChanged.connect(self._selection_changed)
        fields_layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.buttons = {}
        for key, handler in (("add", self.add), ("edit", self.edit), ("duplicate", self.duplicate),
                             ("remove", self.remove)):
            button = QPushButton(tr(f"axis_guides.btn.{key}"))
            button.setAutoDefault(False)
            button.setDefault(False)
            button.clicked.connect(handler)
            row.addWidget(button)
            self.buttons[key] = button
        row.addStretch(1)
        fields_layout.addLayout(row)

        self.values_row = QHBoxLayout()
        self.values_row.setSpacing(6)
        self.fields = {}
        for key, label_key, accessible_key in self.field_specs:
            label = QLabel(tr(label_key))
            field = QLineEdit()
            field.setObjectName(f"axis{self.kind.title()}Field_{key}")
            field.setAccessibleName(tr(accessible_key))
            field.setToolTip(tr("axis_guides.preview.field_hint"))
            field.setMinimumWidth(84)
            field.setMaximumWidth(160)
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            label.setBuddy(field)
            field.textChanged.connect(lambda _text, field_key=key: self._on_field_text_changed(field_key))
            field.editingFinished.connect(lambda field_key=key: self._on_field_editing_finished(field_key))
            self.fields[key] = field
            self.values_row.addWidget(label)
            self.values_row.addWidget(field, 1)
        self.values_row.addStretch(1)
        self.value_field = self.fields.get("value")
        self.lower_field = self.fields.get("lower")
        self.upper_field = self.fields.get("upper")
        self.position_fields = self.fields
        fields_layout.addLayout(self.values_row)
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.setVisible(False)
        fields_layout.addWidget(self.problem)

        self.preview_panel = QWidget()
        preview_layout = QVBoxLayout(self.preview_panel)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(4)
        preview_layout.addWidget(self.preview, 1)
        self.preview_status = QLabel(self.hint_text)
        self.preview_status.setObjectName("muted")
        self.preview_status.setWordWrap(True)
        self.preview_status.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        preview_layout.addWidget(self.preview_status)
        self.preview_note = QLabel()
        self.preview_note.setObjectName("infoBanner")
        self.preview_note.setWordWrap(True)
        self.preview_note.setVisible(False)
        preview_layout.addWidget(self.preview_note)

        self.body = QWidget()
        self.body_layout = QGridLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(10)
        self._reflow(force=True)
        outer.addWidget(self.body, 1)

        self.dialog_buttons = QDialogButtonBox()
        self.apply_button = self.dialog_buttons.addButton(tr("axis_guides.btn.apply"),
                                                          QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = self.dialog_buttons.addButton(tr("axis_guides.btn.cancel"),
                                                           QDialogButtonBox.ButtonRole.RejectRole)
        self.apply_button.setDefault(True)
        self.apply_button.setAutoDefault(False)
        self.cancel_button.setAutoDefault(False)
        self.dialog_buttons.accepted.connect(self.accept)
        self.dialog_buttons.rejected.connect(self.reject)
        outer.addWidget(self.dialog_buttons)

        self.preview.selectionChanged.connect(self._preview_selected)
        self.preview.recordEdited.connect(self._preview_record_edited)
        self.preview.gestureChanged.connect(self._preview_gesture_changed)
        self.finished.connect(lambda _code: self._cleanup())
        self.help_shortcut = _install_help_shortcut(self)
        theme.fit_dialog(self, 1080, 720)
        self._reflow(force=True)
        self._apply_tab_order()
        self.fill(0 if self.records else None)

    # -- setup/helpers -----------------------------------------------------------------------------
    def _support(self):
        if not is_native_plot_axes(self.axes):
            return False, tr("axis_guides.note.unsupported_both")
        x_ok = axis_supports_guides(self.axes, "x", self.overrides.get("x"))
        y_ok = axis_supports_guides(self.axes, "y", self.overrides.get("y"))
        if not x_ok and not y_ok:
            return False, tr("axis_guides.note.unsupported_both")
        if not x_ok:
            return True, tr("axis_guides.note.unsupported_one", axis="X", other="Y")
        if not y_ok:
            return True, tr("axis_guides.note.unsupported_one", axis="Y", other="X")
        return True, ""

    def _reflow(self, *, force=False):
        if not hasattr(self, "body"):
            return
        wide = self.width() >= 880
        if not force and wide == self._wide:
            return
        self._wide = wide
        self.body_layout.removeWidget(self.fields_panel)
        self.body_layout.removeWidget(self.preview_panel)
        if wide:
            self.body_layout.addWidget(self.fields_panel, 0, 0)
            self.body_layout.addWidget(self.preview_panel, 0, 1)
            self.body_layout.setColumnStretch(0, 6)
            self.body_layout.setColumnStretch(1, 6)
            self.body_layout.setRowStretch(0, 1)
            self.body_layout.setRowStretch(1, 0)
        else:
            self.body_layout.addWidget(self.fields_panel, 0, 0)
            self.body_layout.addWidget(self.preview_panel, 1, 0)
            self.body_layout.setColumnStretch(0, 1)
            self.body_layout.setColumnStretch(1, 0)
            self.body_layout.setRowStretch(0, 2)
            self.body_layout.setRowStretch(1, 3)

    def _cleanup(self):
        if self._cleaned:
            return
        self._cleaned = True
        try:
            self.preview.shutdown()
        except Exception:
            pass

    def _apply_tab_order(self):
        chain = [self.table]
        chain.extend(self.fields[key] for key, _label, _accessible in self.field_specs if key in self.fields)
        chain.append(self.preview)
        chain.extend(self.buttons[key] for key in ("add", "edit", "duplicate", "remove"))
        chain.extend((self.apply_button, self.cancel_button))
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def _update_row(self, index):
        if index is None or not (0 <= index < len(self.records)):
            return
        record = self.records[index]
        for column, text in enumerate(self.row(record)):
            text = str(text)
            item = self.table.item(index, column)
            if item is None:
                self.table.setItem(index, column, QTableWidgetItem(text))
            elif item.text() != text:
                item.setText(text)

    def _row_text_for_fields(self, index):
        if index is None or not (0 <= index < len(self.records)):
            return {}
        record = self.records[index]
        return {key: record.get(key) for key in self.fields}

    def _field_message(self, key):
        if key == "value":
            return tr("axis_guides.error.guide_value")
        return tr("axis_guides.error.band_bounds")

    def _sync_fields(self, index):
        self._syncing_fields = True
        try:
            values = self._row_text_for_fields(index)
            enabled = index is not None and self.supported
            for key, field in self.fields.items():
                field.setEnabled(enabled)
                if index is None:
                    if field.text():
                        field.setText("")
                    continue
                value = values.get(key)
                text = _num(value) if value is not None else ""
                if field.text() != text:
                    field.setText(text)
                field.setCursorPosition(0)
        finally:
            self._syncing_fields = False

    def _show_error(self, message):
        self.problem.setText(message)
        self.problem.setVisible(True)

    def _clear_error(self):
        if self.problem.isVisible() or self.problem.text():
            self.problem.setText("")
            self.problem.setVisible(False)

    def _hidden_selected(self):
        index = self.selected()
        if index is None or not (0 <= index < len(self.records)):
            return False
        return not self.records[index].get("visible", True)

    def _update_preview_texts(self):
        if not hasattr(self, "preview_status"):
            return
        blocks = []
        if self._hidden_selected():
            blocks.append(tr("axis_guides.preview.hidden"))
        try:
            limit = self.preview.limit_text()
        except Exception:
            limit = ""
        if limit:
            blocks.append(limit)
        if blocks:
            self.preview_note.setText("\n".join(dict.fromkeys(blocks)))
            self.preview_note.setVisible(True)
        else:
            self.preview_note.setText("")
            self.preview_note.setVisible(False)
        text = self.preview.gesture_text or self.hint_text
        if self.preview_status.text() != text:
            self.preview_status.setText(text)

    # -- fields ------------------------------------------------------------------------------------
    def _apply_field_text(self, key, *, show_empty):
        index = self.selected()
        if index is None or not (0 <= index < len(self.records)):
            return False
        field = self.fields.get(key)
        if field is None or not self.supported:
            return False
        text = field.text()
        if not text.strip():
            if show_empty:
                self._show_error(self._field_message(key))
            return False
        try:
            value = _float(text, self._field_message(key))
        except ValueError as error:
            self._show_error(translate_guide_error(error))
            return False
        record = self.records[index]
        candidate = deepcopy(record)
        if key in ("lower", "upper", "value"):
            candidate[key] = value
        else:
            return False
        try:
            self.validate([candidate])
        except ValueError as error:
            self._show_error(translate_guide_error(error))
            return False
        previous = record.get(key)
        if previous != float(value):
            record[key] = float(value)
            self._update_row(index)
            self.preview.refresh_record(index)
            self._buttons()
            self._update_preview_texts()
        self._clear_error()
        return True

    def _on_field_text_changed(self, key):
        if self._syncing_fields:
            return
        text = self.fields[key].text()
        if not text.strip():
            return
        self._apply_field_text(key, show_empty=False)

    def _on_field_editing_finished(self, key):
        if self._syncing_fields:
            return
        self._apply_field_text(key, show_empty=True)

    def _commit_fields(self):
        if not self.fields:
            return True
        index = self.selected()
        if index is None:
            return True
        if not self.supported:
            return True
        for key in self.fields:
            if not self._apply_field_text(key, show_empty=True):
                return False
        return True

    # -- preview callbacks -------------------------------------------------------------------------
    def _preview_selected(self, index):
        if self._syncing:
            return
        if index is None or index < 0:
            return
        if index >= len(self.records):
            return
        if self.selected() == index:
            self._sync_fields(index)
            self._clear_error()
            self._buttons()
            self._update_preview_texts()
            return
        self._syncing = True
        try:
            self.table.blockSignals(True)
            self.table.selectRow(index)
            item = self.table.item(index, 0)
            if item is not None:
                self.table.scrollToItem(item)
            self.table.blockSignals(False)
        finally:
            self._syncing = False
        self._sync_fields(index)
        self._clear_error()
        self._buttons()
        self._update_preview_texts()

    def _preview_record_edited(self, index):
        if index is None or index != self.selected():
            return
        self._update_row(index)
        self._sync_fields(index)
        self._clear_error()
        self._buttons()
        self._update_preview_texts()

    def _preview_gesture_changed(self, _text):
        self._update_preview_texts()

    # -- table/commands ----------------------------------------------------------------------------
    def fill(self, selected=None):
        self._syncing = True
        try:
            self.table.blockSignals(True)
            self.table.setRowCount(len(self.records))
            for index, record in enumerate(self.records):
                for column, text in enumerate(self.row(record)):
                    self.table.setItem(index, column, QTableWidgetItem(str(text)))
            if selected is not None and self.records:
                self.table.selectRow(max(0, min(selected, len(self.records) - 1)))
            self.table.blockSignals(False)
        finally:
            self._syncing = False
        index = self.selected()
        if hasattr(self, "preview"):
            self._syncing = True
            try:
                self.preview.set_records(self.records)
                self.preview.set_selected(index if index is not None else -1)
            finally:
                self._syncing = False
        self._sync_fields(index)
        self._clear_error()
        self._buttons()
        self._update_preview_texts()

    def selected(self):
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def selected_record(self):
        index = self.selected()
        return self.records[index] if index is not None and 0 <= index < len(self.records) else None

    def _selection_changed(self):
        if self._syncing:
            return
        index = self.selected()
        if hasattr(self, "preview"):
            self._syncing = True
            try:
                self.preview.set_selected(index if index is not None else -1)
            finally:
                self._syncing = False
        self._sync_fields(index)
        self._clear_error()
        self._buttons()
        self._update_preview_texts()

    def _buttons(self):
        chosen, full = self.selected() is not None, len(self.records) >= self.limit
        states = {"add": self.supported and not full, "edit": self.supported and chosen,
                  "duplicate": self.supported and chosen and not full, "remove": chosen}
        for key, enabled in states.items():
            self.buttons[key].setEnabled(enabled)
        if hasattr(self, "fields"):
            index = self.selected()
            enabled = index is not None and self.supported
            for field in self.fields.values():
                field.setEnabled(enabled)

    def _open(self, record=None):
        dialog = self.editor(self, self.axes, record, self.overrides)
        return dialog.result if dialog.exec() == QDialog.DialogCode.Accepted else None

    def add(self):
        if not self._commit_fields():
            return
        if self.supported and len(self.records) < self.limit:
            record = self._open()
            if record is not None:
                self.records.append(record)
                self.fill(len(self.records) - 1)

    def edit(self):
        if not self._commit_fields():
            return
        index = self.selected()
        if index is not None and self.supported:
            record = self._open(self.records[index])
            if record is not None:
                self.records[index] = record
                self.fill(index)

    def duplicate(self):
        if not self._commit_fields():
            return
        index = self.selected()
        if index is not None and len(self.records) < self.limit:
            copied = deepcopy(self.records[index])
            copied["id"] = new_guide_id()
            self.records.insert(index + 1, copied)
            self.fill(index + 1)

    def remove(self):
        if not self._commit_fields():
            return
        index = self.selected()
        if index is not None:
            del self.records[index]
            self.fill(index)

    def accept(self):
        if hasattr(self, "preview") and self.preview.has_active_gesture():
            self.preview.commit_interaction()
        if not self._commit_fields():
            return
        try:
            self.result = self.validate(self.records)
        except ValueError as error:
            self._show_error(translate_guide_error(error))
            return
        super().accept()

    def reject(self):
        if hasattr(self, "preview") and self.preview.has_active_gesture():
            self.preview.cancel_all(notify=False)
        super().reject()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and hasattr(self, "preview") and self.preview.has_active_gesture():
            self.preview.cancel_gesture()
            event.accept()
            return
        super().keyPressEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._reflow()
        if not self._focus_set:
            self._focus_set = True
            self.table.setFocus(Qt.FocusReason.OtherFocusReason)
        self._update_preview_texts()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def closeEvent(self, event):
        super().closeEvent(event)
        self._cleanup()


def _yes(value):
    return tr("axis_guides.yes") if value else tr("axis_guides.no")


class AxisGuidesDialog(_ListDialog):
    limit, editor, title = MAX_GUIDES_TOTAL, GuideEditor, "axis_guides.guides.title"
    kind = "guides"
    columns = ("axis_guides.col.axis", "axis_guides.col.value", "axis_guides.col.tick", "axis_guides.col.line",
               "axis_guides.col.label", "axis_guides.col.side", "axis_guides.col.visible")
    field_specs = (("value", "axis_guides.col.value", "axis_guides.field.value"),)

    @staticmethod
    def row(record):
        return (record["axis"].upper(), _num(record["value"]), _yes(record.get("tick", False)),
                _yes(record.get("line", True)), record.get("label", ""),
                tr(SIDE_LABELS[record.get("side", DEFAULT_GUIDE_SIDE)]), _yes(record.get("visible", True)))

    def validate(self, records):
        records = normalise_guides(records)
        validate_axis_guides_domain(self.axes, records, (), **_scales(self.axes, self.overrides))
        return records


class AxisBandsDialog(_ListDialog):
    limit, editor, title = MAX_BANDS, BandEditor, "axis_guides.bands.title"
    kind = "bands"
    columns = ("axis_guides.col.axis", "axis_guides.col.lower", "axis_guides.col.upper", "axis_guides.col.color",
               "axis_guides.col.alpha", "axis_guides.col.hatch", "axis_guides.col.visible")
    field_specs = (("lower", "axis_guides.col.lower", "axis_guides.field.lower"),
                   ("upper", "axis_guides.col.upper", "axis_guides.field.upper"))

    @staticmethod
    def row(record):
        return (record["axis"].upper(), _num(record["lower"]), _num(record["upper"]), record["color"],
                _num(record.get("alpha", DEFAULT_BAND_ALPHA)),
                tr(HATCH_LABELS.get(record.get("hatch", ""), "axis_guides.hatch.none")),
                _yes(record.get("visible", True)))

    def validate(self, records):
        records = normalise_bands(records)
        validate_axis_guides_domain(self.axes, (), records, **_scales(self.axes, self.overrides))
        return records
