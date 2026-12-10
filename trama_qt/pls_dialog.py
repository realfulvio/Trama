"""PLS regression in the Qt analysis dialog.

Three pages hold the recipe: Data (the response, the predictors as a ticked list in the order the results use, the row
labels), Model (scaling, component choice and its number, the folds of the cross-validation, the loadings shown, scores
and linked graphs) and Prediction (another worksheet of the project, the column each predictor reads there, its row
labels).

The response is never also a predictor: choosing it unticks it from the list, ticking it clears the response. The
fields of the cross-validation stay visible and are enabled only when they apply; their values are kept. The recipe
keeps the canonical English field names of ``analisi.pls_regression``; only the captions are translated. Nothing here
fits: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QSpinBox

from analisi import pls_regression as engine
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr
from analisi.multinomial_logit import is_text_column
from analisi.pls_regression_labels import describe_error

from .canonical_dialog import SetList
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "pls.tab.data"), ("options", "pls.tab.model"), ("prediction", "pls.tab.prediction"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class PredictorList(SetList):
    """The ticked, ordered list of predictors with the captions of this analysis."""

    def __init__(self, columns, saved):
        super().__init__("plsPredictors", columns, saved)
        self.up.setText(tr("pls.order.up"))
        self.down.setText(tr("pls.order.down"))


def _usable_columns(data, saved):
    """The numeric columns of the worksheet, and any saved column that is still there (shown even if it became text,
    so the engine can say why)."""
    columns = [str(name) for name in data.columns]
    kept = {str(name) for name in saved if str(name) in columns}
    return [name for name in columns if name in kept or not is_text_column(data, name)]


def _saved_list(saved, field):
    value = saved.get(field)
    return [str(name) for name in value] if isinstance(value, (list, tuple)) else []


def _whole(value, default):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _spin(name, low, high, value):
    box = QSpinBox()
    box.setObjectName(name)
    box.setRange(low, high)
    box.setValue(min(max(value, low), high))
    box.setAccelerated(True)
    return box


class PlsEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        self.saved = saved
        self.mapping_saved = dict(saved.get(engine.COLUMNS) or {}) if isinstance(saved.get(engine.COLUMNS), dict) \
            else {}
        self.forms = {}
        data_form, model_form, prediction_form = pages["variables"], pages["options"], pages["prediction"]
        saved_response = saved.get(engine.RESPONSE) if isinstance(saved.get(engine.RESPONSE), str) else ""
        saved_predictors = [name for name in _saved_list(saved, engine.PREDICTORS) if name != saved_response]
        columns = _usable_columns(self.data, [*saved_predictors, saved_response])
        all_columns = [str(name) for name in self.data.columns]

        # ---- Data
        data_form.addRow(_note(tr("pls.hint.data")))
        self.response = _combo("plsResponse", contents=14)
        self.response.addItem(tr("pls.caption.choose"), "")
        for name in columns:
            self.response.addItem(name, name)
        _select(self.response, saved_response or "",
                missing=lambda name: tr("pls.caption.missing_column", column=name))
        self.response.setAccessibleName(tr("pls.field.response"))
        data_form.addRow(_caption(tr("pls.field.response")), self.response)
        self.predictors = PredictorList(columns, saved_predictors)
        self.predictors.setAccessibleName(tr("pls.field.predictors"))
        self.predictors.list.setAccessibleName(tr("pls.field.predictors"))
        data_form.addRow(_caption(tr("pls.field.predictors")), self.predictors)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = _combo("plsLabels", contents=14)
        self.labels.addItem(tr("pls.caption.none_column"), "")
        for name in all_columns:
            self.labels.addItem(name, name)
        _select(self.labels, saved.get(engine.ROW_LABELS) or "",
                missing=lambda name: tr("pls.caption.missing_column", column=name))
        self.labels.setAccessibleName(tr("pls.field.labels"))
        data_form.addRow(_caption(tr("pls.field.labels")), self.labels)
        data_form.addRow(_note(tr("pls.hint.labels")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.ROW_LABELS] = (data_form, self.labels)

        # ---- Model
        self.scaling = self._choices("plsScaling", engine.SCALINGS, saved.get(engine.SCALING),
                                     engine.DEFAULTS[engine.SCALING], "pls.field.scaling")
        model_form.addRow(_caption(tr("pls.field.scaling")), self.scaling)
        model_form.addRow(_note(tr("pls.hint.scaling")))
        self.choice = self._choices("plsChoice", engine.CHOICES, saved.get(engine.CHOICE),
                                    engine.DEFAULTS[engine.CHOICE], "pls.field.choice")
        model_form.addRow(_caption(tr("pls.field.choice")), self.choice)
        self.components = _spin("plsComponents", 1, engine.MAX_COMPONENTS,
                                _whole(saved.get(engine.COMPONENTS), engine.DEFAULTS[engine.COMPONENTS]))
        self.components_caption = _caption(tr("pls.field.components"))
        model_form.addRow(self.components_caption, self.components)
        self.choice_note = _note("")
        model_form.addRow(self.choice_note)
        self.assignment = self._choices("plsAssignment", engine.ASSIGNMENTS, saved.get(engine.ASSIGNMENT),
                                        engine.DEFAULTS[engine.ASSIGNMENT], "pls.field.assignment")
        model_form.addRow(_caption(tr("pls.field.assignment")), self.assignment)
        self.folds = _spin("plsFolds", 2, engine.MAX_FOLDS, _whole(saved.get(engine.FOLDS),
                                                                  engine.DEFAULTS[engine.FOLDS]))
        self.folds.setAccessibleName(tr("pls.field.folds"))
        model_form.addRow(_caption(tr("pls.field.folds")), self.folds)
        self.seed = _spin("plsSeed", 0, engine.MAX_SEED, _whole(saved.get(engine.SEED), engine.DEFAULTS[engine.SEED]))
        self.seed.setAccessibleName(tr("pls.field.seed"))
        model_form.addRow(_caption(tr("pls.field.seed")), self.seed)
        self.fold_column = _combo("plsFoldColumn", contents=14)
        self.fold_column.addItem(tr("pls.caption.choose"), "")
        for name in all_columns:
            self.fold_column.addItem(name, name)
        _select(self.fold_column, saved.get(engine.FOLD_COLUMN) or "",
                missing=lambda name: tr("pls.caption.missing_column", column=name))
        self.fold_column.setAccessibleName(tr("pls.field.fold_column"))
        model_form.addRow(_caption(tr("pls.field.fold_column")), self.fold_column)
        self.fold_note = _note("")
        model_form.addRow(self.fold_note)
        self.loadings = self._choices("plsLoadings", engine.LOADING_KINDS, saved.get(engine.LOADINGS),
                                      engine.DEFAULTS[engine.LOADINGS], "pls.field.loadings")
        model_form.addRow(_caption(tr("pls.field.loadings")), self.loadings)
        model_form.addRow(_note(tr("pls.hint.loadings")))
        self.scores = QCheckBox()
        self.scores.setObjectName("plsScores")
        self.scores.setChecked(bool(saved.get(engine.SCORES, True)))
        self.scores.setAccessibleName(tr("pls.field.scores"))
        model_form.addRow(_caption(tr("pls.field.scores")), self.scores)
        model_form.addRow(_note(tr("pls.hint.scores")))
        self.linked = QCheckBox()
        self.linked.setObjectName("plsLinked")
        self.linked.setChecked(True)
        self.linked.setAccessibleName(tr("pls.field.linked"))
        model_form.addRow(_caption(tr("pls.field.linked")), self.linked)
        model_form.addRow(_note(tr("pls.hint.linked")))
        self.forms.update({engine.SCALING: (model_form, self.scaling), engine.CHOICE: (model_form, self.choice),
                           engine.COMPONENTS: (model_form, self.components),
                           engine.ASSIGNMENT: (model_form, self.assignment), engine.FOLDS: (model_form, self.folds),
                           engine.SEED: (model_form, self.seed), engine.FOLD_COLUMN: (model_form, self.fold_column),
                           engine.LOADINGS: (model_form, self.loadings), engine.SCORES: (model_form, self.scores),
                           engine.LINKED: (model_form, self.linked)})

        # ---- Prediction
        prediction_form.addRow(_note(tr("pls.hint.prediction")))
        self.sheet = _combo("plsSheet")
        self.sheet.addItem(tr("pls.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("pls.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("pls.field.sheet"))
        prediction_form.addRow(_caption(tr("pls.field.sheet")), self.sheet)
        self.mapping = Grid("plsMapping", [tr("pls.header.Predictor"), tr("pls.field.column")])
        self.mapping.setAccessibleName(tr("pls.field.columns"))
        prediction_form.addRow(self.mapping)
        self.sheet_labels = _combo("plsSheetLabels", contents=14)
        self.sheet_labels.setAccessibleName(tr("pls.field.sheet_labels"))
        self.sheet_labels_saved = saved.get(engine.SHEET_LABELS)
        prediction_form.addRow(_caption(tr("pls.field.sheet_labels")), self.sheet_labels)
        self.sheet_note = _note(tr("pls.hint.mapping" if self.sources else "pls.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("pls.hint.prediction_changed")))
        self.forms[engine.SHEET] = (prediction_form, self.sheet)
        self.forms[engine.COLUMNS] = (prediction_form, self.mapping)
        self.forms[engine.SHEET_LABELS] = (prediction_form, self.sheet_labels)

        for form in (data_form, model_form, prediction_form):
            _stretch(form)
        self._fill_mapping()
        self._fill_sheet_labels()
        self._sync_roles()
        self._sync_choice()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(self._labels_changed)
        for box, field in ((self.scaling, engine.SCALING), (self.loadings, engine.LOADINGS),
                           (self.fold_column, engine.FOLD_COLUMN)):
            box.currentIndexChanged.connect(lambda _index, field=field: dialog.clear_field_error(field))
        self.choice.currentIndexChanged.connect(self._choice_changed)
        self.assignment.currentIndexChanged.connect(self._choice_changed)
        for spin, field in ((self.components, engine.COMPONENTS), (self.folds, engine.FOLDS),
                            (self.seed, engine.SEED)):
            spin.valueChanged.connect(lambda _value, field=field: dialog.clear_field_error(field))
        self.scores.toggled.connect(lambda _checked: dialog.clear_field_error(engine.SCORES))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.sheet_labels.currentIndexChanged.connect(
            lambda _index: dialog.clear_field_error(engine.SHEET_LABELS))
        self._enable()

    @staticmethod
    def _choices(name, values, saved, default, caption):
        box = _combo(name, contents=16)
        for value in values:
            box.addItem(tr(f"pls.choice.{value}"), value)
        _select(box, saved if saved in values else default)
        box.setAccessibleName(tr(caption))
        return box

    # -- roles -------------------------------------------------------------------------------------------------------
    def _complete_rows(self, names):
        """Rows with every chosen cell filled and not excluded (what the engine uses), counted without reading
        numbers."""
        if not names:
            return 0
        filled = np.ones(len(self.data), dtype=bool)
        for name in names:
            if name in self.data.columns:
                filled &= engine._filled(self.data[name])
        excluded = engine._excluded_cells(self.data)
        for name in names:
            rows = [row for row in excluded.get(name, ()) if 0 <= row < len(filled)]
            filled[rows] = False
        return int(filled.sum())

    def _sync_roles(self):
        response, predictors = self.response.currentData() or "", self.predictors.values()
        none = tr("pls.hint.roles_none")
        lines = [tr("pls.hint.roles", response=response or none, predictors=", ".join(predictors) or none)]
        if response and predictors:
            names = [response, *predictors]
            if self.choice.currentData() == engine.CROSS_VALIDATION and self.assignment.currentData() == \
                    engine.COLUMN and self.fold_column.currentData():
                names.append(self.fold_column.currentData())
            lines.append(tr("pls.hint.roles_rows", rows=localized_count(f"{self._complete_rows(names):,}")))
        self.roles.setText("\n".join(lines))

    def _response_changed(self, _index=None):
        self.dialog.clear_field_error(engine.RESPONSE)
        self.dialog.clear_field_error(engine.PREDICTORS)
        response = self.response.currentData()
        if response and self.predictors.untick({response}):
            self.predictors.changed.emit()
            return
        self._sync_roles()

    def _predictors_changed(self):
        self.dialog.clear_field_error(engine.PREDICTORS)
        self.dialog.clear_field_error(engine.COMPONENTS)
        response = self.response.currentData()
        if response and response in self.predictors.values():
            self.response.blockSignals(True)
            _select(self.response, "")
            self.response.blockSignals(False)
        self._fill_mapping()
        self._sync_roles()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.sheet_labels.currentData():
            self.sheet_labels.clear()
            self._fill_sheet_labels()

    # -- model -------------------------------------------------------------------------------------------------------
    def _sync_choice(self):
        cross = self.choice.currentData() == engine.CROSS_VALIDATION
        self.components_caption.setText(tr("pls.field.max_components" if cross else "pls.field.components"))
        self.components.setAccessibleName(tr("pls.field.max_components" if cross else "pls.field.components"))
        self.choice_note.setText(tr("pls.hint.cv" if cross else "pls.hint.fixed"))
        column = self.assignment.currentData() == engine.COLUMN
        self.fold_note.setText(tr("pls.hint.fold_column" if column else "pls.hint.random"))

    def _choice_changed(self, _index=None):
        for field in (engine.CHOICE, engine.ASSIGNMENT, engine.COMPONENTS, engine.FOLDS, engine.SEED,
                      engine.FOLD_COLUMN):
            self.dialog.clear_field_error(field)
        self._sync_choice()
        self._sync_roles()
        self._enable()

    # -- prediction --------------------------------------------------------------------------------------------------
    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _keep_mapping(self):
        for row in range(self.mapping.rowCount()):
            name = self.mapping.item(row, 0).text() if self.mapping.item(row, 0) else None
            box = self.mapping.cellWidget(row, 1)
            if name and box is not None:
                self.mapping_saved[name] = box.currentData()

    def _fill_mapping(self):
        self._keep_mapping()
        columns = self._sheet_columns()
        predictors = self.predictors.values()
        self.mapping.blockSignals(True)
        self.mapping.setRowCount(len(predictors))
        for row, name in enumerate(predictors):
            self.mapping.text(row, 0, name)
            box = _combo(f"plsColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('pls.field.column')}")
            box.addItem(tr("pls.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing else is guessed
            _select(box, wanted if columns or wanted else "",
                    missing=lambda column: tr("pls.caption.missing_column", column=column))
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.COLUMNS))
            self.mapping.put(row, 1, box)
            self.mapping.setColumnWidth(1, max(self.mapping.columnWidth(1), box.sizeHint().width()))
        self.mapping.blockSignals(False)
        self.mapping.fit_rows(6)
        self._enable()

    def _fill_sheet_labels(self):
        previous = self.sheet_labels.currentData() if self.sheet_labels.count() else self.sheet_labels_saved
        columns = self._sheet_columns()
        if previous in (None, ""):
            estimation = self.labels.currentData()
            previous = estimation if estimation and estimation in columns else ""
        self.sheet_labels.blockSignals(True)
        self.sheet_labels.clear()
        self.sheet_labels.addItem(tr("pls.caption.none_column"), "")
        for column in columns:
            self.sheet_labels.addItem(column, column)
        _select(self.sheet_labels, previous if self.sheet.currentData() else "",
                missing=lambda column: tr("pls.caption.missing_column", column=column))
        self.sheet_labels.blockSignals(False)

    def _sheet_changed(self, _index=None):
        self.dialog.clear_field_error(engine.SHEET)
        self.dialog.clear_field_error(engine.COLUMNS)
        self._fill_mapping()
        self.sheet_labels.clear()
        self.sheet_labels_saved = None
        self._fill_sheet_labels()
        self._enable()

    def _enable(self):
        if not hasattr(self, "sheet"):
            return
        cross = self.choice.currentData() == engine.CROSS_VALIDATION
        column = self.assignment.currentData() == engine.COLUMN
        self.assignment.setEnabled(cross)
        self.folds.setEnabled(cross and not column)
        self.seed.setEnabled(cross and not column)
        self.fold_column.setEnabled(cross and column)
        self.sheet.setEnabled(bool(self.sources) or bool(self.sheet.currentData()))
        mapped = bool(self.sheet.currentData())
        self.mapping.setEnabled(mapped)
        self.sheet_labels.setEnabled(mapped)

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        choice = self.choice.currentData()
        options = {engine.RESPONSE: self.response.currentData() or "", engine.PREDICTORS: self.predictors.values(),
                   engine.SCALING: self.scaling.currentData(), engine.CHOICE: choice,
                   engine.COMPONENTS: int(self.components.value()), engine.LOADINGS: self.loadings.currentData(),
                   engine.SCORES: self.scores.isChecked()}
        if choice == engine.CROSS_VALIDATION:
            assignment = self.assignment.currentData()
            options[engine.ASSIGNMENT] = assignment
            if assignment == engine.RANDOM:
                options[engine.FOLDS] = int(self.folds.value())
                options[engine.SEED] = int(self.seed.value())
            else:
                options[engine.FOLD_COLUMN] = self.fold_column.currentData() or ""
        labels = self.labels.currentData()
        if labels:
            options[engine.ROW_LABELS] = labels
        sheet = self.sheet.currentData()
        if sheet:
            options[engine.SHEET] = sheet
            options[engine.COLUMNS] = {self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 1).currentData()
                                       or "" for row in range(self.mapping.rowCount())}
            if self.sheet_labels.currentData():
                options[engine.SHEET_LABELS] = self.sheet_labels.currentData()
        if self.linked.isChecked():
            options[engine.LINKED] = True  # the graphs are added once (only those missing); the project drops it
        return options

    def check(self, options):
        """The checks that need no fit: the recipe, the prediction sheet and its columns."""
        engine.check_dialog_options(self.data, options)
        sheet = options.get(engine.SHEET)
        if sheet:
            if sheet not in self.sources:
                raise FieldError(engine.SHEET, engine.message("sheet_missing", name=sheet))
            available = {str(name) for name in self.sources[sheet]}
            for name, column in options[engine.COLUMNS].items():
                if column and column not in available:
                    raise FieldError(engine.COLUMNS, engine.message("column_absent", name=name, column=column,
                                                                    sheet=sheet))
            labels = options.get(engine.SHEET_LABELS)
            if labels and labels not in available:
                raise FieldError(engine.SHEET_LABELS, engine.message("labels_absent", column=labels, sheet=sheet))

    # -- errors ------------------------------------------------------------------------------------------------------
    def focus(self, field, error=None):
        target = self.forms.get(field)
        if target is None:
            return False
        form, widget = target
        tabs = self.dialog.tabs
        for index in range(tabs.count()):
            scroll = tabs.widget(index)
            if scroll.widget().layout() is form:
                tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        if field == engine.COLUMNS:
            boxes = [self.mapping.cellWidget(row, 1) for row in range(self.mapping.rowCount())]
            boxes = [box for box in boxes if box is not None]
            empty = [box for box in boxes if not box.currentData()]
            target_box = (empty or boxes or [None])[0]
            if target_box is not None:
                target_box.setFocus()
                return True
        if isinstance(widget, SetList):
            widget.list.setFocus()
            return True
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the PLS regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return PlsEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["PlsEditor", "PredictorList", "attach", "message", "page_specs"]
