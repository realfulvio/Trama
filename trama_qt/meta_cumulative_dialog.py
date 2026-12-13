"""The Cumulative page of Meta-analysis of effect estimates in the Qt analysis dialog.

One optional page: the switch, the order (sheet order or a numeric column, ascending or descending) and the request
for the linked cumulative graph. The model of the Options page is kept as chosen. A meta-analysis that never turned the
mode on writes none of these keys, so older recipes and results stay byte for byte the same. With a subgroup column the
page is disabled and an information banner says why.

The page computes nothing: the checks of the engine (``meta_analysis.check_options``, which reads the order cells of
the studies used) run before the dialog closes and the steps are pooled on the worker.
"""
from PySide6.QtWidgets import QCheckBox

from analisi import meta_analysis as base
from analisi import meta_cumulative as engine
from analisi.i18n import localized_count, tr, translate_message, ui

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGE = "cumulative"


def page_specs(method):
    """The extra page of Meta-analysis of effect estimates."""
    return ((PAGE, tr("metacum.tab")),) if method == base.META_ANALYSIS else ()


class CumulativeEditor:
    """Binds the cumulative keys of a Meta-analysis recipe to the Cumulative page of the AnalysisDialog."""

    def __init__(self, dialog, form, saved):
        self.dialog = dialog
        self.form = form
        self.data = dialog.data
        was_on = engine.active(saved)

        form.addRow(_note(tr("metacum.note.intro")))
        self.subgroups_note = _note(tr("metacum.note.subgroups"))
        self.subgroups_note.setObjectName("infoBanner")
        form.addRow(self.subgroups_note)

        self.on = QCheckBox()
        self.on.setObjectName("metacumOn")
        self.on.setChecked(was_on)
        self.on.setAccessibleName(tr("metacum.field.on"))
        self.on_caption = _caption(tr("metacum.field.on"))
        form.addRow(self.on_caption, self.on)

        self.column = _combo("metacumOrder")
        self.column.addItem(tr("metacum.caption.sheet"), "")
        for name in self.data.columns:
            self.column.addItem(str(name), str(name))
        _select(self.column, (saved.get(engine.ORDER_COLUMN) or "") if was_on else "",
                missing=lambda name: tr("metacum.caption.missing_column", column=name))
        self.column.setAccessibleName(tr("metacum.field.order"))
        self.column_caption = _caption(tr("metacum.field.order"))
        form.addRow(self.column_caption, self.column)

        self.direction = _combo("metacumDirection", contents=12)
        for choice in engine.DIRECTIONS:
            self.direction.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.direction, saved.get(engine.DIRECTION, engine.ASCENDING) if was_on else engine.ASCENDING)
        self.direction.setAccessibleName(tr("metacum.field.direction"))
        self.direction_caption = _caption(tr("metacum.field.direction"))
        form.addRow(self.direction_caption, self.direction)
        self.order_note = _note(tr("metacum.note.order"))
        form.addRow(self.order_note)

        self.graph = QCheckBox(tr("metacum.caption.graph"))
        self.graph.setObjectName("metacumGraph")
        # A new cumulative analysis proposes the linked graph; once added, the request is dropped from the recipe.
        self.graph.setChecked(saved.get(engine.GRAPH, not was_on) is True)
        self.graph.setAccessibleName(tr("metacum.caption.graph"))
        self.graph_caption = _caption(tr("metacum.field.graph"))
        form.addRow(self.graph_caption, self.graph)
        self.graph_note = _note(tr("metacum.note.graph"))
        form.addRow(self.graph_note)
        _stretch(form)

        self.widgets = {engine.CUMULATIVE: self.on, engine.ORDER_COLUMN: self.column,
                        engine.DIRECTION: self.direction, engine.GRAPH: self.graph}
        self.on.toggled.connect(lambda _on: self._changed(engine.CUMULATIVE))
        self.column.currentIndexChanged.connect(lambda _index: self._changed(engine.ORDER_COLUMN))
        self.direction.currentIndexChanged.connect(lambda _index: self._changed(engine.DIRECTION))
        self.graph.toggled.connect(lambda _on: self._changed(engine.GRAPH))
        subgroups = getattr(dialog, "meta_subgroups", None)
        if subgroups is not None:
            subgroups.column.currentIndexChanged.connect(lambda _index: self._refresh())
        self._refresh()

    # -- state -----------------------------------------------------------------------------------------------------
    def blocked(self):
        """True while the Subgroups page has a subgroup column: the two modes do not combine."""
        subgroups = getattr(self.dialog, "meta_subgroups", None)
        return subgroups is not None and subgroups.chosen()

    def _refresh(self):
        blocked = self.blocked()
        self.subgroups_note.setVisible(blocked)
        self.on.setEnabled(not blocked)
        on = self.on.isChecked() and not blocked
        for widget in (self.column, self.graph):
            widget.setEnabled(on)
        self.direction.setEnabled(on and bool(self.column.currentData()))

    def _changed(self, field):
        self.dialog.clear_field_error(field)
        if field == engine.ORDER_COLUMN:
            self.dialog.clear_field_error(engine.DIRECTION)
        self._refresh()

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        """The cumulative keys of the recipe; none at all while the mode is off or subgroups are chosen."""
        if not self.on.isChecked() or self.blocked():
            return {}
        return {engine.CUMULATIVE: True, engine.ORDER_COLUMN: self.column.currentData() or "",
                engine.DIRECTION: self.direction.currentData(), engine.GRAPH: self.graph.isChecked()}

    def check(self, options):
        """Fields and order cells of the studies used, with the main fit; the steps are pooled on the worker."""
        if engine.active(options):
            base.check_options(self.data, options)

    # -- errors ----------------------------------------------------------------------------------------------------
    def owns(self, field):
        return field in engine.FIELDS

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
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows Meta-analysis of effect estimates, else None."""
    if dialog.method != base.META_ANALYSIS or PAGE not in pages:
        return None
    return CumulativeEditor(dialog, pages[PAGE], saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: (tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS  # noqa: E731
                            else tr(base.LABEL_KEYS[text]) if text in base.LABEL_KEYS else text)
    convert = {"field": caption, "other": caption, "count": localized_count}
    shown = translate_message(str(error), engine.ERROR_PREFIX, convert=convert)
    if shown == str(error):
        shown = translate_message(str(error), base.ERROR_PREFIX, convert=convert)
    return ui(shown) if shown == str(error) else shown


__all__ = ["CumulativeEditor", "PAGE", "attach", "message", "page_specs"]
