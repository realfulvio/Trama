"""Multinomial logistic regression in the Qt analysis dialog.

Four pages hold the recipe: Data (response, predictors and which of them are categorical), Model (reference class,
class order, reference levels, intercept-only, confidence level), Prediction (another worksheet of the project and the
column each predictor reads there) and Graph (the predictor on the X axis and the value the others are held at).

The recipe keeps the canonical English field names of ``analisi.multinomial_logit``; only the captions are translated.
Nothing here fits a model: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHeaderView, QLabel, QLineEdit, QSizePolicy,
                               QTableWidget, QTableWidgetItem, QWidget)

from analisi import multinomial_logit as engine
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.i18n import tr
from analisi.multinomial_logit_labels import describe_error
from analisi.ordinal_logit_options import OrderState, shown

from .ordinal_options import OrderEditor
from .strings import qt

MAX_DISTINCT_CLASSES = 20


def _note(text):
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def _caption(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setMinimumWidth(150)
    label.setMaximumWidth(230)
    return label


def _combo(name, *, contents=18):
    box = QComboBox()
    box.setObjectName(name)
    box.setMinimumContentsLength(contents)
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    return box


def _stretch(form):
    """The free height of a page goes below the last row, not between the rows."""
    spacer = QWidget()
    spacer.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
    form.addRow(spacer)


def _select(box, value, *, missing=None):
    """Select ``value`` by its data; a saved value that is gone stays visible as missing instead of being replaced."""
    position = box.findData(value)
    if position < 0 and value not in (None, "") and missing is not None:
        box.addItem(missing(value), value)
        position = box.count() - 1
    box.setCurrentIndex(max(position, 0) if box.count() else -1)


class ClassState(OrderState):
    """The saved order of the classes, with the wording of this analysis."""

    def hint(self):
        if not self.observed:
            return tr("mnl.hint.order" if self.order else "mnl.hint.order_empty"), False
        added = [label for label in self.observed if label not in self.order]
        removed = [label for label in self.order if label not in self.observed]
        if added and removed:
            return tr("mnl.hint.order_changed", added=shown(added), removed=shown(removed)), True
        if removed:
            return tr("mnl.hint.order_removed", removed=shown(removed)), True
        if added:
            return tr("mnl.hint.order_added", added=shown(added)), True
        return tr("mnl.hint.order"), False


class ClassOrder(OrderEditor):
    def __init__(self, saved):
        super().__init__(saved)
        self.state = ClassState(saved)
        self.list.setObjectName("mnlOrder")
        for button in (self.up, self.down, self.reset):
            button.setAutoDefault(False)  # Enter in the list or a table confirms the dialog, never a button of the form
        self._render()


class Grid(QTableWidget):
    """A small table that leaves Return and Enter for the default button of the dialog."""

    changed = Signal()

    def __init__(self, name, headers, parent=None):
        super().__init__(0, len(headers), parent)
        self.setObjectName(name)
        self.setHorizontalHeaderLabels(headers)
        self.verticalHeader().hide()
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTabKeyNavigation(False)  # Tab leaves the table for the next control; the arrows move between rows
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.setMinimumHeight(110)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)

    def fit_rows(self, visible=6):
        """Show up to ``visible`` rows with no inner scrolling; more rows scroll in the table."""
        count = min(max(self.rowCount(), 1), visible)
        height = self.horizontalHeader().height() + 2 * self.frameWidth() + sum(
            self.rowHeight(row) if row < self.rowCount() else 28 for row in range(count))
        self.setMinimumHeight(height + 4)
        self.setMaximumHeight(height + 4 if self.rowCount() <= visible else 16777215)

    def put(self, row, column, widget):
        self.setCellWidget(row, column, widget)
        self.setRowHeight(row, max(self.rowHeight(row), widget.sizeHint().height() + 4))

    def text(self, row, column, value):
        item = QTableWidgetItem(value)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.setItem(row, column, item)


class PredictorTable(Grid):
    """One row per worksheet column: use it as a predictor, and code it as categorical."""

    def __init__(self, data, saved_predictors, saved_categorical):
        super().__init__("mnlPredictors", [tr("mnl.field.predictors"), tr("mnl.caption.categorical")])
        self.columns = [str(name) for name in data.columns]
        self.forced = {}
        self.setRowCount(len(self.columns))
        self.setAccessibleName(tr("mnl.field.predictors"))
        self.blockSignals(True)
        for row, name in enumerate(self.columns):
            use = QTableWidgetItem(name)
            use.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            use.setCheckState(Qt.CheckState.Checked if name in saved_predictors else Qt.CheckState.Unchecked)
            self.setItem(row, 0, use)
            forced = engine.is_text_column(data, name)
            self.forced[name] = forced
            kind = QTableWidgetItem()
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            checked = forced or (name in saved_categorical if saved_categorical is not None
                                 else engine.is_categorical_column(data, name))
            if not forced:
                flags |= Qt.ItemFlag.ItemIsUserCheckable
            kind.setFlags(flags)
            kind.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            if forced:
                kind.setToolTip(tr("mnl.hint.type"))
            self.setItem(row, 1, kind)
        self.blockSignals(False)
        self.itemChanged.connect(lambda _item: self.changed.emit())
        self.response = None
        self.setMinimumHeight(200)

    def set_response(self, name):
        """The response is not a predictor: its row is unchecked and cannot be checked."""
        self.response = name
        self.blockSignals(True)
        for row, column in enumerate(self.columns):
            use = self.item(row, 0)
            if column == name:
                use.setCheckState(Qt.CheckState.Unchecked)
                use.setFlags(Qt.ItemFlag.NoItemFlags)
                self.item(row, 1).setFlags(Qt.ItemFlag.NoItemFlags)
            else:
                use.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
                kind = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                self.item(row, 1).setFlags(kind if self.forced[column] else kind | Qt.ItemFlag.ItemIsUserCheckable)
        self.blockSignals(False)

    def chosen(self):
        return [name for row, name in enumerate(self.columns)
                if self.item(row, 0).checkState() == Qt.CheckState.Checked]

    def categorical(self):
        chosen = set(self.chosen())
        return [name for row, name in enumerate(self.columns)
                if name in chosen and self.item(row, 1).checkState() == Qt.CheckState.Checked]


class MultinomialEditor:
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
        data_form, model_form = pages["variables"], pages["options"]
        prediction_form, graph_form = pages["prediction"], pages["graph"]

        # ---- Data
        data_form.addRow(_note(tr("mnl.hint.data")))
        self.response = _combo("mnlResponse")
        for name in self.columns:
            self.response.addItem(name, name)
        wanted = saved.get(engine.RESPONSE)
        _select(self.response, wanted if wanted else self._default_response(),
                missing=lambda name: tr("mnl.caption.missing_column", column=name))
        self.response.setAccessibleName(tr("mnl.field.response"))
        data_form.addRow(_caption(tr("mnl.field.response")), self.response)
        saved_predictors = [str(name) for name in saved.get(engine.PREDICTORS) or ()
                            if isinstance(saved.get(engine.PREDICTORS), (list, tuple))]
        categorical = saved.get(engine.CATEGORICAL)
        self.predictors = PredictorTable(self.data, set(saved_predictors),
                                         {str(name) for name in categorical} if isinstance(categorical, (list, tuple))
                                         else None)
        data_form.addRow(self.predictors)
        data_form.addRow(_note(tr("mnl.hint.type")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.CATEGORICAL] = (data_form, self.predictors)

        # ---- Model
        self.reference = _combo("mnlReference")
        self.reference.setAccessibleName(tr("mnl.field.reference"))
        model_form.addRow(_caption(tr("mnl.field.reference")), self.reference)
        model_form.addRow(_note(tr("mnl.hint.reference")))
        self.order = ClassOrder(saved.get(engine.CLASS_ORDER))
        self.order.list.setAccessibleName(tr("mnl.field.order"))
        model_form.addRow(_caption(tr("mnl.field.order")), self.order)
        self.levels = Grid("mnlLevels", [tr("mnl.header.Predictor"), tr("mnl.header.Reference level")])
        self.levels.setAccessibleName(tr("mnl.field.base_levels"))
        model_form.addRow(_caption(tr("mnl.field.base_levels")), self.levels)
        self.levels_note = _note(tr("mnl.hint.base_levels"))
        model_form.addRow(self.levels_note)
        self.intercept = QCheckBox()
        self.intercept.setObjectName("mnlIntercept")
        self.intercept.setChecked(bool(saved.get(engine.INTERCEPT_ONLY, False)))
        self.intercept.setAccessibleName(tr("mnl.field.intercept_only"))
        model_form.addRow(_caption(tr("mnl.field.intercept_only")), self.intercept)
        model_form.addRow(_note(tr("mnl.hint.intercept_only")))
        level = saved.get(engine.LEVEL, engine.DEFAULT_LEVEL)
        self.level = QLineEdit(str(level))
        self.level.setObjectName("mnlLevel")
        self.level.setAccessibleName(tr("mnl.field.level"))
        model_form.addRow(_caption(tr("mnl.field.level")), self.level)
        self.forms.update({engine.CLASS_ORDER: (model_form, self.order), engine.REFERENCE: (model_form, self.reference),
                           engine.BASE_LEVELS: (model_form, self.levels),
                           engine.INTERCEPT_ONLY: (model_form, self.intercept), engine.LEVEL: (model_form, self.level)})

        # ---- Prediction
        prediction_form.addRow(_note(tr("mnl.hint.prediction")))
        self.sheet = _combo("mnlSheet")
        self.sheet.addItem(tr("mnl.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.PREDICT_SHEET) or "",
                missing=lambda title: tr("mnl.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("mnl.field.sheet"))
        prediction_form.addRow(_caption(tr("mnl.field.sheet")), self.sheet)
        self.mapping = Grid("mnlMapping", [tr("mnl.header.Predictor"), tr("mnl.header.Type"), tr("mnl.field.column")])
        self.mapping.setAccessibleName(tr("mnl.field.columns"))
        prediction_form.addRow(self.mapping)
        self.sheet_note = _note(tr("mnl.hint.mapping" if self.sources else "mnl.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("mnl.hint.prediction_changed")))
        self.forms[engine.PREDICT_SHEET] = (prediction_form, self.sheet)
        self.forms[engine.PREDICT_COLUMNS] = (prediction_form, self.mapping)

        # ---- Graph
        self.graph = QCheckBox()
        self.graph.setObjectName("mnlGraph")
        self.graph.setChecked(bool(saved.get(engine.GRAPH, False)))
        self.graph.setAccessibleName(tr("mnl.field.show_graph"))
        graph_form.addRow(_caption(tr("mnl.field.show_graph")), self.graph)
        self.graph_note = _note(tr("mnl.hint.graph"))
        graph_form.addRow(self.graph_note)
        self.graph_predictor = _combo("mnlGraphPredictor")
        self.graph_predictor.setAccessibleName(tr("mnl.field.graph_predictor"))
        graph_form.addRow(_caption(tr("mnl.field.graph_predictor")), self.graph_predictor)
        self.fixed = Grid("mnlFixed", [tr("mnl.header.Predictor"), tr("mnl.caption.value")])
        self.fixed.setAccessibleName(tr("mnl.field.graph_values"))
        graph_form.addRow(_caption(tr("mnl.field.graph_values")), self.fixed)
        self.forms[engine.GRAPH] = (graph_form, self.graph)
        self.forms[engine.GRAPH_PREDICTOR] = (graph_form, self.graph_predictor)
        self.forms[engine.GRAPH_VALUES] = (graph_form, self.fixed)

        for form in (data_form, model_form, prediction_form, graph_form):
            _stretch(form)
        self.defaults = {}
        self.predictors.set_response(self.response.currentData())
        self._sync_classes(first=True)
        self._sync_dependents()
        for signal in (self.response.currentIndexChanged,):
            signal.connect(self._response_changed)
        self.predictors.changed.connect(self._predictors_changed)
        self.order.changed.connect(self._order_changed)
        self.levels.changed.connect(self._clear_levels_error)
        self.intercept.toggled.connect(self._intercept_changed)
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.graph.toggled.connect(self._graph_changed)
        self.graph_predictor.currentIndexChanged.connect(self._graph_predictor_changed)
        self.level.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LEVEL))
        from . import multinomial_validation_dialog  # the Validation page builds on the helpers of this module
        self.validation = multinomial_validation_dialog.attach(self, pages, saved)
        self._enable()

    # -- defaults ----------------------------------------------------------------------------------------------
    def _default_response(self):
        """A first analysis proposes a text column with three to twenty distinct values, else the first text column."""
        text = [name for name in self.columns if engine.is_text_column(self.data, name)]
        for name in text:
            distinct = self.data[name].dropna().nunique()
            if 3 <= distinct <= MAX_DISTINCT_CLASSES:
                return name
        return text[0] if text else (self.columns[0] if self.columns else "")

    # -- state shared by the pages ---------------------------------------------------------------------------------
    def _response(self):
        return self.response.currentData() or ""

    def _chosen(self):
        return self.predictors.chosen()

    def _categorical(self):
        return self.predictors.categorical()

    def _sync_classes(self, first=False):
        response = self._response()
        observed = engine.proposed_classes(self.data, response, self._chosen()) if response else []
        self.order.sync(observed, response)
        self._fill_reference(self.saved.get(engine.REFERENCE) if first else None)

    def _fill_reference(self, wanted=None):
        """The classes in the saved order; the selected one stays selected while it is still a class."""
        keep = wanted if wanted not in (None, "") else self.reference.currentData()
        labels = self.order.values()
        self.reference.blockSignals(True)
        self.reference.clear()
        for position, label in enumerate(labels):
            self.reference.addItem(label, label)
        if keep not in labels and keep not in (None, ""):
            self.reference.addItem(tr("mnl.caption.missing_level", level=engine.label_of(keep)
                                      if not isinstance(keep, str) else keep), keep)
            labels = [*labels, keep]
        self.reference.setCurrentIndex(max(labels.index(keep), 0) if keep in labels and labels else 0 if labels else -1)
        self.reference.blockSignals(False)

    def _sync_dependents(self):
        """Everything that depends on the chosen predictors: reference levels, column mapping, graph."""
        chosen, categorical = self._chosen(), self._categorical()
        response = self._response()
        coded = [name for name in chosen if name in categorical or engine.is_text_column(self.data, name)]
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
            box = _combo(f"mnlLevel{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('mnl.header.Reference level')}")
            for level in self.level_choices.get(name, ()):
                box.addItem(level, level)
            _select(box, self.base_saved.get(name),
                    missing=lambda level: tr("mnl.caption.missing_level", level=level))
            box.currentIndexChanged.connect(lambda _index, field=name, widget=box: self._level_picked(field, widget))
            self.levels.put(row, 1, box)
        self.levels.blockSignals(False)
        self.levels.fit_rows(5)
        self.levels.setVisible(bool(coded))
        self.levels_note.setText(tr("mnl.hint.base_levels" if coded else "mnl.hint.levels_none"))

    def _level_picked(self, name, box):
        self.base_saved[name] = box.currentData()
        self._clear_levels_error()
        self._fill_graph(self._response(), self._chosen(), self._coded())

    def _clear_levels_error(self):
        self.dialog.clear_field_error(engine.BASE_LEVELS)

    def _coded(self):
        categorical = self._categorical()
        return [name for name in self._chosen() if name in categorical or engine.is_text_column(self.data, name)]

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
            self.mapping.text(row, 1, tr("mnl.type.categorical" if name in coded else "mnl.type.continuous"))
            box = _combo(f"mnlColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('mnl.field.column')}")
            box.addItem(tr("mnl.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing is guessed beyond that
            _select(box, wanted, missing=lambda column: tr("mnl.caption.missing_column", column=column))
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
        self.defaults = engine.graph_defaults(self.data, response, chosen, coded, base, level_choices=self.level_choices) if (
            response and others) else {}
        self.fixed.blockSignals(True)
        self.fixed.setRowCount(len(others))
        for row, name in enumerate(others):
            self.fixed.text(row, 0, name)
            default = self.defaults.get(name)
            if name in coded:
                box = _combo(f"mnlFixed{row + 1}", contents=14)
                box.addItem(tr("mnl.caption.reference_level", level=default) if default is not None else "", "")
                for level in self.level_choices.get(name, ()):
                    box.addItem(level, level)
                _select(box, self.fixed_saved.get(name),
                        missing=lambda level: tr("mnl.caption.missing_level", level=level))
                box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.GRAPH_VALUES))
                widget = box
            else:
                widget = QLineEdit()
                widget.setObjectName(f"mnlFixed{row + 1}")
                saved = self.fixed_saved.get(name)
                widget.setText("" if saved in (None, "") else str(saved))
                widget.setPlaceholderText(tr("mnl.caption.mean", value=engine.label_of(default))
                                          if default is not None else "")
                widget.textChanged.connect(lambda _text: self.dialog.clear_field_error(engine.GRAPH_VALUES))
            widget.setAccessibleName(f"{name} · {tr('mnl.caption.value')}")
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
        self._sync_classes()
        self._sync_dependents()
        if self.validation is not None:
            self.validation.refresh()

    def _predictors_changed(self):
        self.dialog.clear_field_error(engine.PREDICTORS)
        self.dialog.clear_field_error(engine.CATEGORICAL)
        self._sync_classes()
        self._sync_dependents()
        if self.validation is not None:
            self.validation.refresh()

    def _order_changed(self):
        self.dialog.clear_field_error(engine.CLASS_ORDER)
        self._fill_reference()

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
        text = ("mnl.hint.graph" if has_continuous else "mnl.hint.graph_none") if model else "mnl.hint.graph_intercept"
        self.graph_note.setText(tr(text))
        if getattr(self, "validation", None) is not None:
            self.validation._enable()

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        chosen, coded = self._chosen(), self._coded()
        intercept_only = self.intercept.isChecked()
        number = self.level.text().strip()
        try:
            level = float(decimal_comma(number))
        except ValueError:
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("mnl.field.level"))) from None
        if not np.isfinite(level):
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("mnl.field.level")))
        options = {engine.RESPONSE: self._response(), engine.PREDICTORS: chosen,
                   engine.CATEGORICAL: self._categorical(), engine.INTERCEPT_ONLY: intercept_only,
                   engine.CLASS_ORDER: self.order.values(), engine.LEVEL: level}
        reference = self.reference.currentData()
        if reference not in (None, ""):
            options[engine.REFERENCE] = reference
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
        if self.validation is not None:
            options.update(self.validation.options())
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
                    raise FieldError(engine.GRAPH_VALUES, engine.message("graph_value_number", name=name)) from None
                if not np.isfinite(value):
                    raise FieldError(engine.GRAPH_VALUES, engine.message("graph_value_number", name=name))
                fixed[name] = value
            elif widget.currentData() not in (None, ""):
                fixed[name] = widget.currentData()
        return fixed

    def check(self, options):
        """The checks that need no fit: the recipe, the classes the dialog shows, the prediction sheet and its columns."""
        engine.check_dialog_options(self.data, options, self.order.state.observed or None)
        sheet = options.get(engine.PREDICT_SHEET)
        if sheet:
            if sheet not in self.sources:
                raise FieldError(engine.PREDICT_SHEET, engine.message("predict_missing", name=sheet))
            available = {str(name) for name in self.sources[sheet]}
            for name, column in options[engine.PREDICT_COLUMNS].items():
                if column and column not in available:
                    raise FieldError(engine.PREDICT_COLUMNS,
                                     engine.message("predict_column", name=name, column=column, sheet=sheet))
        if self.validation is not None:
            self.validation.check(options)

    # -- errors ----------------------------------------------------------------------------------------------------
    def focus(self, field, error=None):
        if self.validation is not None and self.validation.focus(field):
            return True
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
    """The editor when the dialog shows Multinomial logistic regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return MultinomialEditor(dialog, pages, saved)


def message(error, field=None):
    from . import multinomial_validation_dialog
    if getattr(error, "field", field) in multinomial_validation_dialog.engine.OPTION_NAMES:
        return multinomial_validation_dialog.message(error, field)
    return describe_error(error, field)


__all__ = ["MultinomialEditor", "attach", "message"]
