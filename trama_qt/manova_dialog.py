"""MANOVA in the Qt analysis dialog.

Two pages hold the recipe. Data: the responses (a ticked list in the order the tables use, with Up and Down), the row
identifier and a preview of the rows that enter the analysis (rows used and omitted, the cells with their counts, the
first omitted rows). Model: Factor A, the optional Factor B, the interaction as an explicit choice, up to two
covariates, the statistic shown and the display of the E and H matrices.

A column ticked as a response is unticked among the covariates and the other way round, so the two lists stay apart
while the user works; the engine checks every role again. The recipe keeps the canonical English field names of
``analisi.manova``; only the captions are translated. Nothing here fits: the recipe checks of the engine run before
the dialog closes, the fit runs on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel

from analisi import manova as engine
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.manova_text import ERROR_PREFIX
from analisi.multinomial_logit import is_text_column

from .cochran_q_dialog import ConditionOrder
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "manova.tab.data"), ("options", "manova.tab.model"))
PREVIEW_ROWS = 200_000  # a longer worksheet is previewed when the user presses Run, not at every change
PREVIEW_CELLS = 12


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class ColumnList(ConditionOrder):
    """A ticked list of columns in order, with the captions of this analysis."""

    def __init__(self, name, columns, saved, rows=6):
        super().__init__(columns, saved)
        self.setObjectName(name)
        self.list.setObjectName(f"{name}List")
        self.up.setText(tr("manova.order.up"))
        self.down.setText(tr("manova.order.down"))
        self.up.setObjectName(f"{name}Up")
        self.down.setObjectName(f"{name}Down")
        self.list.setMaximumHeight(max(90, min(24 * rows + 8, 24 * len(columns) + 8)))

    def showEvent(self, event):
        # A dialog reopened on an error focuses this list before the style sheet is applied, and the rows keep the
        # unstyled height; lay them out again once the list is shown.
        super().showEvent(event)
        self.list.doItemsLayout()

    def untick(self, names):
        """Untick ``names`` without moving them; True when something changed."""
        changed = False
        self.list.blockSignals(True)
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.text() in names and item.checkState() == Qt.CheckState.Checked:
                item.setCheckState(Qt.CheckState.Unchecked)
                changed = True
        self.list.blockSignals(False)
        return changed


def _usable_columns(data, saved):
    """The numeric columns of the worksheet, and any saved column still there (shown even if it became text, so the
    engine can say why)."""
    columns = [str(name) for name in data.columns]
    kept = {str(name) for name in saved if str(name) in columns}
    return [name for name in columns if name in kept or not is_text_column(data, name)]


def _saved_list(saved, field):
    value = saved.get(field)
    return [str(name) for name in value] if isinstance(value, (list, tuple)) else []


class ManovaEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if not any(name in saved for name in (engine.RESPONSES, engine.FACTOR_A)):
            saved = {**engine.defaults(self.data), **saved}  # a new analysis proposes its factors and identifier
        self.forms = {}
        data_form, model_form = pages["variables"], pages["options"]
        responses, covariates = _saved_list(saved, engine.RESPONSES), _saved_list(saved, engine.COVARIATES)
        columns = _usable_columns(self.data, [*responses, *covariates])
        missing = lambda name: tr("manova.caption.missing_column", column=name)  # noqa: E731

        # ---- Data
        data_form.addRow(_note(tr("manova.note.data")))
        self.responses = ColumnList("manovaResponses", columns, responses)
        self.responses.setAccessibleName(tr("manova.field.responses"))
        self.responses.list.setAccessibleName(tr("manova.field.responses"))
        data_form.addRow(_caption(tr("manova.field.responses")), self.responses)
        self.identifier = _combo("manovaIdentifier")
        self.identifier.addItem(tr("manova.caption.none"), "")
        for name in self.data.columns:
            self.identifier.addItem(str(name), str(name))
        _select(self.identifier, saved.get(engine.ID) or "", missing=missing)
        self.identifier.setAccessibleName(tr("manova.field.id"))
        data_form.addRow(_caption(tr("manova.field.id")), self.identifier)
        self.preview = QLabel()
        self.preview.setObjectName("muted")
        self.preview.setWordWrap(True)
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        self.preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.preview)
        self.forms[engine.RESPONSES] = (data_form, self.responses)
        self.forms[engine.ID] = (data_form, self.identifier)

        # ---- Model
        model_form.addRow(_note(tr("manova.note.model")))
        self.factor_a = _combo("manovaFactorA")
        for name in self.data.columns:
            self.factor_a.addItem(str(name), str(name))
        _select(self.factor_a, saved.get(engine.FACTOR_A) or "", missing=missing)
        if not saved.get(engine.FACTOR_A):
            self.factor_a.setCurrentIndex(-1)
        self.factor_a.setAccessibleName(tr("manova.field.factor_a"))
        model_form.addRow(_caption(tr("manova.field.factor_a")), self.factor_a)
        self.factor_b = _combo("manovaFactorB")
        self.factor_b.addItem(tr("manova.caption.none"), "")
        for name in self.data.columns:
            self.factor_b.addItem(str(name), str(name))
        _select(self.factor_b, saved.get(engine.FACTOR_B) or "", missing=missing)
        self.factor_b.setAccessibleName(tr("manova.field.factor_b"))
        model_form.addRow(_caption(tr("manova.field.factor_b")), self.factor_b)
        self.interaction = QCheckBox()
        self.interaction.setObjectName("manovaInteraction")
        self.interaction.setChecked(bool(saved.get(engine.INTERACTION, engine.DEFAULTS[engine.INTERACTION])))
        self.interaction.setAccessibleName(tr("manova.field.interaction"))
        model_form.addRow(_caption(tr("manova.field.interaction")), self.interaction)
        model_form.addRow(_note(tr("manova.note.interaction")))
        self.covariates = ColumnList("manovaCovariates", columns,
                                     [name for name in covariates if name not in responses], rows=4)
        self.covariates.setAccessibleName(tr("manova.field.covariates"))
        self.covariates.list.setAccessibleName(tr("manova.field.covariates"))
        model_form.addRow(_caption(tr("manova.field.covariates")), self.covariates)
        self.statistic = _combo("manovaStatistic", contents=16)
        for choice in engine.STATISTIC_CHOICES:
            self.statistic.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.statistic, saved.get(engine.STATISTIC, engine.DEFAULTS[engine.STATISTIC]))
        self.statistic.setAccessibleName(tr("manova.field.statistic"))
        model_form.addRow(_caption(tr("manova.field.statistic")), self.statistic)
        model_form.addRow(_note(tr("manova.note.statistic")))
        self.matrices = _combo("manovaMatrices", contents=16)
        for choice in engine.MATRIX_CHOICES:
            self.matrices.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.matrices, saved.get(engine.MATRICES, engine.DEFAULTS[engine.MATRICES]))
        self.matrices.setAccessibleName(tr("manova.field.matrices"))
        model_form.addRow(_caption(tr("manova.field.matrices")), self.matrices)
        model_form.addRow(_note(tr("manova.note.matrices")))
        self.forms.update({engine.FACTOR_A: (model_form, self.factor_a), engine.FACTOR_B: (model_form, self.factor_b),
                           engine.INTERACTION: (model_form, self.interaction),
                           engine.COVARIATES: (model_form, self.covariates),
                           engine.STATISTIC: (model_form, self.statistic),
                           engine.MATRICES: (model_form, self.matrices)})
        for form in (data_form, model_form):
            _stretch(form)

        self.responses.changed.connect(lambda: self._lists_changed(self.responses, self.covariates))
        self.covariates.changed.connect(lambda: self._lists_changed(self.covariates, self.responses))
        self.identifier.currentIndexChanged.connect(lambda _index: self._changed(engine.ID))
        self.factor_a.currentIndexChanged.connect(lambda _index: self._changed(engine.FACTOR_A))
        self.factor_b.currentIndexChanged.connect(lambda _index: self._changed(engine.FACTOR_B))
        self.interaction.toggled.connect(lambda _checked: self._changed(engine.INTERACTION))
        self.statistic.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.STATISTIC))
        self.matrices.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.MATRICES))
        self._enable()
        self.refresh_preview()

    # -- reactions -----------------------------------------------------------------------------------------------
    def _clear_roles(self):
        for name in (engine.RESPONSES, engine.FACTOR_A, engine.FACTOR_B, engine.INTERACTION, engine.COVARIATES,
                     engine.ID):
            self.dialog.clear_field_error(name)

    def _lists_changed(self, source, other):
        self._clear_roles()
        if other.untick(set(source.values())):
            other.changed.emit()
            return
        self.refresh_preview()

    def _changed(self, _field):
        self._clear_roles()  # a role taken by another field is refused on one of the two: clear both
        self._enable()
        self.refresh_preview()

    def _enable(self):
        self.interaction.setEnabled(bool(self.factor_b.currentData()))

    def refresh_preview(self):
        options = self.options()
        if len(self.data) > PREVIEW_ROWS:
            self.preview.setText(tr("manova.preview.model", terms=" + ".join(self._terms(options)) or "–",
                                    responses=len(options.get(engine.RESPONSES, ()))))
            return
        found = engine.preview(self.data, options)
        if found is None:
            self.preview.setText(tr("manova.preview.none"))
            return
        lines = [tr("manova.preview.rows", used=localized_count(f"{found['used']:,}"),
                    total=localized_count(f"{found['total']:,}"), omitted=localized_count(f"{found['omitted']:,}"))]
        cells = [f"{label} {count}" for label, count in found["cells"][:PREVIEW_CELLS]]
        if len(found["cells"]) > PREVIEW_CELLS:
            cells.append("…")
        lines.append(tr("manova.preview.cells", cells="; ".join(cells)))
        if found["empty"]:
            lines.append(tr("manova.preview.empty", cells=", ".join(found["empty"])))
        if found["first"]:
            lines.append(tr("manova.preview.first", rows=", ".join(found["first"])))
        lines.append(tr("manova.preview.model", terms=" + ".join(found["terms"]), responses=found["responses"]))
        self.preview.setText("\n".join(lines))

    @staticmethod
    def _terms(options):
        terms = [name for name in (options.get(engine.FACTOR_A), options.get(engine.FACTOR_B)) if name]
        terms += list(options.get(engine.COVARIATES, ()))
        if len(terms) >= 2 and options.get(engine.FACTOR_B) and options.get(engine.INTERACTION):
            terms.append(f"{options[engine.FACTOR_A]}:{options[engine.FACTOR_B]}")
        return terms

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.RESPONSES: self.responses.values(), engine.COVARIATES: self.covariates.values(),
                   engine.INTERACTION: self.interaction.isChecked(), engine.STATISTIC: self.statistic.currentData(),
                   engine.MATRICES: self.matrices.currentData()}
        if self.factor_a.currentData():
            options[engine.FACTOR_A] = self.factor_a.currentData()
        if self.factor_b.currentData():
            options[engine.FACTOR_B] = self.factor_b.currentData()
        if self.identifier.currentData():
            options[engine.ID] = self.identifier.currentData()
        return options

    def check(self, options):
        """The checks that need no cell: the recipe and its columns."""
        engine.check_dialog_options(self.data, options)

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
        if isinstance(widget, ColumnList):
            widget.list.setFocus()
            return True
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the MANOVA, else None."""
    if dialog.method != engine.METHOD:
        return None
    return ManovaEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, "limit": localized_count,
                                                             "count": localized_count, "other": caption})
    return ui(shown) if shown == str(error) else shown


__all__ = ["ColumnList", "ManovaEditor", "attach", "message", "page_specs"]
