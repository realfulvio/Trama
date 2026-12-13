"""K-medoids (PAM) in the Qt analysis dialog, and the options of its linked assignment graph.

The analysis has three pages: Data (the ticked numeric variables in their order and an optional row identifier, with
the purpose note and the plan of the chosen rows), Options (k and the distance, with the limits) and Graphs (the linked
assignment and silhouette graphs to add, and the two variables of the assignment graph). The recipe keeps the canonical
English field names of ``analisi.kmedoids``; only the captions are translated. Nothing here computes a distance: the
checks of the engine (recipe, cells, k against the complete rows and the distinct points, and the budgets) run before
the dialog closes, the calculation runs on the worker.

The linked assignment graph uses the same dialog for its own options (Change on the graph): two of the variables of the
analysis and the medoid markers. They change the drawing only: the graph reads the assignments sheet, nothing is fitted
again.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import kmedoids as engine
from analisi import kmedoids_plot as plot
from analisi.cohen_kappa_options import read_typed
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.kmedoids_text import ERROR_PREFIX

from .cochran_q_dialog import ConditionOrder
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "kmedoids.tab.data"), ("options", "kmedoids.tab.options"), ("graphs", "kmedoids.tab.graphs"))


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


class KMedoidsEditor(_Pages):
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.VARIABLES not in saved:
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        self.saved = saved
        numeric = engine.numeric_columns(self.data)
        data_form, options_form, graphs_form = pages["variables"], pages["options"], pages["graphs"]
        self.forms = {}
        missing = lambda name: tr("kmedoids.caption.missing_column", column=name)  # noqa: E731

        # ---- Data
        purpose = _note(tr("kmedoids.note.purpose"))
        purpose.setObjectName("infoBanner")
        data_form.addRow(purpose)
        data_form.addRow(_note(tr("kmedoids.note.data")))
        self.variables = ConditionOrder(_offered(numeric, saved.get(engine.VARIABLES)), saved.get(engine.VARIABLES, ()))
        self.variables.setObjectName("kmedoidsVariables")
        self.variables.list.setAccessibleName(tr("kmedoids.field.variables"))
        data_form.addRow(_caption(tr("kmedoids.field.variables")), self.variables)
        self.forms[engine.VARIABLES] = (data_form, self.variables)
        self.identifier = _combo("kmedoidsIdentifier")
        self.identifier.addItem(tr("kmedoids.caption.none"), "")
        for column in self.data.columns:
            self.identifier.addItem(str(column), str(column))
        _select(self.identifier, saved.get(engine.ID) or "", missing=missing)
        self.identifier.setAccessibleName(tr("kmedoids.field.id"))
        data_form.addRow(_caption(tr("kmedoids.field.id")), self.identifier)
        self.forms[engine.ID] = (data_form, self.identifier)
        self.plan = _note("")
        self.plan.setObjectName("infoBanner")
        self.plan.setTextFormat(Qt.TextFormat.PlainText)
        data_form.addRow(self.plan)

        # ---- Options
        self.k = QLineEdit(str(saved.get(engine.K, engine.DEFAULTS[engine.K])))
        self.k.setObjectName("kmedoidsK")
        self.k.setAccessibleName(tr("kmedoids.field.k"))
        options_form.addRow(_caption(tr("kmedoids.field.k")), self.k)
        options_form.addRow(_note(tr("kmedoids.note.k")))
        self.forms[engine.K] = (options_form, self.k)
        self.distance = _combo("kmedoidsDistance", contents=16)
        for choice in engine.DISTANCES:
            self.distance.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.distance, saved.get(engine.DISTANCE, engine.DEFAULTS[engine.DISTANCE]))
        self.distance.setAccessibleName(tr("kmedoids.field.distance"))
        options_form.addRow(_caption(tr("kmedoids.field.distance")), self.distance)
        self.distance_note = _note("")
        options_form.addRow(self.distance_note)
        self.forms[engine.DISTANCE] = (options_form, self.distance)
        limits = _note(tr("kmedoids.note.limits", rows=localized_count(f"{engine.MAX_ROWS:,}"),
                          work=localized_count(f"{engine.WORK_LIMIT:,}")))
        options_form.addRow(limits)

        # ---- Graphs
        graphs_form.addRow(_note(tr("kmedoids.note.graphs")))
        self.graphs = {}
        for name, key in ((engine.ASSIGNMENT_GRAPH, "Assignment"), (engine.SILHOUETTE_GRAPH, "Silhouette")):
            box = QCheckBox(tr(engine.LABEL_KEYS[name]))
            box.setObjectName(f"kmedoids{key}Graph")
            box.setChecked(saved.get(name, engine.DEFAULTS[name]) is not False)
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            graphs_form.addRow(box)
            self.graphs[name] = box
            self.forms[name] = (graphs_form, box)
        self.axes, self.axis_captions = {}, {}
        for name, key in ((engine.GRAPH_X, "X"), (engine.GRAPH_Y, "Y")):
            box = _combo(f"kmedoidsGraph{key}", contents=16)
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            graphs_form.addRow(caption, box)
            self.axes[name] = box
            self.axis_captions[name] = caption
            self.forms[name] = (graphs_form, box)
        self._saved_axes = {name: saved.get(name) for name in self.axes}
        for form in (data_form, options_form, graphs_form):
            _stretch(form)

        self.variables.changed.connect(lambda: self._changed(engine.VARIABLES))
        self.identifier.currentIndexChanged.connect(lambda _index: self._changed(engine.ID))
        self.k.textChanged.connect(lambda _text: self._changed(engine.K))
        self.distance.currentIndexChanged.connect(lambda _index: self._changed(engine.DISTANCE))
        self.graphs[engine.ASSIGNMENT_GRAPH].toggled.connect(lambda _checked: self._refresh_axes())
        for name, box in self.axes.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self.dialog.clear_field_error(field))
        self._fill_axes()
        self._refresh()

    # -- reactions -----------------------------------------------------------------------------------------------
    def _changed(self, field):
        for name in (engine.VARIABLES, engine.ID, engine.K, engine.DISTANCE):
            self.dialog.clear_field_error(name)  # k and the budgets depend on several fields
        if field == engine.VARIABLES:
            self._fill_axes()
        self._refresh()

    def _fill_axes(self):
        """The ticked variables, keeping the chosen (or saved) pair when it is still ticked."""
        names = self.variables.values()
        for position, (name, box) in enumerate(self.axes.items()):
            current = box.currentData() if box.count() else self._saved_axes.get(name)
            box.blockSignals(True)
            box.clear()
            for column in names:
                box.addItem(str(column), str(column))
            if current in names:
                _select(box, current)
            elif len(names) > position:
                box.setCurrentIndex(position)
            box.blockSignals(False)
        self._refresh_axes()

    def _refresh_axes(self):
        enabled = self.graphs[engine.ASSIGNMENT_GRAPH].isChecked()
        for name, box in self.axes.items():
            box.setEnabled(enabled)
            self.axis_captions[name].setEnabled(enabled)

    def _refresh(self):
        self.distance_note.setText(tr("kmedoids.note." + str(self.distance.currentData())))
        self._refresh_plan()

    def _refresh_plan(self):
        """Complete rows, variables and distinct points of the chosen columns (no distance is computed)."""
        try:
            options = {**self.options(), engine.K: 2}
            plan = engine.check_options(self.data, options)
        except Exception:  # an incomplete or refused recipe: the banner on Run tells why
            self.plan.setVisible(False)
            return
        self.plan.setText(tr("kmedoids.hint.plan", n=localized_count(f"{plan.n:,}"),
                             variables=len(plan.settings.variables), distinct=localized_count(f"{plan.distinct:,}"),
                             omitted=localized_count(f"{len(plan.omitted):,}")))
        self.plan.setVisible(True)

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.VARIABLES: self.variables.values()}
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        options[engine.K] = read_typed(self.k.text())
        options[engine.DISTANCE] = self.distance.currentData()
        for name, box in self.graphs.items():
            options[name] = box.isChecked()  # one-shot requests: the project adds the missing graphs, then drops them
        if self.graphs[engine.ASSIGNMENT_GRAPH].isChecked():
            for name, box in self.axes.items():
                if box.currentData():
                    options[name] = box.currentData()
        return options

    def check(self, options):
        """The checks that need no distance: recipe, cells, k and the budgets; then the two graph variables."""
        engine.check_options(self.data, options)
        if options.get(engine.ASSIGNMENT_GRAPH) and options.get(engine.GRAPH_X) == options.get(engine.GRAPH_Y):
            raise FieldError(engine.GRAPH_Y, engine.MESSAGES["graph_same"].format(field=engine.GRAPH_Y))


class GraphEditor(_Pages):
    """The options of the linked assignment graph: two variables and the medoid markers."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        frame = dialog.data
        self.names = plot.variables(frame)
        saved = {**plot.graph_defaults(frame), **{key: value for key, value in saved.items() if value is not None}}
        axes_form, options_form = pages["variables"], pages["options"]
        self.forms = {}
        axes_form.addRow(_note(tr("kmedoids.graph.note")))
        self.boxes = {}
        for name, key in ((plot.X, "X"), (plot.Y, "Y")):
            box = _combo(f"kmedoidsPlot{key}", contents=16)
            for column in self.names:
                box.addItem(str(column), str(column))
            _select(box, saved.get(name), missing=lambda value: tr("kmedoids.caption.missing_column", column=value))
            box.setAccessibleName(tr(plot.LABEL_KEYS[name]))
            axes_form.addRow(_caption(tr(plot.LABEL_KEYS[name])), box)
            self.boxes[name] = box
            self.forms[name] = (axes_form, box)
        self.mark = QCheckBox(tr(plot.LABEL_KEYS[plot.MARK]))
        self.mark.setObjectName("kmedoidsPlotMedoids")
        self.mark.setChecked(saved.get(plot.MARK, True) is not False)
        self.mark.setAccessibleName(tr(plot.LABEL_KEYS[plot.MARK]))
        options_form.addRow(self.mark)
        self.forms[plot.MARK] = (options_form, self.mark)
        for form in (axes_form, options_form):
            _stretch(form)
        for name, box in self.boxes.items():
            box.currentIndexChanged.connect(lambda _index: [self.dialog.clear_field_error(other)
                                                            for other in self.boxes])

    def options(self):
        options = {name: box.currentData() for name, box in self.boxes.items() if box.currentData()}
        options[plot.MARK] = self.mark.isChecked()
        return options

    def check(self, options):
        plot.read_graph_options(self.dialog.data, options)


def attach(dialog, pages, saved):
    """The editor when the dialog shows the analysis or its assignment graph, else None."""
    if dialog.method == engine.METHOD:
        return KMedoidsEditor(dialog, pages, saved)
    if dialog.method == plot.ASSIGNMENT_METHOD:
        return GraphEditor(dialog, pages, saved)
    return None


def graph_available(frame):
    """The assignment graph is offered for an assignments sheet of this analysis (rows known by identity)."""
    return plot.assignments_available(frame) and engine.SOURCE_ATTR in frame.attrs


def _caption_of(text):
    key = engine.NAME_KEYS.get(text) or engine.LABEL_KEYS.get(text) or plot.LABEL_KEYS.get(text)
    return tr(key) if key else text


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    shown = translate_message(error, ERROR_PREFIX, convert={
        "field": _caption_of, "other": _caption_of, "limit": localized_count, "count": localized_count,
        "n": localized_count, "work": localized_count, "bytes": localized_count, "distinct": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs(method=engine.METHOD):
    if method == plot.ASSIGNMENT_METHOD:
        return (("variables", tr("kmedoids.graph.tab")), ("options", tr("kmedoids.graph.tab_display")))
    return tuple((key, tr(caption)) for key, caption in PAGES)


METHODS = (engine.METHOD, plot.ASSIGNMENT_METHOD)

__all__ = ["GraphEditor", "KMedoidsEditor", "METHODS", "attach", "graph_available", "message", "page_specs"]
