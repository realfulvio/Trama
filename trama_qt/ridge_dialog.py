"""Ridge regression in the Qt analysis dialog.

Two pages hold the recipe: Data (the response, the predictors as a ticked list in the order the results use, the row
labels) and Model (Standardize predictors, the choice of λ, the fixed λ or the list tried by cross-validation with its
folds and seed, the linked RMSE–λ graph). The wiring follows the PLS regression dialog.

The response is never also a predictor: choosing it unticks it from the list, ticking it clears the response. The
fields that do not apply stay visible, disabled, with their values kept. λ values are typed as text (decimal point or
comma, separated by semicolons or spaces) and stored as the doubles they read as, so no digit is lost; a value that does
not read as a number is passed on as text and the engine names it. The recipe keeps the canonical English field names
of ``analisi.ridge_regression``; only the captions are translated. Nothing here fits: the cheap checks of the engine run
before the dialog closes, the fit runs on the worker.
"""
import re

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QSpinBox

from analisi import ridge_regression as engine
from analisi.i18n import active_language, localized_count, tr
from analisi.multinomial_logit import is_text_column
from analisi.ridge_regression_labels import describe_error

from .canonical_dialog import SetList
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "ridge.tab.data"), ("options", "ridge.tab.model"))
_SEPARATORS = re.compile(r"[;\s]+")


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class PredictorList(SetList):
    """The ticked, ordered list of predictors with the captions of this analysis."""

    def __init__(self, columns, saved):
        super().__init__("ridgePredictors", columns, saved)
        self.up.setText(tr("ridge.order.up"))
        self.down.setText(tr("ridge.order.down"))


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


def shown_number(value):
    """A saved λ as text with every digit, with the decimal comma in Italian."""
    number = engine.penalty(value)
    if number is None:
        return str(value)
    text = engine.number_text(number)
    return text.replace(".", ",") if active_language() == "it" else text


def read_number(text):
    """The double a typed λ reads as, or the text itself when it is not a number (the engine says why)."""
    text = text.strip()
    number = engine.penalty(text)
    return number if number is not None else text


def read_list(text):
    return [read_number(item) for item in _SEPARATORS.split(text.strip()) if item]


def _line(name, text, width=22):
    edit = QLineEdit(text)
    edit.setObjectName(name)
    edit.setMinimumWidth(edit.fontMetrics().averageCharWidth() * width)
    return edit


class RidgeEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.saved = saved
        self.forms = {}
        data_form, model_form = pages["variables"], pages["options"]
        saved_response = saved.get(engine.RESPONSE) if isinstance(saved.get(engine.RESPONSE), str) else ""
        saved_predictors = [name for name in _saved_list(saved, engine.PREDICTORS) if name != saved_response]
        columns = _usable_columns(self.data, [*saved_predictors, saved_response])
        all_columns = [str(name) for name in self.data.columns]

        # ---- Data
        data_form.addRow(_note(tr("ridge.hint.data")))
        self.response = _combo("ridgeResponse", contents=14)
        self.response.addItem(tr("ridge.caption.choose"), "")
        for name in columns:
            self.response.addItem(name, name)
        _select(self.response, saved_response or "",
                missing=lambda name: tr("ridge.caption.missing_column", column=name))
        self.response.setAccessibleName(tr("ridge.field.response"))
        data_form.addRow(_caption(tr("ridge.field.response")), self.response)
        self.predictors = PredictorList(columns, saved_predictors)
        self.predictors.setAccessibleName(tr("ridge.field.predictors"))
        self.predictors.list.setAccessibleName(tr("ridge.field.predictors"))
        data_form.addRow(_caption(tr("ridge.field.predictors")), self.predictors)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = _combo("ridgeLabels", contents=14)
        self.labels.addItem(tr("ridge.caption.none_column"), "")
        for name in all_columns:
            self.labels.addItem(name, name)
        _select(self.labels, saved.get(engine.ROW_LABELS) or "",
                missing=lambda name: tr("ridge.caption.missing_column", column=name))
        self.labels.setAccessibleName(tr("ridge.field.labels"))
        data_form.addRow(_caption(tr("ridge.field.labels")), self.labels)
        data_form.addRow(_note(tr("ridge.hint.labels")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.ROW_LABELS] = (data_form, self.labels)

        # ---- Model
        self.standardize = QCheckBox()
        self.standardize.setObjectName("ridgeStandardize")
        flag = saved.get(engine.STANDARDIZE, engine.DEFAULTS[engine.STANDARDIZE])
        self.standardize.setChecked(flag if isinstance(flag, bool) else engine.DEFAULTS[engine.STANDARDIZE])
        self.standardize.setAccessibleName(tr("ridge.field.standardize"))
        model_form.addRow(_caption(tr("ridge.field.standardize")), self.standardize)
        model_form.addRow(_note(tr("ridge.hint.standardize")))
        self.choice = _combo("ridgeChoice", contents=16)
        for value in engine.CHOICES:
            self.choice.addItem(tr(f"ridge.choice.{value}"), value)
        choice = saved.get(engine.CHOICE)
        _select(self.choice, choice if choice in engine.CHOICES else engine.DEFAULTS[engine.CHOICE])
        self.choice.setAccessibleName(tr("ridge.field.choice"))
        model_form.addRow(_caption(tr("ridge.field.choice")), self.choice)
        self.lambda_ = _line("ridgeLambda", shown_number(saved.get(engine.LAMBDA, engine.DEFAULTS[engine.LAMBDA])), 14)
        self.lambda_.setAccessibleName(tr("ridge.field.lambda"))
        model_form.addRow(_caption(tr("ridge.field.lambda")), self.lambda_)
        model_form.addRow(_note(tr("ridge.hint.fixed")))
        values = saved.get(engine.LAMBDAS, engine.DEFAULTS[engine.LAMBDAS])
        values = values if isinstance(values, (list, tuple)) else engine.DEFAULTS[engine.LAMBDAS]
        self.lambdas = _line("ridgeLambdas", "; ".join(shown_number(value) for value in values), 30)
        self.lambdas.setAccessibleName(tr("ridge.field.lambdas"))
        model_form.addRow(_caption(tr("ridge.field.lambdas")), self.lambdas)
        model_form.addRow(_note(tr("ridge.hint.lambdas")))
        self.folds = _spin("ridgeFolds", engine.MIN_FOLDS, engine.MAX_FOLDS,
                           _whole(saved.get(engine.FOLDS), engine.DEFAULTS[engine.FOLDS]))
        self.folds.setAccessibleName(tr("ridge.field.folds"))
        model_form.addRow(_caption(tr("ridge.field.folds")), self.folds)
        self.seed = _spin("ridgeSeed", 0, engine.MAX_SEED, _whole(saved.get(engine.SEED), engine.DEFAULTS[engine.SEED]))
        self.seed.setAccessibleName(tr("ridge.field.seed"))
        model_form.addRow(_caption(tr("ridge.field.seed")), self.seed)
        model_form.addRow(_note(tr("ridge.hint.folds")))
        self.choice_note = _note("")
        model_form.addRow(self.choice_note)
        self.linked = QCheckBox()
        self.linked.setObjectName("ridgeLinked")
        self.linked.setChecked(True)
        self.linked.setAccessibleName(tr("ridge.field.linked"))
        model_form.addRow(_caption(tr("ridge.field.linked")), self.linked)
        model_form.addRow(_note(tr("ridge.hint.linked")))
        self.forms.update({engine.STANDARDIZE: (model_form, self.standardize), engine.CHOICE: (model_form, self.choice),
                           engine.LAMBDA: (model_form, self.lambda_), engine.LAMBDAS: (model_form, self.lambdas),
                           engine.FOLDS: (model_form, self.folds), engine.SEED: (model_form, self.seed),
                           engine.LINKED: (model_form, self.linked)})

        for form in (data_form, model_form):
            _stretch(form)
        self._sync_roles()
        self._sync_choice()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.ROW_LABELS))
        self.standardize.toggled.connect(lambda _checked: dialog.clear_field_error(engine.STANDARDIZE))
        self.choice.currentIndexChanged.connect(self._choice_changed)
        self.lambda_.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDA))
        self.lambdas.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDAS))
        for spin, field in ((self.folds, engine.FOLDS), (self.seed, engine.SEED)):
            spin.valueChanged.connect(lambda _value, field=field: dialog.clear_field_error(field))
        self._enable()

    # -- roles -------------------------------------------------------------------------------------------------------
    def _complete_rows(self, names):
        """Rows with every chosen cell filled and not excluded, counted without reading numbers (a cell that is not a
        finite number is counted here and listed by the analysis with its reason)."""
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
        none = tr("ridge.hint.roles_none")
        lines = [tr("ridge.hint.roles", response=response or none, predictors=", ".join(predictors) or none)]
        if response and predictors:
            rows = self._complete_rows([response, *predictors])
            lines.append(tr("ridge.hint.roles_rows", rows=localized_count(f"{rows:,}")))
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
        response = self.response.currentData()
        if response and response in self.predictors.values():
            self.response.blockSignals(True)
            _select(self.response, "")
            self.response.blockSignals(False)
        self._sync_roles()

    # -- model -------------------------------------------------------------------------------------------------------
    def _sync_choice(self):
        cross = self.choice.currentData() == engine.CROSS_VALIDATION
        self.choice_note.setText(tr("ridge.hint.cv" if cross else "ridge.hint.fixed"))

    def _choice_changed(self, _index=None):
        for field in (engine.CHOICE, engine.LAMBDA, engine.LAMBDAS, engine.FOLDS, engine.SEED):
            self.dialog.clear_field_error(field)
        self._sync_choice()
        self._enable()

    def _enable(self):
        cross = self.choice.currentData() == engine.CROSS_VALIDATION
        self.lambda_.setEnabled(not cross)
        for widget in (self.lambdas, self.folds, self.seed, self.linked):
            widget.setEnabled(cross)

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        choice = self.choice.currentData()
        options = {engine.RESPONSE: self.response.currentData() or "", engine.PREDICTORS: self.predictors.values(),
                   engine.STANDARDIZE: self.standardize.isChecked(), engine.CHOICE: choice}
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
        return options

    def check(self, options):
        """The checks that need no fit: the recipe."""
        engine.check_dialog_options(self.data, options)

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
        if isinstance(widget, SetList):
            widget.list.setFocus()
            return True
        widget.setFocus()
        if isinstance(widget, QLineEdit):
            widget.selectAll()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the ridge regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return RidgeEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["PredictorList", "RidgeEditor", "attach", "message", "page_specs", "read_list", "read_number"]
