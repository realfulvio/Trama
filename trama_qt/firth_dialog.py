"""Firth logistic regression in the Qt analysis dialog.

Four pages hold the recipe: Data (response, event class, predictors and which of them are categorical), Model
(reference levels, intercept only, intervals and tests, confidence level), Prediction (another worksheet of the
project and the column each predictor reads there) and Graph (the predictor on the X axis and the value the others
are held at).

The recipe keeps the canonical English field names of ``analisi.firth_logit``; only the captions are translated.
Nothing here fits a model: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
import numpy as np
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import firth_logit as engine
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.firth_logit_labels import describe_error
from analisi.i18n import tr

from . import multinomial_dialog as shared
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .strings import qt


class PredictorTable(shared.PredictorTable):
    """The predictor table of the multinomial dialog, with the captions and the name of this analysis."""

    def __init__(self, data, saved_predictors, saved_categorical):
        super().__init__(data, saved_predictors, saved_categorical)
        self.setObjectName("firthPredictors")
        self.setHorizontalHeaderLabels([tr("firth.field.predictors"), tr("firth.caption.categorical")])
        self.setAccessibleName(tr("firth.field.predictors"))
        for row, name in enumerate(self.columns):
            if self.forced[name]:
                self.item(row, 1).setToolTip(tr("firth.hint.type"))


class FirthEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        self.columns = [str(name) for name in self.data.columns]
        self.saved = saved
        self.base_saved = dict(saved.get(engine.BASE_LEVELS) or {}) if isinstance(
            saved.get(engine.BASE_LEVELS), dict) else {}
        self.mapping_saved = dict(saved.get(engine.PREDICT_COLUMNS) or {}) if isinstance(
            saved.get(engine.PREDICT_COLUMNS), dict) else {}
        self.fixed_saved = dict(saved.get(engine.GRAPH_VALUES) or {}) if isinstance(
            saved.get(engine.GRAPH_VALUES), dict) else {}
        self.event_saved = saved.get(engine.EVENT)
        self.forms = {}
        data_form, model_form = pages["variables"], pages["options"]
        prediction_form, graph_form = pages["prediction"], pages["graph"]

        # ---- Data
        data_form.addRow(_note(tr("firth.hint.data")))
        self.response = _combo("firthResponse")
        for name in self.columns:
            self.response.addItem(name, name)
        wanted = saved.get(engine.RESPONSE)
        _select(self.response, wanted if wanted else self._default_response(),
                missing=lambda name: tr("firth.caption.missing_column", column=name))
        self.response.setAccessibleName(tr("firth.field.response"))
        data_form.addRow(_caption(tr("firth.field.response")), self.response)
        self.event = _combo("firthEvent", contents=14)
        self.event.setAccessibleName(tr("firth.field.event"))
        data_form.addRow(_caption(tr("firth.field.event")), self.event)
        self.event_note = _note(tr("firth.hint.event"))
        data_form.addRow(self.event_note)
        saved_predictors = [str(name) for name in saved.get(engine.PREDICTORS) or ()
                            if isinstance(saved.get(engine.PREDICTORS), (list, tuple))]
        categorical = saved.get(engine.CATEGORICAL)
        self.predictors = PredictorTable(self.data, set(saved_predictors),
                                         {str(name) for name in categorical} if isinstance(categorical, (list, tuple))
                                         else None)
        data_form.addRow(self.predictors)
        data_form.addRow(_note(tr("firth.hint.type")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.EVENT] = (data_form, self.event)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.CATEGORICAL] = (data_form, self.predictors)

        # ---- Model
        self.levels = Grid("firthLevels", [tr("firth.header.Predictor"), tr("firth.header.Reference level")])
        self.levels.setAccessibleName(tr("firth.field.base_levels"))
        model_form.addRow(_caption(tr("firth.field.base_levels")), self.levels)
        self.levels_note = _note(tr("firth.hint.base_levels"))
        model_form.addRow(self.levels_note)
        self.intercept = QCheckBox()
        self.intercept.setObjectName("firthIntercept")
        self.intercept.setChecked(bool(saved.get(engine.INTERCEPT_ONLY, False)))
        self.intercept.setAccessibleName(tr("firth.field.intercept_only"))
        model_form.addRow(_caption(tr("firth.field.intercept_only")), self.intercept)
        model_form.addRow(_note(tr("firth.hint.intercept_only")))
        self.inference = _combo("firthInference")
        for choice in engine.INFERENCE_CHOICES:
            self.inference.addItem(tr(f"firth.choice.{choice}"), choice)
        _select(self.inference, saved.get(engine.INFERENCE, engine.PROFILE))
        self.inference.setAccessibleName(tr("firth.field.inference"))
        model_form.addRow(_caption(tr("firth.field.inference")), self.inference)
        model_form.addRow(_note(tr("firth.hint.inference")))
        level = saved.get(engine.LEVEL, engine.DEFAULT_LEVEL)
        self.level = QLineEdit(str(level))
        self.level.setObjectName("firthLevel")
        self.level.setAccessibleName(tr("firth.field.level"))
        model_form.addRow(_caption(tr("firth.field.level")), self.level)
        self.forms.update({engine.BASE_LEVELS: (model_form, self.levels),
                           engine.INTERCEPT_ONLY: (model_form, self.intercept),
                           engine.INFERENCE: (model_form, self.inference), engine.LEVEL: (model_form, self.level)})

        # ---- Prediction
        prediction_form.addRow(_note(tr("firth.hint.prediction")))
        self.sheet = _combo("firthSheet")
        self.sheet.addItem(tr("firth.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.PREDICT_SHEET) or "",
                missing=lambda title: tr("firth.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("firth.field.sheet"))
        prediction_form.addRow(_caption(tr("firth.field.sheet")), self.sheet)
        self.mapping = Grid("firthMapping", [tr("firth.header.Predictor"), tr("firth.header.Type"),
                                             tr("firth.field.column")])
        self.mapping.setAccessibleName(tr("firth.field.columns"))
        prediction_form.addRow(self.mapping)
        self.sheet_note = _note(tr("firth.hint.mapping" if self.sources else "firth.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("firth.hint.prediction_changed")))
        self.forms[engine.PREDICT_SHEET] = (prediction_form, self.sheet)
        self.forms[engine.PREDICT_COLUMNS] = (prediction_form, self.mapping)

        # ---- Graph
        self.graph = QCheckBox()
        self.graph.setObjectName("firthGraph")
        self.graph.setChecked(bool(saved.get(engine.GRAPH, False)))
        self.graph.setAccessibleName(tr("firth.field.show_graph"))
        graph_form.addRow(_caption(tr("firth.field.show_graph")), self.graph)
        self.graph_note = _note(tr("firth.hint.graph"))
        graph_form.addRow(self.graph_note)
        self.graph_predictor = _combo("firthGraphPredictor")
        self.graph_predictor.setAccessibleName(tr("firth.field.graph_predictor"))
        graph_form.addRow(_caption(tr("firth.field.graph_predictor")), self.graph_predictor)
        self.fixed = Grid("firthFixed", [tr("firth.header.Predictor"), tr("firth.caption.value")])
        self.fixed.setAccessibleName(tr("firth.field.graph_values"))
        graph_form.addRow(_caption(tr("firth.field.graph_values")), self.fixed)
        self.forms[engine.GRAPH] = (graph_form, self.graph)
        self.forms[engine.GRAPH_PREDICTOR] = (graph_form, self.graph_predictor)
        self.forms[engine.GRAPH_VALUES] = (graph_form, self.fixed)

        for form in (data_form, model_form, prediction_form, graph_form):
            _stretch(form)
        self.defaults = {}
        self.level_choices = {}
        self.predictors.set_response(self.response.currentData())
        self._sync_outcomes(first=True)
        self._sync_dependents()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.event.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.EVENT))
        self.predictors.changed.connect(self._predictors_changed)
        self.levels.changed.connect(self._clear_levels_error)
        self.intercept.toggled.connect(self._intercept_changed)
        self.inference.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.INFERENCE))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.graph.toggled.connect(self._graph_changed)
        self.graph_predictor.currentIndexChanged.connect(self._graph_predictor_changed)
        self.level.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LEVEL))
        self._enable()

    # -- defaults ----------------------------------------------------------------------------------------------
    def _default_response(self):
        """A first analysis proposes a 0/1 column, else the first column with exactly two distinct values, else the
        first column."""
        two = [name for name in self.columns if self.data[name].dropna().nunique() == 2]
        for name in two:
            values = self.data[name].dropna()
            if not engine.is_text_column(self.data, name) and set(values.astype(float).unique()) == {0.0, 1.0}:
                return name
        return two[0] if two else (self.columns[0] if self.columns else "")

    # -- state shared by the pages ---------------------------------------------------------------------------------
    def _response(self):
        return self.response.currentData() or ""

    def _chosen(self):
        return self.predictors.chosen()

    def _categorical(self):
        return self.predictors.categorical()

    def _coded(self):
        categorical = self._categorical()
        return [name for name in self._chosen() if name in categorical or engine.is_text_column(self.data, name)]

    def _sync_outcomes(self, first=False):
        """The outcomes of the response in the used rows; the chosen event stays chosen while it is an outcome."""
        response = self._response()
        outcomes = engine.proposed_outcomes(self.data, response, self._chosen()) if response else []
        keep = self.event_saved if first else self.event.currentData()
        if keep in (None, "") or (not first and keep not in outcomes):
            keep = engine.default_event(outcomes)
        if keep is not None and not isinstance(keep, str):
            keep = engine.label_of(keep)
        self.event.blockSignals(True)
        self.event.clear()
        for label in outcomes:
            self.event.addItem(label, label)
        _select(self.event, keep, missing=lambda label: tr("firth.caption.missing_level", level=label))
        self.event.blockSignals(False)
        if not response or not outcomes:
            self.event_note.setText(tr("firth.hint.event_empty"))
        elif len(outcomes) != 2:
            self.event_note.setText(tr("firth.hint.event_count", count=len(outcomes)))
        else:
            self.event_note.setText(tr("firth.hint.event"))

    def _sync_dependents(self):
        """Everything that depends on the chosen predictors: reference levels, column mapping, graph."""
        chosen, coded = self._chosen(), self._coded()
        response = self._response()
        self.level_choices = {name: engine.proposed_levels(self.data, response, chosen, name)
                              for name in coded} if response else {}
        self._keep_levels()
        self._fill_levels(coded)
        self._fill_mapping(chosen, coded)
        self._fill_graph(response, chosen, coded)

    # -- reference levels ----------------------------------------------------------------------------------------
    def _keep_levels(self):
        for row in range(self.levels.rowCount()):
            name = self.levels.item(row, 0).text() if self.levels.item(row, 0) else None
            box = self.levels.cellWidget(row, 1)
            if name and box is not None and box.currentData() not in (None, ""):
                self.base_saved[name] = box.currentData()

    def _fill_levels(self, coded):
        self.levels.blockSignals(True)
        self.levels.setRowCount(len(coded))
        for row, name in enumerate(coded):
            self.levels.text(row, 0, name)
            box = _combo(f"firthLevel{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('firth.header.Reference level')}")
            for level in self.level_choices.get(name, ()):
                box.addItem(level, level)
            _select(box, self.base_saved.get(name),
                    missing=lambda level: tr("firth.caption.missing_level", level=level))
            box.currentIndexChanged.connect(lambda _index, field=name, widget=box: self._level_picked(field, widget))
            self.levels.put(row, 1, box)
        self.levels.blockSignals(False)
        self.levels.fit_rows(5)
        self.levels.setVisible(bool(coded))
        self.levels_note.setText(tr("firth.hint.base_levels" if coded else "firth.hint.levels_none"))

    def _level_picked(self, name, box):
        self.base_saved[name] = box.currentData()
        self._clear_levels_error()
        self._fill_graph(self._response(), self._chosen(), self._coded())

    def _clear_levels_error(self):
        self.dialog.clear_field_error(engine.BASE_LEVELS)

    # -- prediction mapping ----------------------------------------------------------------------------------------
    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _keep_mapping(self):
        for row in range(self.mapping.rowCount()):
            name = self.mapping.item(row, 0).text() if self.mapping.item(row, 0) else None
            box = self.mapping.cellWidget(row, 2)
            if name and box is not None:
                self.mapping_saved[name] = box.currentData()

    def _fill_mapping(self, chosen, coded):
        self._keep_mapping()
        columns = self._sheet_columns()
        self.mapping.blockSignals(True)
        self.mapping.setRowCount(len(chosen))
        for row, name in enumerate(chosen):
            self.mapping.text(row, 0, name)
            self.mapping.text(row, 1, tr("firth.type.categorical" if name in coded else "firth.type.continuous"))
            box = _combo(f"firthColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('firth.field.column')}")
            box.addItem(tr("firth.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing is guessed beyond that
            _select(box, wanted, missing=lambda column: tr("firth.caption.missing_column", column=column))
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.PREDICT_COLUMNS))
            self.mapping.put(row, 2, box)
        self.mapping.blockSignals(False)
        self.mapping.fit_rows(6)

    def _sheet_changed(self, _index=None):
        self.dialog.clear_field_error(engine.PREDICT_SHEET)
        self._keep_mapping()
        self._fill_mapping(self._chosen(), self._coded())
        self._enable()

    # -- graph ---------------------------------------------------------------------------------------------------
    def _fill_graph(self, response, chosen, coded):
        continuous = [name for name in chosen if name not in coded]
        previous = self.graph_predictor.currentData() or self.saved.get(engine.GRAPH_PREDICTOR)
        self.graph_predictor.blockSignals(True)
        self.graph_predictor.clear()
        for name in continuous:
            self.graph_predictor.addItem(name, name)
        _select(self.graph_predictor, previous if previous in continuous else None)
        self.graph_predictor.blockSignals(False)
        self._fill_fixed(response, chosen, coded)

    def _keep_fixed(self):
        for row in range(self.fixed.rowCount()):
            name = self.fixed.item(row, 0).text() if self.fixed.item(row, 0) else None
            widget = self.fixed.cellWidget(row, 1)
            if not name or widget is None:
                continue
            if isinstance(widget, QLineEdit):
                if widget.text().strip():
                    self.fixed_saved[name] = widget.text().strip()
                else:
                    self.fixed_saved.pop(name, None)
            elif widget.currentData() not in (None, ""):
                self.fixed_saved[name] = widget.currentData()
            else:
                self.fixed_saved.pop(name, None)

    def _fill_fixed(self, response, chosen, coded):
        self._keep_fixed()
        target = self.graph_predictor.currentData()
        others = [name for name in chosen if name != target]
        base = {name: self.base_saved[name] for name in coded if self.base_saved.get(name)}
        self.defaults = engine.graph_defaults(self.data, response, chosen, coded, base,
                                              level_choices=self.level_choices) if (response and others) else {}
        self.fixed.blockSignals(True)
        self.fixed.setRowCount(len(others))
        for row, name in enumerate(others):
            self.fixed.text(row, 0, name)
            default = self.defaults.get(name)
            if name in coded:
                box = _combo(f"firthFixed{row + 1}", contents=14)
                box.addItem(tr("firth.caption.reference_level", level=default) if default is not None else "", "")
                for level in self.level_choices.get(name, ()):
                    box.addItem(level, level)
                _select(box, self.fixed_saved.get(name),
                        missing=lambda level: tr("firth.caption.missing_level", level=level))
                box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.GRAPH_VALUES))
                widget = box
            else:
                widget = QLineEdit()
                widget.setObjectName(f"firthFixed{row + 1}")
                saved = self.fixed_saved.get(name)
                widget.setText("" if saved in (None, "") else str(saved))
                widget.setPlaceholderText(tr("firth.caption.mean", value=engine.label_of(default))
                                          if default is not None else "")
                widget.textChanged.connect(lambda _text: self.dialog.clear_field_error(engine.GRAPH_VALUES))
            widget.setAccessibleName(f"{name} · {tr('firth.caption.value')}")
            self.fixed.put(row, 1, widget)
        self.fixed.blockSignals(False)
        self.fixed.fit_rows(5)

    def _graph_predictor_changed(self, _index=None):
        self.dialog.clear_field_error(engine.GRAPH_PREDICTOR)
        self._fill_fixed(self._response(), self._chosen(), self._coded())

    # -- reactions -----------------------------------------------------------------------------------------------
    def _response_changed(self, _index=None):
        self.dialog.clear_field_error(engine.RESPONSE)
        self.dialog.clear_field_error(engine.EVENT)
        self.predictors.set_response(self._response())
        self._sync_outcomes()
        self._sync_dependents()

    def _predictors_changed(self):
        self.dialog.clear_field_error(engine.PREDICTORS)
        self.dialog.clear_field_error(engine.CATEGORICAL)
        self._sync_outcomes()
        self._sync_dependents()

    def _intercept_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.INTERCEPT_ONLY)
        self._enable()

    def _graph_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.GRAPH)
        self._enable()

    def _enable(self):
        """The intercept-only model has nothing to apply to another sheet and nothing to draw."""
        model = not self.intercept.isChecked()
        have_sheet = bool(self.sources) and model
        self.sheet.setEnabled(have_sheet)
        self.mapping.setEnabled(have_sheet and bool(self.sheet.currentData()))
        has_continuous = self.graph_predictor.count() > 0
        self.graph.setEnabled(model and has_continuous)
        for widget in (self.graph_predictor, self.fixed):
            widget.setEnabled(model and has_continuous and self.graph.isChecked())
        text = ("firth.hint.graph" if has_continuous else "firth.hint.graph_none") if model \
            else "firth.hint.graph_intercept"
        self.graph_note.setText(tr(text))

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        chosen, coded = self._chosen(), self._coded()
        intercept_only = self.intercept.isChecked()
        number = self.level.text().strip()
        try:
            level = float(decimal_comma(number))
        except ValueError:
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("firth.field.level"))) from None
        if not np.isfinite(level):
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("firth.field.level")))
        options = {engine.RESPONSE: self._response(), engine.PREDICTORS: chosen,
                   engine.CATEGORICAL: self._categorical(), engine.INTERCEPT_ONLY: intercept_only,
                   engine.INFERENCE: self.inference.currentData() or engine.PROFILE, engine.LEVEL: level}
        event = self.event.currentData()
        if event not in (None, ""):
            options[engine.EVENT] = event
        base = {}
        for row in range(self.levels.rowCount()):
            name = self.levels.item(row, 0).text()
            value = self.levels.cellWidget(row, 1).currentData()
            if name in coded and value not in (None, ""):
                base[name] = value
        if base:
            options[engine.BASE_LEVELS] = base
        sheet = self.sheet.currentData()
        if sheet and not intercept_only:
            options[engine.PREDICT_SHEET] = sheet
            options[engine.PREDICT_COLUMNS] = {
                self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 2).currentData() or ""
                for row in range(self.mapping.rowCount())}
        options[engine.GRAPH] = bool(self.graph.isChecked() and self.graph.isEnabled() and not intercept_only)
        if options[engine.GRAPH]:
            options[engine.GRAPH_PREDICTOR] = self.graph_predictor.currentData()
            fixed = self._typed_fixed()
            if fixed:
                options[engine.GRAPH_VALUES] = fixed
        return options

    def _typed_fixed(self):
        """Only the values the user chose: an empty field keeps the default, which the result shows."""
        fixed = {}
        for row in range(self.fixed.rowCount()):
            name = self.fixed.item(row, 0).text()
            widget = self.fixed.cellWidget(row, 1)
            if isinstance(widget, QLineEdit):
                text = widget.text().strip()
                if not text:
                    continue
                try:
                    value = float(decimal_comma(text))
                except ValueError:
                    raise FieldError(engine.GRAPH_VALUES,
                                     engine.mnl.message("graph_value_number", name=name)) from None
                if not np.isfinite(value):
                    raise FieldError(engine.GRAPH_VALUES, engine.mnl.message("graph_value_number", name=name))
                fixed[name] = value
            elif widget.currentData() not in (None, ""):
                fixed[name] = widget.currentData()
        return fixed

    def check(self, options):
        """The checks that need no fit: the recipe, the outcomes the dialog shows, the prediction sheet and columns."""
        engine.check_dialog_options(self.data, options)
        outcomes = [self.event.itemData(index) for index in range(self.event.count())]
        response = options.get(engine.RESPONSE)
        observed = engine.proposed_outcomes(self.data, response, options.get(engine.PREDICTORS) or [])
        if len(observed) == 1:
            raise FieldError(engine.RESPONSE, engine.message("one_outcome", name=response, value=observed[0]))
        if len(observed) > 2:
            raise FieldError(engine.RESPONSE, engine.message("outcomes_many", name=response, count=len(observed)))
        if observed and options.get(engine.EVENT) not in observed:
            raise FieldError(engine.EVENT, engine.message("event_class", name=str(options.get(engine.EVENT)),
                                                          names=engine.mnl._names(observed or outcomes)))
        sheet = options.get(engine.PREDICT_SHEET)
        if sheet:
            if sheet not in self.sources:
                raise FieldError(engine.PREDICT_SHEET, engine.message("predict_missing", name=sheet))
            available = {str(name) for name in self.sources[sheet]}
            for name, column in options[engine.PREDICT_COLUMNS].items():
                if column and column not in available:
                    raise FieldError(engine.PREDICT_COLUMNS,
                                     engine.message("predict_column", name=name, column=column, sheet=sheet))

    # -- errors ----------------------------------------------------------------------------------------------------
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
        if isinstance(widget, Grid):
            column = {engine.PREDICT_COLUMNS: 2, engine.BASE_LEVELS: 1, engine.GRAPH_VALUES: 1}.get(field)
            if column is not None:
                inner = [widget.cellWidget(row, column) for row in range(widget.rowCount())]
                inner = [box for box in inner if box is not None]
                if field == engine.PREDICT_COLUMNS:
                    inner = [box for box in inner if not box.currentData()] or inner
                if inner:
                    inner[0].setFocus()
                    return True
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows Firth logistic regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return FirthEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["FirthEditor", "attach", "message"]
