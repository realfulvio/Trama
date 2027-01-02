"""Theil–Sen regression in the Qt analysis dialog.

Two pages hold the recipe: Data (X, Y, optional row identifier, usable-pair summary) and Model
(intercept method, confidence level, linked graph). The level accepts a decimal comma. Nothing
here fits: the cheap checks run before the dialog closes, the fit runs on the worker.
"""
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import theil_sen as engine
from analisi.i18n import tr, translate_message, ui

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "theil.tab.data"), ("options", "theil.tab.model"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


def _number_text(value):
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


class TheilSenEditor:
    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        names = [str(name) for name in self.data.columns]
        data_form, model_form = pages["variables"], pages["options"]
        self.forms = {}
        self.x = _combo("theilX")
        self.y = _combo("theilY")
        self.identifier = _combo("theilIdentifier")
        for box in (self.x, self.y):
            for name in names:
                box.addItem(name, name)
        self.identifier.addItem(tr("theil.caption.none"), "")
        for name in names:
            self.identifier.addItem(name, name)
        saved_x = saved.get(engine.X) or (names[0] if names else "")
        saved_y = saved.get(engine.Y) or (names[1] if len(names) > 1 else (names[0] if names else ""))
        _select(self.x, saved_x, missing=lambda column: tr("theil.caption.missing_column", column=column))
        _select(self.y, saved_y, missing=lambda column: tr("theil.caption.missing_column", column=column))
        identifier = saved.get(engine.ID) or ""
        if identifier == "Optional":
            identifier = ""
        _select(self.identifier, identifier, missing=lambda column: tr("theil.caption.missing_column", column=column))
        self.intercept = _combo("theilIntercept", contents=16)
        self.intercept.addItem(tr("theil.choice.separate"), engine.SEPARATE)
        self.intercept.addItem(tr("theil.choice.joint"), engine.JOINT)
        _select(self.intercept, saved.get(engine.INTERCEPT, engine.SEPARATE))
        self.level = QLineEdit(_number_text(saved.get(engine.LEVEL, 95.0)))
        self.level.setObjectName("theilLevel")
        self.graph = QCheckBox()
        self.graph.setObjectName("theilGraph")
        self.graph.setChecked(bool(saved.get(engine.GRAPH, True)))
        self.summary = _note("")
        for form, field, caption, widget in (
            (data_form, engine.X, "theil.field.x", self.x),
            (data_form, engine.Y, "theil.field.y", self.y),
            (data_form, engine.ID, "theil.field.id", self.identifier),
            (model_form, engine.INTERCEPT, "theil.field.intercept", self.intercept),
            (model_form, engine.LEVEL, "theil.field.level", self.level),
            (model_form, engine.GRAPH, "theil.field.graph", self.graph),
        ):
            widget.setAccessibleName(tr(caption))
            form.addRow(_caption(tr(caption)), widget)
            self.forms[field] = form, widget
            dialog.rows[field] = _caption(tr(caption)), widget
        data_form.addRow(self.summary)
        model_form.addRow(_note(tr("theil.note")))
        for form in (data_form, model_form):
            _stretch(form)
        self.x.currentIndexChanged.connect(self._refresh)
        self.y.currentIndexChanged.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        used, omitted = engine.usable_summary(self.data, {engine.X: self.x.currentData(), engine.Y: self.y.currentData()})
        self.summary.setText(tr("theil.summary", used=used, omitted=omitted))

    def options(self):
        identifier = self.identifier.currentData() or ""
        return {
            engine.X: self.x.currentData() or "",
            engine.Y: self.y.currentData() or "",
            engine.ID: identifier if identifier else "Optional",
            engine.INTERCEPT: self.intercept.currentData() or engine.SEPARATE,
            engine.LEVEL: self.level.text().strip(),
            engine.GRAPH: self.graph.isChecked(),
        }

    def check(self, options):
        engine.check_dialog_options(self.data, options)
        engine.read_level(options.get(engine.LEVEL, 95.0))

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
        if isinstance(widget, QLineEdit):
            widget.selectAll()
        return True


def attach(dialog, pages, saved):
    return TheilSenEditor(dialog, pages, saved) if dialog.method == engine.METHOD else None


def message(error, field=None):
    shown = translate_message(error, engine.ERROR_PREFIX)
    return ui(shown) if shown == str(error) else shown
