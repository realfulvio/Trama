"""Model terms and factor order of the Multifactor ANOVA dialog in Qt (0.95 beta).

The engine (``analisi.anova_terms`` and ``analisi.anova_ss``) already fits Selected terms and Type I, II
and III sums of squares. This module gives the Qt dialog the two editors the classic dialog has:

* ``TermEditor`` is the ``Model terms`` field: main effects, two-way and three-way interactions of the
  ticked Factors as check boxes, the model summary, the lower-order terms an interaction still needs
  with an explicit *Add required terms*, and the terms that a deselected factor (or an orphan name of a
  saved recipe) has made unavailable, with an explicit *Remove unavailable terms*. The draft lives in a
  Python dict keyed by factor sets, never in the widgets, so the literal names reach the recipe
  unchanged and a term survives while its factor is unticked for a moment or the mode goes to Full
  hierarchy and back.
* ``FactorOrder`` sits under ``Sums of squares``: the note of the chosen type and, for Type I, the
  ticked factors with Up and Down (also Ctrl+Up and Ctrl+Down on the list) and the order in which the
  terms enter. The order is a list of names: a factor unticked and ticked again keeps its place, a
  factor ticked for the first time goes last. It becomes the ``Factors`` of the recipe.
* ``AnovaFields`` binds both to the generic fields of ``AnalysisDialog``. It hides Interaction order
  under Selected terms, writes the canonical recipe (the same keys and omissions as the classic dialog),
  runs the cheap checks of the engine before the dialog closes and words their errors in the active
  language. The fit itself stays on the Qt worker.

Every editor starts from copies of the recipe being edited, so Cancel leaves the analysis untouched.
"""
from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from analisi import ancova_conditional as conditional
from analisi import anova_diagnostics as diagnostic
from analisi import anova_comparison_plot as intervals
from analisi import anova_grouped_plot as grouped
from analisi import anova_hc3 as robust
from analisi import anova_marginal_means as marginal
from analisi import anova_planned_contrasts as planned
from analisi import fdr_control
from analisi.anova_diagnostics import ALPHA as DIAGNOSTIC_ALPHA, ASSUMPTIONS, TEST_SET
from analisi.anova_contrast_editor import check_contrast_input, contrast_context
from analisi.anova_diagnostics import format_anova_error, graph_choice, ensure_graph_budget
from analisi.anova_diagnostics import validate as validate_diagnostics
from analisi.anova_ss import KEY as SUMS_OF_SQUARES, TYPE_I, TYPE_II, TYPE_III, sums_of_squares
from analisi.anova_covariates import COVARIATES, TERMS as COVARIATE_TERMS, check_request as check_covariates
from analisi.anova_covariates import requested_terms
from analisi.anova_terms import (ALLOW_NONHIERARCHICAL, CELLS_FIELD, COMPARE_FIELD, COMPARISON_CONFIDENCE, COMPARISONS_WITHOUT_INTERVALS,
                                 CONTROL_FIELD, FULL, MAX_FACTORS, MAX_ORDER, MODEL_TERMS, NEWMAN_KEULS, SELECTED,
                                 TERM_SELECTION, WITHIN_FIELD, active_factors, check_comparison_controls,
                                 check_newman_keuls, check_options, comparison_confidence, full_terms, label,
                                 missing_lower_terms, prerequisites)
from analisi.field_error import FieldError
from analisi.i18n import tr, ui

from .strings import qt

METHOD = "Multifactor ANOVA"
FACTORS = "Factors"
ORDER = "Interaction order"
GROUP_KEYS = {1: "anova.terms.group.main", 2: "anova.terms.group.two", 3: "anova.terms.group.three"}
_COLUMNS = 2  # check boxes per row inside a group


def _plain(widget):
    """Labels show factor names literally: no rich text, so ``<`` or ``&`` in a name stays as typed."""
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    return widget


def _note(name="muted"):
    note = _plain(QLabel())
    note.setObjectName(name)
    note.setVisible(False)
    return note


def _say(widget, text):
    widget.setText(text)
    widget.setVisible(bool(text))


def _mnemonic_free(text):
    """Button and check box captions treat ``&`` as a shortcut marker; a factor name keeps it."""
    return text.replace("&", "&&")


def _clean(saved):
    """The terms of a saved ``Model terms`` list: factor set → names as saved. Malformed entries are skipped."""
    terms = {}
    if isinstance(saved, (list, tuple)):
        for term in saved:
            if isinstance(term, (list, tuple)) and term and all(isinstance(name, str) for name in term):
                terms.setdefault(frozenset(term), tuple(term))
    return terms


class TermEditor(QWidget):
    """Check boxes for the terms of the model, its summary and the notes of the chosen term selection.

    The dialog sets the callables ``factors`` (ticked names in the order of ``FactorOrder``), ``offered``
    (every name of the Factors list), ``selected`` (Selected terms is on), ``order`` (the text of
    Interaction order) and ``response``. ``changed`` fires after every edit of the draft.
    """

    changed = Signal()

    def __init__(self, saved=None, parent=None, *, allow_nonhierarchical=False):
        super().__init__(parent)
        self.setObjectName("anovaTermEditor")
        self.chosen = _clean(saved)
        self.touched = bool(self.chosen)
        self.factors = lambda: []
        self.offered = lambda: []
        self.selected = lambda: False
        self.order = lambda: 1
        self.response = lambda: ""
        self.boxes = {}
        self._building = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.tools = QWidget()
        tools = QHBoxLayout(self.tools)
        tools.setContentsMargins(0, 0, 0, 0)
        self.all_button = QPushButton(tr("anova.terms.select_all"))
        self.clear_button = QPushButton(tr("anova.terms.clear"))
        self.add_button = QPushButton(tr("anova.terms.add_required"))
        for button, command in ((self.all_button, self.select_all), (self.clear_button, self.clear),
                                (self.add_button, self.add_required)):
            button.setAutoDefault(False)
            button.clicked.connect(command)
            tools.addWidget(button)
        tools.addStretch(1)
        layout.addWidget(self.tools)
        self.allow_nonhierarchical = QCheckBox(tr("anova.terms.allow_nonhierarchical"))
        self.allow_nonhierarchical.setObjectName("anovaAllowNonhierarchical")
        self.allow_nonhierarchical.setChecked(allow_nonhierarchical)
        self.allow_nonhierarchical.toggled.connect(self.describe)
        layout.addWidget(self.allow_nonhierarchical)
        self.groups = {}
        self.group_selection = {}
        for size, key in GROUP_KEYS.items():
            box = QGroupBox(tr(key))
            grid = QGridLayout(box)
            grid.setContentsMargins(10, 6, 10, 6)
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(4)
            group_choice = QCheckBox(tr("anova.terms.group_toggle"))
            group_choice.setAccessibleName(tr("anova.terms.group_toggle_name", group=tr(key)))
            group_choice.clicked.connect(
                lambda checked, size=size: self._set_terms((term for term in self.available() if len(term) == size),
                                                           checked))
            grid.addWidget(group_choice, 0, 0, 1, _COLUMNS)
            self.groups[size] = box
            self.group_selection[size] = group_choice
            layout.addWidget(box)
        self.summary = _plain(QLabel())
        layout.addWidget(self.summary)
        self.outside = _note()
        layout.addWidget(self.outside)
        self.problem = _note("notice")
        layout.addWidget(self.problem)
        self.unavailable_note = _note("notice")
        layout.addWidget(self.unavailable_note)
        self.remove_button = QPushButton(qt("qt.anova.remove_unavailable"))
        self.remove_button.setAutoDefault(False)
        self.remove_button.clicked.connect(self.remove_unavailable)
        self.remove_button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.remove_button)
        self.note = _note()
        layout.addWidget(self.note)
        self.refresh()

    # -- state ------------------------------------------------------------------------------------
    def names(self):
        return [name for name in self.factors() if isinstance(name, str)]

    def too_many(self):
        return len(self.names()) > MAX_FACTORS

    def available(self):
        """Every term the ticked Factors allow, in model order; none beyond the engine's eight factors."""
        names = self.names()
        if not names or self.too_many():
            return []
        return list(full_terms(names, min(MAX_ORDER, len(names))))

    def _order_value(self):
        try:
            value = int(str(self.order()).strip())
        except (TypeError, ValueError):
            return 1
        return max(1, min(MAX_ORDER, value))

    def _full(self):
        names = self.names()
        if not names or self.too_many():
            return []
        return list(full_terms(names, min(self._order_value(), len(names))))

    def _follow_full(self):
        """An untouched editor holds the Full hierarchy of the ticked Factors and Interaction order."""
        if not self.touched:
            self.chosen = {frozenset(term): term for term in self._full()}

    def terms(self):
        """The ticked terms that the current Factors allow, in model order (tuples of names)."""
        self._follow_full()
        return [term for term in self.available() if frozenset(term) in self.chosen]

    def unavailable(self):
        """Draft terms that the current Factors do not allow: ``(set aside, orphan)`` lists of saved names.

        An orphan names a factor that is not even in the Factors list (a column renamed or removed since
        the recipe was saved). The others wait for their factor to be ticked again.
        """
        self._follow_full()
        allowed = {frozenset(term) for term in self.available()}
        offered = set(self.offered())
        aside, orphan = [], []
        for key, names in self.chosen.items():
            if key in allowed:
                continue
            (orphan if any(name not in offered for name in names) else aside).append(names)
        return aside, orphan

    def values(self):
        """``Model terms`` of the recipe: the allowed terms in model order, then any unavailable draft term.

        Unavailable terms are never dropped silently: the engine check names them on Model terms, and
        *Remove unavailable terms* takes them out.
        """
        aside, orphan = self.unavailable()
        return [list(term) for term in self.terms()] + [list(term) for term in (*aside, *orphan)]

    def current_terms(self):
        """The terms of the model as it stands: the ticked terms for Selected terms, else the Full hierarchy."""
        return self.terms() if self.selected() else self._full()

    # -- editing ----------------------------------------------------------------------------------
    def _toggle(self, term, checked):
        if self._building:
            return
        self._follow_full()
        key = frozenset(term)
        if checked:
            self.chosen[key] = term
        else:
            self.chosen.pop(key, None)
        self.touched = True
        self.describe()

    def _set_terms(self, terms, checked):
        self._follow_full()
        for term in terms:
            if checked:
                self.chosen.setdefault(frozenset(term), term)
            else:
                self.chosen.pop(frozenset(term), None)
        self.touched = True
        self.refresh()

    def select_all(self):
        self._set_terms(self.available(), True)

    def clear(self):
        self._set_terms(self.available(), False)

    def add_required(self):
        for term in prerequisites(self.terms(), self.names()):
            self.chosen.setdefault(frozenset(term), term)
        self.touched = True
        self.refresh()
        self._focus_after_edit()

    def remove_unavailable(self):
        aside, orphan = self.unavailable()
        for names in (*aside, *orphan):
            self.chosen.pop(frozenset(names), None)
        self.touched = True
        self.refresh()
        self._focus_after_edit()

    def _focus_after_edit(self):
        """A button that hides itself hands the keyboard focus to the first term, not to nowhere."""
        target = self.focusProxy()
        if target is not None and target.isVisible():
            target.setFocus(Qt.FocusReason.OtherFocusReason)

    # -- display ----------------------------------------------------------------------------------
    def refresh(self):
        """Rebuild the check boxes for the ticked Factors, then show the state of the draft."""
        self._follow_full()
        self._building = True
        try:
            for box in self.boxes.values():
                box.setParent(None)
                box.deleteLater()
            self.boxes = {}
            for size, group in self.groups.items():
                grid = group.layout()
                members = [term for term in self.available() if len(term) == size]
                for index, term in enumerate(members):
                    box = QCheckBox(_mnemonic_free(label(term)), group)
                    box.setToolTip(" × ".join(term))
                    box.setChecked(frozenset(term) in self.chosen)
                    box.toggled.connect(lambda checked, term=term: self._toggle(term, checked))
                    grid.addWidget(box, 1 + index // _COLUMNS, index % _COLUMNS)
                    # Shown now, not by the layout's queued show: the page measures the new boxes at once,
                    # so a scrolling page never squeezes them under their height.
                    box.setVisible(True)
                    self.boxes[term] = box
        finally:
            self._building = False
        self.sync()
        self.updateGeometry()

    def sync(self):
        """Show what the mode needs: the term check boxes and tools only for Selected terms."""
        selected = bool(self.selected())
        self.tools.setVisible(selected)
        self.allow_nonhierarchical.setVisible(selected)
        for size, group in self.groups.items():
            group.setVisible(selected and any(len(term) == size for term in self.boxes))
        self.describe()

    def describe(self):
        names, selected = self.names(), bool(self.selected())
        terms = self.current_terms()
        if not names:
            _say(self.summary, tr("anova.terms.no_factors"))
        elif self.too_many():
            _say(self.summary, tr("anova.terms.error.factors"))
        elif terms:
            model = f"{self.response() or 'Y'} = {' + '.join(label(term) for term in terms)}"
            _say(self.summary, tr("anova.terms.summary", model=model))
        else:
            _say(self.summary, tr("anova.terms.summary_none"))
        used = {name for term in terms for name in term}
        idle = [name for name in names if name not in used]
        _say(self.outside, tr("anova.terms.outside", factors=", ".join(idle)) if selected and idle else "")
        require_hierarchy = not self.allow_nonhierarchical.isChecked()
        _say(self.problem, self._problems(terms) if selected and require_hierarchy else "")
        aside, orphan = self.unavailable() if selected else ([], [])
        lines = []
        if aside:
            lines.append(qt("qt.anova.set_aside", terms=", ".join(label(term) for term in aside)))
        if orphan:
            offered = set(self.offered())
            missing = list(dict.fromkeys(name for term in orphan for name in term if name not in offered))
            lines.append(qt("qt.anova.orphan", terms=", ".join(label(term) for term in orphan),
                            factors=", ".join(missing)))
        _say(self.unavailable_note, "\n".join(lines))
        self.remove_button.setVisible(bool(aside or orphan))
        note = ("anova.terms.full_note" if not selected else "anova.terms.selected_note"
                if require_hierarchy else "anova.terms.nonhierarchical_note")
        _say(self.note, tr(note))
        self.all_button.setEnabled(bool(self.available()))
        self.clear_button.setEnabled(any(frozenset(term) in self.chosen for term in self.available()))
        self.add_button.setEnabled(selected and require_hierarchy and bool(prerequisites(terms, names)))
        self._sync_group_selection()
        self.setFocusProxy(self._focus_target(selected))
        self.changed.emit()

    def _sync_group_selection(self):
        for size, group_choice in self.group_selection.items():
            checks = [box.isChecked() for term, box in self.boxes.items() if len(term) == size]
            partial = any(checks) and not all(checks)
            group_choice.setTristate(partial)
            if partial:
                group_choice.setCheckState(Qt.CheckState.PartiallyChecked)
            else:
                group_choice.setChecked(bool(checks) and all(checks))

    def _focus_target(self, selected):
        """Where ``focus_field('Model terms')`` lands: the fix for the problem shown, else the first term."""
        if not selected:
            return None
        if self.add_button.isEnabled():
            return self.add_button
        if self.remove_button.isVisibleTo(self):
            return self.remove_button
        for term in self.available():
            if term in self.boxes:
                return self.boxes[term]
        return self.all_button

    @staticmethod
    def _problems(terms):
        have = set(terms)
        lines = []
        for term in terms:
            missing = missing_lower_terms(term, have)
            if missing:
                lines.append(tr("anova.terms.needs", term=label(term), missing=", ".join(map(label, missing))))
        return "\n".join(lines)


class FactorOrder(QWidget):
    """The note of the chosen type of sums of squares, the Type I factor order and the order of the terms.

    The dialog sets ``factors`` (ticked names, worksheet order), ``kind`` (the canonical type chosen) and
    ``terms`` (the model terms in model order). ``moved`` fires after the user moves a factor.
    """

    moved = Signal()

    def __init__(self, saved=None, parent=None):
        super().__init__(parent)
        self.setObjectName("anovaFactorOrder")
        self.rank = [name for name in dict.fromkeys(saved or ()) if isinstance(name, str)]
        self.factors = lambda: []
        self.kind = lambda: TYPE_III
        self.terms = lambda: []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(4)
        self.note = _note()
        layout.addWidget(self.note)
        self.box = QWidget()
        box = QGridLayout(self.box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setHorizontalSpacing(8)
        self.caption = _plain(QLabel(tr("anova.ss.order")))
        box.addWidget(self.caption, 0, 0, 1, 2)
        self.list = QListWidget()
        self.list.setObjectName("anovaFactorOrderList")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.caption.setBuddy(self.list)
        box.addWidget(self.list, 1, 0)
        buttons = QVBoxLayout()
        self.up = QPushButton(ui("Up"))
        self.down = QPushButton(ui("Down"))
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, step=step: self.move(step))
            buttons.addWidget(button)
        buttons.addStretch(1)
        box.addLayout(buttons, 1, 1)
        self.list.installEventFilter(self)  # Ctrl+Up and Ctrl+Down move the current factor
        self.help = _plain(QLabel(f"{tr('anova.ss.order.help')} {qt('qt.anova.order_keys')}"))
        self.help.setObjectName("muted")
        box.addWidget(self.help, 2, 0, 1, 2)
        box.setColumnStretch(0, 1)
        layout.addWidget(self.box)
        self.preview = _note()
        layout.addWidget(self.preview)
        self.refresh()

    def eventFilter(self, watched, event):
        if (watched is self.list and event.type() == QEvent.Type.KeyPress
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and not self.box.isHidden()):
            self.move(-1 if event.key() == Qt.Key.Key_Up else 1)
            return True
        return super().eventFilter(watched, event)

    def names(self):
        return [name for name in self.factors() if isinstance(name, str)]

    def arrange(self, names):
        """``names`` (worksheet order) in the order chosen here. A name not seen before goes last."""
        for name in names:
            if name not in self.rank:
                self.rank.append(name)
        return [name for name in self.rank if name in names]

    def ordered(self):
        return self.arrange(self.names())

    def move(self, step):
        row = self.list.currentRow()
        names = self.ordered()
        target = row + step
        if row < 0 or not 0 <= target < len(names):
            return
        a, b = self.rank.index(names[row]), self.rank.index(names[target])
        self.rank[a], self.rank[b] = self.rank[b], self.rank[a]
        self.refresh(selected=target)
        self.moved.emit()
        self.describe()

    def refresh(self, selected=None):
        """Show the ticked factors in the order chosen, the note of the type and the order of the terms."""
        names = self.ordered()
        if selected is None:
            current = self.list.currentItem()
            picked = current.data(Qt.ItemDataRole.UserRole) if current is not None else None
            selected = names.index(picked) if picked in names else (0 if names else None)
        self.list.blockSignals(True)
        self.list.clear()
        for name in names:
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.list.addItem(item)
        if selected is not None and names:
            self.list.setCurrentRow(selected)
        self.list.blockSignals(False)
        row = self.list.sizeHintForRow(0) if names else self.list.fontMetrics().height() + 6
        self.list.setFixedHeight(min(MAX_FACTORS, max(2, len(names))) * row + 2 * self.list.frameWidth() + 4)
        self.sync()

    def sync(self):
        """Show what the type needs: the order of Type I, the notes of Type I and of Type II."""
        type_one = self.kind() == TYPE_I and bool(self.names())
        self.box.setVisible(type_one)
        several = len(self.names()) > 1
        self.up.setEnabled(type_one and several)
        self.down.setEnabled(type_one and several)
        self.describe()

    def describe(self):
        kind = self.kind()
        terms = list(self.terms()) if self.names() else []
        if kind == TYPE_I:
            _say(self.note, tr("anova.ss.note.1"))
            _say(self.preview, tr("anova.ss.preview", terms=" → ".join(label(term) for term in terms))
                 if terms else "")
        elif kind == TYPE_II and any(len(term) > 1 for term in terms):
            _say(self.note, tr("anova.ss.note.2"))
            _say(self.preview, "")
        else:
            _say(self.note, "")
            _say(self.preview, "")


class AnovaFields:
    """Binds the two editors to the generic fields of ``AnalysisDialog`` for Multifactor ANOVA."""

    def __init__(self, dialog, saved):
        self.dialog, self.saved = dialog, dict(saved)
        controls = dialog.controls
        self.factor_list = controls[FACTORS][1]
        self.response = controls["Response"][1]
        self.selection = controls[TERM_SELECTION][1]
        self.interaction = controls[ORDER][1]
        self.kind_box = controls[SUMS_OF_SQUARES][1]
        self.editor = controls[MODEL_TERMS][1]
        self.assumptions = controls[ASSUMPTIONS][1]
        self.assumptions.toggled.connect(self.sync_assumption_tests)
        self.sync_assumption_tests(self.assumptions.isChecked())
        self.attach_linked_plots()
        self.order = FactorOrder(self.saved.get(FACTORS))
        _caption, widget, form = dialog.rows[SUMS_OF_SQUARES]
        row, _role = form.getWidgetPosition(widget)
        form.insertRow(row + 1, self.order)
        self.form = form

        self.order.factors = self.ticked
        self.order.kind = self.kind
        self.order.terms = self.editor.current_terms
        self.editor.factors = self.order.ordered
        self.editor.offered = self.offered
        self.editor.selected = self.is_selected
        self.editor.order = self.interaction.text
        self.editor.response = self.response.currentText

        self.factor_list.itemChanged.connect(self._factors_changed)
        self.response.currentIndexChanged.connect(lambda _index: self.editor.describe())
        self.selection.currentIndexChanged.connect(lambda _index: self.sync_mode())
        self.interaction.textChanged.connect(lambda _text: self.editor.refresh())
        self.kind_box.currentIndexChanged.connect(lambda _index: self.order.sync())
        self.order.moved.connect(self.editor.refresh)
        self.editor.changed.connect(self.order.describe)
        self.editor.changed.connect(self.relayout)
        self.kind_box.currentIndexChanged.connect(lambda _index: self.relayout())
        self._relayout_pending = False
        self.compare = controls[COMPARE_FIELD][1]
        self.cells = controls[CELLS_FIELD][1]
        self.correction = controls["Correction"][1]
        self.linked_intervals = QCheckBox(qt("qt.anova.linked_intervals"))
        self.linked_intervals.setObjectName("anovaLinkedIntervals")
        self.linked_intervals.setChecked(saved.get(intervals.LINKED_PLOT) is True)
        _, field, form = self.dialog.rows[COMPARISON_CONFIDENCE]
        row, _role = form.getWidgetPosition(field)
        form.insertRow(row + 1, self.linked_intervals)
        self.dialog.rows[intervals.LINKED_PLOT] = None, self.linked_intervals, form
        self.compare.currentIndexChanged.connect(self.sync_comparison_levels)
        self.cells.itemChanged.connect(self.sync_comparison_levels)
        self.correction.currentIndexChanged.connect(self.sync_comparison_levels)
        self.sync_comparison_levels()
        self.attach_grouped_factor()
        # Planned contrasts (0.96): the panel reads the model factors and their levels as the dialog stands.
        self.contrasts = controls[planned.CONTRASTS][1] if planned.CONTRASTS in controls else None
        if self.contrasts is not None:
            self.contrasts.context = self.contrast_context
            for key in (planned.FACTORS, planned.CORRECTION, planned.ALPHA):
                dialog.rows[key] = dialog.rows[planned.CONTRASTS]
            self.editor.changed.connect(self.contrasts.refresh)
            self.response.currentIndexChanged.connect(lambda _index: self.contrasts.refresh())
        # Estimated marginal means: the panel lists the model factors as the dialog stands.
        self.means = controls[marginal.ENABLED][1] if marginal.ENABLED in controls else None
        if self.means is not None:
            self.means.context = self.contrast_context
            for key in (marginal.FACTORS, marginal.OVERALL, marginal.CONFIDENCE):
                dialog.rows[key] = dialog.rows[marginal.ENABLED]
            self.editor.changed.connect(self.means.refresh)
            self.response.currentIndexChanged.connect(lambda _index: self.means.refresh())
            self.order.moved.connect(self.means.refresh)
        self.order.refresh()
        self.editor.refresh()  # the term check boxes follow the order of the recipe being edited
        self.sync_mode()
        if self.means is not None:
            self.means.refresh()
        self.covariates = controls[COVARIATES][1] if COVARIATES in controls else None
        if self.covariates is not None:
            dialog.rows[COVARIATE_TERMS] = dialog.rows[COVARIATES]
            self.response.currentIndexChanged.connect(lambda _index: self.sync_covariates())
            self.factor_list.itemChanged.connect(lambda _item: self.sync_covariates())
            self.order.moved.connect(self.sync_covariates)
            self.editor.changed.connect(self.sync_covariates)
            self.interaction.textChanged.connect(lambda _text: self.sync_covariates())
            self.selection.currentIndexChanged.connect(lambda _index: self.sync_covariates())
        # Values of the covariates in the means, simple slopes and the prediction profile.
        self.slopes = controls[conditional.SLOPES][1] if conditional.SLOPES in controls else None
        self.profile = controls[conditional.PROFILE][1] if conditional.PROFILE in controls else None
        for panel, keys in ((self.slopes, conditional.SLOPE_KEYS), (self.profile, conditional.PROFILE_KEYS)):
            if panel is None:
                continue
            panel.context = self.ancova_context
            for key in keys[1:]:
                dialog.rows[key] = dialog.rows[keys[0]]
        if self.means is not None:
            self.means.covariates = self.covariate_names
            dialog.rows[conditional.VALUES] = dialog.rows[marginal.ENABLED]
        if self.covariates is not None:
            self.covariates.changed.connect(self.sync_ancova)
            self.sync_covariates()
        self.sync_ancova()
        self.editor.changed.connect(self.clear_resolved_term_error)
        self.attach_robust()

    def attach_robust(self):
        """``Robust inference`` (None or HC3) shows for Type III without covariates; a note explains HC3."""
        self.robust = self.dialog.controls[robust.KEY][1] if robust.KEY in self.dialog.controls else None
        if self.robust is None:
            return
        self.robust.setObjectName("anovaRobustInference")
        for value, key in ((robust.NONE, "anova.hc3.choice.none"), (robust.HC3, "anova.hc3.choice.hc3")):
            index = self.robust.findData(value)
            if index >= 0:  # "None" is feminine here (inferenza robusta: Nessuna)
                self.robust.setItemText(index, tr(key))
        self.robust_note = _note()
        self.robust_note.setObjectName("anovaRobustNote")
        self.robust_note.setText(tr("anova.hc3.note"))
        _caption, field, form = self.dialog.rows[robust.KEY]
        row, _role = form.getWidgetPosition(field)
        form.insertRow(row + 1, self.robust_note)
        self.robust_form = form
        self.kind_box.currentIndexChanged.connect(lambda _index: self.sync_robust())
        self.robust.currentIndexChanged.connect(lambda _index: self.sync_robust())
        if self.covariates is not None:
            self.covariates.changed.connect(self.sync_robust)
        self.sync_robust()

    def robust_available(self):
        """HC3 belongs to Type III without covariates: the fixed crossed factors of this first version."""
        return self.kind() == TYPE_III and not self.covariate_names()

    def sync_robust(self, *_args):
        if self.robust is None:
            return
        available = self.robust_available()
        self.dialog._set_field_visibility({robust.KEY: available})
        self.robust_form.setRowVisible(self.robust_note, available and self.robust.currentData() == robust.HC3)
        if self.dialog.error_field == robust.KEY and robust.KEY in self.dialog.hidden:
            self.dialog.clear_field_error(robust.KEY)
        self.relayout()

    def clear_resolved_term_error(self):
        if self.dialog.error_field != MODEL_TERMS:
            return
        options = {
            FACTORS: self.editor.names(), TERM_SELECTION: self.selection.currentData(),
            MODEL_TERMS: self.editor.values(), ALLOW_NONHIERARCHICAL: self.editor.allow_nonhierarchical.isChecked(),
        }
        try:
            check_options(options)
        except FieldError:
            return
        self.dialog.clear_field_error(MODEL_TERMS)

    def attach_linked_plots(self):
        self.diagnostics = self.dialog.controls[diagnostic.DIAGNOSTICS][1]
        self.inline_graph = self.dialog.controls[diagnostic.GRAPH][1]
        group = QWidget()
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.linked_plots = {}
        initial = diagnostic.requested_linked_plots(self.saved)
        for graph in diagnostic.GRAPHS[1:]:
            box = QCheckBox(tr(diagnostic.GRAPH_CHOICE_KEYS[graph]))
            box.setChecked(graph in initial)
            self.linked_plots[graph] = box
            layout.addWidget(box)
        group.setFocusProxy(next(iter(self.linked_plots.values())))
        caption = _plain(QLabel(tr(diagnostic.LABEL_KEYS[diagnostic.LINKED_PLOTS])))
        _, field, form = self.dialog.rows[diagnostic.GRAPH]
        row, _role = form.getWidgetPosition(field)
        form.insertRow(row + 1, caption, group)
        self.dialog.rows[diagnostic.LINKED_PLOTS] = caption, group, form
        self.diagnostics.toggled.connect(self.sync_linked_plots)
        self.inline_graph.currentIndexChanged.connect(self.sync_linked_plots)
        self.linked_plots[diagnostic.GRAPH_QQ].toggled.connect(self.sync_linked_plots)
        self.sync_linked_plots()

    def sync_linked_plots(self, _changed=None):
        enabled = self.diagnostics.isChecked()
        inline = self.inline_graph.currentData()
        qq = enabled and (inline == diagnostic.GRAPH_QQ or self.linked_plots[diagnostic.GRAPH_QQ].isChecked())
        self.dialog._set_field_visibility({diagnostic.LINKED_PLOTS: enabled, diagnostic.QQ_SCALE: qq, diagnostic.QQ_LINE: qq})
        for graph, box in self.linked_plots.items():
            box.setEnabled(graph != inline)

    def attach_grouped_factor(self):
        self.grouped_factor = QComboBox()
        self.grouped_factor.setObjectName("anovaObservedSeries")
        self.grouped_factor.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.grouped_factor.setMinimumContentsLength(16)
        self.grouped_factor.setPlaceholderText(qt("qt.anova.grouped_choose"))
        self.grouped_factor.setToolTip(qt("qt.anova.grouped_help"))
        self.grouped_factor.currentIndexChanged.connect(self.remember_grouped_factor)
        self.grouped_factor_draft = self.saved.get(grouped.PRIMARY)
        caption = _plain(QLabel(qt("qt.anova.grouped_factor")))
        caption.setBuddy(self.grouped_factor)
        _, field, form = self.dialog.rows[fdr_control.LEVEL]
        row, _role = form.getWidgetPosition(field)
        form.insertRow(row + 1, caption, self.grouped_factor)
        self.dialog.rows[grouped.PRIMARY] = caption, self.grouped_factor, form
        self.editor.changed.connect(self.sync_grouped_factor)
        self.sync_grouped_factor()

    def remember_grouped_factor(self, _index):
        self.grouped_factor_draft = self.grouped_factor.currentData()

    def sync_grouped_factor(self):
        factors = self.model_factors()
        available = len(factors) >= 2
        combo = self.grouped_factor
        combo.blockSignals(True)
        try:
            combo.clear()
            if not self.saved.get(grouped.PRIMARY):
                combo.addItem(qt("qt.anova.grouped_none"), None)
            if available:
                for factor in factors:
                    combo.addItem(factor, factor)
            selected = combo.findData(self.grouped_factor_draft)
            combo.setCurrentIndex(selected if selected >= 0 or self.saved.get(grouped.PRIMARY) else 0)
        finally:
            combo.blockSignals(False)
        combo.setEnabled(available)

    def sync_comparison_levels(self, _changed=None):
        compared = self.compare.currentData()
        cells = any(self.cells.item(row).checkState() == Qt.CheckState.Checked
                    for row in range(self.cells.count()))
        correction = self.correction.currentData()
        active = bool(compared or cells)
        show_intervals = active and correction not in COMPARISONS_WITHOUT_INTERVALS
        self.dialog._set_field_visibility({
            COMPARISON_CONFIDENCE: show_intervals,
            intervals.LINKED_PLOT: show_intervals,
            fdr_control.LEVEL: active and correction in fdr_control.FDR_METHODS,
        })
        if self.dialog.error_field in {COMPARISON_CONFIDENCE, intervals.LINKED_PLOT, fdr_control.LEVEL} and (
                self.dialog.error_field in self.dialog.hidden):
            self.dialog.clear_field_error(self.dialog.error_field)

    def sync_covariates(self):
        """The columns offered as covariates follow the response and the factors of the model."""
        if self.covariates is None:
            return
        response = self.response.currentData() or self.response.currentText()
        self.covariates.set_roles(response, self.model_factors(), self.model_pairs())

    def covariate_names(self):
        """The covariates that are checked in the model, in the order of the worksheet list."""
        return self.covariates.checked() if self.covariates is not None else []

    def model_pairs(self):
        """The two-factor interactions that the model as the dialog stands contains."""
        names = self.order.ordered()
        if self.is_selected():
            terms = self.editor.terms()
        else:
            from analisi.anova_terms import full_terms
            terms = full_terms(names, min(self.editor._order_value(), len(names))) if names else []
        return [tuple(term) for term in terms if len(term) == 2]

    def ancova_context(self):
        """Covariates, model factors and their levels, for the simple-slopes and profile panels."""
        model, levels, _check = self.contrast_context()
        return self.covariate_names(), model, levels

    def sync_ancova(self):
        """The conditional panels and the means follow the covariates and the model factors."""
        for panel in (self.slopes, self.profile):
            if panel is not None:
                panel.refresh()
        if self.means is not None:
            self.means.refresh()

    # -- live state -------------------------------------------------------------------------------
    def ticked(self):
        """The names ticked in Factors, in the order of the worksheet list."""
        items = (self.factor_list.item(row) for row in range(self.factor_list.count()))
        return [item.text() for item in items if item.checkState() == Qt.CheckState.Checked]

    def sync_assumption_tests(self, enabled):
        self.dialog._set_field_visibility({TEST_SET: enabled, DIAGNOSTIC_ALPHA: enabled})

    def offered(self):
        return [self.factor_list.item(row).text() for row in range(self.factor_list.count())]

    def is_selected(self):
        return self.selection.currentData() == SELECTED

    def kind(self):
        value = self.kind_box.currentData()
        return value if value in (TYPE_I, TYPE_II, TYPE_III) else TYPE_III

    def model_factors(self):
        """The factors of the model as the dialog stands, in the order of the recipe's Factors."""
        names = self.order.ordered()
        return active_factors(names, self.editor.terms()) if self.is_selected() else names

    def contrast_context(self):
        """Model factors, their levels in the rows the fit will use, and the engine's data check."""
        model = self.model_factors()
        response = self.response.currentData() or self.response.currentText()
        levels, check = contrast_context(self.dialog.data, response, model)
        return model, levels, check

    def relayout(self):
        """Measure the Options page again once the editors settle.

        Notes appear, wrap and vanish as the choices change. The scrolling page sizes itself by height for
        width; a measure taken in the same event as the change can be short, and the term check boxes would
        then be drawn squeezed. One deferred pass per burst of changes recomputes it.
        """
        if self._relayout_pending:
            return
        self._relayout_pending = True

        def run():
            self._relayout_pending = False
            page = self.form.parentWidget()
            if page is None:
                return
            for widget in (self.editor, self.order):
                widget.updateGeometry()
            self.form.invalidate()
            self.form.activate()  # lay the page out now, so what is drawn next is already measured
            page.updateGeometry()

        QTimer.singleShot(0, self.editor, run)

    def _factors_changed(self, _item=None):
        self.order.refresh()
        self.editor.refresh()

    def sync_mode(self):
        """Interaction order belongs to Full hierarchy; the term check boxes to Selected terms."""
        selected = self.is_selected()
        self.form.setRowVisible(self.interaction, not selected)
        if selected:
            self.dialog.hidden.add(ORDER)
        else:
            self.dialog.hidden.discard(ORDER)
        self.editor.sync()

    # -- recipe -----------------------------------------------------------------------------------
    def canonical(self, options):
        """The recipe as the classic dialog writes it, from the generic values of the dialog.

        ``Factors`` follows the order chosen for Type I. Full hierarchy keeps the recipe free of the 0.83
        keys unless the recipe being edited already had them; Selected terms writes the terms and leaves
        Interaction order out unless the recipe had it. Type III is omitted when the recipe had no
        ``Sums of squares``.
        """
        options = dict(options)
        if FACTORS in options:
            options[FACTORS] = self.order.arrange(list(options[FACTORS]))
        options.pop(ALLOW_NONHIERARCHICAL, None)
        if options.get(TERM_SELECTION) == SELECTED:
            options[MODEL_TERMS] = self.editor.values()
            if self.editor.allow_nonhierarchical.isChecked():
                options[ALLOW_NONHIERARCHICAL] = True
            if ORDER in self.saved:
                try:
                    options[ORDER] = int(self.interaction.text().strip())
                except ValueError:
                    options[ORDER] = self.saved[ORDER]
        else:
            options.pop(MODEL_TERMS, None)
            if TERM_SELECTION not in self.saved:
                options.pop(TERM_SELECTION, None)
        if options.get(SUMS_OF_SQUARES) == TYPE_III and SUMS_OF_SQUARES not in self.saved:
            options.pop(SUMS_OF_SQUARES, None)
        # Robust inference: None is written only when the recipe being edited had the key; hidden is absent.
        if options.get(robust.KEY) == robust.NONE and robust.KEY not in self.saved:
            options.pop(robust.KEY, None)
        primary = (self.grouped_factor.currentData() if self.grouped_factor.isEnabled()
                   else self.saved.get(grouped.PRIMARY))
        if primary is not None:
            options[grouped.PRIMARY] = primary
        if not self.linked_intervals.isHidden() and self.linked_intervals.isChecked():
            options[intervals.LINKED_PLOT] = True
        if self.diagnostics.isChecked():
            selected = [graph for graph, box in self.linked_plots.items() if box.isEnabled() and box.isChecked()]
            if selected:
                options[diagnostic.LINKED_PLOTS] = selected
        if options.get(diagnostic.QQ_SCALE) == diagnostic.QQ_NORMAL and diagnostic.QQ_SCALE not in self.saved:
            options.pop(diagnostic.QQ_SCALE, None)
        if DIAGNOSTIC_ALPHA in self.saved:
            options.setdefault(DIAGNOSTIC_ALPHA, self.saved[DIAGNOSTIC_ALPHA])
        from analisi.workbench import METHODS
        keys = list(METHODS[METHOD])
        return {**{key: options[key] for key in keys if key in options},
                **{key: value for key, value in options.items() if key not in keys}}

    def check(self, options):
        """The cheap checks of the engine, before the dialog closes. The fit runs on the worker."""
        from analisi.workbench import _anova_row_count, check_anova_options
        kind = sums_of_squares(options)
        covariate_names = check_covariates(options) or ()
        robust.requested(options, sums_of_squares=kind, covariates=covariate_names)
        terms = check_options(options)
        factors = options.get(FACTORS) or []
        if terms is not None:
            check_comparison_controls(options, factors, terms)
        check_anova_options(options)
        if options.get("Correction") == NEWMAN_KEULS and (options.get(CELLS_FIELD) or options.get(COMPARE_FIELD)):
            check_newman_keuls(options.get(WITHIN_FIELD), options.get("Families", "Separate").lower(),
                              options.get(CONTROL_FIELD, "").strip())
        comparison_confidence(options)
        if options.get("Correction") in fdr_control.FDR_METHODS and (options.get(CELLS_FIELD) or options.get(COMPARE_FIELD)):
            fdr_control.discovery_level(options)
        model = active_factors(factors, terms) if terms is not None else list(factors)
        if self.saved.get(grouped.PRIMARY) and len(model) >= 2 and options.get(grouped.PRIMARY) not in model:
            raise FieldError(grouped.PRIMARY, qt("qt.anova.grouped_choose"))
        check_contrast_input(options, self.dialog.data, model)
        requested_terms(options, list(covariate_names), model)
        slope_request = conditional.check_slopes(options, covariate_names, model)
        profile_request = conditional.check_profile(options, covariate_names, model)
        request = marginal.check_options(options, model)
        mean_values = {}
        if request is not None:
            marginal.check_data(request, self.dialog.data, options.get("Response"), model)
            mean_values = conditional.check_means_values(options, covariate_names)
        conditional.check_budgets(self.dialog.data, options.get("Response"), model, list(covariate_names), request,
                                  mean_values, slope_request, profile_request)
        validate_diagnostics(options)
        graph = graph_choice(options)
        linked = diagnostic.requested_linked_plots(options)
        if graph != "None" or linked:
            used = active_factors(factors, terms) if terms is not None else factors
            count = _anova_row_count(self.dialog.data, options.get("Response"), used, covariate_names)
            if count is not None:
                ensure_graph_budget(count, graph, linked)

    @staticmethod
    def message(error):
        """An engine error in the active language, prefixed by its field caption when the engine words it."""
        if isinstance(error, FieldError):
            return format_anova_error(error) or fdr_control.format_fdr_error(error) or str(error)
        return str(error)


def attach(dialog, saved):
    """The ANOVA bindings of a dialog showing Multifactor ANOVA; None for any other analysis."""
    if dialog.method != METHOD or MODEL_TERMS not in dialog.controls:
        return None
    return AnovaFields(dialog, saved)


__all__ = ["AnovaFields", "FactorOrder", "TermEditor", "attach", "FULL", "SELECTED"]
