"""Pitman–Morgan paired variances in the Qt analysis dialog."""
import pandas as pd
from PySide6.QtWidgets import QCheckBox

from analisi import pitman_morgan as engine
from analisi.i18n import tr, translate_message

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "pm.tab.data"), ("options", "pm.tab.test"))


def _columns(frame, numeric_only):
    names = []
    for name in frame.columns:
        if isinstance(frame[name], pd.DataFrame):
            continue
        if numeric_only and not (pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])):
            continue
        names.append(str(name))
    return names


class PitmanMorganEditor:
    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if not any(name in saved for name in engine.DATA_FIELDS):
            saved = {**engine.defaults(self.data), **saved}
        data_form, test_form = pages["variables"], pages["options"]
        self.forms = {}
        self.rows = {}
        data_form.addRow(_note(tr("pm.note.dialog")))
        numeric = _columns(self.data, True)
        self.columns = {}
        for name, key, pool in ((engine.X, "X", numeric), (engine.Y, "Y", numeric)):
            box = _combo(f"pm{key}")
            for column in pool:
                box.addItem(column, column)
            _select(box, saved.get(name) or "", missing=lambda column: tr("pm.error.missing", name=column))
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            data_form.addRow(caption, box)
            self.columns[name] = box
            self.forms[name] = (data_form, box)
        self.identifier = _combo("pmId")
        self.identifier.addItem("", None)
        for column in _columns(self.data, False):
            self.identifier.addItem(column, column)
        _select(self.identifier, saved.get(engine.ID) or "", missing=lambda column: tr("pm.error.missing", name=column))
        self.identifier.setAccessibleName(tr(engine.LABEL_KEYS[engine.ID]))
        data_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.ID])), self.identifier)
        self.forms[engine.ID] = (data_form, self.identifier)

        self.alternative = _combo("pmAlternative", contents=24)
        for choice in engine.ALTERNATIVES:
            self.alternative.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.alternative, saved.get(engine.ALTERNATIVE, engine.TWO_SIDED))
        self.alternative.setAccessibleName(tr(engine.LABEL_KEYS[engine.ALTERNATIVE]))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.ALTERNATIVE])), self.alternative)
        self.forms[engine.ALTERNATIVE] = (test_form, self.alternative)
        self.graph = QCheckBox(tr(engine.LABEL_KEYS[engine.SHOW_GRAPH]))
        self.graph.setObjectName("pmGraph")
        self.graph.setChecked(bool(saved.get(engine.SHOW_GRAPH, True)))
        test_form.addRow(self.graph)
        self.forms[engine.SHOW_GRAPH] = (test_form, self.graph)
        for form in (data_form, test_form):
            _stretch(form)
        for name, box in self.columns.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self.dialog.clear_field_error(field))

    def options(self):
        options = {
            engine.X: self.columns[engine.X].currentData(),
            engine.Y: self.columns[engine.Y].currentData(),
            engine.ALTERNATIVE: self.alternative.currentData(),
            engine.SHOW_GRAPH: self.graph.isChecked(),
        }
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        return options

    def check(self, options):
        engine.check_options(self.data, options)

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
    if dialog.method != engine.METHOD:
        return None
    return PitmanMorganEditor(dialog, pages, saved)


def message(error, field=None):
    return translate_message(str(error), "pm.error.")


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["PitmanMorganEditor", "attach", "message", "page_specs"]
