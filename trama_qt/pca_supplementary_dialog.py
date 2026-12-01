"""Supplementary observations of a principal component analysis in the Qt analysis dialog.

One page holds the option: the switch, the worksheet of the observations (another worksheet of the project), the map
from each PCA variable to a column of that worksheet, an optional label column and the graph switch. Columns with the
same name as a variable are proposed; any other choice is explicit. A variable without a column, mapped to a column that
the worksheet no longer has, or sharing its column with another variable is highlighted in the map and blocks OK.

The recipe keeps the canonical English field names of ``analisi.pca_supplementary``. A PCA that never turned the
option on writes none of its keys, so older recipes stay byte for byte the same.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QCheckBox

from analisi import pca_supplementary as engine
from analisi.field_error import FieldError
from analisi.i18n import tr, translate_message, ui

from . import theme
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch

_CHECK = 2


class SupplementaryEditor:
    """Binds the supplementary keys of a PCA recipe to its page of the AnalysisDialog."""

    def __init__(self, dialog, form, saved):
        self.dialog = dialog
        self.form = form
        self.sources = dict(dialog.join_sources or {})
        self.saved_on = engine.ENABLE in saved
        mapping = saved.get(engine.COLUMNS)
        self.mapping_saved = dict(mapping) if isinstance(mapping, dict) else {}
        self.label_saved = saved.get(engine.LABEL) if isinstance(saved.get(engine.LABEL), str) else None
        self.widgets = {}

        form.addRow(_note(tr("pca.supp.hint.intro")))
        self.enable = QCheckBox()
        self.enable.setObjectName("pcaSuppEnable")
        self.enable.setChecked(saved.get(engine.ENABLE) is True)
        self.enable.setAccessibleName(tr("pca.supp.field.enable"))
        form.addRow(_caption(tr("pca.supp.field.enable")), self.enable)

        self.sheet = _combo("pcaSuppSheet")
        self.sheet.addItem(tr("pca.supp.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("pca.supp.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("pca.supp.field.sheet"))
        form.addRow(_caption(tr("pca.supp.field.sheet")), self.sheet)

        self.mapping = Grid("pcaSuppMapping", [tr("pca.supp.header.variable"), tr("pca.supp.header.column"),
                                               tr("pca.supp.header.check")])
        self.mapping.setAccessibleName(tr("pca.supp.field.columns"))
        form.addRow(self.mapping)
        self.mapping_note = _note(tr("pca.supp.hint.mapping" if self.sources else "pca.supp.hint.no_sheet"))
        form.addRow(self.mapping_note)
        self.problem_note = _note("")
        self.problem_note.setObjectName("errorText")
        self.problem_note.hide()
        form.addRow(self.problem_note)

        self.label = _combo("pcaSuppLabel")
        self.label.setAccessibleName(tr("pca.supp.field.label"))
        form.addRow(_caption(tr("pca.supp.field.label")), self.label)
        self.graph = QCheckBox()
        self.graph.setObjectName("pcaSuppGraph")
        self.graph.setChecked(bool(saved.get(engine.GRAPH, True)) if self.saved_on else True)
        self.graph.setAccessibleName(tr("pca.supp.field.graph"))
        form.addRow(_caption(tr("pca.supp.field.graph")), self.graph)
        form.addRow(_note(tr("pca.supp.hint.changed")))
        _stretch(form)
        self.widgets = {engine.ENABLE: self.enable, engine.SHEET: self.sheet, engine.COLUMNS: self.mapping,
                        engine.LABEL: self.label, engine.GRAPH: self.graph}

        self.variables_box = dialog.controls.get("Variables", (None, None))[1]
        self._fill()
        self.enable.toggled.connect(self._enabled_changed)
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.label.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.LABEL))
        if self.variables_box is not None and hasattr(self.variables_box, "itemChanged"):
            self.variables_box.itemChanged.connect(lambda _item: self._fill())
        self._enable()

    # -- the map ---------------------------------------------------------------------------------------------------
    def _variables(self):
        box = self.variables_box
        if box is None or not hasattr(box, "count"):
            return []
        return [box.item(row).text() for row in range(box.count())
                if box.item(row).checkState() == Qt.CheckState.Checked]

    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _keep(self):
        for row in range(self.mapping.rowCount()):
            item, box = self.mapping.item(row, 0), self.mapping.cellWidget(row, 1)
            if item is not None and box is not None:
                self.mapping_saved[item.text()] = box.currentData() or ""
        if self.label.count():
            self.label_saved = self.label.currentData() or None

    def _fill(self):
        self._keep()
        variables, columns = self._variables(), self._sheet_columns()
        self.mapping.blockSignals(True)
        self.mapping.setRowCount(len(variables))
        for row, name in enumerate(variables):
            self.mapping.text(row, 0, name)
            box = _combo(f"pcaSuppColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('pca.supp.header.column')}")
            box.addItem(tr("pca.supp.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # identical names only; nothing else is guessed
            _select(box, wanted, missing=lambda column: tr("pca.supp.caption.missing_column", column=column))
            box.currentIndexChanged.connect(self._mapping_changed)
            self.mapping.put(row, 1, box)
            self.mapping.text(row, _CHECK, "")
        self.mapping.blockSignals(False)
        boxes = [self.mapping.cellWidget(row, 1) for row in range(self.mapping.rowCount())]
        if boxes:  # the column takes the whole combo, so it never covers the Check column
            self.mapping.setColumnWidth(1, max(box.sizeHint().width() for box in boxes) + 6)
        self.mapping.fit_rows(6)
        previous = self.label_saved
        self.label.blockSignals(True)
        self.label.clear()
        self.label.addItem(tr("pca.supp.caption.no_label"), "")
        for column in columns:
            self.label.addItem(column, column)
        _select(self.label, previous or "", missing=lambda column: tr("pca.supp.caption.missing_column", column=column))
        self.label.blockSignals(False)
        self._check_map()

    def current_map(self):
        return {self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 1).currentData() or ""
                for row in range(self.mapping.rowCount())}

    def _check_map(self):
        """Mark every row of the map: OK, not assigned, column not found, assigned twice."""
        found = engine.problems(self._variables(), self.current_map(), self._sheet_columns()) \
            if self.sheet.currentData() else {}
        error = QBrush(QColor(theme.T["error"]))
        for row in range(self.mapping.rowCount()):
            name = self.mapping.item(row, 0).text()
            problem = found.get(name)
            self.mapping.text(row, _CHECK, tr(f"pca.supp.check.{problem or 'ok'}") if self.sheet.currentData() else "")
            self.mapping.item(row, _CHECK).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            box = self.mapping.cellWidget(row, 1)
            box.setProperty("invalid", bool(problem))
            box.setStyleSheet(f"border: 1px solid {theme.T['error']};" if problem and self._active() else "")
            if problem:
                self.mapping.item(row, _CHECK).setForeground(error)
        names = [name for name in found]
        self.problem_note.setText(tr("pca.supp.hint.problems", names=", ".join(names)) if names else "")
        self.problem_note.setVisible(bool(names) and self._active())
        return found

    def _mapping_changed(self, _index=None):
        self.dialog.clear_field_error(engine.COLUMNS)
        self._check_map()

    def _sheet_changed(self, _index=None):
        self.dialog.clear_field_error(engine.SHEET)
        self.dialog.clear_field_error(engine.COLUMNS)
        self._fill()
        self._enable()

    def _enabled_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.SHEET)
        self.dialog.clear_field_error(engine.COLUMNS)
        self._enable()
        self._check_map()

    def _active(self):
        return self.enable.isChecked() and bool(self.sources)

    def _enable(self):
        on = self._active()
        self.enable.setEnabled(bool(self.sources) or self.enable.isChecked())
        self.sheet.setEnabled(on)
        chosen = on and bool(self.sheet.currentData())
        for widget in (self.mapping, self.label, self.graph):
            widget.setEnabled(chosen)

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        """The supplementary keys of the recipe; none at all for a PCA that never had the option."""
        if not self.enable.isChecked() and not self.saved_on:
            return {}
        options = {engine.ENABLE: self.enable.isChecked()}
        sheet = self.sheet.currentData()
        if sheet:
            options[engine.SHEET] = sheet
            options[engine.COLUMNS] = self.current_map()
            label = self.label.currentData()
            if label:
                options[engine.LABEL] = label
            options[engine.GRAPH] = self.graph.isChecked()
        return options

    def check(self, options):
        """The checks that read no data: the recipe, the chosen worksheet and the columns it has."""
        request = engine.settings(options)
        if request is None:
            return
        if request.sheet not in self.sources:
            raise FieldError(engine.SHEET, engine.message("sheet_missing", name=request.sheet))
        available = {str(name) for name in self.sources[request.sheet]}
        for name, column in request.columns.items():
            if column not in available:
                raise FieldError(engine.COLUMNS,
                                 engine.message("column_absent", name=name, column=column, sheet=request.sheet))
        if request.label is not None and request.label not in available:
            raise FieldError(engine.LABEL, engine.message("label_absent", column=request.label, sheet=request.sheet))

    # -- errors ----------------------------------------------------------------------------------------------------
    def focus(self, field, error=None):
        widget = self.widgets.get(field)
        if widget is None:
            return False
        tabs = self.dialog.tabs
        for index in range(tabs.count()):
            scroll = tabs.widget(index)
            if scroll.widget().layout() is self.form:
                tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        if field == engine.COLUMNS:
            found = self._check_map()
            boxes = [self.mapping.cellWidget(row, 1) for row in range(self.mapping.rowCount())
                     if self.mapping.item(row, 0).text() in found]
            boxes = boxes or [self.mapping.cellWidget(row, 1) for row in range(self.mapping.rowCount())]
            if boxes:
                boxes[0].setFocus()
                return True
        widget.setFocus()
        return True

    @staticmethod
    def message(error, field=None):
        text = translate_message(str(error), "pca.supp.error.")
        field = getattr(error, "field", field)
        if field and field in engine.OPTION_NAMES:
            label = ui(field)
            if field.lower() not in text.lower() and label.lower() not in text.lower():
                text = f"{label}: {text}"
        return text


def attach(dialog, pages, saved):
    """The editor when the dialog shows a principal component analysis, else None."""
    if dialog.method != engine.METHOD or "supplementary" not in pages:
        return None
    return SupplementaryEditor(dialog, pages["supplementary"], saved)


__all__ = ["SupplementaryEditor", "attach"]
