"""Quantile regression in the Qt analysis dialog.

Five pages hold the recipe: Data (response, predictors and which of them are categorical, row labels), Model
(quantiles, reference levels, intercept only), Intervals (bootstrap, replicates, seed, confidence level), Prediction
(another worksheet of the project, the column each predictor reads there and its row labels) and Graph (the predictor
on the X axis, the value the others are held at, the band between quantiles).

The recipe keeps the canonical English field names of ``analisi.quantile_regression``; only the captions are
translated. Nothing here fits a model: the cheap checks of the engine run before the dialog closes, the fit runs on the
worker.
"""
import re

import numpy as np
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QPushButton, QWidget

from analisi import quantile_regression as engine
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.i18n import active_language, localized_count, tr
from analisi.quantile_regression_labels import describe_error

from . import multinomial_dialog as shared
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .strings import qt


class PredictorTable(shared.PredictorTable):
    """The predictor table of the multinomial dialog, with the captions and the name of this analysis."""

    def __init__(self, data, saved_predictors, saved_categorical):
        super().__init__(data, saved_predictors, saved_categorical)
        self.setObjectName("qrPredictors")
        self.setHorizontalHeaderLabels([tr("qr.field.predictors"), tr("qr.caption.categorical")])
        self.setAccessibleName(tr("qr.field.predictors"))
        for row, name in enumerate(self.columns):
            if self.forced[name]:
                self.item(row, 1).setToolTip(tr("qr.hint.type"))


def quantiles_text(values):
    """The quantiles as the field shows them: ascending, separated by semicolons, decimal comma in Italian."""
    return "; ".join(engine.tau_text(value) for value in sorted(values))


def parse_quantiles(text):
    """The numbers typed in the field, in the order typed. Semicolons separate the values; in English a comma does
    too when there is no semicolon. Raises FieldError on Quantiles."""
    text = text.strip()
    if not text:
        return []
    separator = ";" if ";" in text or active_language() != "en" else ","
    values = []
    for part in text.split(separator):
        part = part.strip()
        if not part:
            continue
        try:
            number = float(decimal_comma(part)) if re.fullmatch(r"[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?",
                                                                part) else None
        except ValueError:
            number = None
        if number is None or not np.isfinite(number):
            raise FieldError(engine.QUANTILES, engine.message("quantiles_list"))
        values.append(number)
    return values


class QuantileEditor:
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
        self.forms = {}
        data_form, model_form, boot_form = pages["variables"], pages["options"], pages["bootstrap"]
        prediction_form, graph_form = pages["prediction"], pages["graph"]

        # ---- Data
        data_form.addRow(_note(tr("qr.hint.data")))
        self.response = _combo("qrResponse")
        for name in self.columns:
            self.response.addItem(name, name)
        wanted = saved.get(engine.RESPONSE)
        _select(self.response, wanted if wanted else self._default_response(),
                missing=lambda name: tr("qr.caption.missing_column", column=name))
        self.response.setAccessibleName(tr("qr.field.response"))
        data_form.addRow(_caption(tr("qr.field.response")), self.response)
        saved_predictors = [str(name) for name in saved.get(engine.PREDICTORS) or ()
                            if isinstance(saved.get(engine.PREDICTORS), (list, tuple))]
        categorical = saved.get(engine.CATEGORICAL)
        self.predictors = PredictorTable(self.data, set(saved_predictors),
                                         {str(name) for name in categorical} if isinstance(categorical, (list, tuple))
                                         else None)
        data_form.addRow(self.predictors)
        data_form.addRow(_note(tr("qr.hint.type")))
        self.labels = _combo("qrLabels", contents=14)
        self.labels.addItem(tr("qr.caption.none_column"), "")
        for name in self.columns:
            self.labels.addItem(name, name)
        _select(self.labels, saved.get(engine.ROW_LABELS) or "",
                missing=lambda name: tr("qr.caption.missing_column", column=name))
        self.labels.setAccessibleName(tr("qr.field.labels"))
        data_form.addRow(_caption(tr("qr.field.labels")), self.labels)
        data_form.addRow(_note(tr("qr.hint.labels")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.CATEGORICAL] = (data_form, self.predictors)
        self.forms[engine.ROW_LABELS] = (data_form, self.labels)

        # ---- Model
        given = saved.get(engine.QUANTILES)
        values = [float(value) for value in given if engine.mnl._finite_real(value) is not None] \
            if isinstance(given, (list, tuple)) else list(engine.DEFAULT_QUANTILES)
        self.quantiles = QLineEdit(quantiles_text(values))
        self.quantiles.setObjectName("qrQuantiles")
        self.quantiles.setAccessibleName(tr("qr.field.quantiles"))
        model_form.addRow(_caption(tr("qr.field.quantiles")), self.quantiles)
        quick = QWidget()
        row = QHBoxLayout(quick)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.quick = {}
        for value in engine.QUICK_QUANTILES:
            button = QPushButton(engine.tau_text(value))
            button.setObjectName(f"qrQuick{int(round(value * 100)):02d}")
            button.setCheckable(True)
            button.setAutoDefault(False)  # Enter in a field runs the analysis, never toggles a quantile
            button.setAccessibleName(f"{tr('qr.caption.quick')} {engine.tau_text(value)}")
            button.clicked.connect(lambda _checked=False, value=value: self._toggle_quantile(value))
            row.addWidget(button)
            self.quick[value] = button
        row.addStretch(1)
        # Caption and buttons on rows of their own: the five buttons take the full width of a compact dialog.
        model_form.addRow(_caption(tr("qr.caption.quick")))
        model_form.addRow(quick)
        self.chosen_note = _note("")
        model_form.addRow(self.chosen_note)
        model_form.addRow(_note(tr("qr.hint.quantiles", example=quantiles_text((0.25, 0.5, 0.75)))))
        self.levels = Grid("qrLevels", [tr("qr.header.Predictor"), tr("qr.header.Reference level")])
        self.levels.setAccessibleName(tr("qr.field.base_levels"))
        model_form.addRow(_caption(tr("qr.field.base_levels")), self.levels)
        self.levels_note = _note(tr("qr.hint.base_levels"))
        model_form.addRow(self.levels_note)
        self.intercept = QCheckBox()
        self.intercept.setObjectName("qrIntercept")
        self.intercept.setChecked(bool(saved.get(engine.INTERCEPT_ONLY, False)))
        self.intercept.setAccessibleName(tr("qr.field.intercept_only"))
        model_form.addRow(_caption(tr("qr.field.intercept_only")), self.intercept)
        model_form.addRow(_note(tr("qr.hint.intercept_only")))
        self.forms.update({engine.QUANTILES: (model_form, self.quantiles),
                           engine.BASE_LEVELS: (model_form, self.levels),
                           engine.INTERCEPT_ONLY: (model_form, self.intercept)})

        # ---- Intervals
        boot_form.addRow(_note(tr("qr.hint.bootstrap")))
        self.bootstrap = QCheckBox()
        self.bootstrap.setObjectName("qrBootstrap")
        self.bootstrap.setChecked(bool(saved.get(engine.BOOTSTRAP, False)))
        self.bootstrap.setAccessibleName(tr("qr.field.bootstrap"))
        boot_form.addRow(_caption(tr("qr.field.bootstrap")), self.bootstrap)
        self.replicates = QLineEdit(str(saved.get(engine.REPLICATES, engine.DEFAULT_REPLICATES)))
        self.replicates.setObjectName("qrReplicates")
        self.replicates.setAccessibleName(tr("qr.field.replicates"))
        boot_form.addRow(_caption(tr("qr.field.replicates")), self.replicates)
        boot_form.addRow(_note(tr("qr.hint.replicates", low=engine.MIN_REPLICATES,
                                  high=localized_count(f"{engine.MAX_REPLICATES:,}"),
                                  limit=localized_count(f"{engine.BOOTSTRAP_BUDGET:,}"))))
        self.seed = QLineEdit(str(saved.get(engine.SEED, engine.DEFAULT_SEED)))
        self.seed.setObjectName("qrSeed")
        self.seed.setAccessibleName(tr("qr.field.seed"))
        boot_form.addRow(_caption(tr("qr.field.seed")), self.seed)
        boot_form.addRow(_note(tr("qr.hint.seed")))
        level = saved.get(engine.LEVEL, engine.DEFAULT_LEVEL)
        self.level = QLineEdit(engine.label_of(level) if engine.mnl._finite_real(level) is not None else str(level))
        self.level.setObjectName("qrLevel")
        self.level.setAccessibleName(tr("qr.field.level"))
        boot_form.addRow(_caption(tr("qr.field.level")), self.level)
        self.forms.update({engine.BOOTSTRAP: (boot_form, self.bootstrap),
                           engine.REPLICATES: (boot_form, self.replicates), engine.SEED: (boot_form, self.seed),
                           engine.LEVEL: (boot_form, self.level)})

        # ---- Prediction
        prediction_form.addRow(_note(tr("qr.hint.prediction")))
        self.sheet = _combo("qrSheet")
        self.sheet.addItem(tr("qr.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.PREDICT_SHEET) or "",
                missing=lambda title: tr("qr.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("qr.field.sheet"))
        prediction_form.addRow(_caption(tr("qr.field.sheet")), self.sheet)
        self.mapping = Grid("qrMapping", [tr("qr.header.Predictor"), tr("qr.header.Type"), tr("qr.field.column")])
        self.mapping.setAccessibleName(tr("qr.field.columns"))
        prediction_form.addRow(self.mapping)
        self.predict_labels = _combo("qrPredictLabels", contents=14)
        self.predict_labels.setAccessibleName(tr("qr.field.predict_labels"))
        self.predict_labels_saved = saved.get(engine.PREDICT_LABELS)
        prediction_form.addRow(_caption(tr("qr.field.predict_labels")), self.predict_labels)
        self.sheet_note = _note(tr("qr.hint.mapping" if self.sources else "qr.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("qr.hint.prediction_changed")))
        self.forms[engine.PREDICT_SHEET] = (prediction_form, self.sheet)
        self.forms[engine.PREDICT_COLUMNS] = (prediction_form, self.mapping)
        self.forms[engine.PREDICT_LABELS] = (prediction_form, self.predict_labels)

        # ---- Graph
        self.graph = QCheckBox()
        self.graph.setObjectName("qrGraph")
        self.graph.setChecked(bool(saved.get(engine.GRAPH, False)))
        self.graph.setAccessibleName(tr("qr.field.show_graph"))
        graph_form.addRow(_caption(tr("qr.field.show_graph")), self.graph)
        self.graph_note = _note(tr("qr.hint.graph"))
        graph_form.addRow(self.graph_note)
        self.graph_predictor = _combo("qrGraphPredictor")
        self.graph_predictor.setAccessibleName(tr("qr.field.graph_predictor"))
        graph_form.addRow(_caption(tr("qr.field.graph_predictor")), self.graph_predictor)
        self.fixed = Grid("qrFixed", [tr("qr.header.Predictor"), tr("qr.caption.value")])
        self.fixed.setAccessibleName(tr("qr.field.graph_values"))
        graph_form.addRow(_caption(tr("qr.field.graph_values")), self.fixed)
        self.band = QCheckBox()
        self.band.setObjectName("qrBand")
        self.band.setChecked(bool(saved.get(engine.GRAPH_BAND, False)))
        self.band.setAccessibleName(tr("qr.field.band"))
        graph_form.addRow(_caption(tr("qr.field.band")), self.band)
        graph_form.addRow(_note(tr("qr.hint.band")))
        self.forms[engine.GRAPH] = (graph_form, self.graph)
        self.forms[engine.GRAPH_PREDICTOR] = (graph_form, self.graph_predictor)
        self.forms[engine.GRAPH_VALUES] = (graph_form, self.fixed)
        self.forms[engine.GRAPH_BAND] = (graph_form, self.band)

        for form in (data_form, model_form, boot_form, prediction_form, graph_form):
            _stretch(form)
        self.defaults = {}
        self.level_choices = {}
        self.predictors.set_response(self.response.currentData())
        self._sync_dependents()
        self._fill_predict_labels()
        self._sync_quantiles()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(self._labels_changed)
        self.levels.changed.connect(self._clear_levels_error)
        self.intercept.toggled.connect(self._intercept_changed)
        self.quantiles.textChanged.connect(self._quantiles_changed)
        self.bootstrap.toggled.connect(self._bootstrap_changed)
        self.replicates.textChanged.connect(lambda _text: dialog.clear_field_error(engine.REPLICATES))
        self.seed.textChanged.connect(lambda _text: dialog.clear_field_error(engine.SEED))
        self.level.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LEVEL))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.predict_labels.currentIndexChanged.connect(
            lambda _index: dialog.clear_field_error(engine.PREDICT_LABELS))
        self.graph.toggled.connect(self._graph_changed)
        self.band.toggled.connect(lambda _checked: dialog.clear_field_error(engine.GRAPH_BAND))
        self.graph_predictor.currentIndexChanged.connect(self._graph_predictor_changed)
        self._enable()

    # -- defaults ----------------------------------------------------------------------------------------------
    def _default_response(self):
        """A first analysis proposes the last numeric column, else the first column."""
        numeric = [name for name in self.columns if not engine.is_text_column(self.data, name)]
        return numeric[-1] if numeric else (self.columns[0] if self.columns else "")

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

    # -- quantiles -------------------------------------------------------------------------------------------------
    def _typed(self):
        try:
            return parse_quantiles(self.quantiles.text())
        except FieldError:
            return None

    def _sync_quantiles(self):
        values = self._typed()
        for value, button in self.quick.items():
            button.blockSignals(True)
            button.setChecked(values is not None and value in values)
            button.blockSignals(False)
        if values:
            self.chosen_note.setText(tr("qr.caption.chosen", values=quantiles_text(set(values))))
        else:
            self.chosen_note.setText("")

    def _toggle_quantile(self, value):
        values = self._typed()
        if values is None:
            values = []
        values = [item for item in values if item != value] if value in values else [*values, value]
        self.quantiles.setText(quantiles_text(values))

    def _quantiles_changed(self, _text=None):
        self.dialog.clear_field_error(engine.QUANTILES)
        self.dialog.clear_field_error(engine.GRAPH_BAND)
        self._sync_quantiles()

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
            box = _combo(f"qrLevel{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('qr.header.Reference level')}")
            for level in self.level_choices.get(name, ()):
                box.addItem(level, level)
            _select(box, self.base_saved.get(name),
                    missing=lambda level: tr("qr.caption.missing_level", level=level))
            box.currentIndexChanged.connect(lambda _index, field=name, widget=box: self._level_picked(field, widget))
            self.levels.put(row, 1, box)
        self.levels.blockSignals(False)
        self.levels.fit_rows(5)
        self.levels.setVisible(bool(coded))
        self.levels_note.setText(tr("qr.hint.base_levels" if coded else "qr.hint.levels_none"))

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
            self.mapping.text(row, 1, tr("qr.type.categorical" if name in coded else "qr.type.continuous"))
            box = _combo(f"qrColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('qr.field.column')}")
            box.addItem(tr("qr.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing is guessed beyond that
            _select(box, wanted, missing=lambda column: tr("qr.caption.missing_column", column=column))
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.PREDICT_COLUMNS))
            self.mapping.put(row, 2, box)
        self.mapping.blockSignals(False)
        self.mapping.fit_rows(6)

    def _fill_predict_labels(self):
        """The label column of the prediction sheet: the saved one, else the column named like the estimation labels."""
        previous = self.predict_labels.currentData() if self.predict_labels.count() else self.predict_labels_saved
        columns = self._sheet_columns()
        if previous in (None, ""):
            estimation = self.labels.currentData()
            previous = estimation if estimation and estimation in columns else ""
        self.predict_labels.blockSignals(True)
        self.predict_labels.clear()
        self.predict_labels.addItem(tr("qr.caption.none_column"), "")
        for column in columns:
            self.predict_labels.addItem(column, column)
        _select(self.predict_labels, previous if self.sheet.currentData() else "",
                missing=lambda column: tr("qr.caption.missing_column", column=column))
        self.predict_labels.blockSignals(False)

    def _sheet_changed(self, _index=None):
        self.dialog.clear_field_error(engine.PREDICT_SHEET)
        self._keep_mapping()
        self._fill_mapping(self._chosen(), self._coded())
        self.predict_labels.clear()
        self.predict_labels_saved = None
        self._fill_predict_labels()
        self._enable()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.predict_labels.currentData():
            self.predict_labels.clear()
            self._fill_predict_labels()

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
                box = _combo(f"qrFixed{row + 1}", contents=14)
                box.addItem(tr("qr.caption.reference_level", level=default) if default is not None else "", "")
                for level in self.level_choices.get(name, ()):
                    box.addItem(level, level)
                _select(box, self.fixed_saved.get(name),
                        missing=lambda level: tr("qr.caption.missing_level", level=level))
                box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.GRAPH_VALUES))
                widget = box
            else:
                widget = QLineEdit()
                widget.setObjectName(f"qrFixed{row + 1}")
                saved = self.fixed_saved.get(name)
                widget.setText("" if saved in (None, "") else str(saved))
                widget.setPlaceholderText(tr("qr.caption.mean", value=engine.label_of(default))
                                          if default is not None else "")
                widget.textChanged.connect(lambda _text: self.dialog.clear_field_error(engine.GRAPH_VALUES))
            widget.setAccessibleName(f"{name} · {tr('qr.caption.value')}")
            self.fixed.put(row, 1, widget)
        self.fixed.blockSignals(False)
        self.fixed.fit_rows(5)

    def _graph_predictor_changed(self, _index=None):
        self.dialog.clear_field_error(engine.GRAPH_PREDICTOR)
        self._fill_fixed(self._response(), self._chosen(), self._coded())

    # -- reactions -----------------------------------------------------------------------------------------------
    def _response_changed(self, _index=None):
        self.dialog.clear_field_error(engine.RESPONSE)
        self.predictors.set_response(self._response())
        self._sync_dependents()

    def _predictors_changed(self):
        self.dialog.clear_field_error(engine.PREDICTORS)
        self.dialog.clear_field_error(engine.CATEGORICAL)
        self._sync_dependents()
        self._enable()

    def _intercept_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.INTERCEPT_ONLY)
        self._enable()

    def _bootstrap_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.BOOTSTRAP)
        self._enable()

    def _graph_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.GRAPH)
        self._enable()

    def _enable(self):
        """The intercept-only model has nothing to apply to another sheet and nothing to draw."""
        model = not self.intercept.isChecked()
        have_sheet = bool(self.sources) and model
        self.sheet.setEnabled(have_sheet)
        mapped = have_sheet and bool(self.sheet.currentData())
        self.mapping.setEnabled(mapped)
        self.predict_labels.setEnabled(mapped)
        has_continuous = self.graph_predictor.count() > 0
        self.graph.setEnabled(model and has_continuous)
        drawing = model and has_continuous and self.graph.isChecked()
        for widget in (self.graph_predictor, self.fixed, self.band):
            widget.setEnabled(drawing)
        text = ("qr.hint.graph" if has_continuous else "qr.hint.graph_none") if model else "qr.hint.graph_intercept"
        self.graph_note.setText(tr(text))
        for widget in (self.replicates, self.seed, self.level):
            widget.setEnabled(self.bootstrap.isChecked())

    # -- values ----------------------------------------------------------------------------------------------------
    def _number(self, widget, field_name, caption):
        text = widget.text().strip()
        try:
            value = float(decimal_comma(text))
        except ValueError:
            raise FieldError(field_name, qt("qt.number", name=tr(caption))) from None
        if not np.isfinite(value):
            raise FieldError(field_name, qt("qt.number", name=tr(caption)))
        return value

    def _integer(self, widget, field_name, key, **values):
        text = widget.text().strip().replace(" ", "").replace(" ", "")
        if not re.fullmatch(r"\d+", text):
            raise FieldError(field_name, engine.message(key, **values))
        return int(text)

    def options(self):
        chosen, coded = self._chosen(), self._coded()
        intercept_only = self.intercept.isChecked()
        quantiles = parse_quantiles(self.quantiles.text())
        options = {engine.RESPONSE: self._response(), engine.PREDICTORS: chosen,
                   engine.CATEGORICAL: self._categorical(), engine.INTERCEPT_ONLY: intercept_only,
                   engine.QUANTILES: quantiles,
                   engine.BOOTSTRAP: self.bootstrap.isChecked(),
                   engine.REPLICATES: self._integer(self.replicates, engine.REPLICATES, "replicates",
                                                    low=engine.MIN_REPLICATES, high=engine.MAX_REPLICATES),
                   engine.SEED: self._integer(self.seed, engine.SEED, "seed"),
                   engine.LEVEL: self._number(self.level, engine.LEVEL, "qr.field.level")}
        if quantiles and len(set(quantiles)) == len(quantiles):
            options[engine.QUANTILES] = sorted(quantiles)
        labels = self.labels.currentData()
        if labels:
            options[engine.ROW_LABELS] = labels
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
            if self.predict_labels.currentData():
                options[engine.PREDICT_LABELS] = self.predict_labels.currentData()
        options[engine.GRAPH] = bool(self.graph.isChecked() and self.graph.isEnabled() and not intercept_only)
        if options[engine.GRAPH]:
            options[engine.GRAPH_PREDICTOR] = self.graph_predictor.currentData()
            fixed = self._typed_fixed()
            if fixed:
                options[engine.GRAPH_VALUES] = fixed
            options[engine.GRAPH_BAND] = self.band.isChecked()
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
        """The checks that need no fit: the recipe, the prediction sheet and its columns."""
        engine.check_dialog_options(self.data, options)
        sheet = options.get(engine.PREDICT_SHEET)
        if sheet:
            if sheet not in self.sources:
                raise FieldError(engine.PREDICT_SHEET, engine.message("predict_missing", name=sheet))
            available = {str(name) for name in self.sources[sheet]}
            for name, column in options[engine.PREDICT_COLUMNS].items():
                if column and column not in available:
                    raise FieldError(engine.PREDICT_COLUMNS,
                                     engine.message("predict_column", name=name, column=column, sheet=sheet))
            labels = options.get(engine.PREDICT_LABELS)
            if labels and labels not in available:
                raise FieldError(engine.PREDICT_LABELS, engine.message("predict_labels", name=labels))
        if options.get(engine.GRAPH) and options.get(engine.GRAPH_BAND) and len(options[engine.QUANTILES]) < 2:
            raise FieldError(engine.GRAPH_BAND, engine.message("band_quantiles"))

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
    """The editor when the dialog shows Quantile regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return QuantileEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["QuantileEditor", "attach", "message", "parse_quantiles", "quantiles_text"]
