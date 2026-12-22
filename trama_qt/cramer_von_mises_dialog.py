"""Two-sample Cramér–von Mises test in the Qt analysis dialog.

The recipe keeps the English field names of ``analisi.cramer_von_mises``. The permutation tail runs on the worker.
"""
import pandas as pd
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import cramer_von_mises as engine
from analisi.cohen_kappa_options import read_typed
from analisi.i18n import tr, translate_message

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "cvm.tab.data"), ("options", "cvm.tab.inference"))


def _number_text(value):
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


def _numeric(frame):
    return [str(name) for name in frame.columns if not isinstance(frame[name], pd.DataFrame)
            and pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]


class CramerVonMisesEditor:
    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if not any(name in saved for name in engine.DATA_FIELDS):
            saved = {**engine.defaults(self.data), **saved}
        data_form, test_form = pages["variables"], pages["options"]
        self.forms = {}
        numeric = _numeric(self.data)
        columns = [str(name) for name in self.data.columns if not isinstance(self.data[name], pd.DataFrame)]

        data_form.addRow(_note(tr("cvm.note.dialog")))
        self.format = _combo("cvmFormat", contents=28)
        for choice in (engine.COLUMNS, engine.GROUPED):
            self.format.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.format, saved.get(engine.INPUT, engine.COLUMNS))
        self.format.setAccessibleName(tr(engine.LABEL_KEYS[engine.INPUT]))
        data_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.INPUT])), self.format)
        self.forms[engine.INPUT] = (data_form, self.format)

        self.columns = {}
        self.rows = {}
        for name, key, pool in (
                (engine.FIRST, "First", numeric), (engine.SECOND, "Second", numeric),
                (engine.RESPONSE, "Response", numeric), (engine.GROUP, "Group", columns)):
            box = _combo(f"cvm{key}")
            for column in pool:
                box.addItem(column, column)
            _select(box, saved.get(name) or "", missing=lambda column: tr("cvm.error.missing", name=column))
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            data_form.addRow(caption, box)
            self.columns[name] = box
            self.rows[name] = (caption, box)
            self.forms[name] = (data_form, box)

        self.first_group = _combo("cvmFirstGroup", contents=24)
        self.first_group.setAccessibleName(tr(engine.LABEL_KEYS[engine.FIRST_GROUP]))
        caption = _caption(tr(engine.LABEL_KEYS[engine.FIRST_GROUP]))
        data_form.addRow(caption, self.first_group)
        self.rows[engine.FIRST_GROUP] = (caption, self.first_group)
        self.forms[engine.FIRST_GROUP] = (data_form, self.first_group)
        self._saved_group = saved.get(engine.FIRST_GROUP)

        self.method = _combo("cvmMethod", contents=24)
        for choice in (engine.AUTOMATIC, engine.EXACT, engine.MONTE_CARLO):
            self.method.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.method, saved.get(engine.P_METHOD, engine.AUTOMATIC))
        self.method.setAccessibleName(tr(engine.LABEL_KEYS[engine.P_METHOD]))
        test_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.P_METHOD])), self.method)
        self.forms[engine.P_METHOD] = (test_form, self.method)

        self.typed = {}
        for name, default in ((engine.REPLICATIONS, engine.DEFAULT_REPLICATIONS), (engine.SEED, 1)):
            edit = QLineEdit(_number_text(saved.get(name, default)))
            edit.setObjectName("cvm" + name)
            edit.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            test_form.addRow(caption, edit)
            self.typed[name] = edit
            self.rows[name] = (caption, edit)
            self.forms[name] = (test_form, edit)

        self.graph = QCheckBox(tr(engine.LABEL_KEYS[engine.SHOW_GRAPH]))
        self.graph.setObjectName("cvmGraph")
        self.graph.setChecked(bool(saved.get(engine.SHOW_GRAPH, True)))
        test_form.addRow(self.graph)
        self.forms[engine.SHOW_GRAPH] = (test_form, self.graph)
        for form in (data_form, test_form):
            _stretch(form)

        self.format.currentIndexChanged.connect(self._refresh)
        self.method.currentIndexChanged.connect(self._refresh)
        self.columns[engine.GROUP].currentIndexChanged.connect(self._refresh_levels)
        for name, box in self.columns.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self.dialog.clear_field_error(field))
        self.first_group.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.FIRST_GROUP))
        for name, edit in self.typed.items():
            edit.textChanged.connect(lambda _text, field=name: self.dialog.clear_field_error(field))
        self._refresh_levels()
        self._refresh()

    def _refresh_levels(self):
        column = self.columns[engine.GROUP].currentData()
        current = self.first_group.currentData() or self._saved_group
        self.first_group.blockSignals(True)
        self.first_group.clear()
        for level in engine.group_levels(self.data, column):
            self.first_group.addItem(str(level), level)
        if current and self.first_group.findData(current) < 0:
            self.first_group.addItem(str(current), current)
        _select(self.first_group, current or "")
        self.first_group.blockSignals(False)
        self._saved_group = None

    def _refresh(self, _index=None):
        shown = engine.visibility(self.format.currentData(), self.method.currentData())
        for name, (caption, widget) in self.rows.items():
            visible = shown.get(name, True)
            caption.setVisible(visible)
            widget.setVisible(visible)
        self.dialog.clear_field_error(engine.INPUT)

    def options(self):
        options = {
            engine.INPUT: self.format.currentData(),
            engine.P_METHOD: self.method.currentData(),
            engine.SHOW_GRAPH: self.graph.isChecked(),
        }
        for name, box in self.columns.items():
            if box.currentData():
                options[name] = box.currentData()
        if self.first_group.currentData():
            options[engine.FIRST_GROUP] = self.first_group.currentData()
        for name, edit in self.typed.items():
            options[name] = read_typed(edit.text())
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
    return CramerVonMisesEditor(dialog, pages, saved)


def message(error, field=None):
    shown = translate_message(str(error), "cvm.error.")
    return shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["CramerVonMisesEditor", "attach", "message", "page_specs"]
