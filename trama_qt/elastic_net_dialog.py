"""Elastic net regression in the Qt analysis dialog.

Five pages hold the recipe: Data (the numeric response, the predictors as a ticked list in the order the results use,
the row labels), Penalty (α, Standardize predictors, the choice of λ, the fixed λ or the list tried by
cross-validation; the objective and the definition of λ are always shown), Validation (folds dealt with a seed or read
from a fold column, the rule that picks λ), Prediction (another worksheet of the project, the column each predictor
reads there, its row labels) and Graphs (the two linked graphs of the cross-validation). The wiring follows the
binary ridge logistic regression dialog.

The response is never also a predictor: choosing it unticks it from the list, ticking it clears the response. The fold
column is neither. The fields that do not apply stay visible, disabled, with their values kept. α and λ are typed as
text (decimal point or comma; λ lists separated by semicolons or spaces) and stored as the doubles they read as. The
recipe keeps the canonical English field names of ``analisi.elastic_net``; only the captions are translated. Nothing
here fits: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit

from analisi import elastic_net as engine
from analisi.elastic_net_labels import describe_error
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr
from analisi.multinomial_logit import is_text_column
from analisi.ridge_regression import _excluded_cells, _filled

from .canonical_dialog import SetList
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .ridge_dialog import _line, _saved_list, _spin, _whole, read_list, read_number, shown_number

PAGES = (("variables", "enet.tab.data"), ("options", "enet.tab.penalty"), ("validation", "enet.tab.validation"),
         ("prediction", "enet.tab.prediction"), ("graph", "enet.tab.graphs"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class PredictorList(SetList):
    """The ticked, ordered list of predictors with the captions of this analysis."""

    def __init__(self, columns, saved):
        super().__init__("enetPredictors", columns, saved)
        self.up.setText(tr("enet.order.up"))
        self.down.setText(tr("enet.order.down"))


def _numeric_columns(data, saved):
    """The numeric columns of the worksheet, and any saved column that is still there (shown even if it became text,
    so the engine can say why)."""
    columns = [str(name) for name in data.columns]
    kept = {str(name) for name in saved if str(name) in columns}
    return [name for name in columns if name in kept or not is_text_column(data, name)]


def _shown_share(value):
    """A saved α as text with every digit (decimal comma in Italian); text that is not a number stays as typed."""
    return shown_number(value)


class ElasticNetEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        self.saved = saved
        self.mapping_saved = dict(saved.get(engine.COLUMNS) or {}) if isinstance(saved.get(engine.COLUMNS), dict) \
            else {}
        self.forms = {}
        data_form, penalty_form = pages["variables"], pages["options"]
        validation_form, prediction_form, graph_form = pages["validation"], pages["prediction"], pages["graph"]
        saved_response = saved.get(engine.RESPONSE) if isinstance(saved.get(engine.RESPONSE), str) else ""
        saved_predictors = [name for name in _saved_list(saved, engine.PREDICTORS) if name != saved_response]
        all_columns = [str(name) for name in self.data.columns]
        columns = _numeric_columns(self.data, saved_predictors)
        missing_column = lambda name: tr("enet.caption.missing_column", column=name)  # noqa: E731

        # ---- Data
        data_form.addRow(_note(tr("enet.hint.data")))
        self.response = _combo("enetResponse", contents=14)
        self.response.addItem(tr("enet.caption.choose"), "")
        for name in all_columns:
            self.response.addItem(name, name)
        _select(self.response, saved_response or "", missing=missing_column)
        self.response.setAccessibleName(tr("enet.field.response"))
        data_form.addRow(_caption(tr("enet.field.response")), self.response)
        self.predictors = PredictorList(columns, saved_predictors)
        self.predictors.setAccessibleName(tr("enet.field.predictors"))
        self.predictors.list.setAccessibleName(tr("enet.field.predictors"))
        data_form.addRow(_caption(tr("enet.field.predictors")), self.predictors)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = _combo("enetLabels", contents=14)
        self.labels.addItem(tr("enet.caption.none_column"), "")
        for name in all_columns:
            self.labels.addItem(name, name)
        _select(self.labels, saved.get(engine.ROW_LABELS) or "", missing=missing_column)
        self.labels.setAccessibleName(tr("enet.field.labels"))
        data_form.addRow(_caption(tr("enet.field.labels")), self.labels)
        data_form.addRow(_note(tr("enet.hint.labels")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.ROW_LABELS] = (data_form, self.labels)

        # ---- Penalty
        penalty_form.addRow(_note(tr("enet.hint.objective")))
        self.alpha = _line("enetAlpha", _shown_share(saved.get(engine.ALPHA, engine.DEFAULTS[engine.ALPHA])), 14)
        self.alpha.setAccessibleName(tr("enet.field.alpha"))
        penalty_form.addRow(_caption(tr("enet.field.alpha")), self.alpha)
        penalty_form.addRow(_note(tr("enet.hint.alpha")))
        self.standardize = QCheckBox()
        self.standardize.setObjectName("enetStandardize")
        flag = saved.get(engine.STANDARDIZE, engine.DEFAULTS[engine.STANDARDIZE])
        self.standardize.setChecked(flag if isinstance(flag, bool) else engine.DEFAULTS[engine.STANDARDIZE])
        self.standardize.setAccessibleName(tr("enet.field.standardize"))
        penalty_form.addRow(_caption(tr("enet.field.standardize")), self.standardize)
        penalty_form.addRow(_note(tr("enet.hint.standardize")))
        self.choice = _combo("enetChoice", contents=16)
        for value in engine.CHOICES:
            self.choice.addItem(tr(f"enet.choice.{value}"), value)
        choice = saved.get(engine.CHOICE)
        _select(self.choice, choice if choice in engine.CHOICES else engine.DEFAULTS[engine.CHOICE])
        self.choice.setAccessibleName(tr("enet.field.choice"))
        penalty_form.addRow(_caption(tr("enet.field.choice")), self.choice)
        self.lambda_ = _line("enetLambda", shown_number(saved.get(engine.LAMBDA, engine.DEFAULTS[engine.LAMBDA])), 14)
        self.lambda_.setAccessibleName(tr("enet.field.lambda"))
        penalty_form.addRow(_caption(tr("enet.field.lambda")), self.lambda_)
        values = saved.get(engine.LAMBDAS, engine.DEFAULTS[engine.LAMBDAS])
        values = values if isinstance(values, (list, tuple)) else engine.DEFAULTS[engine.LAMBDAS]
        self.lambdas = _line("enetLambdas", "; ".join(shown_number(value) for value in values), 30)
        self.lambdas.setAccessibleName(tr("enet.field.lambdas"))
        penalty_form.addRow(_caption(tr("enet.field.lambdas")), self.lambdas)
        penalty_form.addRow(_note(tr("enet.hint.lambdas")))
        self.choice_note = _note("")
        penalty_form.addRow(self.choice_note)
        self.forms.update({engine.ALPHA: (penalty_form, self.alpha),
                           engine.STANDARDIZE: (penalty_form, self.standardize),
                           engine.CHOICE: (penalty_form, self.choice), engine.LAMBDA: (penalty_form, self.lambda_),
                           engine.LAMBDAS: (penalty_form, self.lambdas)})

        # ---- Validation
        self.validation_note = _note(tr("enet.hint.validation_fixed"))
        validation_form.addRow(self.validation_note)
        self.assignment = _combo("enetAssignment", contents=16)
        for value in engine.ASSIGNMENTS:
            self.assignment.addItem(tr(f"enet.choice.{value}"), value)
        assignment = saved.get(engine.ASSIGNMENT)
        _select(self.assignment, assignment if assignment in engine.ASSIGNMENTS else engine.DEFAULTS[engine.ASSIGNMENT])
        self.assignment.setAccessibleName(tr("enet.field.assignment"))
        validation_form.addRow(_caption(tr("enet.field.assignment")), self.assignment)
        self.folds = _spin("enetFolds", engine.MIN_FOLDS, engine.MAX_FOLDS,
                           _whole(saved.get(engine.FOLDS), engine.DEFAULTS[engine.FOLDS]))
        self.folds.setAccessibleName(tr("enet.field.folds"))
        validation_form.addRow(_caption(tr("enet.field.folds")), self.folds)
        self.seed = _spin("enetSeed", 0, engine.MAX_SEED, _whole(saved.get(engine.SEED), engine.DEFAULTS[engine.SEED]))
        self.seed.setAccessibleName(tr("enet.field.seed"))
        validation_form.addRow(_caption(tr("enet.field.seed")), self.seed)
        validation_form.addRow(_note(tr("enet.hint.random")))
        self.fold_column = _combo("enetFoldColumn", contents=14)
        self.fold_column.addItem(tr("enet.caption.choose"), "")
        for name in all_columns:
            self.fold_column.addItem(name, name)
        _select(self.fold_column, saved.get(engine.FOLD_COLUMN) or "", missing=missing_column)
        self.fold_column.setAccessibleName(tr("enet.field.fold_column"))
        validation_form.addRow(_caption(tr("enet.field.fold_column")), self.fold_column)
        validation_form.addRow(_note(tr("enet.hint.fold_column")))
        self.rule = _combo("enetRule", contents=16)
        for value in engine.RULES:
            self.rule.addItem(tr(f"enet.choice.{value}"), value)
        rule = saved.get(engine.RULE)
        _select(self.rule, rule if rule in engine.RULES else engine.DEFAULTS[engine.RULE])
        self.rule.setAccessibleName(tr("enet.field.rule"))
        validation_form.addRow(_caption(tr("enet.field.rule")), self.rule)
        validation_form.addRow(_note(tr("enet.hint.rule")))
        self.forms.update({engine.ASSIGNMENT: (validation_form, self.assignment),
                           engine.FOLDS: (validation_form, self.folds), engine.SEED: (validation_form, self.seed),
                           engine.FOLD_COLUMN: (validation_form, self.fold_column),
                           engine.RULE: (validation_form, self.rule)})

        # ---- Prediction
        prediction_form.addRow(_note(tr("enet.hint.prediction")))
        self.sheet = _combo("enetSheet")
        self.sheet.addItem(tr("enet.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("enet.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("enet.field.sheet"))
        prediction_form.addRow(_caption(tr("enet.field.sheet")), self.sheet)
        self.mapping = Grid("enetMapping", [tr("enet.header.Predictor"), tr("enet.field.column")])
        self.mapping.setAccessibleName(tr("enet.field.columns"))
        prediction_form.addRow(self.mapping)
        self.sheet_labels = _combo("enetSheetLabels", contents=14)
        self.sheet_labels.setAccessibleName(tr("enet.field.sheet_labels"))
        self.sheet_labels_saved = saved.get(engine.SHEET_LABELS)
        prediction_form.addRow(_caption(tr("enet.field.sheet_labels")), self.sheet_labels)
        self.sheet_note = _note(tr("enet.hint.mapping" if self.sources else "enet.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("enet.hint.prediction_changed")))
        self.forms[engine.SHEET] = (prediction_form, self.sheet)
        self.forms[engine.COLUMNS] = (prediction_form, self.mapping)
        self.forms[engine.SHEET_LABELS] = (prediction_form, self.sheet_labels)

        # ---- Graphs
        self.graph_note = _note("")
        graph_form.addRow(self.graph_note)
        self.linked = QCheckBox()
        self.linked.setObjectName("enetLinked")
        self.linked.setChecked(True)
        self.linked.setAccessibleName(tr("enet.field.linked"))
        graph_form.addRow(_caption(tr("enet.field.linked")), self.linked)
        self.forms[engine.LINKED] = (graph_form, self.linked)

        for form in (data_form, penalty_form, validation_form, prediction_form, graph_form):
            _stretch(form)
        self._fill_mapping()
        self._fill_sheet_labels()
        self._sync_roles()
        self._sync_choice()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(self._labels_changed)
        self.alpha.textChanged.connect(lambda _text: dialog.clear_field_error(engine.ALPHA))
        self.standardize.toggled.connect(lambda _checked: dialog.clear_field_error(engine.STANDARDIZE))
        self.choice.currentIndexChanged.connect(self._choice_changed)
        self.lambda_.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDA))
        self.lambdas.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDAS))
        self.assignment.currentIndexChanged.connect(self._assignment_changed)
        for spin, field in ((self.folds, engine.FOLDS), (self.seed, engine.SEED)):
            spin.valueChanged.connect(lambda _value, field=field: dialog.clear_field_error(field))
        self.fold_column.currentIndexChanged.connect(self._fold_column_changed)
        self.rule.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.RULE))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.sheet_labels.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.SHEET_LABELS))
        self._enable()

    # -- roles -------------------------------------------------------------------------------------------------------
    def _complete_rows(self, names):
        """Rows with every chosen cell filled and not excluded, counted without reading values (a cell that cannot be
        read is counted here and listed by the analysis with its reason)."""
        if not names:
            return 0
        filled = np.ones(len(self.data), dtype=bool)
        for name in names:
            if name in self.data.columns:
                filled &= _filled(self.data[name])
        excluded = _excluded_cells(self.data)
        for name in names:
            rows = [row for row in excluded.get(name, ()) if 0 <= row < len(filled)]
            filled[rows] = False
        return int(filled.sum())

    def _sync_roles(self):
        response, predictors = self.response.currentData() or "", self.predictors.values()
        none = tr("enet.hint.roles_none")
        lines = [tr("enet.hint.roles", response=response or none, predictors=", ".join(predictors) or none)]
        if response and predictors:
            rows = self._complete_rows([response, *predictors])
            lines.append(tr("enet.hint.roles_rows", rows=localized_count(f"{rows:,}")))
        self.roles.setText("\n".join(lines))

    def _response_changed(self, _index=None):
        for field in (engine.RESPONSE, engine.PREDICTORS, engine.FOLD_COLUMN):
            self.dialog.clear_field_error(field)
        response = self.response.currentData()
        if response and self.predictors.untick({response}):
            self.predictors.changed.emit()
            return
        self._sync_roles()

    def _predictors_changed(self):
        for field in (engine.PREDICTORS, engine.COLUMNS, engine.FOLD_COLUMN):
            self.dialog.clear_field_error(field)
        response = self.response.currentData()
        if response and response in self.predictors.values():
            self.response.blockSignals(True)
            _select(self.response, "")
            self.response.blockSignals(False)
        self._sync_roles()
        self._fill_mapping()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.sheet_labels.currentData():
            self.sheet_labels.clear()
            self._fill_sheet_labels()

    # -- penalty and validation --------------------------------------------------------------------------------------
    def _cross(self):
        return self.choice.currentData() == engine.CROSS_VALIDATION

    def _sync_choice(self):
        cross = self._cross()
        self.choice_note.setText(tr("enet.hint.cv" if cross else "enet.hint.fixed"))
        self.validation_note.setVisible(not cross)
        self.graph_note.setText(tr("enet.hint.linked" if cross else "enet.hint.graphs_fixed"))

    def _choice_changed(self, _index=None):
        for field in (engine.CHOICE, engine.LAMBDA, engine.LAMBDAS, engine.ASSIGNMENT, engine.FOLDS, engine.SEED,
                      engine.FOLD_COLUMN, engine.RULE):
            self.dialog.clear_field_error(field)
        self._sync_choice()
        self._enable()

    def _assignment_changed(self, _index=None):
        for field in (engine.ASSIGNMENT, engine.FOLDS, engine.SEED, engine.FOLD_COLUMN):
            self.dialog.clear_field_error(field)
        self._enable()

    def _fold_column_changed(self, _index=None):
        self.dialog.clear_field_error(engine.FOLD_COLUMN)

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
            box = _combo(f"enetColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('enet.field.column')}")
            box.addItem(tr("enet.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing else is guessed
            _select(box, wanted if columns or wanted else "",
                    missing=lambda column: tr("enet.caption.missing_column", column=column))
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
        self.sheet_labels.addItem(tr("enet.caption.none_column"), "")
        for column in columns:
            self.sheet_labels.addItem(column, column)
        _select(self.sheet_labels, previous if self.sheet.currentData() else "",
                missing=lambda column: tr("enet.caption.missing_column", column=column))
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
        if not hasattr(self, "linked"):
            return
        cross = self._cross()
        random = self.assignment.currentData() == engine.RANDOM
        self.lambda_.setEnabled(not cross)
        for widget in (self.lambdas, self.assignment, self.rule, self.linked):
            widget.setEnabled(cross)
        for widget in (self.folds, self.seed):
            widget.setEnabled(cross and random)
        self.fold_column.setEnabled(cross and not random)
        self.sheet.setEnabled(bool(self.sources) or bool(self.sheet.currentData()))
        mapped = bool(self.sheet.currentData())
        self.mapping.setEnabled(mapped)
        self.sheet_labels.setEnabled(mapped)

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        choice = self.choice.currentData()
        options = {engine.RESPONSE: self.response.currentData() or "", engine.PREDICTORS: self.predictors.values(),
                   engine.ALPHA: read_number(self.alpha.text()), engine.STANDARDIZE: self.standardize.isChecked(),
                   engine.CHOICE: choice, engine.RULE: self.rule.currentData()}
        if choice == engine.CROSS_VALIDATION:
            options[engine.LAMBDAS] = read_list(self.lambdas.text())
            assignment = self.assignment.currentData()
            options[engine.ASSIGNMENT] = assignment
            if assignment == engine.RANDOM:
                options[engine.FOLDS] = int(self.folds.value())
                options[engine.SEED] = int(self.seed.value())
            else:
                options[engine.FOLD_COLUMN] = self.fold_column.currentData() or ""
            if self.linked.isChecked():
                options[engine.LINKED] = True  # the graphs are added once (when missing); the project drops it
        else:
            options[engine.LAMBDA] = read_number(self.lambda_.text())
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
        return options

    def check(self, options):
        """The checks that need no fit: the recipe, the prediction sheet and its columns."""
        engine.check_dialog_options(self.data, options)
        sheet = options.get(engine.SHEET)
        if sheet:
            if sheet not in self.sources:
                raise engine.missing_sheet(sheet)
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
        if isinstance(widget, QLineEdit):
            widget.selectAll()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the elastic net regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return ElasticNetEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["ElasticNetEditor", "PredictorList", "attach", "message", "page_specs"]
