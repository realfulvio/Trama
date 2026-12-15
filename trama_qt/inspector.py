"""Graph Inspector on Qt: a side panel that previews style changes on the live graph.

Same contract as the classic panel (``analisi.graph_inspector``): it edits a draft copy of the confirmed
style, previews every valid change with ``apply_style`` and hands the draft to ``commit`` only on Apply.
Cancel, closing the panel and leaving the graph restore the confirmed style. Keys it does not manage stay
in the draft untouched.
"""
from copy import deepcopy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from analisi.axis_breaks import (AXIS_BREAKS, SUPPORT_ATTR, axis_breaks_panel_problem, axis_breaks_problem,
                                 axis_breaks_reason)
from analisi.plot_insets import INSET_SUPPORT_ATTR, PLOT_INSETS, insets_problem, insets_reason
from analisi.bubble_style import describe_bubble_artists
from analisi.hierarchical_style import describe_hierarchical_artists
from analisi.linked_axes import LINKED_AXES, linked_axes_status, supported_dimensions
from analisi.i18n import tr, translate_message
from analisi.observation_labels import LABELS
from analisi.point_style import POINTS
from analisi.presentation import (LEGEND_LOCATIONS, LINE_STYLES, MARKERS, SCALES, active_series_fields, apply_style,
                                  axis_has_numeric_ticks, capture_defaults, graph_groups, graph_series,
                                  validate_graph_style, zero_baseline_axes)
from analisi.xy_error_bands import (INTERVAL_STYLE, has_y_intervals, validate_band_confirmation)
from analisi.xy_series import XY_METHOD

from .graph_format import LEGEND_LABELS, LINE_LABELS, MARKER_LABELS, SCALE_LABELS, Choice, _color_button, series_name
from .label_inspector import LabelEditor
from .point_inspector import PointEditor
from .xy_error_bands import XYBandControls, series_default_color, translate_band_error

AUTO = "Default"
AUTO_LABELS = {AUTO: "graph.choice.default"}
CAPTIONS = {key: "graph.inspector." + key
            for key in ("label", "color", "line_style", "width", "marker", "marker_size", "marker_color")}
TEXT_FIELDS = {"title": 0, "xlabel": 1, "ylabel": 2}
NUMBER_FIELDS = {"width", "marker_size"}
SECTION_KEYS = {"data": ("series",), "points": (POINTS,), "labels": (LABELS,),
                "axes": ("xlabel", "ylabel", "xscale", "yscale", AXIS_BREAKS, LINKED_AXES, PLOT_INSETS),
                "bubble": ("bubble",),
                "page": ("title", "grid", "legend")}
PREVIEW_DELAY_MS = 350


class FieldProblem(ValueError):
    pass


def _translated(error):
    """An engine message in the active language: graph messages first, then the linked-axes ones."""
    from analisi.observation_labels import translate_label_error
    from analisi.point_style import translate_point_error
    from .axis_breaks import translate_breaks_error
    from .linked_axes import translate_linked_error

    text = translate_band_error(error)
    if text == str(error):
        text = translate_message(error)
    for translate in (translate_point_error, translate_label_error, translate_breaks_error, translate_linked_error):
        if text == str(error):
            text = translate(error)
    return text


def _number(text, what):
    try:
        return float(text.replace(",", ".")) if text.count(",") <= 1 else float(text)
    except ValueError as error:
        raise FieldProblem(tr(what)) from error


class GraphInspector(QFrame):
    def __init__(self, run, canvas, *, confirmed, commit, closed, element=None, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setFixedWidth(330)  # Room for the rounded fields at 150% without a sideways scroll bar.
        self.run, self.canvas, self.figure = run, canvas, canvas.figure
        self._confirmed, self._commit, self._closed = confirmed, commit, closed
        self._xy = run.method == XY_METHOD
        self.axes = self.figure.axes[0]
        capture_defaults(self.figure)
        self.defaults = self.axes._tramastat_defaults
        self.groups = graph_groups(self.axes)
        self.elements = self._elements()
        self.draft = deepcopy(self._confirmed() or {})
        self.errors, self.messages, self.widgets = {}, {}, {}
        self._due = []
        self._loading = False
        self._element_key = element
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(PREVIEW_DELAY_MS)
        self.timer.timeout.connect(self._flush)
        self._build()
        self._load()
        self._click = canvas.mpl_connect("button_press_event", self._clicked)

    # -- construction ---------------------------------------------------------------------------------
    def _elements(self):
        names = [group.name for group in self.groups]
        elements = []
        for group in self.groups:
            name = group.name
            if names.count(name) > 1:
                parts = group.key.split(":", 3)
                name = f"{name} ({parts[2]})" if len(parts) > 3 else f"{name} ({group.key})"
            elements.append({"kind": "group", "key": group.key, "name": name, "item": group})
        if not elements:
            elements = [{"kind": "series", "key": series.key, "name": series_name(series), "item": series}
                        for series in graph_series(self.axes)]
        return elements

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        title = QLabel(tr("graph.inspector.title"))
        title.setObjectName("sectionTitle")
        outer.addWidget(title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(0, 0, 4, 0)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        warning = getattr(self.run.result, "style_warning", None)
        if warning:
            label = QLabel(tr("graph.inspector.review", warning=warning))
            label.setObjectName("errorBanner")
            label.setWordWrap(True)
            self.body.addWidget(label)
        if describe_hierarchical_artists(self.figure):
            button = QPushButton(tr("hierarchy.style.button"))
            button.clicked.connect(self.edit_hierarchical)
            self.body.addWidget(button)
        self.bubble_section = None
        if describe_bubble_artists(self.figure):
            from .bubble_style import BubbleInspectorSection
            self.bubble_section = BubbleInspectorSection(self)
        self._data_section()
        self.points = PointEditor(self)
        self.labels = LabelEditor(self)
        self._axes_section()
        self._page_section()
        self.body.addStretch(1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.hide()
        outer.addWidget(self.status)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.apply_button = QPushButton(tr("graph.inspector.apply"))
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(self.apply)
        self.cancel_button = QPushButton(tr("graph.inspector.cancel"))
        self.cancel_button.clicked.connect(self.cancel)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.cancel_button)
        outer.addLayout(buttons)

    def _section(self, name, title):
        box = QGroupBox(title)
        form = QFormLayout(box)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.body.addWidget(box)
        return form

    def _finish(self, form, name):
        reset = QPushButton(tr("graph.inspector.reset_section"))
        reset.clicked.connect(lambda: self.reset_section(name))
        form.addRow(reset)

    def _message(self, form, source):
        label = QLabel()
        label.setObjectName("errorBanner")
        label.setWordWrap(True)
        label.setVisible(False)
        form.addRow(label)
        self.messages[source] = label

    def _line(self, form, source, caption):
        field = QLineEdit()
        field.textEdited.connect(lambda _text: self._schedule(source))
        field.editingFinished.connect(lambda: self._now(source))
        form.addRow(caption, field)
        self.widgets[source] = field
        self._message(form, source)
        return field

    def _choice(self, form, source, caption, values, labels):
        field = Choice(values, labels)
        field.currentIndexChanged.connect(lambda _i: self._now(source))
        form.addRow(caption, field)
        self.widgets[source] = field
        self._message(form, source)
        return field

    def _data_section(self):
        form = self._section("data", tr("graph.inspector.data"))
        self.selector = QComboBox()
        self.selector.addItems([item["name"] for item in self.elements])
        self.selector.setEnabled(bool(self.elements))
        self.selector.currentIndexChanged.connect(lambda _i: self._select())
        form.addRow(tr("graph.inspector.element"), self.selector)
        if not self.elements:
            hint = QLabel(tr("graph.series.none"))
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            form.addRow(hint)
        elif self._xy:
            self.xy_hint = QLabel(tr("graph.inspector.xy_hint"))
            self.xy_hint.setObjectName("muted")
            self.xy_hint.setWordWrap(True)
            form.addRow(self.xy_hint)
        self.fields = {}
        for key, caption in CAPTIONS.items():
            source = "element:" + key
            if key == "line_style":
                field = self._choice(form, source, tr(caption), (AUTO, *LINE_STYLES), {**AUTO_LABELS, **LINE_LABELS})
            elif key == "marker":
                field = self._choice(form, source, tr(caption), (AUTO, *MARKERS), {**AUTO_LABELS, **MARKER_LABELS})
            else:
                field = QLineEdit()
                field.textEdited.connect(lambda _text, source=source: self._schedule(source))
                field.editingFinished.connect(lambda source=source: self._now(source))
                if key in {"color", "marker_color"}:
                    row = QWidget()
                    line = QHBoxLayout(row)
                    line.setContentsMargins(0, 0, 0, 0)
                    line.addWidget(field, 1)
                    button = _color_button(field)
                    button.clicked.connect(lambda _=False, source=source: self._now(source))
                    line.addWidget(button)
                    form.addRow(tr(caption), row)
                    field.row = row
                else:
                    form.addRow(tr(caption), field)
                self.widgets[source] = field
                self._message(form, source)
            self.fields[key] = field
        visible = QCheckBox(tr("graph.inspector.show"))
        visible.toggled.connect(lambda _on: self._now("element:visible"))
        form.addRow(visible)
        self.fields["visible"] = self.widgets["element:visible"] = visible
        self.messages["element:visible"] = QLabel()
        self.xy_band_controls = None
        has_xy_bands = (
            any(item["kind"] == "series" and has_y_intervals(item["item"]) for item in self.elements)
            or any(isinstance(opts, dict) and INTERVAL_STYLE in opts for opts in self.draft.get("series", {}).values())
        )
        if has_xy_bands:
            self.xy_band_controls = XYBandControls(lambda: self._now("element:xy_band"), compact=True)
            form.addRow(self.xy_band_controls)
            self.widgets["element:xy_band"] = self.xy_band_controls
            self._message(form, "element:xy_band")
        self.data_form = form
        hint = QLabel(tr("graph.inspector.blank_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        form.addRow(hint)
        self._finish(form, "data")

    def _axes_section(self):
        form = self._section("axes", tr("graph.inspector.axes"))
        self._line(form, "xlabel", tr("graph.field.xlabel"))
        self._line(form, "ylabel", tr("graph.field.ylabel"))
        for dimension in ("x", "y"):
            zero = dimension in zero_baseline_axes(self.axes)
            self._choice(form, dimension + "scale", tr("graph.inspector.scale", axis=dimension.upper()),
                         ("linear",) if zero else SCALES, SCALE_LABELS)
            row = QWidget()
            pair = QHBoxLayout(row)
            pair.setContentsMargins(0, 0, 0, 0)
            source = dimension + "range"
            for bound in ("min", "max"):
                field = QLineEdit()
                field.textEdited.connect(lambda _text, source=source: self._schedule(source))
                field.editingFinished.connect(lambda source=source: self._now(source))
                pair.addWidget(field)
                self.widgets[dimension + bound] = field
            form.addRow(tr("graph.inspector.range", axis=dimension.upper()), row)
            self._message(form, source)
            hint = QLabel(tr("graph.inspector.automatic" if axis_has_numeric_ticks(self.axes, dimension)
                             else "graph.inspector.categorical"))
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            form.addRow(hint)
        self._breaks_controls(form)
        self._linked_controls(form)
        self._insets_controls(form)
        self._finish(form, "axes")

    def _breaks_controls(self, form):
        """Axis breaks: shown when the graph supports breaks on one of its axes."""
        self.breaks_widgets = []
        if not getattr(self.axes, SUPPORT_ATTR, False):
            return
        self.breaks_button = QPushButton(tr("axis_breaks.button"))
        self.breaks_button.setAutoDefault(False)
        self.breaks_button.clicked.connect(self.edit_breaks)
        self.breaks_summary = QLabel()
        self.breaks_summary.setObjectName("muted")
        self.breaks_summary.setWordWrap(True)
        self.breaks_note = QLabel()
        self.breaks_note.setObjectName("muted")
        self.breaks_note.setWordWrap(True)
        for widget in (self.breaks_button, self.breaks_summary, self.breaks_note):
            form.addRow(widget)
            self.breaks_widgets.append(widget)

    def _break_scales(self):
        return {
            dimension: (self.widgets[dimension + "scale"].value()
                        if (dimension + "scale") in self.widgets
                        else getattr(self.axes, dimension + "axis").get_scale())
            for dimension in ("x", "y")}

    def _break_reason(self):
        record = self.draft.get(AXIS_BREAKS) or {}
        axis = record.get("axis")
        blocker = axis_breaks_panel_problem(self.axes)
        reason = blocker or (axis_breaks_problem(self.axes, record, scales=self._break_scales()) if axis else None)
        if reason is None and axis:
            reason = axis_breaks_reason(self.figure)
        return blocker, reason

    def _refresh_breaks(self):
        if not self.breaks_widgets:
            return
        from .axis_breaks import breaks_summary, translate_breaks_error

        record = self.draft.get(AXIS_BREAKS) or {}
        axis = record.get("axis")
        blocker, reason = self._break_reason()
        self.breaks_summary.setText(breaks_summary(record))
        self.breaks_button.setEnabled(not blocker or bool(axis))
        if reason:
            message = translate_breaks_error(ValueError(reason))
            note = tr("axis_breaks.status.ignored", reason=message) if axis else message
            banner = "infoBanner"
        else:
            note = tr("axis_breaks.axis_note", axis=axis.upper()) if axis else ""
            banner = "muted"
        self.breaks_note.setText(note)
        self.breaks_note.setVisible(bool(note))
        if self.breaks_note.objectName() != banner:
            self.breaks_note.setObjectName(banner)
            self.breaks_note.style().unpolish(self.breaks_note)
            self.breaks_note.style().polish(self.breaks_note)

    def edit_breaks(self):
        from .axis_breaks import AxisBreaksDialog, translate_breaks_error

        self._flush()
        saved = deepcopy(self.draft)

        def preview(record):
            if record is None:
                apply_style(self.figure, saved)
                self.canvas.draw_idle()
                return
            candidate = deepcopy(saved)
            if record:
                candidate[AXIS_BREAKS] = record
            else:
                candidate.pop(AXIS_BREAKS, None)
            try:
                apply_style(self.figure, candidate)
            except ValueError as error:
                apply_style(self.figure, saved)
                self.canvas.draw_idle()
                raise ValueError(_translated(error)) from error
            reason = axis_breaks_reason(self.figure) if record else None
            if reason:
                apply_style(self.figure, saved)
                self.canvas.draw_idle()
                raise ValueError(translate_breaks_error(ValueError(reason)))
            self.canvas.draw_idle()

        dialog = AxisBreaksDialog(
            self, self.axes, self.draft.get(AXIS_BREAKS) or {},
            preview=preview, busy=lambda: not self.isEnabled())
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result is None:
            self._refresh_states()
            return
        candidate = deepcopy(self.draft)
        if dialog.result:
            candidate[AXIS_BREAKS] = dialog.result
        else:
            candidate.pop(AXIS_BREAKS, None)
        if candidate != self.draft:
            self._preview(candidate)
        self._refresh_states()

    def _linked_controls(self, form):
        """Secondary axes: shown when the graph can link at least one axis."""
        self.linked_widgets = []
        if not supported_dimensions(self.axes):
            return
        self.linked_button = QPushButton(tr("linked_axes.button"))
        self.linked_button.clicked.connect(self.edit_linked)
        self.linked_summary = QLabel()
        self.linked_note = QLabel()
        for label in (self.linked_summary, self.linked_note):
            label.setObjectName("muted")
            label.setWordWrap(True)
        for widget in (self.linked_button, self.linked_summary, self.linked_note):
            form.addRow(widget)
            self.linked_widgets.append(widget)

    def _refresh_linked(self):
        if not self.linked_widgets:
            return
        from .linked_axes import available_conflicts, conflict_note, linked_summary

        conflicts = available_conflicts(self.axes)
        record = self.draft.get(LINKED_AXES) or {}
        self.linked_summary.setText(linked_summary(record))
        self.linked_note.setText(linked_axes_status(self.figure, self.draft) or conflict_note(conflicts))
        self.linked_button.setEnabled(len(conflicts) < 2 or bool(record))

    def edit_linked(self):
        from .linked_axes import LinkedAxesDialog, available_conflicts

        self._flush()
        scales = {dimension: getattr(self.axes, dimension + "axis").get_scale() for dimension in ("x", "y")}
        dialog = LinkedAxesDialog(self, self.axes, self.draft.get(LINKED_AXES) or {},
                                  conflicts=available_conflicts(self.axes), scales=scales)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result is None:
            return
        candidate = deepcopy(self.draft)
        if dialog.result:
            candidate[LINKED_AXES] = dialog.result
        else:
            candidate.pop(LINKED_AXES, None)
        if candidate != self.draft:
            self._preview(candidate)
        self._refresh_linked()

    def _insets_controls(self, form):
        """Plot insets: shown on supported single-panel XY graphs or when saved insets exist."""
        self.insets_widgets = []
        if not getattr(self.axes, INSET_SUPPORT_ATTR, False) and not self.draft.get(PLOT_INSETS):
            return
        self.insets_button = QPushButton(tr("plot_insets.button"))
        self.insets_button.setAutoDefault(False)
        self.insets_button.clicked.connect(self.edit_insets)
        self.insets_summary = QLabel()
        self.insets_summary.setObjectName("muted")
        self.insets_summary.setWordWrap(True)
        self.insets_note = QLabel()
        self.insets_note.setObjectName("muted")
        self.insets_note.setWordWrap(True)
        for widget in (self.insets_button, self.insets_summary, self.insets_note):
            form.addRow(widget)
            self.insets_widgets.append(widget)

    def _insets_reason(self):
        records = self.draft.get(PLOT_INSETS) or ()
        reason = insets_problem(
            self.axes, records, scales=self._break_scales(),
            breaks=bool((self.draft.get(AXIS_BREAKS) or {}).get("axis")))
        if reason is None and records:
            reason = insets_reason(self.figure)
        return reason

    def _refresh_insets(self):
        if not self.insets_widgets:
            return
        from .plot_insets import insets_summary, translate_insets_error

        records = self.draft.get(PLOT_INSETS) or ()
        reason = self._insets_reason()
        self.insets_summary.setText(insets_summary(records))
        self.insets_button.setEnabled(reason is None or bool(records))
        if reason:
            message = translate_insets_error(ValueError(reason))
            note = tr("plot_insets.status.suspended", reason=message) if records else message
            banner = "infoBanner"
        else:
            note = ""
            banner = "muted"
        self.insets_note.setText(note)
        self.insets_note.setVisible(bool(note))
        if self.insets_note.objectName() != banner:
            self.insets_note.setObjectName(banner)
            self.insets_note.style().unpolish(self.insets_note)
            self.insets_note.style().polish(self.insets_note)

    def edit_insets(self):
        from .plot_insets import PlotInsetsDialog, translate_insets_error

        self._flush()
        saved = deepcopy(self.draft)

        def preview(records):
            if records is None:
                apply_style(self.figure, saved)
                self.canvas.draw_idle()
                return
            candidate = deepcopy(saved)
            if records:
                candidate[PLOT_INSETS] = records
            else:
                candidate.pop(PLOT_INSETS, None)
            try:
                apply_style(self.figure, candidate)
            except ValueError as error:
                apply_style(self.figure, saved)
                self.canvas.draw_idle()
                raise ValueError(_translated(error)) from error
            reason = insets_reason(self.figure) if records else None
            if reason:
                apply_style(self.figure, saved)
                self.canvas.draw_idle()
                raise ValueError(translate_insets_error(ValueError(reason)))
            self.canvas.draw_idle()

        dialog = PlotInsetsDialog(
            self, self.axes, self.draft.get(PLOT_INSETS) or [],
            preview=preview, scales=self._break_scales(), busy=lambda: not self.isEnabled())
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result is None:
            self._refresh_states()
            return
        candidate = deepcopy(self.draft)
        if dialog.result:
            candidate[PLOT_INSETS] = dialog.result
        else:
            candidate.pop(PLOT_INSETS, None)
        if candidate != self.draft:
            self._preview(candidate)
        self._refresh_states()

    def _page_section(self):
        form = self._section("page", tr("graph.inspector.page"))
        self._line(form, "title", tr("graph.field.title"))
        self._choice(form, "legend", tr("graph.inspector.legend"), (AUTO, *LEGEND_LOCATIONS),
                     {**AUTO_LABELS, **LEGEND_LABELS})
        grid = QCheckBox(tr("graph.field.major_grid"))
        grid.toggled.connect(lambda _on: self._now("grid"))
        form.addRow(grid)
        self.widgets["grid"] = grid
        self._finish(form, "page")

    # -- loading --------------------------------------------------------------------------------------
    @property
    def current(self):
        index = self.selector.currentIndex()
        return self.elements[index] if 0 <= index < len(self.elements) else None

    def _load(self):
        self._loading = True
        try:
            for key, index in TEXT_FIELDS.items():
                self.widgets[key].setText(str(self.draft.get(key, self.defaults["texts"][index][1])))
            for dimension in ("x", "y"):
                self.widgets[dimension + "scale"].set(
                    self.draft.get(dimension + "scale", self.defaults["axes"][dimension]["scale"]))
                options = self.draft.get("axis", {}).get(dimension, {})
                for bound in ("min", "max"):
                    self.widgets[dimension + bound].setText("" if bound not in options else f"{options[bound]:g}")
            self.widgets["legend"].set(self.draft.get("legend", AUTO))
            default_grid = any(self.defaults["axes"][d]["major_params"].get("gridOn", False) for d in "xy")
            self.widgets["grid"].setChecked(bool(self.draft.get("grid", default_grid)))
            if self.elements:
                keys = [item["key"] for item in self.elements]
                self.selector.setCurrentIndex(keys.index(self._element_key) if self._element_key in keys else 0)
            self._load_element()
            if self.bubble_section is not None:
                self.bubble_section.load(self.draft)
        finally:
            self._loading = False
        self.points.series_changed(keep=True)
        self.labels.series_changed()
        self._refresh_states()

    def _load_element(self):
        loading, self._loading = self._loading, True
        try:
            item = self.current
            self._element_key = item["key"] if item else None
            bucket = "groups" if item and item["kind"] == "group" else "series"
            options = self.draft.get(bucket, {}).get(item["key"], {}) if item else {}
            series = bool(item) and item["kind"] == "series"
            allowed = item["item"].fields if series else {"color", "visible"}
            for key, field in self.fields.items():
                shown = bool(item) and key in allowed
                widget = getattr(field, "row", field)
                widget.setVisible(shown)
                label = self.data_form.labelForField(widget)
                if label is not None:
                    label.setVisible(shown)
                if key == "visible":
                    field.setChecked(options.get("visible", True))
                    if series:
                        field.setText(tr("graph.series.visible"))
                    elif item:
                        field.setText(tr("graph.inspector.show_kind." + item["item"].kind))
                elif key == "marker":
                    markers = [label for label, code in MARKERS.items()
                               if code != "none" or (item and item["item"].kind in {"line", "errorbar", "xy"})]
                    field.set_values((AUTO, *markers), {**AUTO_LABELS, **MARKER_LABELS})
                    field.set(next((label for label in markers if MARKERS[label] == options.get("marker")), AUTO))
                elif key == "line_style":
                    field.set(options.get(key, AUTO))
                else:
                    field.setText(str(options.get(key, "")))
            for source in [source for source in self.errors if source.startswith("element:")]:
                self._flag(source, None)
            if self.xy_band_controls is not None:
                if series:
                    self.xy_band_controls.load(options, series_default_color(item["item"], options))
                else:
                    self.xy_band_controls.setVisible(False)
        finally:
            self._loading = loading

    def _refresh_states(self):
        self._refresh_linked()
        self._refresh_breaks()
        self._refresh_insets()
        _blocker, reason = self._break_reason() if self.breaks_widgets else (None, None)
        for dimension in ("x", "y"):
            numeric = axis_has_numeric_ticks(self.axes, dimension)
            zero = dimension in zero_baseline_axes(self.axes)
            has_breaks = self.draft.get(AXIS_BREAKS, {}).get("axis") == dimension
            scale_value = self.widgets[dimension + "scale"].value() if (dimension + "scale") in self.widgets else "linear"
            fields_broken = has_breaks and not reason
            scale_broken = has_breaks and scale_value == "linear" and not _blocker
            for bound in ("min", "max"):
                self.widgets[dimension + bound].setEnabled(numeric and not fields_broken)
            self.widgets[dimension + "scale"].setEnabled(
                numeric and not zero and not scale_broken and not (self._xy and dimension == "y"))
        item = self.current
        if item and item["kind"] == "series":
            series = item["item"]
            active = active_series_fields(self.axes, series)
            for key, field in self.fields.items():
                if key in series.fields:
                    getattr(field, "row", field).setEnabled(key in active)
            if self._xy and hasattr(self, "xy_hint"):
                self.xy_hint.setText(tr("graph.inspector.xy_inactive" if active != series.fields
                                        else "graph.inspector.xy_hint"))
            if self.xy_band_controls is not None:
                opts = self.draft.get("series", {}).get(item["key"], {})
                self.xy_band_controls.refresh_state(
                    self.axes,
                    series,
                    self.draft,
                    scales=self._break_scales(),
                    default_color=series_default_color(series, opts),
                )
        elif self.xy_band_controls is not None:
            self.xy_band_controls.setVisible(False)

    # -- editing ---------------------------------------------------------------------------------------
    def edit_hierarchical(self):
        from .hierarchical_style import HierarchicalStyleDialog

        self._flush()
        dialog = HierarchicalStyleDialog(self, self.figure, self.draft.get("hierarchical"))
        if dialog.exec() != HierarchicalStyleDialog.DialogCode.Accepted:
            return
        candidate = deepcopy(self.draft)
        if dialog.result:
            candidate["hierarchical"] = dialog.result
        else:
            candidate.pop("hierarchical", None)
        if candidate != self.draft:
            self._preview(candidate)

    def edit_bubble(self):
        from .bubble_style import BubbleStyleDialog

        self._flush()
        dialog = BubbleStyleDialog(self, self.figure, self.draft.get("bubble"), full_style=self.draft)
        try:
            if dialog.exec() != BubbleStyleDialog.DialogCode.Accepted:
                return
            section = dialog.result
        finally:
            dialog.deleteLater()
        candidate = deepcopy(self.draft)
        if section:
            candidate["bubble"] = section
        else:
            candidate.pop("bubble", None)
        if candidate != self.draft:
            self._preview(candidate)
        if self.bubble_section is not None:
            self.bubble_section.load(self.draft)

    def _schedule(self, source):
        if self._loading:
            return
        if source not in self._due:
            self._due.append(source)
        self.timer.start()

    def _now(self, source):
        if self._loading:
            return
        if source in self._due:
            self._due.remove(source)
        if not self._due:
            self.timer.stop()
        self._update(source)

    def _flush(self):
        due, self._due = self._due, []
        self.timer.stop()
        for source in due:
            self._update(source)

    def _update(self, source):
        candidate = deepcopy(self.draft)
        try:
            self._write(candidate, source)
            validate_graph_style(self.axes, candidate)
            if source == "element:xy_band":
                validate_band_confirmation(self.axes, candidate, scales=self._break_scales())
        except ValueError as error:
            self._flag(source, _translated(error))
            return
        self._flag(source, None)
        if candidate != self.draft:
            self._preview(candidate)

    def _preview(self, candidate):
        try:
            apply_style(self.figure, candidate)
        except ValueError as error:
            apply_style(self.figure, self.draft)
            self.canvas.draw_idle()
            self.show_status(_translated(error), error=True)
            return False
        self.draft = candidate
        self.show_status("")
        self._refresh_states()
        self.points.refresh()
        self.labels.refresh()
        self.canvas.draw_idle()
        return True

    def show_status(self, text, *, error=False):
        self.status.setObjectName("errorBanner" if error and text else "muted")
        self.status.setText(text)
        self.status.setVisible(bool(text))
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _flag(self, source, message):
        label = self.messages.get(source)
        if message:
            self.errors[source] = message
            if label is not None:
                label.setText(message)
                label.setVisible(True)
        else:
            self.errors.pop(source, None)
            if label is not None:
                label.setVisible(False)

    def _write(self, style, source):
        if source in TEXT_FIELDS:
            default = self.defaults["texts"][TEXT_FIELDS[source]][1]
            value = self.widgets[source].text()
            if value == default:
                style.pop(source, None)
            else:
                style[source] = value
        elif source in {"xrange", "yrange", "xscale", "yscale"}:
            self._write_axis(style, source[0], source[1:])
        elif source == "legend":
            value = self.widgets["legend"].value()
            if value == AUTO:
                style.pop("legend", None)
            else:
                style["legend"] = value
        elif source == "grid":
            style["grid"] = self.widgets["grid"].isChecked()
        elif source.startswith("element:"):
            self._write_element(style, source[8:])
        elif source == "point":
            self.points.write(style)
        elif source.startswith("label"):
            self.labels.write(style, source)
        elif source.startswith("bubble:") and self.bubble_section is not None:
            self.bubble_section.write(style)

    def _write_axis(self, style, dimension, part):
        if part == "scale":
            scale = self.widgets[dimension + "scale"].value()
            if scale == self.defaults["axes"][dimension]["scale"]:
                style.pop(dimension + "scale", None)
            else:
                style[dimension + "scale"] = scale
            return
        low, high = (self.widgets[dimension + bound].text().strip() for bound in ("min", "max"))
        if bool(low) != bool(high):
            raise FieldProblem(tr("graph.inspector.both_limits"))
        options = style.setdefault("axis", {}).setdefault(dimension, {})
        if low:
            options["min"] = _number(low, "graph.inspector.enter_minimum")
            options["max"] = _number(high, "graph.inspector.enter_maximum")
        else:
            options.pop("min", None)
            options.pop("max", None)
        self._tidy_axis(style)

    @staticmethod
    def _tidy_axis(style):
        axis = style.get("axis", {})
        for dimension in [key for key, options in axis.items() if not options]:
            del axis[dimension]
        if not axis:
            style.pop("axis", None)

    def _write_element(self, style, field):
        item = self.current
        if item is None:
            return
        bucket = "groups" if item["kind"] == "group" else "series"
        options = style.setdefault(bucket, {}).setdefault(item["key"], {})
        if field == "xy_band" and self.xy_band_controls is not None:
            options = self.xy_band_controls.apply_to(options)
            if options:
                style[bucket][item["key"]] = options
            else:
                style[bucket].pop(item["key"], None)
            if not style[bucket]:
                del style[bucket]
            return
        widget = self.fields[field]
        if field == "visible":
            if widget.isChecked():
                options.pop("visible", None)
            else:
                options["visible"] = False
        else:
            value = widget.value() if isinstance(widget, Choice) else widget.text().strip()
            if not value or (field in {"marker", "line_style"} and value == AUTO):
                options.pop(field, None)
            elif field == "marker":
                options[field] = MARKERS[value]
            elif field in NUMBER_FIELDS:
                options[field] = _number(value, "graph.inspector.enter_size")
            else:
                options[field] = value
        if not options:
            del style[bucket][item["key"]]
        if not style[bucket]:
            del style[bucket]

    def _select(self):
        if self._loading:
            return
        self._load_element()
        self.points.series_changed()
        self.labels.series_changed()
        self._refresh_states()

    def select_group(self, key):
        keys = [item["key"] for item in self.elements]
        if key in keys:
            self.selector.setCurrentIndex(keys.index(key))
            return True
        return False

    def _clicked(self, event):
        toolbar = getattr(self.canvas, "toolbar", None)
        win = self.window()
        if (event.button != 1 or event.inaxes is not self.axes
                or (toolbar is not None and str(getattr(toolbar, "mode", "")))
                or (hasattr(win, "xy_region_active") and win.xy_region_active())):
            return
        if self.points.click(event):
            return
        for group in reversed(self.groups):
            if any(artist.get_visible() and artist.contains(event)[0] for artist, _ in group.artists):
                self.select_group(group.key)
                return

    # -- reset, apply, cancel -----------------------------------------------------------------------
    def reset_section(self, name):
        candidate = deepcopy(self.draft)
        keys = ("groups",) if name == "data" and self.groups else SECTION_KEYS[name]
        for key in keys:
            if key != "yscale" or not self._xy:
                candidate.pop(key, None)
        if name == "axes":
            for options in candidate.get("axis", {}).values():
                options.pop("min", None)
                options.pop("max", None)
            self._tidy_axis(candidate)
        self._due = []
        self.timer.stop()
        prefixes = {"data": ("element:",), "points": ("point",), "labels": ("label",), "axes": ("x", "y"),
                    "bubble": ("bubble:",),
                    "page": ("title", "legend", "grid")}[name]
        for source in [source for source in self.errors if source.startswith(prefixes)]:
            self._flag(source, None)
        if candidate != self.draft and not self._preview(candidate):
            return
        self._load()

    @property
    def has_draft(self):
        return bool(self._due or self.errors) or self.draft != (self._confirmed() or {})

    def apply(self):
        self._flush()
        if self.errors:
            self.show_status(tr("graph.inspector.fix_fields"), error=True)
            return False
        try:
            validate_graph_style(self.axes, self.draft)
            validate_band_confirmation(self.axes, self.draft, scales=self._break_scales())
            apply_style(self.figure, self.draft)
            self._commit(deepcopy(self.draft))
        except ValueError as error:
            self.show_status(_translated(error), error=True)
            return False
        self.show_status(tr("graph.inspector.applied"))
        self.canvas.draw_idle()
        return True

    def discard(self):
        self._due = []
        self.timer.stop()
        for source in list(self.errors):
            self._flag(source, None)
        self.draft = deepcopy(self._confirmed() or {})
        try:
            apply_style(self.figure, self.draft)
        except ValueError:
            pass
        self.canvas.draw_idle()
        self._load()
        self.show_status("")

    def cancel(self):
        self.discard()
        self._closed()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
            return
        super().keyPressEvent(event)

    def dispose(self):
        """The page is being rebuilt: restore the confirmed style and stop listening to the canvas."""
        self.timer.stop()
        self.points.dispose()
        try:
            self.canvas.mpl_disconnect(self._click)
        except (AttributeError, ValueError):
            pass
        if self.figure.axes:
            try:
                apply_style(self.figure, deepcopy(self._confirmed() or {}))
            except ValueError:
                pass
