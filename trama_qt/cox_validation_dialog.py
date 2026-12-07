"""External validation of a Cox model in the Qt analysis dialog: the Validation page.

The page holds the switch, the validation worksheet (another worksheet of the project), the map from Time, Event and
every predictor of the model to a column of that worksheet, the event and censor values of that worksheet, the
confirmation that its times use the unit of the estimation times, the horizons of the Brier score, Uno's τ, the
calibration horizon and groups, the confidence level, the bootstrap and the one-time requests of the linked graphs.
Columns with the same name are proposed; any other choice is explicit. A role without a column, mapped to a column the
worksheet no longer has or sharing its column with another role is highlighted in the map and blocks OK.

The recipe keeps the canonical English field names of ``analisi.cox_validation``. A Cox regression that never turned
the option on writes none of its keys, so older recipes stay byte for byte the same.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import cox_outputs, cox_validation as engine
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr, translate_message
from analisi.time_roc import number_text

from . import theme
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch

PAGE = "validation"
_CHECK = 2
_ROLE_KEYS = {"Time": "coxval.caption.role_time", "Event": "coxval.caption.role_event"}


def role_caption(text):
    """Time and Event as the dialog shows them; a quoted predictor name stays literal."""
    return tr(_ROLE_KEYS[text]) if text in _ROLE_KEYS else text


def _number_text(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return number_text(float(value))
    return "" if value is None else str(value)


class ValidationEditor:
    """Binds the validation keys of a Cox recipe to its page of the AnalysisDialog."""

    def __init__(self, dialog, form, saved):
        self.dialog = dialog
        self.form = form
        self.sources = dict(dialog.join_sources or {})
        self.saved_on = engine.ENABLE in saved
        mapping = saved.get(engine.COLUMNS)
        self.mapping_saved = dict(mapping) if isinstance(mapping, dict) else {}
        self.role_saved = {engine.TIME: saved.get(engine.TIME) or "", engine.EVENT: saved.get(engine.EVENT) or ""}

        form.addRow(_note(tr("coxval.hint.intro")))
        self.enable = self._check("coxvalEnable", saved.get(engine.ENABLE) is True, "coxval.field.enable")
        form.addRow(_caption(tr("coxval.field.enable")), self.enable)

        self.sheet = _combo("coxvalSheet")
        self.sheet.addItem(tr("coxval.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("coxval.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("coxval.field.sheet"))
        form.addRow(_caption(tr("coxval.field.sheet")), self.sheet)

        self.mapping = Grid("coxvalMapping", [tr("coxval.caption.role"), tr("coxval.caption.column"),
                                              tr("coxval.caption.check")])
        self.mapping.setAccessibleName(tr("coxval.field.columns"))
        form.addRow(self.mapping)
        self.mapping_note = _note(tr("coxval.hint.mapping" if self.sources else "coxval.hint.no_sheet"))
        form.addRow(self.mapping_note)
        self.problem_note = _note("")
        self.problem_note.setObjectName("errorText")
        self.problem_note.hide()
        form.addRow(self.problem_note)

        controls = dialog.controls
        estimation_event = controls.get(cox_outputs.EVENT_VALUE, (None, None))[1]
        estimation_censor = controls.get(cox_outputs.CENSOR_VALUE, (None, None))[1]
        default_event = estimation_event.text().strip() if isinstance(estimation_event, QLineEdit) else "1"
        default_censor = estimation_censor.text().strip() if isinstance(estimation_censor, QLineEdit) else "0"
        self.event_value = self._line("coxvalEventValue", saved.get(engine.EVENT_VALUE, default_event or "1"),
                                      "coxval.field.event_value")
        form.addRow(_caption(tr("coxval.field.event_value")), self.event_value)
        self.censor_value = self._line("coxvalCensorValue", saved.get(engine.CENSOR_VALUE, default_censor or "0"),
                                       "coxval.field.censor_value")
        form.addRow(_caption(tr("coxval.field.censor_value")), self.censor_value)
        self.units = self._check("coxvalUnits", saved.get(engine.UNITS) is True, "coxval.field.units")
        form.addRow(_caption(tr("coxval.field.units")), self.units)

        form.addRow(_note(tr("coxval.hint.metrics")))
        horizons = saved.get(engine.HORIZONS) or []
        self.horizons = self._line("coxvalHorizons", "; ".join(_number_text(value) for value in horizons)
                                   if isinstance(horizons, (list, tuple)) else str(horizons), "coxval.field.horizons")
        form.addRow(_caption(tr("coxval.field.horizons")), self.horizons)
        self.tau = self._line("coxvalTau", _number_text(saved.get(engine.TAU)), "coxval.field.tau")
        form.addRow(_caption(tr("coxval.field.tau")), self.tau)
        self.calibration_time = self._line("coxvalCalibrationTime", _number_text(saved.get(engine.CALIBRATION_TIME)),
                                           "coxval.field.calibration_time")
        form.addRow(_caption(tr("coxval.field.calibration_time")), self.calibration_time)
        self.groups = self._line("coxvalGroups", _number_text(saved.get(engine.GROUPS, engine.DEFAULTS[engine.GROUPS])),
                                 "coxval.field.groups")
        form.addRow(_caption(tr("coxval.field.groups")), self.groups)
        self.level = self._line("coxvalLevel", _number_text(saved.get(engine.LEVEL, engine.DEFAULTS[engine.LEVEL])),
                                "coxval.field.level")
        form.addRow(_caption(tr("coxval.field.level")), self.level)

        form.addRow(_note(tr("coxval.hint.bootstrap")))
        self.bootstrap = self._check("coxvalBootstrap", saved.get(engine.BOOTSTRAP) is True, "coxval.field.bootstrap")
        form.addRow(_caption(tr("coxval.field.bootstrap")), self.bootstrap)
        self.replicates = self._line("coxvalReplicates",
                                     _number_text(saved.get(engine.REPLICATES, engine.DEFAULTS[engine.REPLICATES])),
                                     "coxval.field.replicates")
        form.addRow(_caption(tr("coxval.field.replicates")), self.replicates)
        self.seed = self._line("coxvalSeed", _number_text(saved.get(engine.SEED, engine.DEFAULTS[engine.SEED])),
                               "coxval.field.seed")
        form.addRow(_caption(tr("coxval.field.seed")), self.seed)

        form.addRow(_note(tr("coxval.hint.graphs")))
        new = not self.saved_on
        self.calibration_graph = self._check("coxvalCalibrationGraph", new, "coxval.field.calibration_graph")
        form.addRow(_caption(tr("coxval.field.calibration_graph")), self.calibration_graph)
        self.brier_graph = self._check("coxvalBrierGraph", new, "coxval.field.brier_graph")
        form.addRow(_caption(tr("coxval.field.brier_graph")), self.brier_graph)
        _stretch(form)

        self.widgets = {engine.ENABLE: self.enable, engine.SHEET: self.sheet, engine.COLUMNS: self.mapping,
                        engine.TIME: self.mapping, engine.EVENT: self.mapping,
                        engine.EVENT_VALUE: self.event_value, engine.CENSOR_VALUE: self.censor_value,
                        engine.UNITS: self.units, engine.HORIZONS: self.horizons, engine.TAU: self.tau,
                        engine.CALIBRATION_TIME: self.calibration_time, engine.GROUPS: self.groups,
                        engine.LEVEL: self.level, engine.BOOTSTRAP: self.bootstrap,
                        engine.REPLICATES: self.replicates, engine.SEED: self.seed,
                        engine.CALIBRATION_GRAPH: self.calibration_graph, engine.BRIER_GRAPH: self.brier_graph}

        self.predictors_box = controls.get("Predictors", (None, None))[1]
        self.time_box = controls.get("Time", (None, None))[1]
        self.event_box = controls.get("Event", (None, None))[1]
        self._fill()
        self.enable.toggled.connect(self._enabled_changed)
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.bootstrap.toggled.connect(self._enable)
        if self.predictors_box is not None and hasattr(self.predictors_box, "itemChanged"):
            self.predictors_box.itemChanged.connect(lambda _item: self._fill())
        for name, widget in ((engine.EVENT_VALUE, self.event_value), (engine.CENSOR_VALUE, self.censor_value),
                             (engine.HORIZONS, self.horizons), (engine.TAU, self.tau),
                             (engine.CALIBRATION_TIME, self.calibration_time), (engine.GROUPS, self.groups),
                             (engine.LEVEL, self.level), (engine.REPLICATES, self.replicates),
                             (engine.SEED, self.seed)):
            widget.textChanged.connect(lambda _text, field=name: dialog.clear_field_error(field))
        self.units.toggled.connect(lambda _checked: dialog.clear_field_error(engine.UNITS))
        self._enable()

    # -- widgets ---------------------------------------------------------------------------------------------------
    @staticmethod
    def _line(name, value, caption):
        line = QLineEdit("" if value is None else str(value))
        line.setObjectName(name)
        line.setAccessibleName(tr(caption))
        return line

    @staticmethod
    def _check(name, checked, caption):
        box = QCheckBox()
        box.setObjectName(name)
        box.setChecked(bool(checked))
        box.setAccessibleName(tr(caption))
        return box

    # -- the map ---------------------------------------------------------------------------------------------------
    def predictors(self):
        box = self.predictors_box
        if box is None or not hasattr(box, "count"):
            return []
        return [box.item(row).text() for row in range(box.count())
                if box.item(row).checkState() == Qt.CheckState.Checked]

    def _estimation_column(self, box):
        if box is None or not hasattr(box, "currentData"):
            return ""
        return box.currentData() or (box.currentText() if hasattr(box, "currentText") else "") or ""

    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _roles(self):
        """(key, shown role, wanted column) of every row of the map: Time, Event, then the predictors."""
        return [(engine.TIME, tr("coxval.caption.role_time"), self._estimation_column(self.time_box)),
                (engine.EVENT, tr("coxval.caption.role_event"), self._estimation_column(self.event_box)),
                *((name, name, name) for name in self.predictors())]

    def _keep(self):
        for row in range(self.mapping.rowCount()):
            item, box = self.mapping.item(row, 0), self.mapping.cellWidget(row, 1)
            if item is None or box is None:
                continue
            key = item.data(Qt.ItemDataRole.UserRole)
            if key in (engine.TIME, engine.EVENT):
                self.role_saved[key] = box.currentData() or ""
            else:
                self.mapping_saved[key] = box.currentData() or ""

    def _fill(self):
        self._keep()
        roles, columns = self._roles(), self._sheet_columns()
        self.mapping.blockSignals(True)
        self.mapping.setRowCount(len(roles))
        for row, (key, shown, proposed) in enumerate(roles):
            self.mapping.text(row, 0, shown)
            self.mapping.item(row, 0).setData(Qt.ItemDataRole.UserRole, key)
            box = _combo(f"coxvalColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{shown} · {tr('coxval.caption.column')}")
            box.addItem(tr("coxval.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.role_saved.get(key) if key in (engine.TIME, engine.EVENT) else self.mapping_saved.get(key)
            if wanted in (None, ""):
                wanted = proposed if proposed in columns else ""  # identical names only; nothing else is guessed
            _select(box, wanted, missing=lambda column: tr("coxval.caption.missing_column", column=column))
            box.currentIndexChanged.connect(self._mapping_changed)
            self.mapping.put(row, 1, box)
            self.mapping.text(row, _CHECK, "")
        self.mapping.blockSignals(False)
        boxes = [self.mapping.cellWidget(row, 1) for row in range(self.mapping.rowCount())]
        if boxes:
            self.mapping.setColumnWidth(1, max(box.sizeHint().width() for box in boxes) + 6)
        self.mapping.fit_rows(6)
        self._check_map()

    def current(self):
        """(time column, event column, {predictor: column}) as the map shows them."""
        time = event = ""
        mapping = {}
        for row in range(self.mapping.rowCount()):
            key = self.mapping.item(row, 0).data(Qt.ItemDataRole.UserRole)
            column = self.mapping.cellWidget(row, 1).currentData() or ""
            if key == engine.TIME:
                time = column
            elif key == engine.EVENT:
                event = column
            else:
                mapping[key] = column
        return time, event, mapping

    def _check_map(self):
        time, event, mapping = self.current()
        found = engine.problems(self.predictors(), mapping, self._sheet_columns(), time, event) \
            if self.sheet.currentData() else {}
        error = QBrush(QColor(theme.T["error"]))
        names = []
        for row in range(self.mapping.rowCount()):
            item = self.mapping.item(row, 0)
            problem = found.get(item.data(Qt.ItemDataRole.UserRole))
            shown = tr(f"coxval.caption.check_{problem or 'ok'}") if self.sheet.currentData() else ""
            self.mapping.text(row, _CHECK, shown)
            self.mapping.item(row, _CHECK).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            box = self.mapping.cellWidget(row, 1)
            box.setProperty("invalid", bool(problem))
            box.setStyleSheet(f"border: 1px solid {theme.T['error']};" if problem and self._active() else "")
            if problem:
                self.mapping.item(row, _CHECK).setForeground(error)
                names.append(item.text())
        self.problem_note.setText(tr("coxval.hint.problems", names=", ".join(names)) if names else "")
        self.problem_note.setVisible(bool(names) and self._active())
        return found

    def _mapping_changed(self, _index=None):
        for name in (engine.COLUMNS, engine.TIME, engine.EVENT):
            self.dialog.clear_field_error(name)
        self._check_map()

    def _sheet_changed(self, _index=None):
        for name in (engine.SHEET, engine.COLUMNS, engine.TIME, engine.EVENT):
            self.dialog.clear_field_error(name)
        self._fill()
        self._enable()

    def _enabled_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.ENABLE)
        self.dialog.clear_field_error(engine.SHEET)
        self._enable()
        self._check_map()

    def _active(self):
        return self.enable.isChecked() and bool(self.sources)

    def _enable(self, *_args):
        on = self._active()
        self.enable.setEnabled(bool(self.sources) or self.enable.isChecked())
        self.sheet.setEnabled(on)
        chosen = on and bool(self.sheet.currentData())
        for widget in (self.mapping, self.event_value, self.censor_value, self.units, self.horizons, self.tau,
                       self.calibration_time, self.groups, self.level, self.bootstrap, self.calibration_graph,
                       self.brier_graph):
            widget.setEnabled(chosen)
        for widget in (self.replicates, self.seed):
            widget.setEnabled(chosen and self.bootstrap.isChecked())

    # -- values ----------------------------------------------------------------------------------------------------
    @staticmethod
    def _value(line):
        text = line.text().strip()
        if not text:
            return ""
        try:
            number = float(decimal_comma(text))
        except ValueError:
            return text
        return int(number) if number.is_integer() and "." not in text and "," not in text and "e" not in \
            text.lower() else number

    def options(self):
        """The validation keys of the recipe; none at all for a Cox regression that never had the option."""
        if not self.enable.isChecked() and not self.saved_on:
            return {}
        options = {engine.ENABLE: self.enable.isChecked()}
        sheet = self.sheet.currentData()
        if not sheet:
            return options
        time, event, mapping = self.current()
        horizons = []
        for text in self.horizons.text().replace(";", " ").split():
            try:
                horizons.append(float(decimal_comma(text)))
            except ValueError:
                horizons.append(text)  # the engine names the position of the value that is not a number
        options.update({engine.SHEET: sheet, engine.TIME: time, engine.EVENT: event, engine.COLUMNS: mapping,
                        engine.EVENT_VALUE: self.event_value.text().strip(),
                        engine.CENSOR_VALUE: self.censor_value.text().strip(), engine.UNITS: self.units.isChecked(),
                        engine.HORIZONS: horizons, engine.TAU: self._value(self.tau),
                        engine.CALIBRATION_TIME: self._value(self.calibration_time),
                        engine.GROUPS: self._value(self.groups), engine.LEVEL: self._value(self.level),
                        engine.BOOTSTRAP: self.bootstrap.isChecked(),
                        engine.REPLICATES: self._value(self.replicates), engine.SEED: self._value(self.seed)})
        if self.enable.isChecked():
            for name, box in ((engine.CALIBRATION_GRAPH, self.calibration_graph),
                              (engine.BRIER_GRAPH, self.brier_graph)):
                if box.isChecked():
                    options[name] = True
        return options

    def check(self, options):
        """The checks that read no data: the recipe, the chosen worksheet and the columns it has."""
        settings = engine.read_settings(options, self.predictors())
        if settings is None:
            return
        if settings.sheet not in self.sources:
            raise FieldError(engine.SHEET, engine.message("sheet_missing", name=settings.sheet))
        if settings.sheet == self.dialog.join_left:
            raise FieldError(engine.SHEET, engine.message("sheet_same", name=settings.sheet))
        available = {str(name) for name in self.sources[settings.sheet]}
        for field, column, role in ((engine.TIME, settings.time, "Time"), (engine.EVENT, settings.event, "Event")):
            if column not in available:
                raise FieldError(field, engine.message("column_absent", column=column, name=role,
                                                       sheet=settings.sheet))
        for name, column in settings.columns.items():
            if column not in available:
                raise FieldError(engine.COLUMNS, engine.message("column_absent", column=column, name=f'"{name}"',
                                                                sheet=settings.sheet))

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
        if widget is self.mapping:
            found = self._check_map()
            rows = [row for row in range(self.mapping.rowCount())
                    if self.mapping.item(row, 0).data(Qt.ItemDataRole.UserRole) in found
                    or self.mapping.item(row, 0).data(Qt.ItemDataRole.UserRole) == field]
            row = rows[0] if rows else 0
            if self.mapping.rowCount():
                self.mapping.cellWidget(row, 1).setFocus()
                return True
        if not widget.isEnabled() and field in (engine.REPLICATES, engine.SEED):
            widget = self.bootstrap
        if not widget.isEnabled():
            widget = self.enable
        widget.setFocus()
        return True


def message(error, field=None):
    """An engine message of the validation in the active language."""
    counts = {name: localized_count for name in ("count", "limit", "work", "high")}
    text = translate_message(str(error), "coxval.error.", convert={"role": role_caption, "first": role_caption,
                                                                   "second": role_caption, "name": role_caption,
                                                                   **counts})
    return text  # every message names what it is about: no field caption in front


def attach(dialog, pages, saved):
    """The editor when the dialog shows the Cox regression with its Validation page, else None."""
    if dialog.method != engine.METHOD or PAGE not in pages:
        return None
    return ValidationEditor(dialog, pages[PAGE], saved)


__all__ = ["PAGE", "ValidationEditor", "attach", "message", "role_caption"]
