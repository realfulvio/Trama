"""PERMANOVA in the Qt analysis dialog.

Two pages hold the recipe: Data (the ticked responses in their order, the factor, an optional block and an optional
row identifier, with the exchangeability and dispersion notes and the plan of the chosen rows) and Options (distance,
p value method, permutations and seed). The recipe keeps the canonical English field names of ``analisi.permanova``;
only the captions are translated. Nothing here computes a distance: the checks of the engine (recipe, cells, levels,
Bray–Curtis values and the budgets) run before the dialog closes, the calculation runs on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit

from analisi import permanova as engine
from analisi.cohen_kappa_options import read_typed
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.permanova_text import ERROR_PREFIX

from .cochran_q_dialog import ConditionOrder
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "permanova.tab.data"), ("options", "permanova.tab.options"))


def _offered(numeric, saved):
    """Numeric columns, with any saved name first (a column that is gone stays visible and is refused by name)."""
    names = [str(name) for name in saved] if isinstance(saved, (list, tuple)) else []
    return list(dict.fromkeys([*names, *numeric]))


class PermanovaEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.RESPONSES not in saved and engine.FACTOR not in saved:
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        self.saved = saved
        numeric = engine.numeric_columns(self.data)
        data_form, options_form = pages["variables"], pages["options"]
        self.forms = {}
        missing = lambda name: tr("permanova.caption.missing_column", column=name)  # noqa: E731

        # ---- Data
        data_form.addRow(_note(tr("permanova.note.data")))
        self.responses = ConditionOrder(_offered(numeric, saved.get(engine.RESPONSES)), saved.get(engine.RESPONSES, ()))
        self.responses.setObjectName("permanovaResponses")
        self.responses.list.setAccessibleName(tr("permanova.field.responses"))
        data_form.addRow(_caption(tr("permanova.field.responses")), self.responses)
        self.columns = {}
        for name, key, optional in ((engine.FACTOR, "Factor", False), (engine.BLOCK, "Block", True),
                                    (engine.ID, "Identifier", True)):
            box = _combo(f"permanova{key}")
            if optional:
                box.addItem(tr("permanova.caption.none"), "")
            for column in self.data.columns:
                box.addItem(str(column), str(column))
            _select(box, saved.get(name) or "", missing=missing)
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            data_form.addRow(_caption(tr(engine.LABEL_KEYS[name])), box)
            self.columns[name] = box
            self.forms[name] = (data_form, box)
            if name == engine.BLOCK:
                self.exchange = _note("")
                data_form.addRow(self.exchange)
        self.dispersion = _note(tr("permanova.note.dispersion"))
        self.dispersion.setObjectName("infoBanner")
        data_form.addRow(self.dispersion)
        self.plan = _note("")
        self.plan.setObjectName("infoBanner")
        self.plan.setTextFormat(Qt.TextFormat.PlainText)
        data_form.addRow(self.plan)
        self.forms[engine.RESPONSES] = (data_form, self.responses)

        # ---- Options
        self.combos, self.notes = {}, {}
        for name, choices, key in ((engine.DISTANCE, engine.DISTANCES, "Distance"),
                                   (engine.P_VALUE, engine.P_METHODS, "PValue")):
            box = _combo(f"permanova{key}", contents=24)
            for choice in choices:
                box.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
            _select(box, saved.get(name, engine.DEFAULTS[name]))
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            options_form.addRow(_caption(tr(engine.LABEL_KEYS[name])), box)
            note = _note("")
            options_form.addRow(note)
            self.combos[name], self.notes[name] = box, note
            self.forms[name] = (options_form, box)
        self.typed = {}
        for name, key in ((engine.PERMUTATIONS, "Permutations"), (engine.SEED, "Seed")):
            edit = QLineEdit(str(saved.get(name, engine.DEFAULTS[name])))
            edit.setObjectName(f"permanova{key}")
            edit.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            options_form.addRow(caption, edit)
            self.typed[name] = (caption, edit)
            self.forms[name] = (options_form, edit)
        for form in (data_form, options_form):
            _stretch(form)

        self.responses.changed.connect(lambda: self._changed(engine.RESPONSES))
        for name, box in self.columns.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        for name, box in self.combos.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        for name, (_caption_label, edit) in self.typed.items():
            edit.textChanged.connect(lambda _text, field=name: self._changed(field))
        self._refresh()

    # -- reactions -----------------------------------------------------------------------------------------------
    def _changed(self, field):
        self.dialog.clear_field_error(field)
        for name in (engine.RESPONSES, engine.FACTOR, engine.BLOCK, engine.ID, engine.DISTANCE, engine.P_VALUE,
                     engine.PERMUTATIONS):
            if name != field:
                self.dialog.clear_field_error(name)  # budgets and reused columns depend on several fields
        self._refresh()

    def _refresh(self):
        for name, box in self.combos.items():
            prefix = "permanova.note.p." if name == engine.P_VALUE else "permanova.note."
            self.notes[name].setText(tr(prefix + str(box.currentData())))
        random = self.combos[engine.P_VALUE].currentData() != engine.EXACT
        for caption, edit in self.typed.values():
            caption.setVisible(random)
            edit.setVisible(random)
        blocked = bool(self.columns[engine.BLOCK].currentData())
        self.exchange.setText(tr("permanova.note.block" if blocked else "permanova.note.no_block"))
        self._refresh_plan()

    def _refresh_plan(self):
        """Rows, groups, blocks and distinct assignments of the chosen columns (no distance is computed)."""
        try:  # the count does not depend on the p method: an exact test over the limit still shows it
            plan = engine.check_options(self.data, {**self.options(), engine.P_VALUE: engine.AUTOMATIC})
        except Exception:  # an incomplete or refused recipe: the banner on Run tells why
            self.plan.setVisible(False)
            return
        limit = localized_count(f"{engine.EXACT_ASSIGNMENTS:,}")
        assignments = (localized_count(f"{plan.assignments:,}") if plan.assignments <= engine.EXACT_ASSIGNMENTS
                       else tr("permanova.hint.more", limit=limit))
        blocks = (tr("permanova.hint.blocks", count=localized_count(f"{len(plan.block_levels):,}"))
                  if plan.settings.block is not None else tr("permanova.hint.no_block"))
        self.plan.setText(tr("permanova.hint.plan", n=localized_count(f"{plan.n:,}"), groups=plan.a, blocks=blocks,
                             assignments=assignments))
        self.plan.setVisible(True)

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.RESPONSES: self.responses.values()}
        for name, box in self.columns.items():
            if box.currentData():
                options[name] = box.currentData()
        for name, box in self.combos.items():
            options[name] = box.currentData()
        for name, (_caption_label, edit) in self.typed.items():
            options[name] = read_typed(edit.text())  # kept as typed, also while hidden
        return options

    def check(self, options):
        """The checks that need no distance: recipe, cells, levels, Bray–Curtis values and the budgets."""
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
    """The editor when the dialog shows PERMANOVA, else None."""
    if dialog.method != engine.METHOD:
        return None
    return PermanovaEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={
        "field": caption, "other": caption, "limit": localized_count, "count": localized_count,
        "high": localized_count, "n": localized_count, "work": localized_count, "most": localized_count,
        "assignments": localized_count, "limit_work": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["PermanovaEditor", "attach", "message", "page_specs"]
