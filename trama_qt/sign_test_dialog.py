"""Exact sign test in the Qt analysis dialog.

Two pages hold the recipe: Data (one sample or paired columns, the Values column or First and Second, an optional row
identifier) and Test and interval (threshold δ, alternative, interval level, row detail table). The recipe keeps the
canonical English field names of ``analisi.sign_test``; only the captions are translated. Every choice is saved, also
the column of the design that is not shown. Nothing here counts a sign: the checks of the engine (recipe, columns,
typed numbers) run before the dialog closes, the calculation runs on the worker.
"""
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import sign_test as engine
from analisi.cohen_kappa_options import read_typed
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.sign_test_text import ERROR_PREFIX

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "sign.tab.data"), ("options", "sign.tab.test"))
COLUMN_FIELDS = (engine.VALUES, engine.FIRST, engine.SECOND)


def _number_text(value):
    """A saved typed number as the user reads it: 0 not 0.0, 95 not 95.0; anything else as written."""
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


class SignTestEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if not any(name in saved for name in COLUMN_FIELDS):
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        numeric = engine.numeric_columns(self.data)
        data_form, test_form = pages["variables"], pages["options"]
        self.forms = {}
        self.rows = {}

        # ---- Data
        data_form.addRow(_note(tr("sign.note.data")))
        self.design = _combo("signDesign", contents=26)
        for choice in engine.DESIGNS:
            self.design.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.design, saved.get(engine.DESIGN, engine.DEFAULTS[engine.DESIGN]))
        self.design.setAccessibleName(tr(engine.LABEL_KEYS[engine.DESIGN]))
        data_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.DESIGN])), self.design)
        self.forms[engine.DESIGN] = (data_form, self.design)
        self.columns = {}
        for name, key in ((engine.VALUES, "Values"), (engine.FIRST, "First"), (engine.SECOND, "Second")):
            box = _combo(f"sign{key}")
            for column in numeric:
                box.addItem(column, column)
            _select(box, saved.get(name) or "", missing=lambda column: tr("sign.caption.missing_column",
                                                                          column=column))
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            data_form.addRow(caption, box)
            self.columns[name] = box
            self.rows[name] = (caption, box)
            self.forms[name] = (data_form, box)
        self.identifier = _combo("signIdentifier")
        self.identifier.addItem(tr("sign.caption.none"), "")
        for name in self.data.columns:
            self.identifier.addItem(str(name), str(name))
        _select(self.identifier, saved.get(engine.ID) or "",
                missing=lambda name: tr("sign.caption.missing_column", column=name))
        self.identifier.setAccessibleName(tr(engine.LABEL_KEYS[engine.ID]))
        data_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.ID])), self.identifier)
        self.forms[engine.ID] = (data_form, self.identifier)

        # ---- Test and interval
        self.typed = {}
        threshold = QLineEdit(_number_text(saved.get(engine.THRESHOLD, engine.DEFAULTS[engine.THRESHOLD])))
        threshold.setObjectName("signThreshold")
        threshold.setAccessibleName(tr(engine.LABEL_KEYS[engine.THRESHOLD]))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.THRESHOLD])), threshold)
        self.typed[engine.THRESHOLD] = threshold
        self.forms[engine.THRESHOLD] = (test_form, threshold)
        self.alternative = _combo("signAlternative", contents=26)
        for choice in engine.ALTERNATIVES:
            self.alternative.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.alternative, saved.get(engine.ALTERNATIVE, engine.DEFAULTS[engine.ALTERNATIVE]))
        self.alternative.setAccessibleName(tr(engine.LABEL_KEYS[engine.ALTERNATIVE]))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.ALTERNATIVE])), self.alternative)
        self.forms[engine.ALTERNATIVE] = (test_form, self.alternative)
        test_form.addRow(_note(tr("sign.note.test")))
        level = QLineEdit(_number_text(saved.get(engine.LEVEL, engine.DEFAULTS[engine.LEVEL])))
        level.setObjectName("signLevel")
        level.setAccessibleName(tr(engine.LABEL_KEYS[engine.LEVEL]))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.LEVEL])), level)
        self.typed[engine.LEVEL] = level
        self.forms[engine.LEVEL] = (test_form, level)
        test_form.addRow(_note(tr("sign.note.interval")))
        self.detail = QCheckBox()
        self.detail.setObjectName("signDetail")
        self.detail.setAccessibleName(tr(engine.LABEL_KEYS[engine.DETAIL]))
        self.detail.setChecked(bool(saved.get(engine.DETAIL, engine.DEFAULTS[engine.DETAIL])))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.DETAIL])), self.detail)
        test_form.addRow(_note(tr("sign.note.detail")))
        self.forms[engine.DETAIL] = (test_form, self.detail)
        for form in (data_form, test_form):
            _stretch(form)

        self.design.currentIndexChanged.connect(lambda _index: self._design_changed())
        for name, box in self.columns.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        self.identifier.currentIndexChanged.connect(lambda _index: self._changed(engine.ID))
        self.alternative.currentIndexChanged.connect(lambda _index: self._changed(engine.ALTERNATIVE))
        for name, edit in self.typed.items():
            edit.textChanged.connect(lambda _text, field=name: self._changed(field))
        self.detail.toggled.connect(lambda _checked: self._changed(engine.DETAIL))
        self._refresh()

    # -- reactions -----------------------------------------------------------------------------------------------
    def paired(self):
        return self.design.currentData() == engine.PAIRED

    def _design_changed(self):
        for name in (engine.DESIGN, *COLUMN_FIELDS, engine.ID):
            self.dialog.clear_field_error(name)
        self._refresh()

    def _changed(self, field):
        self.dialog.clear_field_error(field)
        if field in COLUMN_FIELDS:
            for name in (*COLUMN_FIELDS, engine.ID):  # 'same column' and 'reused' name two fields
                self.dialog.clear_field_error(name)

    def _refresh(self):
        paired = self.paired()
        for name, (caption, box) in self.rows.items():
            shown = paired if name != engine.VALUES else not paired
            caption.setVisible(shown)
            box.setVisible(shown)

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.DESIGN: self.design.currentData()}
        for name, box in self.columns.items():  # every column is kept, also those of the other design
            if box.currentData():
                options[name] = box.currentData()
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        for name, edit in self.typed.items():
            options[name] = read_typed(edit.text())  # kept as typed; the engine refuses it on its field
        options[engine.ALTERNATIVE] = self.alternative.currentData()
        options[engine.DETAIL] = self.detail.isChecked()
        return options

    def check(self, options):
        """The checks that need no count: recipe, columns and typed numbers."""
        engine.read_settings(self.data, options)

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
    """The editor when the dialog shows the exact sign test, else None."""
    if dialog.method != engine.METHOD:
        return None
    return SignTestEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, "limit": localized_count,
                                                             "count": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["SignTestEditor", "attach", "message", "page_specs"]
