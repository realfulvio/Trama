"""Shewhart control charts in the Qt analysis dialog.

Two pages hold the recipe: Data (chart, measurement, phase column with its reference and monitoring levels, order,
row identifier, and for X̄–R the subgroup column and its size n) and Options (the optional run rule, with the notes on
how the limits are estimated and what a signal is). The recipe keeps the canonical English field names of
``analisi.control_chart``; only the captions are translated. Every choice is saved, also the subgroup fields of an
I–MR chart. The checks of the engine (recipe, sequence, phases, subgroups and whether the limits can be estimated) run
before the dialog closes; the tables are built on the worker.
"""
from PySide6.QtWidgets import QCheckBox, QSpinBox

from analisi import control_chart as engine
from analisi.control_chart_text import ERROR_PREFIX
from analisi.i18n import localized_count, tr, translate_message, ui

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "spc.tab.data"), ("options", "spc.tab.options"))
SUBGROUP_FIELDS = (engine.SUBGROUP, engine.SIZE)


class ControlChartEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.VALUES not in saved:
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        self.saved = saved
        columns = [str(name) for name in self.data.columns]
        data_form, options_form = pages["variables"], pages["options"]
        self.forms, self.rows = {}, {}
        missing_column = lambda column: tr("spc.caption.missing_column", column=column)  # noqa: E731

        def row(form, name, widget):
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            widget.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            form.addRow(caption, widget)
            self.forms[name] = (form, widget)
            self.rows[name] = (caption, widget)

        # ---- Data
        data_form.addRow(_note(tr("spc.note.data")))
        self.chart = _combo("spcChart", contents=30)
        for choice in engine.CHARTS:
            self.chart.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.chart, saved.get(engine.CHART, engine.DEFAULTS[engine.CHART]))
        row(data_form, engine.CHART, self.chart)
        self.values = _combo("spcValues")
        for column in engine.numeric_columns(self.data):
            self.values.addItem(column, column)
        _select(self.values, saved.get(engine.VALUES) or "", missing=missing_column)
        row(data_form, engine.VALUES, self.values)
        self.phase = _combo("spcPhase")
        for column in columns:
            self.phase.addItem(column, column)
        _select(self.phase, saved.get(engine.PHASE) or "", missing=missing_column)
        row(data_form, engine.PHASE, self.phase)
        self.levels = {}
        for name, key in ((engine.REFERENCE, "Reference"), (engine.MONITORING, "Monitoring")):
            box = _combo(f"spc{key}")
            self.levels[name] = box
            row(data_form, name, box)
        self._fill_levels({engine.REFERENCE: saved.get(engine.REFERENCE), engine.MONITORING: saved.get(engine.MONITORING)})
        self.order = _combo("spcOrder")
        self.order.addItem(tr("spc.choice.sheet_order"), engine.SHEET_ORDER)
        for column in engine.order_columns(self.data):
            self.order.addItem(column, column)
        _select(self.order, saved.get(engine.ORDER) or engine.SHEET_ORDER, missing=missing_column)
        row(data_form, engine.ORDER, self.order)
        self.identifier = _combo("spcIdentifier")
        self.identifier.addItem(tr("spc.caption.none"), "")
        for column in columns:
            self.identifier.addItem(column, column)
        _select(self.identifier, saved.get(engine.ID) or "", missing=missing_column)
        row(data_form, engine.ID, self.identifier)
        self.subgroup = _combo("spcSubgroup")
        for column in columns:
            self.subgroup.addItem(column, column)
        _select(self.subgroup, saved.get(engine.SUBGROUP) or "", missing=missing_column)
        row(data_form, engine.SUBGROUP, self.subgroup)
        self.size = QSpinBox()
        self.size.setObjectName("spcSize")
        self.size.setRange(engine.MIN_SIZE, engine.MAX_SIZE)
        size = engine._whole(saved.get(engine.SIZE, engine.DEFAULTS[engine.SIZE]))
        self.size.setValue(size if size is not None else engine.DEFAULTS[engine.SIZE])
        row(data_form, engine.SIZE, self.size)
        self.subgroup_note = _note(tr("spc.note.subgroup"))
        data_form.addRow(self.subgroup_note)

        # ---- Options
        options_form.addRow(_note(tr("spc.note.limits")))
        options_form.addRow(_note(tr("spc.note.rules")))
        self.rule8 = QCheckBox(tr(engine.LABEL_KEYS[engine.RULE8]))
        self.rule8.setObjectName("spcRule8")
        self.rule8.setAccessibleName(tr(engine.LABEL_KEYS[engine.RULE8]))
        self.rule8.setChecked(bool(saved.get(engine.RULE8, engine.DEFAULTS[engine.RULE8])))
        options_form.addRow(self.rule8)
        self.forms[engine.RULE8] = (options_form, self.rule8)
        for form in (data_form, options_form):
            _stretch(form)

        self.chart.currentIndexChanged.connect(lambda _index: self._chart_changed())
        self.phase.currentIndexChanged.connect(lambda _index: self._phase_changed())
        for name, box in ((engine.VALUES, self.values), (engine.ORDER, self.order), (engine.ID, self.identifier),
                          (engine.SUBGROUP, self.subgroup), *self.levels.items()):
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        self.size.valueChanged.connect(lambda _value: self._changed(engine.SIZE))
        self.rule8.toggled.connect(lambda _checked: self._changed(engine.RULE8))
        self._refresh()

    # -- reactions -----------------------------------------------------------------------------------------------
    def subgrouped(self):
        return self.chart.currentData() == engine.XBAR

    def _fill_levels(self, wanted):
        column = self.phase.currentData()
        texts = engine.levels(self.data, column) if column in self.data.columns else []
        for position, (name, box) in enumerate(self.levels.items()):
            box.blockSignals(True)
            box.clear()
            for text in texts:
                box.addItem(text, text)
            value = wanted.get(name)
            if value is None or value == "":
                value = texts[position] if len(texts) > position else ""
            _select(box, value, missing=lambda level: tr("spc.caption.missing_level", level=level))
            box.blockSignals(False)

    def _chart_changed(self):
        for name in (engine.CHART, *SUBGROUP_FIELDS, engine.VALUES):
            self.dialog.clear_field_error(name)
        self._refresh()

    def _phase_changed(self):
        for name in (engine.PHASE, engine.REFERENCE, engine.MONITORING):
            self.dialog.clear_field_error(name)
        self._fill_levels({})

    def _changed(self, field):
        self.dialog.clear_field_error(field)
        if field in self.levels:
            for name in self.levels:
                self.dialog.clear_field_error(name)
        self.dialog.clear_field_error(engine.PHASE)  # the order or a level can repair a sequence problem

    def _refresh(self):
        shown = self.subgrouped()
        for name in SUBGROUP_FIELDS:
            caption, widget = self.rows[name]
            caption.setVisible(shown)
            widget.setVisible(shown)
        self.subgroup_note.setVisible(shown)

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.CHART: self.chart.currentData()}
        for name, box in ((engine.VALUES, self.values), (engine.PHASE, self.phase), *self.levels.items(),
                          (engine.SUBGROUP, self.subgroup)):
            if box.currentData():
                options[name] = box.currentData()
        options[engine.ORDER] = self.order.currentData() or engine.SHEET_ORDER
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        options[engine.SIZE] = self.size.value()
        options[engine.RULE8] = self.rule8.isChecked()
        options[engine.LINKED] = True  # the two charts are added once (only those missing); the project drops it
        return options

    def check(self, options):
        """Every check of the input, the estimability of the limits included; no table is built."""
        engine.check(self.data, options)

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
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the control charts, else None."""
    if dialog.method != engine.METHOD:
        return None
    return ControlChartEditor(dialog, pages, saved)


def _caption_of(text):
    key = engine.NAME_KEYS.get(text) or engine.LABEL_KEYS.get(text)
    return tr(key) if key else text


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    shown = translate_message(error, ERROR_PREFIX, convert={"field": _caption_of, "limit": localized_count,
                                                             "count": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["ControlChartEditor", "attach", "message", "page_specs"]
