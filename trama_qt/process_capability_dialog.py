"""Process capability in the Qt analysis dialog.

Two pages hold the recipe: Data (measurement, subgroup, optional row identifier) and Specification (LSL, USL, unit and
whether the linked histogram is added, with the notes on what the indices use and what they do not say). The recipe
keeps the canonical English field names of ``analisi.process_capability``; only the captions are translated. The
limits are shown with every digit and the separator of the language, and accept a decimal comma. The checks of the
engine (recipe and the number of valid measurements) run before the dialog closes, the field in error gets a border in
the theme's error colour and the focus; the tables are built on the worker.
"""
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import process_capability as engine
from analisi.i18n import active_language, localized_count, tr, translate_message, ui
from analisi.process_capability_text import ERROR_PREFIX

from . import theme
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "pcap.tab.data"), ("options", "pcap.tab.specification"))


def shown_number(value):
    """A saved number as the field shows it: every digit, with a decimal comma in Italian."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    text = engine.number_text(value)
    return text.replace(".", ",") if active_language() == "it" else text


class CapabilityEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, checks, focus, field marks and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.VALUES not in saved:
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        self.saved = saved
        columns = [str(name) for name in self.data.columns]
        data_form, spec_form = pages["variables"], pages["options"]
        self.forms, self.marked = {}, set()
        missing_column = lambda column: tr("pcap.caption.missing_column", column=column)  # noqa: E731

        def row(form, name, widget):
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            caption.setBuddy(widget)
            widget.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            form.addRow(caption, widget)
            self.forms[name] = (form, widget)

        # ---- Data
        data_form.addRow(_note(tr("pcap.note.data")))
        self.values = _combo("pcapValues")
        for column in engine.numeric_columns(self.data):
            self.values.addItem(column, column)
        _select(self.values, saved.get(engine.VALUES) or "", missing=missing_column)
        row(data_form, engine.VALUES, self.values)
        self.subgroup = _combo("pcapSubgroup")
        for column in columns:
            self.subgroup.addItem(column, column)
        _select(self.subgroup, saved.get(engine.SUBGROUP) or "", missing=missing_column)
        row(data_form, engine.SUBGROUP, self.subgroup)
        self.identifier = _combo("pcapIdentifier")
        self.identifier.addItem(tr("pcap.caption.none"), "")
        for column in columns:
            self.identifier.addItem(column, column)
        _select(self.identifier, saved.get(engine.ID) or "", missing=missing_column)
        row(data_form, engine.ID, self.identifier)

        # ---- Specification
        spec_form.addRow(_note(tr("pcap.note.limits")))
        self.limits = {}
        for name, object_name in ((engine.LSL, "pcapLSL"), (engine.USL, "pcapUSL")):
            edit = QLineEdit(shown_number(saved.get(name)))
            edit.setObjectName(object_name)
            edit.setPlaceholderText(tr("pcap.placeholder.limit"))
            row(spec_form, name, edit)
            self.limits[name] = edit
        self.unit = QLineEdit(str(saved.get(engine.UNIT) or ""))
        self.unit.setObjectName("pcapUnit")
        self.unit.setMaxLength(engine.MAX_UNIT)
        self.unit.setPlaceholderText(tr("pcap.placeholder.unit"))
        row(spec_form, engine.UNIT, self.unit)
        self.histogram = QCheckBox(tr(engine.LABEL_KEYS[engine.HISTOGRAM]))
        self.histogram.setObjectName("pcapHistogram")
        self.histogram.setAccessibleName(tr(engine.LABEL_KEYS[engine.HISTOGRAM]))
        self.histogram.setChecked(bool(saved.get(engine.HISTOGRAM, engine.DEFAULTS[engine.HISTOGRAM])))
        spec_form.addRow(self.histogram)
        self.forms[engine.HISTOGRAM] = (spec_form, self.histogram)
        spec_form.addRow(_note(tr("pcap.note.indices")))
        for form in (data_form, spec_form):
            _stretch(form)

        for name, box in ((engine.VALUES, self.values), (engine.SUBGROUP, self.subgroup),
                          (engine.ID, self.identifier)):
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        for name, edit in self.limits.items():
            edit.textEdited.connect(lambda _text, field=name: self._changed(field))
        self.unit.textEdited.connect(lambda _text: self._changed(engine.UNIT))
        self.histogram.toggled.connect(lambda _checked: self._changed(engine.HISTOGRAM))

    # -- reactions -----------------------------------------------------------------------------------------------
    def _changed(self, field):
        related = {engine.LSL: (engine.LSL, engine.USL), engine.USL: (engine.LSL, engine.USL),
                   engine.VALUES: engine.COLUMN_FIELDS, engine.SUBGROUP: engine.COLUMN_FIELDS,
                   engine.ID: engine.COLUMN_FIELDS}.get(field, (field,))
        for name in related:
            self.dialog.clear_field_error(name)
            self._mark(name, False)

    def _mark(self, field, on):
        """A border in the theme's error colour on the field in error (removed when it changes)."""
        target = self.forms.get(field)
        if target is None:
            return
        widget = target[1]
        if on:
            self.marked.add(field)
            widget.setProperty("invalid", True)
            widget.setStyleSheet(f"border: 1px solid {theme.T['error']}; border-radius: 0px;")
        elif field in self.marked:
            self.marked.discard(field)
            widget.setProperty("invalid", False)
            widget.setStyleSheet("")

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {}
        for name, box in ((engine.VALUES, self.values), (engine.SUBGROUP, self.subgroup)):
            if box.currentData():
                options[name] = box.currentData()
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        for name, edit in self.limits.items():
            value = engine.number(edit.text())
            if value is not None:
                options[name] = value  # a text that is not a number stays text: the engine refuses it on its field
        options[engine.UNIT] = self.unit.text().strip()
        options[engine.HISTOGRAM] = self.histogram.isChecked()
        if self.histogram.isChecked():
            options[engine.LINKED] = True  # the histogram is added once (if missing); the project drops the request
        return options

    def check(self, options):
        """Every check of the input; no table is built."""
        for name in list(self.marked):
            self._mark(name, False)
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
        self._mark(field, True)
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows process capability, else None."""
    if dialog.method != engine.METHOD:
        return None
    return CapabilityEditor(dialog, pages, saved)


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


__all__ = ["CapabilityEditor", "attach", "message", "page_specs", "shown_number"]
