"""Hurdle count regression in the Qt analysis dialog.

Five pages hold the recipe: Data (count, exposure, reference levels, confidence level), Positive or zero
(its predictors and intercept-only), Count if positive (its predictors, intercept-only and the truncated
distribution), Prediction (another worksheet of the project, the column each variable reads there and an optional
column of row labels) and Graph (the row of the prediction worksheet and K).

The recipe keeps the canonical English field names of ``analisi.hurdle_count``; only the captions are translated.
Nothing here fits a model: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit, QSpinBox

from analisi import hurdle_count as engine
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.hurdle_count_labels import describe_error
from analisi.i18n import tr

from . import multinomial_dialog as shared
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .strings import qt

PAGES = (("variables", "hurdle.tab.data"), ("options", "hurdle.tab.zero"), ("count", "hurdle.tab.count"),
         ("prediction", "hurdle.tab.prediction"), ("graph", "hurdle.tab.graph"))


class PredictorTable(shared.PredictorTable):
    """The predictor table of the multinomial dialog for one part; the count and the exposure cannot be chosen."""

    def __init__(self, data, name, saved_predictors, saved_categorical):
        super().__init__(data, saved_predictors, saved_categorical)
        self.setObjectName(name)
        self.setHorizontalHeaderLabels([tr("hurdle.caption.predictors"), tr("hurdle.caption.categorical")])
        for row, column in enumerate(self.columns):
            if self.forced[column]:
                self.item(row, 1).setToolTip(tr("hurdle.hint.zero"))

    def block(self, names):
        """Rows of ``names`` are unchecked and disabled; the others can be chosen."""
        self.blockSignals(True)
        for row, column in enumerate(self.columns):
            use, kind = self.item(row, 0), self.item(row, 1)
            if column in names:
                use.setCheckState(Qt.CheckState.Unchecked)
                use.setFlags(Qt.ItemFlag.NoItemFlags)
                kind.setFlags(Qt.ItemFlag.NoItemFlags)
            else:
                use.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
                flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                kind.setFlags(flags if self.forced[column] else flags | Qt.ItemFlag.ItemIsUserCheckable)
        self.blockSignals(False)


def _names(saved, field):
    value = saved.get(field)
    return [str(name) for name in value] if isinstance(value, (list, tuple)) else []


class HurdleEditor:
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
        self.forms = {}
        data_form, zero_form, count_form = pages["variables"], pages["options"], pages["count"]
        prediction_form, graph_form = pages["prediction"], pages["graph"]

        # ---- Data
        data_form.addRow(_note(tr("hurdle.hint.data")))
        self.count = _combo("hurdleCount")
        for name in self.columns:
            self.count.addItem(name, name)
        _select(self.count, saved.get(engine.COUNT) or self._default_count(),
                missing=lambda name: tr("hurdle.caption.missing_column", column=name))
        self.count.setAccessibleName(tr("hurdle.field.count"))
        data_form.addRow(_caption(tr("hurdle.field.count")), self.count)
        self.exposure = _combo("hurdleExposure")
        self.exposure.addItem(tr("hurdle.caption.none"), "")
        for name in self.columns:
            self.exposure.addItem(name, name)
        _select(self.exposure, saved.get(engine.EXPOSURE) or "",
                missing=lambda name: tr("hurdle.caption.missing_column", column=name))
        self.exposure.setAccessibleName(tr("hurdle.field.exposure"))
        data_form.addRow(_caption(tr("hurdle.field.exposure")), self.exposure)
        data_form.addRow(_note(tr("hurdle.hint.exposure")))
        self.levels = Grid("hurdleLevels", [tr("hurdle.header.Predictor"), tr("hurdle.header.Reference level")])
        self.levels.setAccessibleName(tr("hurdle.field.base_levels"))
        data_form.addRow(_caption(tr("hurdle.field.base_levels")), self.levels)
        self.levels_note = _note(tr("hurdle.hint.base_levels"))
        data_form.addRow(self.levels_note)
        self.level = QLineEdit(str(saved.get(engine.LEVEL, engine.DEFAULT_LEVEL)))
        self.level.setObjectName("hurdleLevel")
        self.level.setAccessibleName(tr("hurdle.field.level"))
        data_form.addRow(_caption(tr("hurdle.field.level")), self.level)
        self.forms.update({engine.COUNT: (data_form, self.count), engine.EXPOSURE: (data_form, self.exposure),
                           engine.BASE_LEVELS: (data_form, self.levels), engine.LEVEL: (data_form, self.level)})

        # ---- the two parts
        self.tables, self.intercepts = {}, {}
        for part, form, hint in (("zero", zero_form, "hurdle.hint.zero"), ("count", count_form, "hurdle.hint.count")):
            predictors_field, categorical_field, intercept_field = engine.PARTS[part]
            form.addRow(_note(tr(hint)))
            categorical = saved.get(categorical_field)
            table = PredictorTable(self.data, f"hurdle{part.title()}Predictors",
                                   set(_names(saved, predictors_field)),
                                   set(_names(saved, categorical_field)) if isinstance(categorical, (list, tuple))
                                   else None)
            table.setAccessibleName(tr(f"hurdle.field.{part}_predictors"))
            form.addRow(table)
            box = QCheckBox()
            box.setObjectName(f"hurdle{part.title()}Intercept")
            box.setChecked(bool(saved.get(intercept_field, False)))
            box.setAccessibleName(tr(f"hurdle.field.{part}_intercept_only"))
            form.addRow(_caption(tr("hurdle.caption.intercept_only")), box)
            form.addRow(_note(tr("hurdle.hint.intercept_only")))
            self.tables[part], self.intercepts[part] = table, box
            self.forms.update({predictors_field: (form, table), categorical_field: (form, table),
                               intercept_field: (form, box)})
        self.distribution = _combo("hurdleDistribution")
        for choice in engine.DISTRIBUTIONS:
            self.distribution.addItem(tr(f"hurdle.choice.{choice}"), choice)
        _select(self.distribution, saved.get(engine.DISTRIBUTION, engine.POISSON))
        self.distribution.setAccessibleName(tr("hurdle.field.distribution"))
        count_form.addRow(_caption(tr("hurdle.field.distribution")), self.distribution)
        count_form.addRow(_note(tr("hurdle.hint.distribution")))
        self.forms[engine.DISTRIBUTION] = (count_form, self.distribution)

        # ---- Prediction
        prediction_form.addRow(_note(tr("hurdle.hint.prediction")))
        self.sheet = _combo("hurdleSheet")
        self.sheet.addItem(tr("hurdle.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.PREDICT_SHEET) or "",
                missing=lambda title: tr("hurdle.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("hurdle.field.sheet"))
        prediction_form.addRow(_caption(tr("hurdle.field.sheet")), self.sheet)
        self.mapping = Grid("hurdleMapping", [tr("hurdle.caption.variable"), tr("hurdle.caption.role"),
                                              tr("hurdle.field.column")])
        self.mapping.setAccessibleName(tr("hurdle.field.columns"))
        prediction_form.addRow(self.mapping)
        self.labels = _combo("hurdleLabels")
        self.labels.setAccessibleName(tr("hurdle.field.labels"))
        prediction_form.addRow(_caption(tr("hurdle.field.labels")), self.labels)
        self.sheet_note = _note(tr("hurdle.hint.mapping" if self.sources else "hurdle.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("hurdle.hint.prediction_changed")))
        self.forms.update({engine.PREDICT_SHEET: (prediction_form, self.sheet),
                           engine.PREDICT_COLUMNS: (prediction_form, self.mapping),
                           engine.PREDICT_LABELS: (prediction_form, self.labels)})

        # ---- Graph
        self.graph = QCheckBox()
        self.graph.setObjectName("hurdleGraph")
        self.graph.setChecked(bool(saved.get(engine.GRAPH, False)))
        self.graph.setAccessibleName(tr("hurdle.field.show_graph"))
        graph_form.addRow(_caption(tr("hurdle.field.show_graph")), self.graph)
        self.graph_note = _note(tr("hurdle.hint.graph"))
        graph_form.addRow(self.graph_note)
        self.graph_row = QSpinBox()
        self.graph_row.setObjectName("hurdleGraphRow")
        self.graph_row.setRange(1, engine.MAX_PREDICTION_ROWS)
        self.graph_row.setValue(self._int(saved.get(engine.GRAPH_ROW), 1, engine.MAX_PREDICTION_ROWS, 1))
        self.graph_row.setAccessibleName(tr("hurdle.field.graph_row"))
        graph_form.addRow(_caption(tr("hurdle.field.graph_row")), self.graph_row)
        self.graph_k = QSpinBox()
        self.graph_k.setObjectName("hurdleGraphK")
        self.graph_k.setRange(1, engine.MAX_K)
        self.graph_k.setValue(self._int(saved.get(engine.GRAPH_K), 1, engine.MAX_K, engine.DEFAULT_K))
        self.graph_k.setAccessibleName(tr("hurdle.field.graph_k"))
        graph_form.addRow(_caption(tr("hurdle.field.graph_k")), self.graph_k)
        self.forms.update({engine.GRAPH: (graph_form, self.graph), engine.GRAPH_ROW: (graph_form, self.graph_row),
                           engine.GRAPH_K: (graph_form, self.graph_k)})

        for form in (data_form, zero_form, count_form, prediction_form, graph_form):
            _stretch(form)
        self.level_choices = {}
        self._block_roles()
        self._sync_dependents()
        self.count.currentIndexChanged.connect(self._roles_changed)
        self.exposure.currentIndexChanged.connect(self._roles_changed)
        for part, table in self.tables.items():
            table.changed.connect(lambda part=part: self._predictors_changed(part))
            self.intercepts[part].toggled.connect(lambda _checked, part=part: self._intercept_changed(part))
        self.levels.changed.connect(lambda: dialog.clear_field_error(engine.BASE_LEVELS))
        self.distribution.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.DISTRIBUTION))
        self.level.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LEVEL))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.labels.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.PREDICT_LABELS))
        self.graph.toggled.connect(self._graph_changed)
        self.graph_row.valueChanged.connect(lambda _value: dialog.clear_field_error(engine.GRAPH_ROW))
        self.graph_k.valueChanged.connect(lambda _value: dialog.clear_field_error(engine.GRAPH_K))
        self._enable()

    @staticmethod
    def _int(value, low, high, default):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return default
        return number if low <= number <= high else default

    def _default_count(self):
        """A first analysis proposes the first numeric column of whole numbers ≥ 0 with zeros and positives."""
        for name in self.columns:
            column = self.data[name]
            if engine.is_text_column(self.data, name):
                continue
            values = column.dropna()
            try:
                numbers = values.astype(float)
            except (TypeError, ValueError):
                continue
            if len(numbers) and (numbers >= 0).all() and (numbers == numbers.round()).all() \
                    and (numbers == 0).any() and (numbers > 0).any():
                return name
        return self.columns[0] if self.columns else ""

    # -- state ---------------------------------------------------------------------------------------------------
    def _count(self):
        return self.count.currentData() or ""

    def _exposure(self):
        return self.exposure.currentData() or ""

    def _chosen(self, part):
        return [] if self.intercepts[part].isChecked() else self.tables[part].chosen()

    def _categorical(self, part):
        return [] if self.intercepts[part].isChecked() else self.tables[part].categorical()

    def _all_predictors(self):
        return list(dict.fromkeys([*self._chosen("zero"), *self._chosen("count")]))

    def _coded(self):
        categorical = set(self._categorical("zero")) | set(self._categorical("count"))
        return [name for name in self._all_predictors()
                if name in categorical or engine.is_text_column(self.data, name)]

    def _block_roles(self):
        blocked = {self._count(), self._exposure()} - {""}
        for table in self.tables.values():
            table.block(blocked)

    def _sync_dependents(self):
        coded = self._coded()
        chosen = self._all_predictors()
        count = self._count()
        columns = [count, *([self._exposure()] if self._exposure() else [])]
        self.level_choices = {name: engine.mnl.proposed_levels(self.data, columns[0], [*columns[1:], *chosen], name)
                              for name in coded} if count else {}
        self._keep_levels()
        self._fill_levels(coded)
        self._fill_mapping(chosen, coded)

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
            box = _combo(f"hurdleLevel{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('hurdle.header.Reference level')}")
            for level in self.level_choices.get(name, ()):
                box.addItem(level, level)
            _select(box, self.base_saved.get(name),
                    missing=lambda level: tr("hurdle.caption.missing_level", level=level))
            box.currentIndexChanged.connect(lambda _index, field=name, widget=box: self._level_picked(field, widget))
            self.levels.put(row, 1, box)
        self.levels.blockSignals(False)
        self.levels.fit_rows(4)
        self.levels.setVisible(bool(coded))
        self.levels_note.setText(tr("hurdle.hint.base_levels" if coded else "hurdle.hint.levels_none"))

    def _level_picked(self, name, box):
        self.base_saved[name] = box.currentData()
        self.dialog.clear_field_error(engine.BASE_LEVELS)

    # -- prediction mapping --------------------------------------------------------------------------------------
    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _keep_mapping(self):
        for row in range(self.mapping.rowCount()):
            name = self.mapping.item(row, 0).text() if self.mapping.item(row, 0) else None
            box = self.mapping.cellWidget(row, 2)
            if name and box is not None:
                self.mapping_saved[name] = box.currentData()

    def _role(self, name):
        zero, count = name in self._chosen("zero"), name in self._chosen("count")
        if zero and count:
            return tr("hurdle.role.both")
        return tr("hurdle.role.zero") if zero else tr("hurdle.role.count")

    def _fill_mapping(self, chosen, coded):
        self._keep_mapping()
        columns = self._sheet_columns()
        variables = [*chosen, *([self._exposure()] if self._exposure() else [])]
        self.mapping.blockSignals(True)
        self.mapping.setRowCount(len(variables))
        for row, name in enumerate(variables):
            self.mapping.text(row, 0, name)
            self.mapping.text(row, 1, tr("hurdle.role.exposure") if name == self._exposure() else self._role(name))
            box = _combo(f"hurdleColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('hurdle.field.column')}")
            box.addItem(tr("hurdle.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = _proposed(name, columns)
            _select(box, wanted, missing=lambda column: tr("hurdle.caption.missing_column", column=column))
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.PREDICT_COLUMNS))
            self.mapping.put(row, 2, box)
        self.mapping.blockSignals(False)
        self.mapping.fit_rows(6)
        previous = self.labels.currentData() if self.labels.count() else self.saved.get(engine.PREDICT_LABELS)
        self.labels.blockSignals(True)
        self.labels.clear()
        self.labels.addItem(tr("hurdle.caption.none"), "")
        for column in columns:
            self.labels.addItem(column, column)
        _select(self.labels, previous or "", missing=lambda column: tr("hurdle.caption.missing_column",
                                                                        column=column))
        self.labels.blockSignals(False)

    def _sheet_changed(self, _index=None):
        self.dialog.clear_field_error(engine.PREDICT_SHEET)
        self.dialog.clear_field_error(engine.GRAPH)
        self._keep_mapping()
        self._fill_mapping(self._all_predictors(), self._coded())
        self._enable()

    # -- reactions -----------------------------------------------------------------------------------------------
    def _roles_changed(self, _index=None):
        for name in (engine.COUNT, engine.EXPOSURE):
            self.dialog.clear_field_error(name)
        self._block_roles()
        self._sync_dependents()

    def _predictors_changed(self, part):
        for name in engine.PARTS[part][:2]:
            self.dialog.clear_field_error(name)
        self._sync_dependents()

    def _intercept_changed(self, part):
        self.dialog.clear_field_error(engine.PARTS[part][0])
        self.dialog.clear_field_error(engine.PARTS[part][2])
        self._sync_dependents()
        self._enable()

    def _graph_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.GRAPH)
        self._enable()

    def _enable(self):
        for part, table in self.tables.items():
            table.setEnabled(not self.intercepts[part].isChecked())
        have_sheet = bool(self.sources)
        self.sheet.setEnabled(have_sheet)
        mapped = have_sheet and bool(self.sheet.currentData())
        self.mapping.setEnabled(mapped)
        self.labels.setEnabled(mapped)
        self.graph.setEnabled(mapped)
        for widget in (self.graph_row, self.graph_k):
            widget.setEnabled(mapped and self.graph.isChecked())
        self.graph_note.setText(tr("hurdle.hint.graph" if mapped else "hurdle.hint.graph_sheet"))

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        number = self.level.text().strip()
        try:
            level = float(decimal_comma(number))
        except ValueError:
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("hurdle.field.level"))) from None
        options = {engine.COUNT: self._count(), engine.DISTRIBUTION: self.distribution.currentData() or engine.POISSON,
                   engine.LEVEL: level}
        if self._exposure():
            options[engine.EXPOSURE] = self._exposure()
        for part, (predictors_field, categorical_field, intercept_field) in engine.PARTS.items():
            options[predictors_field] = self._chosen(part)
            options[categorical_field] = self._categorical(part)
            options[intercept_field] = self.intercepts[part].isChecked()
        coded = self._coded()
        base = {}
        for row in range(self.levels.rowCount()):
            name = self.levels.item(row, 0).text()
            value = self.levels.cellWidget(row, 1).currentData()
            if name in coded and value not in (None, ""):
                base[name] = value
        if base:
            options[engine.BASE_LEVELS] = base
        sheet = self.sheet.currentData()
        if sheet:
            options[engine.PREDICT_SHEET] = sheet
            options[engine.PREDICT_COLUMNS] = {
                self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 2).currentData() or ""
                for row in range(self.mapping.rowCount())}
            if self.labels.currentData():
                options[engine.PREDICT_LABELS] = self.labels.currentData()
        options[engine.GRAPH] = bool(sheet and self.graph.isChecked())
        options[engine.GRAPH_ROW] = self.graph_row.value()
        options[engine.GRAPH_K] = self.graph_k.value()
        return options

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

    # -- errors --------------------------------------------------------------------------------------------------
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
        if isinstance(widget, Grid) and field in (engine.PREDICT_COLUMNS, engine.BASE_LEVELS):
            column = 2 if field == engine.PREDICT_COLUMNS else 1
            inner = [widget.cellWidget(row, column) for row in range(widget.rowCount())]
            inner = [box for box in inner if box is not None]
            if field == engine.PREDICT_COLUMNS:
                inner = [box for box in inner if not box.currentData()] or inner
            if inner:
                inner[0].setFocus()
                return True
        widget.setFocus()
        return True


def _proposed(name, columns):
    """The column the dialog proposes for a variable: the same name, else the same name after a prefix such as
    ``s_`` (case-insensitive); nothing is guessed beyond that."""
    if name in columns:
        return name
    folded = name.casefold()
    for column in columns:
        lowered = column.casefold()
        if lowered == folded or (lowered.endswith("_" + folded) and len(lowered) <= len(folded) + 4):
            return column
    return ""


def attach(dialog, pages, saved):
    """The editor when the dialog shows Hurdle count regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return HurdleEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["HurdleEditor", "attach", "message", "page_specs"]
