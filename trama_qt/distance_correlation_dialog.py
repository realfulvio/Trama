"""Distance correlation in the Qt analysis dialog.

Two pages hold the recipe: Variables (the ticked X and Y columns in their order, an optional row identifier, a note on
the cost of the chosen rows) and Statistic and test (scale, statistic, permutation test with its permutations and
seed, scatter plot). The recipe keeps the canonical English field names of ``analisi.distance_correlation``; only the
captions are translated. Nothing here computes a distance: the checks of the engine (recipe, cells, z-scores and the
budgets) run before the dialog closes, the calculation runs on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import distance_correlation as engine
from analisi.cohen_kappa_options import read_typed
from analisi.distance_correlation_text import ERROR_PREFIX
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr, translate_message, ui

from .cochran_q_dialog import ConditionOrder
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "dcor.tab.data"), ("options", "dcor.tab.test"))


def _offered(numeric, saved):
    """Numeric columns, with any saved name first (a column that is gone stays visible and is refused by name)."""
    names = [str(name) for name in saved] if isinstance(saved, (list, tuple)) else []
    return list(dict.fromkeys([*names, *numeric]))


class DistanceCorrelationEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.X_VARS not in saved and engine.Y_VARS not in saved:
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        self.saved = saved
        numeric = engine.numeric_columns(self.data)
        data_form, test_form = pages["variables"], pages["options"]
        self.forms = {}

        # ---- Variables
        data_form.addRow(_note(tr("dcor.note.data")))
        self.x = ConditionOrder(_offered(numeric, saved.get(engine.X_VARS)), saved.get(engine.X_VARS, ()))
        self.x.setObjectName("dcorX")
        self.x.list.setAccessibleName(tr("dcor.field.x"))
        data_form.addRow(_caption(tr("dcor.field.x")), self.x)
        self.y = ConditionOrder(_offered(numeric, saved.get(engine.Y_VARS)), saved.get(engine.Y_VARS, ()))
        self.y.setObjectName("dcorY")
        self.y.list.setAccessibleName(tr("dcor.field.y"))
        data_form.addRow(_caption(tr("dcor.field.y")), self.y)
        self.identifier = _combo("dcorIdentifier")
        self.identifier.addItem(tr("dcor.caption.none"), "")
        for name in self.data.columns:
            self.identifier.addItem(str(name), str(name))
        _select(self.identifier, saved.get(engine.ID) or "",
                missing=lambda name: tr("dcor.caption.missing_column", column=name))
        self.identifier.setAccessibleName(tr("dcor.field.id"))
        data_form.addRow(_caption(tr("dcor.field.id")), self.identifier)
        data_form.addRow(_note(tr("dcor.note.dependence")))
        self.cost = _note("")
        self.cost.setObjectName("infoBanner")
        self.cost.setTextFormat(Qt.TextFormat.PlainText)
        data_form.addRow(self.cost)
        self.forms.update({engine.X_VARS: (data_form, self.x), engine.Y_VARS: (data_form, self.y),
                           engine.ID: (data_form, self.identifier)})

        # ---- Statistic and test
        self.combos = {}
        self.notes = {}
        for name, choices, key in ((engine.SCALE, engine.SCALES, "scale"), (engine.STATISTIC, engine.STATISTICS,
                                                                           "statistic"),
                                   (engine.TEST, engine.TESTS, "test")):
            box = _combo(f"dcor{key.title()}", contents=24)
            for choice in choices:
                box.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
            _select(box, saved.get(name, engine.DEFAULTS[name]))
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            test_form.addRow(_caption(tr(engine.LABEL_KEYS[name])), box)
            note = _note("")
            test_form.addRow(note)
            self.combos[name], self.notes[name] = box, note
            self.forms[name] = (test_form, box)
        self.typed = {}
        for name, key in ((engine.PERMUTATIONS, "Permutations"), (engine.SEED, "Seed")):
            edit = QLineEdit(str(saved.get(name, engine.DEFAULTS[name])))
            edit.setObjectName(f"dcor{key}")
            edit.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            test_form.addRow(caption, edit)
            self.typed[name] = (caption, edit)
            self.forms[name] = (test_form, edit)
        self.graph = QCheckBox()
        self.graph.setObjectName("dcorGraph")
        self.graph.setAccessibleName(tr("dcor.field.show_graph"))
        self.graph_wanted = bool(saved.get(engine.SHOW_GRAPH, engine.DEFAULTS[engine.SHOW_GRAPH]))
        self.graph.setChecked(self.graph_wanted)
        test_form.addRow(_caption(tr("dcor.field.show_graph")), self.graph)
        self.graph_note = _note(tr("dcor.note.graph"))
        test_form.addRow(self.graph_note)
        self.forms[engine.SHOW_GRAPH] = (test_form, self.graph)
        for form in (data_form, test_form):
            _stretch(form)

        for name, block in ((engine.X_VARS, self.x), (engine.Y_VARS, self.y)):
            block.changed.connect(lambda field=name: self._blocks_changed(field))
        self.identifier.currentIndexChanged.connect(lambda _index: self._changed(engine.ID))
        for name, box in self.combos.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        for name, (_caption_label, edit) in self.typed.items():
            edit.textChanged.connect(lambda _text, field=name: self._changed(field))
        self.graph.toggled.connect(self._graph_toggled)
        self._refresh()

    # -- reactions -----------------------------------------------------------------------------------------------
    def _blocks_changed(self, field):
        for name in (engine.X_VARS, engine.Y_VARS):  # the overlap message names both blocks
            self.dialog.clear_field_error(name)
        self.dialog.clear_field_error(engine.SHOW_GRAPH)
        self._refresh()

    def _changed(self, field):
        self.dialog.clear_field_error(field)
        if field in (engine.TEST, engine.STATISTIC, engine.SCALE):
            for name in (engine.PERMUTATIONS, engine.SEED, engine.X_VARS, engine.Y_VARS):
                self.dialog.clear_field_error(name)  # budget and z-score messages depend on these choices
        self._refresh()

    def _graph_toggled(self, checked):
        if self.graph.isEnabled():
            self.graph_wanted = checked
        self.dialog.clear_field_error(engine.SHOW_GRAPH)

    def _univariate(self):
        return len(self.x.values()) == 1 and len(self.y.values()) == 1

    def _refresh(self):
        for name, box in self.combos.items():
            prefix = "dcor.note.test." if name == engine.TEST else "dcor.note."
            self.notes[name].setText(tr(prefix + str(box.currentData())))
        monte_carlo = self.combos[engine.TEST].currentData() == engine.MONTE_CARLO
        for caption, edit in self.typed.values():
            caption.setVisible(monte_carlo)
            edit.setVisible(monte_carlo)
        univariate = self._univariate()
        self.graph.blockSignals(True)
        self.graph.setEnabled(univariate)
        self.graph.setChecked(self.graph_wanted if univariate else False)
        self.graph.blockSignals(False)
        self.graph_note.setVisible(not univariate)
        self._refresh_cost()

    def _refresh_cost(self):
        """How many complete rows the blocks have, and whether the estimate and the test are within the limits."""
        try:
            options = self.options()
            plan_settings = engine.read_settings(self.data, options)
        except Exception:  # a half-typed recipe never shows a cost
            self.cost.setVisible(False)
            return
        try:
            plan = engine.check_options(self.data, options)
            n, estimate_ok, test_ok = plan.n, True, True
        except FieldError as error:
            n = self._complete_rows(plan_settings)
            if n is None:
                self.cost.setVisible(False)
                return
            estimate_ok, test_ok = self._budgets(n, plan_settings)
            if estimate_ok and test_ok:  # another problem (z-score, too few rows): the banner on OK tells it
                del error
                self.cost.setVisible(False)
                return
        count = localized_count(f"{n:,}")
        estimate = tr("dcor.hint.allowed" if estimate_ok else "dcor.hint.refused")
        if plan_settings.test == engine.NO_TEST:
            text = tr("dcor.hint.cost", n=count, estimate=estimate)
        else:
            text = tr("dcor.hint.cost_test", n=count, estimate=estimate,
                      test=tr("dcor.hint.test_allowed" if test_ok else "dcor.hint.test_refused"))
        self.cost.setText(text)
        self.cost.setVisible(True)

    def _complete_rows(self, settings):
        complete = None
        for name in [*settings.x, *settings.y]:
            _values, state = engine.read_values(self.data[name], engine._excluded(self.data, name))
            rows = state == ""
            complete = rows if complete is None else complete & rows
        return None if complete is None else int(complete.sum())

    @staticmethod
    def _budgets(n, settings):
        try:
            engine.check_budget(n, settings)
            return True, True
        except FieldError as error:
            return error.field != engine.X_VARS, False

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.X_VARS: self.x.values(), engine.Y_VARS: self.y.values()}
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        for name, box in self.combos.items():
            options[name] = box.currentData()
        for name, (_caption_label, edit) in self.typed.items():
            options[name] = read_typed(edit.text())  # kept as typed, also while hidden
        options[engine.SHOW_GRAPH] = bool(self.graph_wanted and self._univariate())
        return options

    def check(self, options):
        """The checks that need no distance: recipe, cells, z-scores and the budgets of the chosen calculation."""
        engine.check_options(self.data, options)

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
    """The editor when the dialog shows Distance correlation, else None."""
    if dialog.method != engine.METHOD:
        return None
    return DistanceCorrelationEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={
        "field": caption, "other": caption, "limit": localized_count, "count": localized_count,
        "high": localized_count, "n": localized_count, "work": localized_count, "most": localized_count,
        "exact": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["DistanceCorrelationEditor", "attach", "message", "page_specs"]
