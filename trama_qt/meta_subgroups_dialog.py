"""The Subgroups page of Meta-analysis of effect estimates in the Qt analysis dialog.

One optional page: the subgroup column, the heterogeneity model, the subgroup order (visible before the calculation,
moved with Up/Down or Alt+Up/Alt+Down, restored to the order of first appearance), the pairwise comparisons and the
graph choices. The other pages keep the fields of the base analysis. A meta-analysis that never chose a subgroup
column writes none of these keys, so older recipes and results stay byte for byte the same.

The page computes nothing: the level list and the hints read the worksheet cells; the checks of the engine
(``meta_subgroups.check_options``) run before the dialog closes and the fit runs on the worker.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QLineEdit, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from analisi import meta_analysis as base
from analisi import meta_subgroups as engine
from analisi.i18n import localized_count, tr, translate_message, ui

from .jonckheere_terpstra_dialog import _OrderList
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGE = "subgroups"
_BASE_ONLY = (base.MODEL, base.INTERVAL, base.LEAVE_ONE_OUT)  # replaced by the heterogeneity model


def page_specs(method):
    """The extra page of Meta-analysis of effect estimates."""
    return ((PAGE, tr("metasub.tab")),) if method == base.META_ANALYSIS else ()


class LevelOrder(QWidget):
    """The subgroup order: one row per level, Up/Down (Alt+Up/Alt+Down) and Restore."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.found = []
        self.list = _OrderList(self)
        self.list.setObjectName("metasubOrder")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(150)
        self.list.setAccessibleName(tr("metasub.field.order"))
        self.setFocusProxy(self.list)
        self.up = QPushButton(tr("metasub.order.up"))
        self.down = QPushButton(tr("metasub.order.down"))
        self.reset = QPushButton(tr("metasub.order.reset"))
        buttons = QVBoxLayout()
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, step=step: self.move(step))
            buttons.addWidget(button)
        self.reset.setAutoDefault(False)
        self.reset.clicked.connect(self.restore)
        buttons.addWidget(self.reset)
        buttons.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(buttons)
        self.list.currentRowChanged.connect(self._sync_buttons)
        self._sync_buttons()

    def values(self):
        return [self.list.item(row).text() for row in range(self.list.count())]

    def set_levels(self, names):
        current = self.list.currentItem().text() if self.list.currentItem() else None
        self.list.blockSignals(True)
        self.list.clear()
        for name in names:
            item = QListWidgetItem(str(name))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.list.addItem(item)
        self.list.blockSignals(False)
        rows = [row for row in range(self.list.count()) if self.list.item(row).text() == current]
        self.list.setCurrentRow(rows[0] if rows else (0 if self.list.count() else -1))
        self._sync_buttons()
        self.changed.emit()

    def move(self, step):
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._sync_buttons()
        self.changed.emit()

    def restore(self):
        self.set_levels(self.found)

    def _sync_buttons(self, *_):
        row, count = self.list.currentRow(), self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.reset.setEnabled(count > 1 and self.values() != self.found)


class SubgroupEditor:
    """Binds the subgroup keys of a Meta-analysis recipe to the Subgroups page of the AnalysisDialog."""

    def __init__(self, dialog, form, saved):
        self.dialog = dialog
        self.form = form
        self.data = dialog.data
        self.saved_order = [str(level) for level in saved.get(engine.ORDER) or []] if engine.active(saved) else []

        form.addRow(_note(tr("metasub.note.intro")))
        self.column = _combo("metasubColumn")
        self.column.addItem(tr("metasub.caption.none"), "")
        for name in self.data.columns:
            self.column.addItem(str(name), str(name))
        _select(self.column, saved.get(engine.SUBGROUP) or "",
                missing=lambda name: tr("metasub.caption.missing_column", column=name))
        self.column.setAccessibleName(tr("metasub.field.subgroup"))
        form.addRow(_caption(tr("metasub.field.subgroup")), self.column)
        self.active_note = _note(tr("metasub.note.active"))
        self.active_note.setObjectName("infoBanner")
        form.addRow(self.active_note)

        self.model = _combo("metasubModel", contents=16)
        for choice in engine.MODELS:
            self.model.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.model, saved.get(engine.HETEROGENEITY, engine.DEFAULTS[engine.HETEROGENEITY]))
        self.model.setAccessibleName(tr("metasub.field.model"))
        self.model_caption = _caption(tr("metasub.field.model"))
        form.addRow(self.model_caption, self.model)
        self.model_note = _note("")
        form.addRow(self.model_note)
        self.singleton_note = _note("")
        self.singleton_note.setObjectName("infoBanner")
        form.addRow(self.singleton_note)

        self.order = LevelOrder()
        self.order_caption = _caption(tr("metasub.field.order"))
        form.addRow(self.order_caption, self.order)
        self.levels_note = _note("")
        form.addRow(self.levels_note)
        self.changes_note = _note("")
        self.changes_note.setObjectName("infoBanner")
        form.addRow(self.changes_note)
        self.order_note = _note(tr("metasub.note.order"))
        form.addRow(self.order_note)

        self.pairwise = QCheckBox()
        self.pairwise.setObjectName("metasubPairwise")
        self.pairwise.setChecked(saved.get(engine.PAIRWISE, engine.DEFAULTS[engine.PAIRWISE]) is True)
        self.pairwise.setAccessibleName(tr("metasub.field.pairwise"))
        self.pairwise_caption = _caption(tr("metasub.field.pairwise"))
        form.addRow(self.pairwise_caption, self.pairwise)
        self.pairwise_note = _note(tr("metasub.note.pairwise"))
        form.addRow(self.pairwise_note)

        self.study_order = _combo("metasubStudyOrder", contents=16)
        for choice in engine.STUDY_ORDERS:
            self.study_order.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.study_order, saved.get(engine.STUDY_ORDER, engine.DEFAULTS[engine.STUDY_ORDER]))
        self.study_order.setAccessibleName(tr("metasub.field.study_order"))
        self.study_order_caption = _caption(tr("metasub.field.study_order"))
        form.addRow(self.study_order_caption, self.study_order)
        self.shown = _combo("metasubShown", contents=16)
        for choice in engine.SHOWN:
            self.shown.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.shown, saved.get(engine.STUDIES_SHOWN, engine.DEFAULTS[engine.STUDIES_SHOWN]))
        self.shown.setAccessibleName(tr("metasub.field.shown"))
        self.shown_caption = _caption(tr("metasub.field.shown"))
        form.addRow(self.shown_caption, self.shown)
        self.per_group = QLineEdit(str(saved.get(engine.PER_GROUP, engine.DEFAULTS[engine.PER_GROUP])))
        self.per_group.setObjectName("metasubPerGroup")
        self.per_group.setAccessibleName(tr("metasub.field.per_group"))
        self.per_group.setMaximumWidth(90)
        self.per_group_caption = _caption(tr("metasub.field.per_group"))
        form.addRow(self.per_group_caption, self.per_group)
        self.graph_note = _note(tr("metasub.note.graph", limit=localized_count(f"{engine.MAX_DRAWN:,}")))
        form.addRow(self.graph_note)
        _stretch(form)

        self.widgets = {engine.SUBGROUP: self.column, engine.HETEROGENEITY: self.model, engine.ORDER: self.order,
                        engine.PAIRWISE: self.pairwise, engine.STUDY_ORDER: self.study_order,
                        engine.STUDIES_SHOWN: self.shown, engine.PER_GROUP: self.per_group}
        self.column.currentIndexChanged.connect(lambda _index: self._column_changed())
        self.model.currentIndexChanged.connect(lambda _index: self._changed(engine.HETEROGENEITY))
        self.order.changed.connect(self._order_changed)
        self.pairwise.toggled.connect(lambda _on: self._changed(engine.PAIRWISE))
        self.study_order.currentIndexChanged.connect(lambda _index: self._changed(engine.STUDY_ORDER))
        self.shown.currentIndexChanged.connect(lambda _index: self._changed(engine.STUDIES_SHOWN))
        self.per_group.textChanged.connect(lambda _text: self._changed(engine.PER_GROUP))
        for name in (base.ESTIMATE, base.SE, base.MEASURE):  # the usable rows, so the levels, depend on these
            control = dialog.controls.get(name, (None, None))[1]
            if control is not None and hasattr(control, "currentIndexChanged"):
                control.currentIndexChanged.connect(lambda _index: self._refresh_levels())
        self._refresh_levels()

    # -- state -----------------------------------------------------------------------------------------------------
    def chosen(self):
        return bool(self.column.currentData())

    def _base_options(self):
        """The base fields as the dialog shows them now (columns and measure), enough to read the usable rows."""
        options = {}
        for name in (base.STUDY, base.ESTIMATE, base.SE, base.MEASURE):
            control = self.dialog.controls.get(name, (None, None))[1]
            if control is not None and hasattr(control, "currentData"):
                options[name] = control.currentData() or None
        return options

    def _probe(self, **extra):
        return {**self._base_options(), engine.SUBGROUP: self.column.currentData(), engine.ORDER: [],
                engine.HETEROGENEITY: engine.SHARED, **extra}

    def _refresh_levels(self):
        """Levels of the usable rows in the saved order (rule of the engine) and the hints that depend on them."""
        if not self.chosen():
            self.order.found = []
            self.order.set_levels([])
            self._refresh()
            return
        probe = self._probe()
        found = engine.levels_found(self.data, probe)
        if found is None:  # the base columns are not chosen yet: every non-blank level of the column
            cells = self.data[self.column.currentData()].tolist() if self.column.currentData() in self.data else []
            found = list(dict.fromkeys(engine.level_text(raw) for raw in cells if not base._blank(raw)))
        self.order.found = found
        order, _added, _removed = engine.resolve_order(found, self.order.values() or self.saved_order)
        _order, added, removed = engine.resolve_order(found, self.saved_order)  # changes since the saved recipe
        self.order.set_levels(order)
        self._refresh(added=added, removed=removed)

    def _refresh(self, added=None, removed=None):
        on = self.chosen()
        for widget in (self.active_note, self.model_caption, self.model, self.model_note, self.order_caption,
                       self.order, self.levels_note, self.order_note, self.pairwise_caption, self.pairwise,
                       self.pairwise_note, self.study_order_caption, self.study_order, self.shown_caption, self.shown,
                       self.per_group_caption, self.per_group, self.graph_note):
            widget.setVisible(on)
        for name in _BASE_ONLY:  # with subgroups the heterogeneity model replaces these fields
            control = self.dialog.controls.get(name, (None, None))[1]
            if control is not None:
                control.setEnabled(not on)
        self.model_note.setText(tr("metasub.note.model." + {engine.COMMON: "common", engine.SHARED: "shared",
                                                            engine.SEPARATE: "separate"}[self.model.currentData()]))
        singles = engine.singletons(self.data, self._probe()) if on else []
        item = self.model.model().item(self.model.findData(engine.SEPARATE))
        item.setEnabled(not singles)  # REML per subgroup needs 2 studies in every subgroup
        self.singleton_note.setText(tr("metasub.note.singletons", names=", ".join(singles or [])))
        self.singleton_note.setVisible(on and bool(singles))
        count = self.order.list.count()
        self.levels_note.setText(tr("metasub.note.levels", count=count))
        if added is not None or removed is not None:
            changes = engine.change_text(added or [], removed or [])
            self.changes_note.setText(tr("metasub.note.changes", changes=changes))
            self.changes_note.setVisible(on and changes != engine.NO_CHANGES)
        elif not on:
            self.changes_note.setVisible(False)
        self.per_group.setEnabled(self.shown.currentData() == engine.LARGEST)

    def _column_changed(self):
        self.dialog.clear_field_error(engine.SUBGROUP)
        self.saved_order = []
        self.order.set_levels([])
        self._refresh_levels()

    def _order_changed(self):
        self.dialog.clear_field_error(engine.ORDER)

    def _changed(self, field):
        self.dialog.clear_field_error(field)
        if field == engine.HETEROGENEITY:
            self.dialog.clear_field_error(engine.SUBGROUP)
        self._refresh()

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        """The subgroup keys of the recipe; none at all without a subgroup column."""
        if not self.chosen():
            return {}
        text = self.per_group.text().strip()
        return {engine.SUBGROUP: self.column.currentData(), engine.HETEROGENEITY: self.model.currentData(),
                engine.ORDER: self.order.values(), engine.PAIRWISE: self.pairwise.isChecked(),
                engine.STUDY_ORDER: self.study_order.currentData(), engine.STUDIES_SHOWN: self.shown.currentData(),
                engine.PER_GROUP: int(text) if text.isdigit() else text}

    def check(self, options):
        """Columns, rows, levels and the feasibility of the model; the fit runs on the worker."""
        if engine.active(options):
            engine.check_options(self.data, options)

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
    return SubgroupEditor(dialog, pages[PAGE], saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: (tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS  # noqa: E731
                            else tr(base.LABEL_KEYS[text]) if text in base.LABEL_KEYS else text)
    convert = {"field": caption, "other": caption, "limit": localized_count, "count": localized_count}
    shown = translate_message(str(error), engine.ERROR_PREFIX, convert=convert)
    if shown == str(error):
        shown = translate_message(str(error), base.ERROR_PREFIX, convert=convert)
    return ui(shown) if shown == str(error) else shown


__all__ = ["LevelOrder", "SubgroupEditor", "attach", "message", "page_specs"]
