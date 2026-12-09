"""Principal coordinates and PERMDISP in the Qt analysis dialog, and the options of its ordination graph.

The analysis has two pages: Data (the ticked variables in their order, an optional group and an optional row identifier,
with the purpose note and the plan of the chosen rows) and Options (distance, with the Lingoes correction named in the
choice and in its note, and the dispersion test with its small-sample correction, permutations and seed). The test is
off at first; its fields are disabled while it is off. The recipe keeps the canonical English field names of
``analisi.pcoa``; only the captions are translated. Nothing here computes a distance: the checks of the engine (recipe,
cells, groups, Bray–Curtis values and the budgets) run before the dialog closes, the calculation runs on the worker.

The linked ordination graph uses the same dialog for its own options (Change on the graph): the two axes, chosen among
the positive axes of the coordinates sheet with their share of inertia, the centroids and the segments. They change
the drawing only: the graph reads the sheet, nothing is decomposed or permuted again.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import pcoa as engine
from analisi import pcoa_plot as plot
from analisi.cohen_kappa_options import read_typed
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.pcoa_text import ERROR_PREFIX

from .cochran_q_dialog import ConditionOrder
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "pcoa.tab.data"), ("options", "pcoa.tab.options"))
TEST_FIELDS = (engine.BIAS, engine.PERMUTATIONS, engine.SEED)
NAME_KEYS = {engine.VARIABLES: "pcoa.name.variables", engine.GROUP: "pcoa.name.group", engine.TEST: "pcoa.name.test",
             engine.BIAS: "pcoa.name.bias"}


def _offered(numeric, saved):
    """Numeric columns, with any saved name first (a column that is gone stays visible and is refused by name)."""
    names = [str(name) for name in saved] if isinstance(saved, (list, tuple)) else []
    return list(dict.fromkeys([*names, *numeric]))


class _Pages:
    """Focus on the field of an error: its page first."""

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


class PcoaEditor(_Pages):
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.VARIABLES not in saved and engine.GROUP not in saved:
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        self.saved = saved
        numeric = engine.numeric_columns(self.data)
        data_form, options_form = pages["variables"], pages["options"]
        self.forms = {}
        missing = lambda name: tr("pcoa.caption.missing_column", column=name)  # noqa: E731

        # ---- Data
        purpose = _note(tr("pcoa.note.purpose"))
        purpose.setObjectName("infoBanner")
        data_form.addRow(purpose)
        data_form.addRow(_note(tr("pcoa.note.data")))
        self.variables = ConditionOrder(_offered(numeric, saved.get(engine.VARIABLES)), saved.get(engine.VARIABLES, ()))
        self.variables.setObjectName("pcoaVariables")
        self.variables.list.setAccessibleName(tr("pcoa.field.variables"))
        data_form.addRow(_caption(tr("pcoa.field.variables")), self.variables)
        self.forms[engine.VARIABLES] = (data_form, self.variables)
        self.columns = {}
        for name, key in ((engine.GROUP, "Group"), (engine.ID, "Identifier")):
            box = _combo(f"pcoa{key}")
            box.addItem(tr("pcoa.caption.none"), "")
            for column in self.data.columns:
                box.addItem(str(column), str(column))
            _select(box, saved.get(name) or "", missing=missing)
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            data_form.addRow(_caption(tr(engine.LABEL_KEYS[name])), box)
            self.columns[name] = box
            self.forms[name] = (data_form, box)
        self.plan = _note("")
        self.plan.setObjectName("infoBanner")
        self.plan.setTextFormat(Qt.TextFormat.PlainText)
        data_form.addRow(self.plan)

        # ---- Options
        self.distance = _combo("pcoaDistance", contents=20)
        for choice in engine.DISTANCES:
            self.distance.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.distance, saved.get(engine.DISTANCE, engine.DEFAULTS[engine.DISTANCE]))
        self.distance.setAccessibleName(tr(engine.LABEL_KEYS[engine.DISTANCE]))
        options_form.addRow(_caption(tr(engine.LABEL_KEYS[engine.DISTANCE])), self.distance)
        self.distance_note = _note("")
        options_form.addRow(self.distance_note)
        self.forms[engine.DISTANCE] = (options_form, self.distance)
        self.checks = {}
        for name, key in ((engine.TEST, "Test"), (engine.BIAS, "Bias")):
            box = QCheckBox(tr(engine.LABEL_KEYS[name]))
            box.setObjectName(f"pcoa{key}")
            box.setChecked(bool(saved.get(name, engine.DEFAULTS[name])) is True)
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            options_form.addRow(box)
            self.checks[name] = box
            self.forms[name] = (options_form, box)
            if name == engine.TEST:
                self.test_note = _note(tr("pcoa.note.test"))
                options_form.addRow(self.test_note)
        self.typed = {}
        for name, key in ((engine.PERMUTATIONS, "Permutations"), (engine.SEED, "Seed")):
            edit = QLineEdit(str(saved.get(name, engine.DEFAULTS[name])))
            edit.setObjectName(f"pcoa{key}")
            edit.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            options_form.addRow(caption, edit)
            self.typed[name] = (caption, edit)
            self.forms[name] = (options_form, edit)
        options_form.addRow(_note(tr("pcoa.note.seed")))
        for form in (data_form, options_form):
            _stretch(form)

        self.variables.changed.connect(lambda: self._changed(engine.VARIABLES))
        for name, box in self.columns.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        self.distance.currentIndexChanged.connect(lambda _index: self._changed(engine.DISTANCE))
        for name, box in self.checks.items():
            box.toggled.connect(lambda _checked, field=name: self._changed(field))
        for name, (_caption_label, edit) in self.typed.items():
            edit.textChanged.connect(lambda _text, field=name: self._changed(field))
        self._refresh()

    # -- reactions -----------------------------------------------------------------------------------------------
    def _changed(self, field):
        self.dialog.clear_field_error(field)
        for name in (engine.VARIABLES, engine.GROUP, engine.ID, engine.DISTANCE, engine.TEST, engine.PERMUTATIONS):
            if name != field:
                self.dialog.clear_field_error(name)  # budgets, groups and reused columns depend on several fields
        self._refresh()

    def _refresh(self):
        choice = self.distance.currentData()
        self.distance_note.setText(tr("pcoa.note." + str(choice), limit=localized_count(f"{engine.BRAY_ROWS:,}")))
        testing = self.checks[engine.TEST].isChecked()
        self.checks[engine.BIAS].setEnabled(testing)
        for caption, edit in self.typed.values():
            caption.setEnabled(testing)
            edit.setEnabled(testing)
        self._refresh_plan()

    def _refresh_plan(self):
        """Rows, variables and groups of the chosen columns (no distance is computed)."""
        try:
            plan = engine.check_options(self.data, {**self.options(), engine.TEST: False})
        except Exception:  # an incomplete or refused recipe: the banner on Run tells why
            self.plan.setVisible(False)
            return
        groups = (tr("pcoa.hint.groups", count=localized_count(f"{plan.a:,}")) if plan.settings.group is not None
                  else tr("pcoa.hint.no_group"))
        self.plan.setText(tr("pcoa.hint.plan", n=localized_count(f"{plan.n:,}"), variables=len(plan.settings.variables),
                             groups=groups))
        self.plan.setVisible(True)

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.VARIABLES: self.variables.values()}
        for name, box in self.columns.items():
            if box.currentData():
                options[name] = box.currentData()
        options[engine.DISTANCE] = self.distance.currentData()
        for name, box in self.checks.items():
            options[name] = box.isChecked()
        for name, (_caption_label, edit) in self.typed.items():
            options[name] = read_typed(edit.text())  # kept as typed, also while the test is off
        options[engine.LINKED] = True  # the linked graphs are added once (only those missing); the project drops it
        return options

    def check(self, options):
        """The checks that need no distance: recipe, cells, groups, Bray–Curtis values and the budgets."""
        engine.check_options(self.data, options)


class GraphEditor(_Pages):
    """The options of the linked ordination graph: two axes, centroids and segments."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        frame = dialog.data
        self.axes = plot.axis_columns(frame)
        shares = frame.attrs.get(engine.INERTIA_ATTR) if frame is not None else None
        axes_form, options_form = pages["variables"], pages["options"]
        self.forms = {}
        axes_form.addRow(_note(tr("pcoa.graph.note")))
        self.boxes = {}
        for name, key in ((plot.X_AXIS, "X"), (plot.Y_AXIS, "Y")):
            box = _combo(f"pcoaGraph{key}", contents=22)
            for index in range(1, len(self.axes) + 1):
                text = (tr("pcoa.graph.choice.axis", axis=index, share=plot.share_text(shares[index - 1]))
                        if shares is not None and index <= len(shares) else tr("pcoa.graph.axis_plain", axis=index))
                box.addItem(text, index)
            if name == plot.Y_AXIS and len(self.axes) == 1:
                box.clear()
                box.addItem(tr("pcoa.graph.choice.off"), plot.OFF)
                box.setEnabled(False)
            else:
                _select(box, saved.get(name, plot.GRAPH_DEFAULTS[name]))
            box.setAccessibleName(tr(plot.LABEL_KEYS[name]))
            axes_form.addRow(_caption(tr(plot.LABEL_KEYS[name])), box)
            self.boxes[name] = box
            self.forms[name] = (axes_form, box)
        self.flags = {}
        for name, key in ((plot.CENTROIDS, "Centroids"), (plot.SEGMENTS, "Segments")):
            box = QCheckBox(tr(plot.LABEL_KEYS[name]))
            box.setObjectName(f"pcoaGraph{key}")
            value = saved.get(name, plot.GRAPH_DEFAULTS[name])
            box.setChecked(value is True)
            box.setAccessibleName(tr(plot.LABEL_KEYS[name]))
            options_form.addRow(box)
            self.flags[name] = box
            self.forms[name] = (options_form, box)
        for form in (axes_form, options_form):
            _stretch(form)
        for name, box in self.boxes.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))

    def _changed(self, field):
        for name in self.boxes:
            self.dialog.clear_field_error(name)

    def options(self):
        options = {name: int(box.currentData()) for name, box in self.boxes.items() if box.currentData() is not None}
        options.update({name: box.isChecked() for name, box in self.flags.items()})
        return options

    def check(self, options):
        if not self.axes:
            raise ValueError(tr("pcoa.graph.rank_zero"))
        plot.read_graph_options(options, len(self.axes))


def graph_available(frame):
    """The ordination graph is offered for a coordinates sheet of this analysis (rows known by identity)."""
    return (frame is not None and engine.ROWS_ATTR in frame.attrs and bool(plot.axis_columns(frame))
            and {"Source row", "Row identifier"}.issubset(frame.columns))


def attach(dialog, pages, saved):
    """The editor when the dialog shows the analysis or its ordination graph, else None."""
    if dialog.method == engine.METHOD:
        return PcoaEditor(dialog, pages, saved)
    if dialog.method == plot.ORDINATION_METHOD:
        return GraphEditor(dialog, pages, saved)
    return None


def _caption_of(text):
    key = NAME_KEYS.get(text) or engine.LABEL_KEYS.get(text) or plot.LABEL_KEYS.get(text)
    return tr(key) if key else text


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    shown = translate_message(error, ERROR_PREFIX, convert={
        "field": _caption_of, "other": _caption_of, "test": _caption_of, "limit": localized_count,
        "count": localized_count, "high": localized_count, "n": localized_count, "work": localized_count,
        "most": localized_count, "cells": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs(method=engine.METHOD):
    if method == plot.ORDINATION_METHOD:
        return (("variables", tr("pcoa.graph.tab")), ("options", tr("pcoa.graph.tab_display")))
    return tuple((key, tr(caption)) for key, caption in PAGES)


METHODS = (engine.METHOD, plot.ORDINATION_METHOD)

__all__ = ["GraphEditor", "METHODS", "PcoaEditor", "attach", "graph_available", "message", "page_specs"]
