"""Arrange the existing series controls into sections in the grouped graph editor."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (QCheckBox, QFormLayout, QGroupBox, QHBoxLayout, QListWidget,
                               QMenu, QPushButton, QToolButton, QVBoxLayout, QWidget)

from analisi.graph_legend import LEGEND_OPTIONS_KEY, grouped_legend_keys
from analisi.grouped_bar_style import BAR_APPEARANCE
from analisi.i18n import tr

class GroupedLegendTitle(QCheckBox):
    """Stage per-series resets until the user applies the format dialog."""
    def __init__(self, dialog):
        super().__init__(tr("grouped_bar.revert_legend"))
        self.setObjectName("revertGroupedLegend")
        self.dialog = dialog
        self.pending = set()
        self.field = dialog.series_fields["label"]
        self.entry_keys = grouped_legend_keys(dialog.axes)
        self.names = {id(handle): name for name, handle in (dialog.grouped_meta or {}).get("handles", {}).items()}
        dialog.selector.currentIndexChanged.connect(self.refresh)
        dialog.series_fields["legend_entry_visible"].toggled.connect(self.refresh)
        self.field.textChanged.connect(self.refresh)
        self.field.textEdited.connect(self.use_series_caption)
        self.clicked.connect(self.stage)
        self.refresh()

    def selected(self):
        index = self.dialog.series_index
        return self.dialog.series[index] if index >= 0 else None

    def keys(self, series):
        name = self.names.get(id(series.artist), series.name)
        return ("grouped:1:" + name, self.entry_keys.get(name, series.key))

    def refresh(self, *_):
        series = self.selected()
        if series is None:
            self.setEnabled(False)
            return
        labels = self.dialog.legend_options.get("labels", {})
        canonical, entry = self.keys(series)
        alias = labels.get(entry, labels.get(canonical, ""))
        reset = series.key in self.pending
        with QSignalBlocker(self):
            self.setChecked(reset)
        self.setEnabled(self.dialog.series_fields["legend_entry_visible"].isChecked()
                        and (reset or bool(alias or self.field.text().strip())))
        layout = self.field.parentWidget().layout()
        if isinstance(layout, QFormLayout) and layout.getWidgetPosition(self.field)[0] >= 0:
            layout.setRowVisible(self.field, not reset)
        self.field.setPlaceholderText(alias or self.names.get(id(series.artist), series.name))

    def use_series_caption(self, *_):
        # A newly typed series caption takes precedence over an older legend editor override.
        series = self.selected()
        if series is not None and "labels" in self.dialog.legend_options:
            self.clear_aliases(self.dialog.legend_options, series)
            self.dialog._legend_summary()
            self.refresh()

    def clear_aliases(self, options, series):
        labels = options.get("labels", {})
        for key in self.keys(series):
            labels.pop(key, None)
        if not labels:
            options.pop("labels", None)

    def stage(self, checked):
        series = self.selected()
        if checked:
            self.pending.add(series.key)
        else:
            self.pending.discard(series.key)
        self.refresh()
        self.dialog._update_grouped_preview()

    def apply(self, style):
        if not self.pending:
            return
        options = style.get(LEGEND_OPTIONS_KEY, {})
        series_styles = style.get("series", {})
        for series in self.dialog.series:
            if series.key not in self.pending:
                continue
            self.clear_aliases(options, series)
            fields = series_styles.get(series.key, {})
            fields.pop("label", None)
            if not fields:
                series_styles.pop(series.key, None)
        if not options:
            style.pop(LEGEND_OPTIONS_KEY, None)
        if not series_styles:
            style.pop("series", None)


def arrange_grouped_appearance(dialog):
    dialog.grouped_sections = True
    form = dialog.series_form
    old_tabs = [dialog.tabs.widget(i) for i in range(dialog.tabs.count())]
    settings, axes, appearance, references = old_tabs[:4]
    dialog.settings_page, dialog.axes_page, dialog.appearance_page = settings, axes, appearance

    dialog.stroke_sections = []

    def section(key, controls):
        box = QGroupBox(tr("grouped_bar." + key))
        if key == "errors":
            # Keep per-field availability independent of the checkable section.
            contents = QWidget(box)
            outer = QVBoxLayout(box)
            outer.addWidget(contents)
            target = QFormLayout(contents)
            target.setContentsMargins(0, 0, 0, 0)
        else:
            target = QFormLayout(box)
        target.setVerticalSpacing(3)
        for control in controls:
            if control is None:
                continue
            row = form.takeRow(control)
            field = row.fieldItem.widget() or row.fieldItem.layout()
            if row.labelItem:
                target.addRow(row.labelItem.widget(), field)
            else:
                target.addRow(field)
        if key == "errors":
            box.setCheckable(True)
            box.setObjectName("groupedErrorBars")
            selected = dialog.series[dialog.series_index] if dialog.series_index >= 0 else None
            initial = dialog.series_values.get(selected.key, {}) if selected else {}
            box.setChecked(initial.get("interval_visible", True))
            dialog.series_fields["interval_visible"] = box
            box.clicked.connect(dialog._update_grouped_preview)
        form.addRow(box)
        if key in ("symbols", "lines"):
            dialog.stroke_sections.append((box, target, key))

    head = QHBoxLayout()
    selector = dialog.selector
    row = form.takeRow(selector)
    label = row.labelItem.widget()
    label.setText(tr("grouped_bar.dataset"))
    head.addWidget(label)
    head.addWidget(selector, 1)
    for step, text in ((-1, "previous"), (1, "next")):
        arrow = QToolButton()
        arrow.setArrowType(Qt.ArrowType.LeftArrow if step < 0 else Qt.ArrowType.RightArrow)
        arrow.setAccessibleName(tr("grouped_bar." + text))
        arrow.setToolTip(arrow.accessibleName())
        arrow.clicked.connect(lambda _, delta=step: selector.setCurrentIndex(selector.currentIndex()+delta))
        def update_arrow(index, button=arrow, delta=step):
            button.setEnabled(0 <= index + delta < selector.count())
        selector.currentIndexChanged.connect(update_arrow)
        update_arrow(selector.currentIndex())
        head.addWidget(arrow)
    from .grouped_format_scope import SeriesScopeDialog
    global_button = QToolButton()
    global_button.setText(tr("grouped_bar.global"))
    global_button.setAccessibleName(tr("grouped.scope.scope"))
    global_button.setToolTip(global_button.accessibleName())
    menu = QMenu(global_button)
    def choose_scope():
        picker = SeriesScopeDialog(dialog, dialog.scope_indexes or (dialog.series_index,))
        if picker.exec():
            dialog.set_series_scope(picker.selected())
    menu.addAction(tr("grouped.scope.change_all"), lambda: dialog.set_series_scope(range(len(dialog.series))))
    menu.addAction(tr("grouped.scope.select"), choose_scope)
    if dialog.series_bar_fields is not None:
        def apply_all():
            from .grouped_bar_editor import validate_appearance
            try:
                style = validate_appearance(dialog.series_bar_fields.draft())
            except ValueError as error:
                dialog.show_error(error)
                return
            dialog._store_series()
            for series in dialog.series:
                if BAR_APPEARANCE in series.fields:
                    values = dialog.series_values.setdefault(series.key, {})
                    if style:
                        values[BAR_APPEARANCE] = dict(style)
                    else:
                        values.pop(BAR_APPEARANCE, None)
            dialog._update_grouped_preview()
        menu.addSeparator()
        dialog.copy_bar_action = menu.addAction(tr("grouped_bar.apply_all"), apply_all)
    global_button.setMenu(menu)
    global_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    dialog.global_bar_button = global_button
    head.addWidget(global_button)
    selector.activated.connect(lambda _: dialog.set_series_scope(()))
    # Keep the active series in reach while scrolling the settings at high DPI.
    pane = QVBoxLayout()
    pane.addLayout(head)
    dialog.series_columns.removeWidget(dialog.series_scroll)
    pane.addWidget(dialog.series_scroll, 1)
    dialog.series_columns.insertLayout(0, pane, 3)
    dialog.series_columns.setStretch(1, 2)

    controls = dialog.series_rows
    for extra in (dialog.grouped_note, dialog.series_hint, dialog.series_bar_group):
        if extra is not None:
            form.takeRow(extra)
    section("style", (dialog.grouped_draw, dialog.grouped_summary))
    if dialog.series_bar_group is not None:
        dialog.series_bar_group.setTitle(tr("grouped_bar.bars"))
        form.addRow(dialog.series_bar_group)
    section("symbols", [controls[key] for key in ("marker", "marker_size", "marker_color")])
    section("errors", [controls["interval_color"], controls["interval_dashed"], dialog.grouped_interval,
                       controls["interval_width"], controls["interval_caps"]])
    section("lines", [controls[key] for key in ("color", "line_style", "width")])
    entry = QCheckBox(tr("grouped_bar.show_legend"))
    entry.setObjectName("groupedShowLegend")
    if dialog.series_index >= 0:
        key = dialog.series[dialog.series_index].key
        entry.setChecked(dialog.series_values.get(key, {}).get("legend_entry_visible", True))
    dialog.series_fields["legend_entry_visible"] = entry
    entry.clicked.connect(dialog._update_grouped_preview)
    form.addRow(entry)
    dialog.grouped_labels = GroupedLegendTitle(dialog)
    form.addRow(dialog.grouped_labels)
    section("options", [
        dialog.grouped_side,
        dialog.grouped_place,
        entry,
        dialog.grouped_labels,
        controls["label"],
        dialog.series_fields["visible"],
        dialog.grouped_row_labels,
        dialog.grouped_row_label_color_row,
        dialog.grouped_row_label_limit,
        dialog.grouped_row_label_note,
    ])
    if dialog.grouped_row_labels is not None:
        QWidget.setTabOrder(dialog.series_fields["visible"], dialog.grouped_row_labels)
        QWidget.setTabOrder(dialog.grouped_row_labels, dialog.grouped_row_label_color)
        QWidget.setTabOrder(dialog.grouped_row_label_color, dialog.grouped_row_label_color.button)
        QWidget.setTabOrder(dialog.grouped_row_label_color.button, dialog.grouped_row_label_limit)
    form.addRow(dialog.grouped_note)
    form.addRow(dialog.series_hint)

    sets = QWidget()
    layout = QVBoxLayout(sets)
    data = QListWidget()
    data.setAccessibleName(tr("grouped_bar.datasets"))
    data.addItems([selector.itemText(i) for i in range(selector.count())])
    visible = dialog.series_fields["visible"]
    for row_index, series in enumerate(dialog.series):
        item = data.item(row_index)
        checked = dialog.series_values.get(series.key, {}).get("visible", True)
        if "visible" in series.fields:
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
    def reflect_visible(checked):
        index = selector.currentIndex()
        if index >= 0 and "visible" in dialog.series[index].fields:
            with QSignalBlocker(data):
                data.item(index).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
    def change_visible(item):
        selected_state = item.checkState()
        selector.setCurrentIndex(data.row(item))
        visible.setChecked(selected_state == Qt.CheckState.Checked)
        dialog._update_grouped_preview()
    data.itemChanged.connect(change_visible)
    visible.toggled.connect(reflect_visible)
    data.setCurrentRow(selector.currentIndex())
    data.currentRowChanged.connect(selector.setCurrentIndex)
    selector.currentIndexChanged.connect(data.setCurrentRow)
    layout.addWidget(data)
    edit = QPushButton(tr("grouped_bar.edit_series"))
    edit.setEnabled(bool(selector.count()))
    edit.clicked.connect(lambda: dialog.tabs.setCurrentWidget(appearance))
    data.itemActivated.connect(lambda _: edit.click())
    layout.addWidget(edit)
    dialog.tabs.addTab(sets, tr("grouped_bar.datasets"))

    notes = QWidget()
    layout = QVBoxLayout(notes)
    records = QListWidget()
    records.setAccessibleName(tr("grouped_bar.annotations"))
    def refresh_notes():
        records.clear()
        records.addItems([note["text"] for note in dialog.annotation_records])
    refresh_notes()
    layout.addWidget(records)
    edit_notes = QPushButton(tr("annotation.title"))
    def open_notes():
        from .annotations import GraphAnnotationsDialog
        editor = GraphAnnotationsDialog(dialog, dialog.axes, dialog.annotation_records)
        if records.currentRow() >= 0:
            editor.table.selectRow(records.currentRow())
        if editor.exec() and editor.result is not None:
            dialog.annotation_records = editor.result
            refresh_notes()
            dialog._update_grouped_preview()
        editor.deleteLater()
    edit_notes.clicked.connect(open_notes)
    records.itemActivated.connect(lambda _: open_notes())
    layout.addWidget(edit_notes)
    dialog.tabs.addTab(notes, tr("grouped_bar.annotations"))
    dialog.tabs.setTabText(dialog.tabs.indexOf(settings), tr("grouped_bar.settings"))
    dialog.tabs.setTabText(dialog.tabs.indexOf(appearance), tr("graph.format.appearance"))
    for index, page in enumerate((appearance, sets, settings, notes, axes, references, *old_tabs[4:])):
        dialog.tabs.tabBar().moveTab(dialog.tabs.indexOf(page), index)
    if len(old_tabs) > 4:
        dialog.spacing_tab = dialog.tabs.indexOf(old_tabs[4])
    dialog.tabs.setCurrentWidget(appearance)
    dialog._series_states()
