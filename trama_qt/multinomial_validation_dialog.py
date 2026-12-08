"""Validation of a multinomial logistic model in the Qt analysis dialog: the Validation page.

The page holds the mode (off, cross-validation, external worksheet), the folds (a number with its seed, or a fold
column of the worksheet), the external worksheet with the map from the observed class and every predictor to one of
its columns, the calibration bins and the one-time request of the linked calibration graph. Columns with the same name
are proposed; any other choice is explicit.

The recipe keeps the canonical English field names of ``analisi.multinomial_validation``. A recipe that never turned
the validation on writes none of its keys, so older recipes stay byte for byte the same and open with the mode off.
Nothing here fits a model: the checks that need no fit run before the dialog closes.
"""
from PySide6.QtWidgets import QCheckBox, QLineEdit, QSpinBox, QWidget

from analisi import multinomial_validation as engine
from analisi.field_error import FieldError
from analisi.i18n import tr, translate_message

from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch

PAGE = "validation"
_FIELD_KEYS = {engine.MODE: "mode", engine.FOLDS: "folds", engine.SEED: "seed", engine.FOLD_COLUMN: "fold_column",
               engine.SHEET: "sheet", engine.COLUMNS: "columns", engine.BINS: "bins",
               engine.CALIBRATION_GRAPH: "calibration_graph"}


def field_label(field):
    key = _FIELD_KEYS.get(field)
    return tr(f"mnlval.field.{key}") if key else str(field)


def message(error, field=None):
    """The banner of a validation error: translated, and naming its field when the text does not."""
    field = getattr(error, "field", field)
    text = translate_message(str(error), "mnlval.error.")
    if field in _FIELD_KEYS:
        label = field_label(field)
        if label.lower() not in text.lower():
            text = f"{label}: {text}"
    return text


class ValidationEditor:
    """Binds the validation keys of a multinomial recipe to its page; ``owner`` is the MultinomialEditor."""

    def __init__(self, owner, form, saved):
        self.owner = owner
        self.dialog = owner.dialog
        self.data = owner.data
        self.form = form
        self.sources = dict(owner.sources)
        self.saved_on = engine.MODE in saved
        mapping = saved.get(engine.COLUMNS)
        self.mapping_saved = dict(mapping) if isinstance(mapping, dict) else {}
        self.fold_saved = saved.get(engine.FOLD_COLUMN) or ""

        form.addRow(_note(tr("mnlval.hint.intro")))
        self.mode = _combo("mnlvalMode")
        for key, value in (("off", engine.OFF), ("cross", engine.CROSS), ("external", engine.EXTERNAL)):
            self.mode.addItem(tr(f"mnlval.caption.{key}"), value)
        _select(self.mode, engine.mode_of(saved))
        self.mode.setAccessibleName(tr("mnlval.field.mode"))
        form.addRow(_caption(tr("mnlval.field.mode")), self.mode)
        self.mode_note = _note("")
        form.addRow(self.mode_note)

        # ---- cross-validation
        self.cross_note = _note(tr("mnlval.hint.cross"))
        form.addRow(self.cross_note)
        self.folds = QSpinBox()
        self.folds.setObjectName("mnlvalFolds")
        self.folds.setRange(engine.MIN_FOLDS, engine.MAX_FOLDS)
        self.folds.setValue(self._int(saved.get(engine.FOLDS), engine.DEFAULTS[engine.FOLDS],
                                      engine.MIN_FOLDS, engine.MAX_FOLDS))
        self.folds.setAccessibleName(tr("mnlval.field.folds"))
        form.addRow(_caption(tr("mnlval.field.folds")), self.folds)
        seed = saved.get(engine.SEED, engine.DEFAULTS[engine.SEED])
        self.seed = QLineEdit("" if seed is None else str(seed))
        self.seed.setObjectName("mnlvalSeed")
        self.seed.setAccessibleName(tr("mnlval.field.seed"))
        form.addRow(_caption(tr("mnlval.field.seed")), self.seed)
        self.fold_column = _combo("mnlvalFoldColumn")
        self.fold_column.setAccessibleName(tr("mnlval.field.fold_column"))
        form.addRow(_caption(tr("mnlval.field.fold_column")), self.fold_column)

        # ---- external worksheet
        self.external_note = _note(tr("mnlval.hint.external" if self.sources else "mnlval.hint.no_sheet"))
        form.addRow(self.external_note)
        self.sheet = _combo("mnlvalSheet")
        self.sheet.addItem(tr("mnlval.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("mnlval.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("mnlval.field.sheet"))
        form.addRow(_caption(tr("mnlval.field.sheet")), self.sheet)
        self.mapping = Grid("mnlvalMapping", [tr("mnlval.caption.role"), tr("mnlval.caption.use"),
                                              tr("mnlval.caption.column")])
        self.mapping.setAccessibleName(tr("mnlval.field.columns"))
        form.addRow(self.mapping)

        # ---- measures and graph
        form.addRow(_note(tr("mnlval.hint.bins")))
        self.bins = QSpinBox()
        self.bins.setObjectName("mnlvalBins")
        self.bins.setRange(engine.MIN_BINS, engine.MAX_BINS)
        self.bins.setValue(self._int(saved.get(engine.BINS), engine.DEFAULTS[engine.BINS], engine.MIN_BINS,
                                     engine.MAX_BINS))
        self.bins.setAccessibleName(tr("mnlval.field.bins"))
        form.addRow(_caption(tr("mnlval.field.bins")), self.bins)
        self.graph = QCheckBox()
        self.graph.setObjectName("mnlvalGraph")
        self.graph.setChecked(not self.saved_on or saved.get(engine.CALIBRATION_GRAPH) is True)
        self.graph.setAccessibleName(tr("mnlval.field.calibration_graph"))
        form.addRow(_caption(tr("mnlval.field.calibration_graph")), self.graph)
        form.addRow(_note(tr("mnlval.hint.graph")))
        _stretch(form)

        self.widgets = {engine.MODE: self.mode, engine.FOLDS: self.folds, engine.SEED: self.seed,
                        engine.FOLD_COLUMN: self.fold_column, engine.SHEET: self.sheet, engine.COLUMNS: self.mapping,
                        engine.BINS: self.bins, engine.CALIBRATION_GRAPH: self.graph}
        self.refresh()
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.fold_column.currentIndexChanged.connect(self._fold_changed)
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.folds.valueChanged.connect(lambda _value: self.dialog.clear_field_error(engine.FOLDS))
        self.seed.textChanged.connect(lambda _text: self.dialog.clear_field_error(engine.SEED))
        self.bins.valueChanged.connect(lambda _value: self.dialog.clear_field_error(engine.BINS))

    @staticmethod
    def _int(value, default, low, high):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return default
        return number if low <= number <= high else default

    # -- state of the model page ---------------------------------------------------------------------------------
    def _roles(self):
        response = self.owner._response()
        return ([response] if response else []) + [name for name in self.owner._chosen() if name != response]

    def refresh(self):
        """Follow the response and predictors of the model: fold column choices and the external map."""
        self._fill_folds()
        self._fill_mapping()
        self._enable()

    def _fill_folds(self):
        current = self.fold_column.currentData() if self.fold_column.count() else self.fold_saved
        roles = set(self._roles())
        self.fold_column.blockSignals(True)
        self.fold_column.clear()
        self.fold_column.addItem(tr("mnlval.caption.stratified"), "")
        for name in self.owner.columns:
            if name not in roles:
                self.fold_column.addItem(name, name)
        _select(self.fold_column, current or "", missing=lambda name: tr("mnlval.caption.missing_column", column=name))
        self.fold_column.blockSignals(False)

    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _keep_mapping(self):
        for row in range(self.mapping.rowCount()):
            name = self.mapping.item(row, 0).text() if self.mapping.item(row, 0) else None
            box = self.mapping.cellWidget(row, 2)
            if name and box is not None:
                self.mapping_saved[name] = box.currentData()

    def _fill_mapping(self):
        self._keep_mapping()
        columns = self._sheet_columns()
        roles = self._roles()
        response = self.owner._response()
        coded = set(self.owner._coded())
        self.mapping.blockSignals(True)
        for row in range(self.mapping.rowCount()):
            old = self.mapping.cellWidget(row, 2)
            if old is not None:  # hidden now: a replaced cell widget is only deleted when the event loop returns
                old.hide()
                self.mapping.removeCellWidget(row, 2)
        self.mapping.setRowCount(len(roles))
        for row, name in enumerate(roles):
            self.mapping.text(row, 0, name)
            if name == response:
                use = tr("mnlval.caption.response")
            else:
                use = tr("mnl.type.categorical" if name in coded else "mnl.type.continuous")
            self.mapping.text(row, 1, use)
            box = _combo(f"mnlvalColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('mnlval.caption.column')}")
            box.addItem(tr("mnlval.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing else is guessed
            _select(box, wanted, missing=lambda column: tr("mnlval.caption.missing_column", column=column))
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.COLUMNS))
            self.mapping.put(row, 2, box)
        self.mapping.blockSignals(False)
        self.mapping.fit_rows(6)
        chain = [self.sheet, self.mapping, *(self.mapping.cellWidget(row, 2) for row in range(len(roles))), self.bins]
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)  # the columns of the map come before the bins, in reading order

    # -- reactions -------------------------------------------------------------------------------------------------
    def _mode_changed(self, _index=None):
        self.dialog.clear_field_error(engine.MODE)
        self._enable()

    def _fold_changed(self, _index=None):
        self.dialog.clear_field_error(engine.FOLD_COLUMN)
        self._enable()

    def _sheet_changed(self, _index=None):
        self.dialog.clear_field_error(engine.SHEET)
        self._fill_mapping()
        self._enable()

    def _enable(self):
        model = not self.owner.intercept.isChecked()
        self.mode.setEnabled(model)
        mode = self.mode.currentData() if model else engine.OFF
        cross, external = mode == engine.CROSS, mode == engine.EXTERNAL
        column = bool(self.fold_column.currentData())
        for widget, on in ((self.folds, cross and not column), (self.seed, cross and not column),
                           (self.fold_column, cross), (self.sheet, external and bool(self.sources)),
                           (self.mapping, external and bool(self.sheet.currentData())),
                           (self.bins, cross or external), (self.graph, cross or external)):
            widget.setEnabled(on)
        self.cross_note.setEnabled(cross)
        self.external_note.setEnabled(external)
        text = "mnlval.hint.intercept" if not model else ("mnlval.hint.off" if mode == engine.OFF else "")
        self.mode_note.setText(tr(text) if text else "")
        self.mode_note.setVisible(bool(text))

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        mode = self.mode.currentData() if not self.owner.intercept.isChecked() else engine.OFF
        if mode == engine.OFF and not self.saved_on:
            return {}  # never turned on: the recipe keeps none of the validation keys
        options = {engine.MODE: mode, engine.BINS: self.bins.value()}
        column = self.fold_column.currentData()
        if column:
            options[engine.FOLD_COLUMN] = column
        else:
            options[engine.FOLDS] = self.folds.value()
            text = self.seed.text().strip()
            options[engine.SEED] = int(text) if text.isdigit() else text
        sheet = self.sheet.currentData()
        if sheet:
            options[engine.SHEET] = sheet
            options[engine.COLUMNS] = {self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 2).currentData()
                                       or "" for row in range(self.mapping.rowCount())}
        if mode != engine.OFF and self.graph.isChecked():
            options[engine.CALIBRATION_GRAPH] = True
        return options

    def check(self, options):
        """The checks that need no fit: the settings, the fold column, the external worksheet and its columns."""
        if not engine.requested(options):
            return
        engine.check_dialog(self.data, options)
        if options.get(engine.MODE) != engine.EXTERNAL:
            return
        sheet = options[engine.SHEET]
        if sheet not in self.sources:
            raise FieldError(engine.SHEET, engine.message("sheet_missing", name=sheet))
        available = {str(name) for name in self.sources[sheet]}
        for name, column in options[engine.COLUMNS].items():
            if column and column not in available:
                raise FieldError(engine.COLUMNS, engine.message("column_absent", column=column, name=name,
                                                                sheet=sheet))

    def focus(self, field):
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
        if widget is self.mapping:
            boxes = [self.mapping.cellWidget(row, 2) for row in range(self.mapping.rowCount())]
            boxes = [box for box in boxes if box is not None]
            target = next((box for box in boxes if not box.currentData()), boxes[0] if boxes else None)
            if target is not None:
                target.setFocus()
                return True
        widget.setFocus()
        return True


def attach(owner, pages, saved):
    """The editor when the dialog has the Validation page, else None."""
    form = pages.get(PAGE)
    return ValidationEditor(owner, form, saved) if form is not None else None


__all__ = ["PAGE", "ValidationEditor", "attach", "message"]
