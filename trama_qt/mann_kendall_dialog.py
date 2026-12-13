"""Mann–Kendall trend in the Qt analysis dialog.

Two pages hold the recipe: Data (response, optional time, optional row identifier) and Trend (p-value method,
alternative, Sen slope). The recipe keeps the canonical English field names of ``analisi.mann_kendall``; only the
captions are translated. The checks of the engine (recipe, equal times, at least three complete pairs) run before
the dialog closes. The statistic and the slope run on the worker.
"""
from PySide6.QtWidgets import QCheckBox

from analisi import mann_kendall as engine
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.mann_kendall_text import ERROR_PREFIX

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "mk.tab.data"), ("options", "mk.tab.test"))


class MannKendallEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.RESPONSE not in saved:
            saved = {**engine.defaults(self.data), **saved}
        numeric = engine.numeric_columns(self.data)
        data_form, test_form = pages["variables"], pages["options"]
        self.forms = {}

        data_form.addRow(_note(tr("mk.note.data")))
        self.response = _combo("mkResponse")
        for column in numeric:
            self.response.addItem(column, column)
        _select(self.response, saved.get(engine.RESPONSE) or "",
                missing=lambda column: tr("mk.caption.missing_column", column=column))
        self.response.setAccessibleName(tr(engine.LABEL_KEYS[engine.RESPONSE]))
        data_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.RESPONSE])), self.response)
        self.forms[engine.RESPONSE] = (data_form, self.response)

        self.time = _combo("mkTime")
        self.time.addItem(tr("mk.caption.none"), "")
        for column in numeric:
            self.time.addItem(column, column)
        _select(self.time, saved.get(engine.TIME) or "",
                missing=lambda column: tr("mk.caption.missing_column", column=column))
        self.time.setAccessibleName(tr(engine.LABEL_KEYS[engine.TIME]))
        data_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.TIME])), self.time)
        self.forms[engine.TIME] = (data_form, self.time)

        self.identifier = _combo("mkIdentifier")
        self.identifier.addItem(tr("mk.caption.none"), "")
        for name in self.data.columns:
            self.identifier.addItem(str(name), str(name))
        _select(self.identifier, saved.get(engine.ID) or "",
                missing=lambda name: tr("mk.caption.missing_column", column=name))
        self.identifier.setAccessibleName(tr(engine.LABEL_KEYS[engine.ID]))
        data_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.ID])), self.identifier)
        self.forms[engine.ID] = (data_form, self.identifier)

        test_form.addRow(_note(tr("mk.note.test")))
        self.method = _combo("mkMethod", contents=26)
        for choice in engine.P_METHODS:
            self.method.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.method, saved.get(engine.P_METHOD, engine.DEFAULTS[engine.P_METHOD]))
        self.method.setAccessibleName(tr(engine.LABEL_KEYS[engine.P_METHOD]))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.P_METHOD])), self.method)
        self.forms[engine.P_METHOD] = (test_form, self.method)

        self.alternative = _combo("mkAlternative", contents=26)
        for choice in engine.ALTERNATIVES:
            self.alternative.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.alternative, saved.get(engine.ALTERNATIVE, engine.DEFAULTS[engine.ALTERNATIVE]))
        self.alternative.setAccessibleName(tr(engine.LABEL_KEYS[engine.ALTERNATIVE]))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.ALTERNATIVE])), self.alternative)
        self.forms[engine.ALTERNATIVE] = (test_form, self.alternative)

        self.sen = QCheckBox()
        self.sen.setObjectName("mkSen")
        self.sen.setAccessibleName(tr(engine.LABEL_KEYS[engine.SEN]))
        self.sen.setChecked(bool(saved.get(engine.SEN, engine.DEFAULTS[engine.SEN])))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.SEN])), self.sen)
        self.forms[engine.SEN] = (test_form, self.sen)
        test_form.addRow(_note(tr("mk.note.sen")))
        test_form.addRow(_note(tr("mk.note.dependence")))
        for form in (data_form, test_form):
            _stretch(form)

        self.response.currentIndexChanged.connect(lambda _index: self._changed(engine.RESPONSE))
        self.time.currentIndexChanged.connect(lambda _index: self._changed(engine.TIME))
        self.identifier.currentIndexChanged.connect(lambda _index: self._changed(engine.ID))
        self.method.currentIndexChanged.connect(lambda _index: self._changed(engine.P_METHOD))
        self.alternative.currentIndexChanged.connect(lambda _index: self._changed(engine.ALTERNATIVE))
        self.sen.toggled.connect(lambda _checked: self._changed(engine.SEN))

    def _changed(self, field):
        self.dialog.clear_field_error(field)
        if field in (engine.RESPONSE, engine.TIME):
            self.dialog.clear_field_error(engine.TIME)
            self.dialog.clear_field_error(engine.RESPONSE)

    def options(self):
        options = {}
        if self.response.currentData():
            options[engine.RESPONSE] = self.response.currentData()
        if self.time.currentData():
            options[engine.TIME] = self.time.currentData()
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        options[engine.P_METHOD] = self.method.currentData()
        options[engine.ALTERNATIVE] = self.alternative.currentData()
        options[engine.SEN] = self.sen.isChecked()
        return options

    def check(self, options):
        """Recipe, equal times and the minimum number of pairs. The statistic runs on the worker."""
        engine.validate(self.data, options)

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
    """The editor when the dialog shows the Mann–Kendall trend, else None."""
    if dialog.method != engine.METHOD:
        return None
    return MannKendallEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, "count": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["MannKendallEditor", "attach", "message", "page_specs"]
