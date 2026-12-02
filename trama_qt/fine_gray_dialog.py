"""Fine–Gray regression in the Qt analysis dialog.

Three pages hold the recipe: Data (time, status, censor and event codes, cause of interest, predictors and which of
them are categorical), Model (reference level of each categorical predictor and the confidence level) and Prediction
and graph (named profiles, the times of the incidence table and the linked graph).

The recipe keeps the canonical English field names of ``analisi.fine_gray``; only the captions are translated. Nothing
here fits a model: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHeaderView, QLineEdit, QTableWidgetItem

from analisi import fine_gray as engine
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.fine_gray_text import ERROR_PREFIX
from analisi.i18n import localized_count, tr, translate_message, ui

from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .predictor_profiles import Profiles
from .strings import qt


def _codes_text(codes):
    return "; ".join(str(code) for code in codes)


def _number_text(value):
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value) if isinstance(value, float) else str(value)


class PredictorTable(Grid):
    """One row per worksheet column: use it as a predictor, and code it as categorical."""

    def __init__(self, data, saved_predictors, saved_categorical):
        super().__init__("fgPredictors", [tr("fg.header.column"), tr("fg.caption.categorical")])
        self.data = data
        self.columns = [str(name) for name in data.columns]
        self.forced = {}
        self.setRowCount(len(self.columns))
        self.setAccessibleName(tr("fg.field.predictors"))
        self.blockSignals(True)
        for row, name in enumerate(self.columns):
            use = QTableWidgetItem(name)
            use.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            use.setCheckState(Qt.CheckState.Checked if name in saved_predictors else Qt.CheckState.Unchecked)
            self.setItem(row, 0, use)
            forced = engine.is_text_column(data, name) and not engine._has_numbers(data[name])
            self.forced[name] = forced
            kind = QTableWidgetItem()
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            if not forced:
                flags |= Qt.ItemFlag.ItemIsUserCheckable
            kind.setFlags(flags)
            kind.setCheckState(Qt.CheckState.Checked if forced or name in saved_categorical else Qt.CheckState.Unchecked)
            if forced:
                kind.setToolTip(tr("fg.note.predictors"))
            self.setItem(row, 1, kind)
        self.blockSignals(False)
        self.itemChanged.connect(lambda _item: self.changed.emit())
        self.setMinimumHeight(180)
        self.roles = ()

    def set_roles(self, names):
        """The time and status columns are not predictors: their rows are unticked and disabled."""
        self.roles = tuple(names)
        self.blockSignals(True)
        for row, column in enumerate(self.columns):
            use, kind = self.item(row, 0), self.item(row, 1)
            self.setRowHidden(row, column in self.roles)
            if column in self.roles:
                use.setCheckState(Qt.CheckState.Unchecked)
                use.setFlags(Qt.ItemFlag.NoItemFlags)
                kind.setFlags(Qt.ItemFlag.NoItemFlags)
            else:
                use.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
                flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                kind.setFlags(flags if self.forced[column] else flags | Qt.ItemFlag.ItemIsUserCheckable)
        self.blockSignals(False)

    def chosen(self):
        return [name for row, name in enumerate(self.columns)
                if self.item(row, 0).checkState() == Qt.CheckState.Checked]

    def categorical(self):
        chosen = set(self.chosen())
        return [name for row, name in enumerate(self.columns)
                if name in chosen and self.item(row, 1).checkState() == Qt.CheckState.Checked]


class FineGrayEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.columns = [str(name) for name in self.data.columns]
        self.saved = saved
        self.base_saved = {str(k): str(v) for k, v in (saved.get(engine.BASE_LEVELS) or {}).items()} if isinstance(
            saved.get(engine.BASE_LEVELS), dict) else {}
        order = saved.get(engine.LEVEL_ORDER)
        self.order_saved = ({str(k): [str(level) for level in v] for k, v in order.items()
                             if isinstance(v, (list, tuple))} if isinstance(order, dict) else {})
        self.forms = {}
        data_form, model_form, prediction_form = pages["variables"], pages["options"], pages["prediction"]
        new = engine.TIME not in saved

        # ---- Data
        data_form.addRow(_note(tr("fg.note.data")))
        self.time = self._column_box("fgTime", saved.get(engine.TIME) or self._default_time(), "fg.field.time")
        data_form.addRow(_caption(tr("fg.field.time")), self.time)
        self.status = self._column_box("fgStatus", saved.get(engine.STATUS) or self._default_status(),
                                       "fg.field.status")
        data_form.addRow(_caption(tr("fg.field.status")), self.status)
        if new:
            censor, events = engine.proposed_codes(self.data, self.status.currentData())
        else:
            censor = saved.get(engine.CENSOR, engine.DEFAULTS[engine.CENSOR])
            events = saved.get(engine.EVENTS, engine.DEFAULTS[engine.EVENTS])
        self.censor = QLineEdit(str(censor))
        self.censor.setObjectName("fgCensor")
        self.censor.setAccessibleName(tr("fg.field.censor"))
        data_form.addRow(_caption(tr("fg.field.censor")), self.censor)
        self.events = QLineEdit(_codes_text(events) if isinstance(events, (list, tuple)) else str(events))
        self.events.setObjectName("fgEvents")
        self.events.setAccessibleName(tr("fg.field.events"))
        data_form.addRow(_caption(tr("fg.field.events")), self.events)
        data_form.addRow(_note(tr("fg.note.codes")))
        self.cause = _combo("fgCause")
        self.cause.setAccessibleName(tr("fg.field.cause"))
        data_form.addRow(_caption(tr("fg.field.cause")), self.cause)
        saved_predictors = [str(name) for name in saved.get(engine.PREDICTORS) or ()] if isinstance(
            saved.get(engine.PREDICTORS), (list, tuple)) else []
        categorical = saved.get(engine.CATEGORICAL)
        self.predictors = PredictorTable(self.data, set(saved_predictors),
                                         {str(name) for name in categorical} if isinstance(categorical, (list, tuple))
                                         else set())
        data_form.addRow(_caption(tr("fg.field.predictors")))
        data_form.addRow(self.predictors)
        data_form.addRow(_note(tr("fg.note.predictors")))
        self.forms.update({engine.TIME: (data_form, self.time), engine.STATUS: (data_form, self.status),
                           engine.CENSOR: (data_form, self.censor), engine.EVENTS: (data_form, self.events),
                           engine.CAUSE: (data_form, self.cause), engine.PREDICTORS: (data_form, self.predictors),
                           engine.CATEGORICAL: (data_form, self.predictors)})

        # ---- Model
        model_form.addRow(_note(tr("fg.note.model")))
        self.levels = Grid("fgLevels", [tr("fg.header.predictor"), tr("fg.header.reference"), tr("fg.header.levels")])
        self.levels.setAccessibleName(tr("fg.field.base_levels"))
        header = self.levels.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        model_form.addRow(_caption(tr("fg.field.base_levels")))
        model_form.addRow(self.levels)
        self.levels_note = _note(tr("fg.note.levels"))
        model_form.addRow(self.levels_note)
        self.level = QLineEdit(_number_text(saved.get(engine.LEVEL, engine.DEFAULTS[engine.LEVEL])))
        self.level.setObjectName("fgLevel")
        self.level.setAccessibleName(tr("fg.field.level"))
        model_form.addRow(_caption(tr("fg.field.level")), self.level)
        self.forms.update({engine.BASE_LEVELS: (model_form, self.levels), engine.LEVEL_ORDER: (model_form, self.levels),
                           engine.LEVEL: (model_form, self.level)})

        # ---- Prediction and graph
        prediction_form.addRow(_note(tr("fg.note.prediction")))
        self.profiles = Profiles(self.data, saved.get(engine.PROFILES) or [], limit=engine.MAX_PROFILES,
                                 label_key=engine.LABEL)
        self.profiles.setObjectName("fgProfiles")
        self.profiles.table.setAccessibleName(tr("fg.field.profiles"))
        for button in (self.profiles.add, self.profiles.remove):
            button.setAutoDefault(False)
        prediction_form.addRow(_caption(tr("fg.field.profiles")))
        prediction_form.addRow(self.profiles)
        times = saved.get(engine.TIMES) or []
        self.times = QLineEdit(_codes_text(_number_text(value) for value in times)
                               if isinstance(times, (list, tuple)) else str(times))
        self.times.setObjectName("fgTimes")
        self.times.setAccessibleName(tr("fg.field.times"))
        prediction_form.addRow(_caption(tr("fg.field.times")), self.times)
        prediction_form.addRow(_note(tr("fg.note.times")))
        self.graph = QCheckBox()
        self.graph.setObjectName("fgGraph")
        self.graph.setChecked(bool(saved.get(engine.SHOW_GRAPH, engine.DEFAULTS[engine.SHOW_GRAPH])))
        self.graph.setAccessibleName(tr("fg.field.show_graph"))
        prediction_form.addRow(_caption(tr("fg.field.show_graph")), self.graph)
        self.forms.update({engine.PROFILES: (prediction_form, self.profiles), engine.TIMES: (prediction_form, self.times),
                           engine.SHOW_GRAPH: (prediction_form, self.graph)})

        for form in (data_form, model_form, prediction_form):
            _stretch(form)
        self._fill_causes(saved.get(engine.CAUSE))
        self._roles_changed()
        self.time.currentIndexChanged.connect(lambda _index: self._role_edited(engine.TIME))
        self.status.currentIndexChanged.connect(self._status_changed)
        self.censor.textChanged.connect(lambda _text: dialog.clear_field_error(engine.CENSOR))
        self.events.textChanged.connect(self._events_changed)
        self.cause.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.CAUSE))
        self.predictors.changed.connect(self._predictors_changed)
        self.level.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LEVEL))
        self.times.textChanged.connect(lambda _text: dialog.clear_field_error(engine.TIMES))
        self.profiles.table.itemChanged.connect(lambda _item: dialog.clear_field_error(engine.PROFILES))
        self.graph.toggled.connect(lambda _checked: dialog.clear_field_error(engine.SHOW_GRAPH))

    # -- defaults ----------------------------------------------------------------------------------------------
    def _column_box(self, name, wanted, caption):
        box = _combo(name)
        for column in self.columns:
            box.addItem(column, column)
        _select(box, wanted, missing=lambda column: tr("fg.caption.missing_column", column=column))
        box.setAccessibleName(tr(caption))
        return box

    def _numeric_columns(self):
        return [name for name in self.columns if not engine.is_text_column(self.data, name)]

    def _default_time(self):
        numeric = self._numeric_columns()
        for name in numeric:
            if name.casefold() in ("time", "tempo", "t", "months", "mesi", "days", "giorni", "follow-up"):
                return name
        return numeric[0] if numeric else (self.columns[0] if self.columns else "")

    def _default_status(self):
        for name in self.columns:
            if name.casefold() in ("status", "stato", "event", "evento", "esito", "outcome", "cause", "causa"):
                return name
        small = [name for name in self.columns if 2 <= self.data[name].dropna().nunique() <= engine.MAX_CAUSES + 1]
        return small[0] if small else (self.columns[1] if len(self.columns) > 1 else "")

    # -- reactions -----------------------------------------------------------------------------------------------
    def _event_codes(self):
        return engine.split_codes(self.events.text())

    def _fill_causes(self, wanted=None):
        keep = wanted if wanted not in (None, "") else self.cause.currentData()
        codes = self._event_codes()
        self.cause.blockSignals(True)
        self.cause.clear()
        for code in codes:
            self.cause.addItem(code, code)
        _select(self.cause, keep, missing=lambda code: tr("fg.caption.missing_level", level=code))
        self.cause.blockSignals(False)

    def _events_changed(self, _text=None):
        self.dialog.clear_field_error(engine.EVENTS)
        self._fill_causes()

    def _role_edited(self, field):
        self.dialog.clear_field_error(field)
        self._roles_changed()

    def _status_changed(self, _index=None):
        """A different status column proposes its own codes; the cause stays when it is still one of them."""
        self.dialog.clear_field_error(engine.STATUS)
        censor, events = engine.proposed_codes(self.data, self.status.currentData())
        self.censor.setText(censor)
        self.events.setText(_codes_text(events))
        self._roles_changed()

    def _roles_changed(self):
        self.predictors.set_roles([self.time.currentData(), self.status.currentData()])
        self._predictors_changed(clear=False)

    def _predictors_changed(self, clear=True):
        if clear:
            self.dialog.clear_field_error(engine.PREDICTORS)
            self.dialog.clear_field_error(engine.CATEGORICAL)
        chosen, coded = self.predictors.chosen(), self.predictors.categorical()
        self._keep_levels()
        self._fill_levels(coded)
        self.profiles.change_predictors(chosen, coded)

    # -- reference levels ------------------------------------------------------------------------------------------
    def _keep_levels(self):
        for row in range(self.levels.rowCount()):
            name = self.levels.item(row, 0).text() if self.levels.item(row, 0) else None
            box = self.levels.cellWidget(row, 1)
            if name and box is not None and box.currentData() not in (None, ""):
                self.base_saved[name] = box.currentData()

    def _ordered(self, name):
        natural = engine.categories(self.data, name)
        order = [level for level in self.order_saved.get(name, ()) if level in natural]
        order += [level for level in natural if level not in order]
        reference = self.base_saved.get(name)
        if reference in order:
            order.remove(reference)
            order.insert(0, reference)
        return order

    def _fill_levels(self, coded):
        self.levels.blockSignals(True)
        self.levels.setRowCount(len(coded))
        for row, name in enumerate(coded):
            self.levels.text(row, 0, name)
            box = _combo(f"fgLevel{row + 1}", contents=12)
            box.setAccessibleName(f"{name} · {tr('fg.header.reference')}")
            for level in engine.categories(self.data, name):
                box.addItem(level, level)
            _select(box, self.base_saved.get(name), missing=lambda level: tr("fg.caption.missing_level", level=level))
            box.currentIndexChanged.connect(lambda _index, field=name, widget=box: self._level_picked(field, widget))
            self.levels.put(row, 1, box)
            self.levels.text(row, 2, "; ".join(self._ordered(name)))
        self.levels.blockSignals(False)
        self.levels.fit_rows(5)
        self.levels.setVisible(bool(coded))
        self.levels_note.setText(tr("fg.note.levels" if coded else "fg.note.levels_none"))

    def _level_picked(self, name, box):
        self.base_saved[name] = box.currentData()
        self.dialog.clear_field_error(engine.BASE_LEVELS)
        for row in range(self.levels.rowCount()):
            if self.levels.item(row, 0).text() == name:
                self.levels.text(row, 2, "; ".join(self._ordered(name)))

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        number = self.level.text().strip()
        try:
            level = float(decimal_comma(number))
        except ValueError:
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("fg.field.level"))) from None
        if not np.isfinite(level):
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("fg.field.level")))
        times = []
        for position, text in enumerate(engine.split_codes(self.times.text()), 1):
            try:
                times.append(float(decimal_comma(text)))
            except ValueError:
                raise FieldError(engine.TIMES, engine.MESSAGES["time_value"].format(position=position, value=text)) \
                    from None
        chosen, coded = self.predictors.chosen(), self.predictors.categorical()
        self._keep_levels()
        options = {engine.TIME: self.time.currentData() or "", engine.STATUS: self.status.currentData() or "",
                   engine.CENSOR: self.censor.text().strip(), engine.EVENTS: self._event_codes(),
                   engine.CAUSE: self.cause.currentData() or "", engine.PREDICTORS: chosen,
                   engine.CATEGORICAL: coded, engine.LEVEL: level, engine.TIMES: times,
                   engine.PROFILES: [{engine.LABEL: record[engine.LABEL],
                                      engine.VALUES: {name: value for name, value in record[engine.VALUES].items()
                                                      if name in chosen}}
                                     for record in self.profiles.values(parse_numbers=False)],
                   engine.SHOW_GRAPH: self.graph.isChecked()}
        base = {name: self.base_saved[name] for name in coded if self.base_saved.get(name)}
        if base:
            options[engine.BASE_LEVELS] = base
        if coded:
            options[engine.LEVEL_ORDER] = {name: self._ordered(name) for name in coded}
        return options

    def check(self, options):
        """The checks that need no fit: recipe, roles, codes, design and profiles."""
        engine.check_options(self.data, options)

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
        if widget is self.levels:
            boxes = [self.levels.cellWidget(row, 1) for row in range(self.levels.rowCount())]
            boxes = [box for box in boxes if box is not None]
            if boxes:
                boxes[0].setFocus()
                return True
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows Fine–Gray regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return FineGrayEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; competing-risks reader messages keep their own catalog."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, "limit": localized_count,
                                                           "count": localized_count})
    if shown == str(error):
        shown = translate_message(error, "cr.error.", convert={"role": caption, "field": caption})
    return ui(shown) if shown == str(error) else shown


__all__ = ["FineGrayEditor", "attach", "message"]
