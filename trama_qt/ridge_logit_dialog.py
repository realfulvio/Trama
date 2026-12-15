"""Binary ridge logistic regression in the Qt analysis dialog.

Three pages hold the recipe: Data (the response, its event class, the predictors as a ticked list in the order the
results use, the row labels), Model (Standardize predictors, the choice of λ, the fixed λ or the list tried by
cross-validation with its folds and seed, the linked log-loss–λ graph) and Predictions (another worksheet of the
project, the column each predictor reads there, its row labels). The wiring follows the ridge regression, PLS
regression and Firth logistic regression dialogs.

The response is never also a predictor: choosing it unticks it from the list, ticking it clears the response. The event
class lists the classes of the response in the rows the analysis would use; a saved class that is no longer there stays
visible as missing. The fields that do not apply stay visible, disabled, with their values kept. λ values are typed as
text (decimal point or comma, separated by semicolons or spaces) and stored as the doubles they read as. The recipe keeps
the canonical English field names of ``analisi.ridge_logit``; only the captions are translated. Nothing here fits: the
cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit

from analisi import ridge_logit as engine
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr
from analisi.multinomial_logit import is_text_column
from analisi.ridge_logit_labels import describe_error

from .canonical_dialog import SetList
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .ridge_dialog import _line, _saved_list, _spin, _whole, read_list, read_number, shown_number

PAGES = (("variables", "rlogit.tab.data"), ("options", "rlogit.tab.model"), ("prediction", "rlogit.tab.prediction"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class PredictorList(SetList):
    """The ticked, ordered list of predictors with the captions of this analysis."""

    def __init__(self, columns, saved):
        super().__init__("rlogitPredictors", columns, saved)
        self.up.setText(tr("rlogit.order.up"))
        self.down.setText(tr("rlogit.order.down"))


def _numeric_columns(data, saved):
    """The numeric columns of the worksheet, and any saved column that is still there (shown even if it became text,
    so the engine can say why)."""
    columns = [str(name) for name in data.columns]
    kept = {str(name) for name in saved if str(name) in columns}
    return [name for name in columns if name in kept or not is_text_column(data, name)]


class RidgeLogitEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        self.saved = saved
        self.event_saved = saved.get(engine.EVENT)
        self.mapping_saved = dict(saved.get(engine.COLUMNS) or {}) if isinstance(saved.get(engine.COLUMNS), dict) \
            else {}
        self.forms = {}
        data_form, model_form, prediction_form = pages["variables"], pages["options"], pages["prediction"]
        saved_response = saved.get(engine.RESPONSE) if isinstance(saved.get(engine.RESPONSE), str) else ""
        saved_predictors = [name for name in _saved_list(saved, engine.PREDICTORS) if name != saved_response]
        all_columns = [str(name) for name in self.data.columns]
        columns = _numeric_columns(self.data, saved_predictors)

        # ---- Data
        data_form.addRow(_note(tr("rlogit.hint.data")))
        self.response = _combo("rlogitResponse", contents=14)
        self.response.addItem(tr("rlogit.caption.choose"), "")
        for name in all_columns:
            self.response.addItem(name, name)
        _select(self.response, saved_response or "",
                missing=lambda name: tr("rlogit.caption.missing_column", column=name))
        self.response.setAccessibleName(tr("rlogit.field.response"))
        data_form.addRow(_caption(tr("rlogit.field.response")), self.response)
        self.event = _combo("rlogitEvent", contents=14)
        self.event.setAccessibleName(tr("rlogit.field.event"))
        data_form.addRow(_caption(tr("rlogit.field.event")), self.event)
        self.event_note = _note(tr("rlogit.hint.event"))
        data_form.addRow(self.event_note)
        self.predictors = PredictorList(columns, saved_predictors)
        self.predictors.setAccessibleName(tr("rlogit.field.predictors"))
        self.predictors.list.setAccessibleName(tr("rlogit.field.predictors"))
        data_form.addRow(_caption(tr("rlogit.field.predictors")), self.predictors)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = _combo("rlogitLabels", contents=14)
        self.labels.addItem(tr("rlogit.caption.none_column"), "")
        for name in all_columns:
            self.labels.addItem(name, name)
        _select(self.labels, saved.get(engine.ROW_LABELS) or "",
                missing=lambda name: tr("rlogit.caption.missing_column", column=name))
        self.labels.setAccessibleName(tr("rlogit.field.labels"))
        data_form.addRow(_caption(tr("rlogit.field.labels")), self.labels)
        data_form.addRow(_note(tr("rlogit.hint.labels")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.EVENT] = (data_form, self.event)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.ROW_LABELS] = (data_form, self.labels)

        # ---- Model
        self.standardize = QCheckBox()
        self.standardize.setObjectName("rlogitStandardize")
        flag = saved.get(engine.STANDARDIZE, engine.DEFAULTS[engine.STANDARDIZE])
        self.standardize.setChecked(flag if isinstance(flag, bool) else engine.DEFAULTS[engine.STANDARDIZE])
        self.standardize.setAccessibleName(tr("rlogit.field.standardize"))
        model_form.addRow(_caption(tr("rlogit.field.standardize")), self.standardize)
        model_form.addRow(_note(tr("rlogit.hint.standardize")))
        self.choice = _combo("rlogitChoice", contents=16)
        for value in engine.CHOICES:
            self.choice.addItem(tr(f"rlogit.choice.{value}"), value)
        choice = saved.get(engine.CHOICE)
        _select(self.choice, choice if choice in engine.CHOICES else engine.DEFAULTS[engine.CHOICE])
        self.choice.setAccessibleName(tr("rlogit.field.choice"))
        model_form.addRow(_caption(tr("rlogit.field.choice")), self.choice)
        self.lambda_ = _line("rlogitLambda", shown_number(saved.get(engine.LAMBDA, engine.DEFAULTS[engine.LAMBDA])),
                             14)
        self.lambda_.setAccessibleName(tr("rlogit.field.lambda"))
        model_form.addRow(_caption(tr("rlogit.field.lambda")), self.lambda_)
        model_form.addRow(_note(tr("rlogit.hint.fixed")))
        values = saved.get(engine.LAMBDAS, engine.DEFAULTS[engine.LAMBDAS])
        values = values if isinstance(values, (list, tuple)) else engine.DEFAULTS[engine.LAMBDAS]
        self.lambdas = _line("rlogitLambdas", "; ".join(shown_number(value) for value in values), 30)
        self.lambdas.setAccessibleName(tr("rlogit.field.lambdas"))
        model_form.addRow(_caption(tr("rlogit.field.lambdas")), self.lambdas)
        model_form.addRow(_note(tr("rlogit.hint.lambdas")))
        self.folds = _spin("rlogitFolds", engine.MIN_FOLDS, engine.MAX_FOLDS,
                           _whole(saved.get(engine.FOLDS), engine.DEFAULTS[engine.FOLDS]))
        self.folds.setAccessibleName(tr("rlogit.field.folds"))
        model_form.addRow(_caption(tr("rlogit.field.folds")), self.folds)
        self.seed = _spin("rlogitSeed", 0, engine.MAX_SEED,
                          _whole(saved.get(engine.SEED), engine.DEFAULTS[engine.SEED]))
        self.seed.setAccessibleName(tr("rlogit.field.seed"))
        model_form.addRow(_caption(tr("rlogit.field.seed")), self.seed)
        model_form.addRow(_note(tr("rlogit.hint.folds")))
        self.choice_note = _note("")
        model_form.addRow(self.choice_note)
        self.linked = QCheckBox()
        self.linked.setObjectName("rlogitLinked")
        self.linked.setChecked(True)
        self.linked.setAccessibleName(tr("rlogit.field.linked"))
        model_form.addRow(_caption(tr("rlogit.field.linked")), self.linked)
        model_form.addRow(_note(tr("rlogit.hint.linked")))
        self.forms.update({engine.STANDARDIZE: (model_form, self.standardize), engine.CHOICE: (model_form, self.choice),
                           engine.LAMBDA: (model_form, self.lambda_), engine.LAMBDAS: (model_form, self.lambdas),
                           engine.FOLDS: (model_form, self.folds), engine.SEED: (model_form, self.seed),
                           engine.LINKED: (model_form, self.linked)})

        # ---- Predictions
        prediction_form.addRow(_note(tr("rlogit.hint.prediction")))
        self.sheet = _combo("rlogitSheet")
        self.sheet.addItem(tr("rlogit.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("rlogit.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("rlogit.field.sheet"))
        prediction_form.addRow(_caption(tr("rlogit.field.sheet")), self.sheet)
        self.mapping = Grid("rlogitMapping", [tr("rlogit.header.Predictor"), tr("rlogit.field.column")])
        self.mapping.setAccessibleName(tr("rlogit.field.columns"))
        prediction_form.addRow(self.mapping)
        self.sheet_labels = _combo("rlogitSheetLabels", contents=14)
        self.sheet_labels.setAccessibleName(tr("rlogit.field.sheet_labels"))
        self.sheet_labels_saved = saved.get(engine.SHEET_LABELS)
        prediction_form.addRow(_caption(tr("rlogit.field.sheet_labels")), self.sheet_labels)
        self.sheet_note = _note(tr("rlogit.hint.mapping" if self.sources else "rlogit.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("rlogit.hint.prediction_changed")))
        self.forms[engine.SHEET] = (prediction_form, self.sheet)
        self.forms[engine.COLUMNS] = (prediction_form, self.mapping)
        self.forms[engine.SHEET_LABELS] = (prediction_form, self.sheet_labels)

        for form in (data_form, model_form, prediction_form):
            _stretch(form)
        self._sync_outcomes(first=True)
        self._fill_mapping()
        self._fill_sheet_labels()
        self._sync_roles()
        self._sync_choice()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.event.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.EVENT))
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(self._labels_changed)
        self.standardize.toggled.connect(lambda _checked: dialog.clear_field_error(engine.STANDARDIZE))
        self.choice.currentIndexChanged.connect(self._choice_changed)
        self.lambda_.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDA))
        self.lambdas.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDAS))
        for spin, field in ((self.folds, engine.FOLDS), (self.seed, engine.SEED)):
            spin.valueChanged.connect(lambda _value, field=field: dialog.clear_field_error(field))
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
                filled &= engine._filled(self.data[name])
        excluded = engine._excluded_cells(self.data)
        for name in names:
            rows = [row for row in excluded.get(name, ()) if 0 <= row < len(filled)]
            filled[rows] = False
        return int(filled.sum())

    def _sync_roles(self):
        response, predictors = self.response.currentData() or "", self.predictors.values()
        none = tr("rlogit.hint.roles_none")
        lines = [tr("rlogit.hint.roles", response=response or none, predictors=", ".join(predictors) or none)]
        if response and predictors:
            rows = self._complete_rows([response, *predictors])
            lines.append(tr("rlogit.hint.roles_rows", rows=localized_count(f"{rows:,}")))
        self.roles.setText("\n".join(lines))

    def _sync_outcomes(self, first=False):
        """The classes of the response in the rows used; the chosen event stays chosen while it is one of them."""
        response = self.response.currentData() or ""
        outcomes = engine.proposed_outcomes(self.data, response, self.predictors.values()) if response else []
        keep = self.event_saved if first else self.event.currentData()
        if keep in (None, "") or (not first and keep not in outcomes):
            keep = engine.default_event(outcomes)
        if keep is not None and not isinstance(keep, str):
            keep = engine.label_of(keep)
        self.event.blockSignals(True)
        self.event.clear()
        for label in outcomes:
            self.event.addItem(label, label)
        _select(self.event, keep, missing=lambda label: tr("rlogit.caption.missing_level", level=label))
        self.event.blockSignals(False)
        if not response or not outcomes:
            self.event_note.setText(tr("rlogit.hint.event_empty"))
        elif len(outcomes) != 2:
            self.event_note.setText(tr("rlogit.hint.event_count", count=len(outcomes)))
        else:
            self.event_note.setText(tr("rlogit.hint.event"))

    def _response_changed(self, _index=None):
        self.dialog.clear_field_error(engine.RESPONSE)
        self.dialog.clear_field_error(engine.EVENT)
        self.dialog.clear_field_error(engine.PREDICTORS)
        response = self.response.currentData()
        if response and self.predictors.untick({response}):
            self.predictors.changed.emit()
            return
        self._sync_outcomes()
        self._sync_roles()

    def _predictors_changed(self):
        self.dialog.clear_field_error(engine.PREDICTORS)
        self.dialog.clear_field_error(engine.COLUMNS)
        response = self.response.currentData()
        if response and response in self.predictors.values():
            self.response.blockSignals(True)
            _select(self.response, "")
            self.response.blockSignals(False)
        self._sync_outcomes()
        self._sync_roles()
        self._fill_mapping()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.sheet_labels.currentData():
            self.sheet_labels.clear()
            self._fill_sheet_labels()

    # -- model -------------------------------------------------------------------------------------------------------
    def _sync_choice(self):
        cross = self.choice.currentData() == engine.CROSS_VALIDATION
        self.choice_note.setText(tr("rlogit.hint.cv" if cross else "rlogit.hint.fixed"))

    def _choice_changed(self, _index=None):
        for field in (engine.CHOICE, engine.LAMBDA, engine.LAMBDAS, engine.FOLDS, engine.SEED):
            self.dialog.clear_field_error(field)
        self._sync_choice()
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
            box = _combo(f"rlogitColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('rlogit.field.column')}")
            box.addItem(tr("rlogit.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing else is guessed
            _select(box, wanted if columns or wanted else "",
                    missing=lambda column: tr("rlogit.caption.missing_column", column=column))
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
        self.sheet_labels.addItem(tr("rlogit.caption.none_column"), "")
        for column in columns:
            self.sheet_labels.addItem(column, column)
        _select(self.sheet_labels, previous if self.sheet.currentData() else "",
                missing=lambda column: tr("rlogit.caption.missing_column", column=column))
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
        self.lambda_.setEnabled(not cross)
        for widget in (self.lambdas, self.folds, self.seed, self.linked):
            widget.setEnabled(cross)
        self.sheet.setEnabled(bool(self.sources) or bool(self.sheet.currentData()))
        mapped = bool(self.sheet.currentData())
        self.mapping.setEnabled(mapped)
        self.sheet_labels.setEnabled(mapped)

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        choice = self.choice.currentData()
        options = {engine.RESPONSE: self.response.currentData() or "", engine.PREDICTORS: self.predictors.values(),
                   engine.STANDARDIZE: self.standardize.isChecked(), engine.CHOICE: choice}
        event = self.event.currentData()
        if event not in (None, ""):
            options[engine.EVENT] = event
        if choice == engine.CROSS_VALIDATION:
            options[engine.LAMBDAS] = read_list(self.lambdas.text())
            options[engine.FOLDS] = int(self.folds.value())
            options[engine.SEED] = int(self.seed.value())
            if self.linked.isChecked():
                options[engine.LINKED] = True  # the graph is added once (when missing); the project drops it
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
        """The checks that need no fit: the recipe, the classes the dialog shows, the prediction sheet and columns."""
        engine.check_dialog_options(self.data, options)
        response = options.get(engine.RESPONSE)
        observed = engine.proposed_outcomes(self.data, response, options.get(engine.PREDICTORS) or [])
        if len(observed) == 1:
            raise FieldError(engine.RESPONSE, engine.message("one_outcome", name=response, value=observed[0]))
        if len(observed) > 2:
            raise FieldError(engine.RESPONSE, engine.message("outcomes_many", name=response, count=len(observed)))
        if len(observed) == 2 and options.get(engine.EVENT) not in observed:
            raise FieldError(engine.EVENT, engine.message("event_class", name=str(options.get(engine.EVENT)),
                                                          first=observed[0], second=observed[1]))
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
        if isinstance(widget, QLineEdit):
            widget.selectAll()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the binary ridge logistic regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return RidgeLogitEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["PredictorList", "RidgeLogitEditor", "attach", "message", "page_specs"]
