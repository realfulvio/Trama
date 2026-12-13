"""Edit confidence ellipse overrides for the observed groups in a worksheet."""

from collections import Counter
from copy import deepcopy

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout)

from analisi import kmeans_reports
from analisi.analysis_chain import RESULT_CONTEXT
from analisi.data import decimal_comma
from analisi.ellipse_workbench import (BY_GROUP, DEFAULT_COLOR, GROUP_BORDER_FIELDS, GROUP_FILL_FIELDS,
                                      GROUP_STYLES, LINE_PATTERNS, MATCH_POINTS, NONE, ellipse_grouping_column,
                                      ellipse_visibility, normalize_ellipse_group_styles)
from analisi.field_error import FieldError
from analisi.graph_legend import typed_group_token
from analisi.hierarchical_workbench import TREE_AXIS, hierarchy_overlay_scopes
from analisi.i18n import ui
from .labels import choice_label
from .theme import fit_dialog

METHOD = "Scatter / confidence ellipse"
CHOICES = ("Group", "Ellipse grouping", "Ellipse group", "Ellipse", "Fill", "Border", "Center marker")


def _series_levels(series):
    levels = [(str(v), typed_group_token(v)) for v in series.dropna().unique()]
    labels = Counter(name for name, _ in levels)
    result = []
    for name, token in levels:
        if labels[name] > 1:
            kind = ui("Text") if token.startswith("str:") else ui("Number")
            name = f"{name} ({kind})"
        result.append((name, token))
    return result


class GroupDialog(QDialog):
    def __init__(self, parent, series, options, styles, *, scopes=None, scope_label=None):
        super().__init__(parent)
        self._scopes = list(scopes) if scopes is not None else [(str(series.name), str(series.name), _series_levels(series))]
        self.scope_index = 0
        self.column = self._scopes[0][0]
        self.styles = normalize_ellipse_group_styles(styles)
        self.error_field = None
        self.setWindowTitle(ui(GROUP_STYLES))
        outer = QVBoxLayout(self)
        note = QLabel(ui("Empty fields inherit the graph style."))
        note.setWordWrap(True)
        outer.addWidget(note)
        form = QFormLayout()
        outer.addLayout(form)

        self.scope_box = None
        if scope_label:
            if len(self._scopes) > 1:
                self.scope_box = QComboBox()
                for scope_key, caption, _ in self._scopes:
                    self.scope_box.addItem(caption, scope_key)
                form.addRow(ui(scope_label), self.scope_box)
            else:
                form.addRow(ui(scope_label), QLabel(self._scopes[0][1]))

        self.groups = QComboBox()
        form.addRow(ui("Group"), self.groups)

        self.fields = {}
        fill = GROUP_FILL_FIELDS if options["Fill"] == BY_GROUP else ()
        border = GROUP_BORDER_FIELDS if options["Border"] == BY_GROUP else ()
        for field in fill + border:
            if field == "Border style":
                widget = QComboBox()
                for value in ("", *LINE_PATTERNS):
                    widget.addItem(choice_label(value), value)
                widget.currentIndexChanged.connect(lambda _=0, name=field: self.clear_error(name))
            else:
                widget = QLineEdit()
                widget.textChanged.connect(lambda _="", name=field: self.clear_error(name))
            self.fields[field] = widget
            if field in ("Fill color", "Border color"):
                row = QHBoxLayout()
                pick = QPushButton(ui("Choose color…"))
                pick.setAutoDefault(False)
                pick.clicked.connect(lambda _=False, edit=widget: self.pick_color(edit))
                row.addWidget(widget)
                row.addWidget(pick)
                form.addRow(ui(field), row)
            else:
                form.addRow(ui(field), widget)

        self.error = QLabel()
        self.error.setObjectName("errorBanner")
        self.error.setWordWrap(True)
        self.error.hide()
        outer.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setDefault(True)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(ui("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        if self.scope_box is not None:
            self.scope_box.currentIndexChanged.connect(self.switch_scope)
        self.groups.currentIndexChanged.connect(self.switch)
        self._load_scope(0)
        self.adjustSize()
        fit_dialog(self, max(380, self.sizeHint().width() + 24), self.sizeHint().height() + 16)

    def clear_error(self, field=None):
        if self.error_field is None:
            return
        if field is None or self.error_field in (field, GROUP_STYLES):
            self.error.clear()
            self.error.hide()
            self.error_field = None

    def pick_color(self, edit):
        color = QColorDialog.getColor(QColor(edit.text() or DEFAULT_COLOR), self)
        if color.isValid():
            edit.setText(color.name())

    def _load_scope(self, index):
        self.scope_index = index
        self.column, _, levels = self._scopes[index]
        with QSignalBlocker(self.groups):
            self.groups.clear()
            for name, token in levels:
                self.groups.addItem(name, token)
        self.load_group(0)

    def load_group(self, index):
        self.index = index
        record = self.styles.get(self.column, {}).get(self.groups.itemData(index), {})
        for field, edit in self.fields.items():
            value = record.get(field, "")
            with QSignalBlocker(edit):
                if isinstance(edit, QComboBox):
                    edit.setCurrentIndex(edit.findData(value))
                else:
                    edit.setText(str(value))

    def store_group(self):
        token = self.groups.itemData(self.index)
        groups = self.styles.get(self.column, {})
        record = dict(groups.get(token, {}))
        for field, edit in self.fields.items():
            record.pop(field, None)
            value = edit.currentData() if isinstance(edit, QComboBox) else edit.text().strip()
            if value:
                record[field] = decimal_comma(value) if field in ("Fill opacity (%)", "Border opacity (%)",
                                                                  "Border width") else value
        try:
            self.styles = normalize_ellipse_group_styles({**self.styles, self.column: {**groups, token: record}})
        except FieldError as error:
            self.error_field = error.field
            self.error.setText(ui(str(error)))
            self.error.show()
            target = self.fields.get(error.field, self.groups)
            target.setFocus()
            if isinstance(target, QLineEdit):
                target.selectAll()
            return False
        self.clear_error()
        return True

    def switch_scope(self, index):
        if self.store_group():
            self._load_scope(index)
        else:
            with QSignalBlocker(self.scope_box):
                self.scope_box.setCurrentIndex(self.scope_index)

    def switch(self, index):
        if self.store_group():
            self.load_group(index)
        else:
            with QSignalBlocker(self.groups):
                self.groups.setCurrentIndex(self.index)

    def accept(self):
        if self.store_group():
            super().accept()


class GroupEditor(QPushButton):
    def __init__(self, dialog, saved):
        super().__init__(ui("Edit group styles…"), dialog)
        self.setAutoDefault(False)
        self.dialog = dialog
        self.styles = deepcopy(saved.get(GROUP_STYLES, {}))
        self.clicked.connect(self.edit)

    def choices(self):
        return {name: self.dialog.controls[name][1].currentData() for name in CHOICES}

    def sync(self):
        options = self.choices()
        column = ellipse_grouping_column(options)
        fields = ellipse_visibility(options)
        fields[GROUP_STYLES] = (options["Ellipse"] != NONE and column in self.dialog.data
                                and BY_GROUP in (options["Fill"], options["Border"]))
        self.dialog._set_field_visibility(fields)

    def edit(self):
        options = self.choices()
        series = self.dialog.data[ellipse_grouping_column(options)]
        if not series.notna().any():
            self.dialog.show_error(ui("The grouping column has no observed values."), GROUP_STYLES)
            return
        try:
            editor = GroupDialog(self, series, options, self.styles)
        except FieldError as error:
            self.dialog.show_error(error, GROUP_STYLES)
            return
        if editor.exec() == QDialog.DialogCode.Accepted:
            self.styles = editor.styles
            self.dialog.clear_field_error(GROUP_STYLES)
            self.dialog.clear_field_error("Fill")


class ClusterGroupEditor(QPushButton):
    """Per-cluster contour style button for linked K-means and hierarchical assignment plots."""

    def __init__(self, dialog, saved):
        super().__init__(ui("Edit group styles…"), dialog)
        self.setAutoDefault(False)
        self.dialog = dialog
        self.styles = deepcopy(saved.get(GROUP_STYLES, {}))
        self.clicked.connect(self.edit)

    def choices(self):
        return {name: self.dialog.controls[name][1].currentData()
                for name in ("Ellipse", "Ellipse grouping", "Fill", "Border")}

    def scopes(self):
        if self.dialog.method == kmeans_reports.PARTITION_GRAPH:
            data = self.dialog.data.attrs.get(RESULT_CONTEXT)
            if not isinstance(data, kmeans_reports.AssignmentPlotData):
                return None, ()
            if kmeans_reports.PARTITION_COUNT in self.dialog.controls:
                count = self.dialog.controls[kmeans_reports.PARTITION_COUNT][1].currentData()
            else:
                count = data.preferred_count()
            if type(count) is not int:
                return None, ()
            levels = kmeans_reports.partition_group_levels(self.dialog.data, count)
            if not levels:
                return None, ()
            scope_key = kmeans_reports.partition_style_scope(count)
            entries = [(str(label), typed_group_token(label)) for label in levels]
            return kmeans_reports.PARTITION_COUNT, [(scope_key, f"k = {count}", entries)]
        axis = self.dialog.controls[TREE_AXIS][1].currentData()
        scopes = []
        for scope_key, axis_name, levels in hierarchy_overlay_scopes(self.dialog.data, axis):
            entries = [(str(label), typed_group_token(label)) for label in levels]
            scopes.append((scope_key, ui(f"{axis_name}s"), entries))
        return TREE_AXIS, scopes

    def is_available(self, overlay_visible):
        if not overlay_visible:
            return False
        options = self.choices()
        if (options["Ellipse"] == NONE
                or options["Ellipse grouping"] != MATCH_POINTS
                or BY_GROUP not in (options["Fill"], options["Border"])):
            return False
        _, active_scopes = self.scopes()
        return bool(active_scopes)

    def edit(self):
        options = self.choices()
        scope_label, active_scopes = self.scopes()
        if not active_scopes:
            self.dialog.show_error(ui("The grouping column has no observed values."), GROUP_STYLES)
            return
        try:
            editor = GroupDialog(self, None, options, self.styles, scopes=active_scopes, scope_label=scope_label)
        except FieldError as error:
            self.dialog.show_error(error, GROUP_STYLES)
            return
        if editor.exec() == QDialog.DialogCode.Accepted:
            self.styles = editor.styles
            self.dialog.clear_field_error(GROUP_STYLES)
            self.dialog.clear_field_error("Fill")
