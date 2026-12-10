"""Factorial PERMANOVA in the Qt analysis dialog.

Two pages hold the recipe. Data: the ticked responses in their order, Factor A, Factor B, an optional permutation
block and an optional row identifier, with the exchangeability note and a preview of the design (rows used and
omitted, rows per A × B cell, empty cells, the blocks with their rows and the permutations of the rows against the
exact limit). Model and test: the model (A + B or A + B + A×B) with what it tests, the distance, the p value method
with the Freedman–Lane note, permutations and seed, and the PERMDISP hint.

The recipe keeps the canonical English field names of ``analisi.permanova_factorial``; only the captions are
translated. Nothing here fits: the checks of the engine (recipe, cells, levels, ranks, residual df, scale and budgets)
run before the dialog closes, the fit and the permutations run on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit

from analisi import permanova_factorial as engine
from analisi.cohen_kappa_options import read_typed
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.permanova_factorial_text import ERROR_PREFIX

from .cochran_q_dialog import ConditionOrder
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "pfact.tab.data"), ("options", "pfact.tab.options"))
PREVIEW_ROWS = 200_000  # a longer worksheet is previewed when the user presses Run, not at every change
PREVIEW_CELLS = 12
PREVIEW_BLOCKS = 8


def _offered(numeric, saved):
    """Numeric columns, with any saved name first (a column that is gone stays visible and is refused by name)."""
    names = [str(name) for name in saved] if isinstance(saved, (list, tuple)) else []
    return list(dict.fromkeys([*names, *numeric]))


def _count(value):
    return localized_count(f"{value:,}")


class FactorialPermanovaEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if not any(name in saved for name in (engine.RESPONSES, engine.FACTOR_A, engine.FACTOR_B)):
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its columns
        numeric = engine.numeric_columns(self.data)
        data_form, options_form = pages["variables"], pages["options"]
        self.forms = {}
        missing = lambda name: tr("pfact.caption.missing_column", column=name)  # noqa: E731

        # ---- Data
        data_form.addRow(_note(tr("pfact.note.data")))
        self.responses = ConditionOrder(_offered(numeric, saved.get(engine.RESPONSES)), saved.get(engine.RESPONSES, ()))
        self.responses.setObjectName("pfactResponses")
        self.responses.list.setAccessibleName(tr("pfact.field.responses"))
        data_form.addRow(_caption(tr("pfact.field.responses")), self.responses)
        self.forms[engine.RESPONSES] = (data_form, self.responses)
        self.columns = {}
        for name, key, optional in ((engine.FACTOR_A, "FactorA", False), (engine.FACTOR_B, "FactorB", False),
                                    (engine.BLOCK, "Block", True), (engine.ID, "Identifier", True)):
            box = _combo(f"pfact{key}")
            if optional:
                box.addItem(tr("pfact.caption.none"), "")
            for column in self.data.columns:
                box.addItem(str(column), str(column))
            _select(box, saved.get(name) or "", missing=missing)
            if not optional and not saved.get(name):
                box.setCurrentIndex(-1)
            box.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            data_form.addRow(_caption(tr(engine.LABEL_KEYS[name])), box)
            self.columns[name] = box
            self.forms[name] = (data_form, box)
            if name == engine.BLOCK:
                self.exchange = _note("")
                data_form.addRow(self.exchange)
        self.preview = QLabel()
        self.preview.setObjectName("infoBanner")
        self.preview.setWordWrap(True)
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        self.preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.preview)

        # ---- Model and test
        self.combos, self.notes = {}, {}
        for name, choices, key in ((engine.MODEL, engine.MODELS, "Model"),
                                   (engine.DISTANCE, engine.DISTANCES, "Distance"),
                                   (engine.P_VALUE, engine.P_METHODS, "PValue")):
            box = _combo(f"pfact{key}", contents=26)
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
            edit.setObjectName(f"pfact{key}")
            edit.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            options_form.addRow(caption, edit)
            self.typed[name] = (caption, edit)
            self.forms[name] = (options_form, edit)
        self.permutation = _note(tr("pfact.note.permutation"))
        options_form.addRow(self.permutation)
        self.dispersion = _note(tr("pfact.note.dispersion"))
        self.dispersion.setObjectName("infoBanner")
        options_form.addRow(self.dispersion)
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
        for name in (engine.RESPONSES, engine.FACTOR_A, engine.FACTOR_B, engine.MODEL, engine.BLOCK, engine.ID,
                     engine.DISTANCE, engine.P_VALUE, engine.PERMUTATIONS, engine.SEED):
            self.dialog.clear_field_error(name)  # ranks, budgets and reused columns depend on several fields
        self._refresh(preview=field not in (engine.DISTANCE, engine.P_VALUE, engine.PERMUTATIONS, engine.SEED))

    def _refresh(self, preview=True):
        limit = _count(engine.EXACT_PERMUTATIONS)
        for name, box in self.combos.items():
            prefix = {engine.P_VALUE: "pfact.note.p.", engine.MODEL: "pfact.note.model."}.get(name, "pfact.note.")
            self.notes[name].setText(tr(prefix + str(box.currentData()), limit=limit))
        random = self.combos[engine.P_VALUE].currentData() != engine.EXACT
        for caption, edit in self.typed.values():
            caption.setVisible(random)
            edit.setVisible(random)
        blocked = bool(self.columns[engine.BLOCK].currentData())
        self.exchange.setText(tr("pfact.note.block" if blocked else "pfact.note.no_block"))
        if preview:
            self.refresh_preview()

    def refresh_preview(self):
        """Rows, cells, blocks and permutations of the chosen columns (no fit, no permutation)."""
        if len(self.data) > PREVIEW_ROWS:
            self.preview.setText(tr("pfact.preview.rows", used="…", total=_count(len(self.data)), omitted="…"))
            return
        found = engine.preview(self.data, self.options())
        if found is None:
            self.preview.setText(tr("pfact.preview.none"))
            return
        lines = [tr("pfact.preview.rows", used=_count(found["used"]), total=_count(found["total"]),
                    omitted=_count(found["omitted"]))]
        cells, empty = [], []
        for i, a in enumerate(found["a_levels"]):
            for j, b in enumerate(found["b_levels"]):
                count = int(found["cells"][i, j])
                cells.append(f"{a} × {b} {_count(count)}")
                if not count:
                    empty.append(f"{a} × {b}")
        if cells:
            shown = cells[:PREVIEW_CELLS] + (["…"] if len(cells) > PREVIEW_CELLS else [])
            lines.append(tr("pfact.preview.cells", cells="; ".join(shown)))
        if empty:
            shown = empty[:PREVIEW_CELLS] + (["…"] if len(empty) > PREVIEW_CELLS else [])
            lines.append(tr("pfact.preview.empty", cells=", ".join(shown)))
        if found["blocked"]:
            blocks = [tr("pfact.preview.rows_of_block", name=name, count=_count(size))
                      for name, size in zip(found["block_levels"], found["block_sizes"])]
            shown = blocks[:PREVIEW_BLOCKS] + (["…"] if len(blocks) > PREVIEW_BLOCKS else [])
            lines.append(tr("pfact.preview.blocks", blocks="; ".join(shown)))
        else:
            lines.append(tr("pfact.preview.no_block", rows=_count(found["used"])))
        limit = _count(engine.EXACT_PERMUTATIONS)
        count = (_count(found["permutations"]) if found["permutations"] <= engine.EXACT_PERMUTATIONS
                 else tr("pfact.preview.more", limit=limit))
        lines.append(tr("pfact.preview.permutations", count=count, limit=limit))
        self.preview.setText("\n".join(lines))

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
        """The checks that need no fit: recipe, cells, levels, ranks, residual df, scale and budgets."""
        self.refresh_preview()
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
        if isinstance(widget, ConditionOrder):
            widget.list.setFocus()
            return True
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the factorial PERMANOVA, else None."""
    if dialog.method != engine.METHOD:
        return None
    return FactorialPermanovaEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={
        "field": caption, "other": caption, "limit": localized_count, "count": localized_count,
        "high": localized_count, "n": localized_count, "work": localized_count, "most": localized_count,
        "permutations": localized_count, "limit_work": localized_count, "columns": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["FactorialPermanovaEditor", "attach", "message", "page_specs"]
