"""Canonical correlation in the Qt analysis dialog.

Three pages hold the recipe: Data (the X and the Y set, each a ticked list in the order the results use, and the row
labels), Options (pairs shown, score table, graph and its pair) and Projection (another worksheet of the project, the
column each X and Y variable reads there, its row labels).

A column ticked in one set is unticked in the other, so the two sets stay disjoint while the user works; the engine
checks it again. A note under the lists repeats the roles, the number of canonical pairs and the complete rows. The
recipe keeps the canonical English field names of ``analisi.canonical_correlation``; only the captions are translated.
Nothing here fits: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel

from analisi import canonical_correlation as engine
from analisi.canonical_correlation_labels import describe_error
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr
from analisi.multinomial_logit import is_text_column

from .cochran_q_dialog import ConditionOrder
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "cca.tab.data"), ("options", "cca.tab.options"), ("projection", "cca.tab.projection"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class SetList(ConditionOrder):
    """A ticked list of columns in order, with the captions of this analysis."""

    def __init__(self, name, columns, saved):
        super().__init__(columns, saved)
        self.setObjectName(name)
        self.list.setObjectName(f"{name}List")
        self.up.setText(tr("cca.order.up"))
        self.down.setText(tr("cca.order.down"))
        self.up.setObjectName(f"{name}Up")
        self.down.setObjectName(f"{name}Down")
        self.list.setMaximumHeight(max(110, min(210, 24 * len(columns) + 8)))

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
    """The numeric columns of the worksheet, and any saved column that is still there (shown even if it became text,
    so the engine can say why)."""
    columns = [str(name) for name in data.columns]
    kept = {str(name) for name in saved if str(name) in columns}
    return [name for name in columns if name in kept or not is_text_column(data, name)]


def _saved_list(saved, field):
    value = saved.get(field)
    return [str(name) for name in value] if isinstance(value, (list, tuple)) else []


class CanonicalEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        self.saved = saved
        self.mapping_saved = dict(saved.get(engine.COLUMNS) or {}) if isinstance(saved.get(engine.COLUMNS), dict) \
            else {}
        self.forms = {}
        data_form, options_form, projection_form = pages["variables"], pages["options"], pages["projection"]
        saved_x, saved_y = _saved_list(saved, engine.X_VARIABLES), _saved_list(saved, engine.Y_VARIABLES)
        columns = _usable_columns(self.data, [*saved_x, *saved_y])

        # ---- Data
        data_form.addRow(_note(tr("cca.hint.data")))
        self.x = SetList("ccaX", columns, saved_x)
        self.x.setAccessibleName(tr("cca.field.x"))
        self.x.list.setAccessibleName(tr("cca.field.x"))
        data_form.addRow(_caption(tr("cca.field.x")), self.x)
        self.y = SetList("ccaY", columns, [name for name in saved_y if name not in saved_x])
        self.y.setAccessibleName(tr("cca.field.y"))
        self.y.list.setAccessibleName(tr("cca.field.y"))
        data_form.addRow(_caption(tr("cca.field.y")), self.y)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = _combo("ccaLabels", contents=14)
        self.labels.addItem(tr("cca.caption.none_column"), "")
        for name in (str(column) for column in self.data.columns):
            self.labels.addItem(name, name)
        _select(self.labels, saved.get(engine.ROW_LABELS) or "",
                missing=lambda name: tr("cca.caption.missing_column", column=name))
        self.labels.setAccessibleName(tr("cca.field.labels"))
        data_form.addRow(_caption(tr("cca.field.labels")), self.labels)
        data_form.addRow(_note(tr("cca.hint.labels")))
        self.forms[engine.X_VARIABLES] = (data_form, self.x)
        self.forms[engine.Y_VARIABLES] = (data_form, self.y)
        self.forms[engine.ROW_LABELS] = (data_form, self.labels)

        # ---- Options
        self.pairs = _combo("ccaPairs", contents=10)
        self.pairs.setAccessibleName(tr("cca.field.pairs"))
        options_form.addRow(_caption(tr("cca.field.pairs")), self.pairs)
        options_form.addRow(_note(tr("cca.hint.pairs")))
        self.scores = QCheckBox()
        self.scores.setObjectName("ccaScores")
        self.scores.setChecked(bool(saved.get(engine.SCORES, True)))
        self.scores.setAccessibleName(tr("cca.field.scores"))
        options_form.addRow(_caption(tr("cca.field.scores")), self.scores)
        options_form.addRow(_note(tr("cca.hint.scores")))
        self.graph = QCheckBox()
        self.graph.setObjectName("ccaGraph")
        self.graph.setChecked(bool(saved.get(engine.GRAPH, False)))
        self.graph.setAccessibleName(tr("cca.field.graph"))
        options_form.addRow(_caption(tr("cca.field.graph")), self.graph)
        self.graph_pair = _combo("ccaGraphPair", contents=10)
        self.graph_pair.setAccessibleName(tr("cca.field.graph_pair"))
        options_form.addRow(_caption(tr("cca.field.graph_pair")), self.graph_pair)
        options_form.addRow(_note(tr("cca.hint.graph")))
        self.forms.update({engine.PAIRS: (options_form, self.pairs), engine.SCORES: (options_form, self.scores),
                           engine.GRAPH: (options_form, self.graph),
                           engine.GRAPH_PAIR: (options_form, self.graph_pair)})

        # ---- Projection
        projection_form.addRow(_note(tr("cca.hint.projection")))
        self.sheet = _combo("ccaSheet")
        self.sheet.addItem(tr("cca.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("cca.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("cca.field.sheet"))
        projection_form.addRow(_caption(tr("cca.field.sheet")), self.sheet)
        self.mapping = Grid("ccaMapping", [tr("cca.header.Variable"), tr("cca.header.Block"),
                                           tr("cca.field.column")])
        self.mapping.setAccessibleName(tr("cca.field.columns"))
        projection_form.addRow(self.mapping)
        self.sheet_labels = _combo("ccaSheetLabels", contents=14)
        self.sheet_labels.setAccessibleName(tr("cca.field.sheet_labels"))
        self.sheet_labels_saved = saved.get(engine.SHEET_LABELS)
        projection_form.addRow(_caption(tr("cca.field.sheet_labels")), self.sheet_labels)
        self.sheet_note = _note(tr("cca.hint.mapping" if self.sources else "cca.hint.no_sheet"))
        projection_form.addRow(self.sheet_note)
        projection_form.addRow(_note(tr("cca.hint.projection_changed")))
        self.forms[engine.SHEET] = (projection_form, self.sheet)
        self.forms[engine.COLUMNS] = (projection_form, self.mapping)
        self.forms[engine.SHEET_LABELS] = (projection_form, self.sheet_labels)

        for form in (data_form, options_form, projection_form):
            _stretch(form)
        self._fill_pairs(saved.get(engine.PAIRS, 0), saved.get(engine.GRAPH_PAIR, 1))
        self._fill_mapping()
        self._fill_sheet_labels()
        self._sync_roles()
        self.x.changed.connect(lambda: self._set_changed(self.x, self.y, engine.X_VARIABLES))
        self.y.changed.connect(lambda: self._set_changed(self.y, self.x, engine.Y_VARIABLES))
        self.labels.currentIndexChanged.connect(self._labels_changed)
        self.pairs.currentIndexChanged.connect(self._pairs_changed)
        self.scores.toggled.connect(lambda _checked: dialog.clear_field_error(engine.SCORES))
        self.graph.toggled.connect(self._graph_changed)
        self.graph_pair.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.GRAPH_PAIR))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.sheet_labels.currentIndexChanged.connect(
            lambda _index: dialog.clear_field_error(engine.SHEET_LABELS))
        self._enable()

    # -- the two sets ------------------------------------------------------------------------------------------------
    def _roots(self):
        return min(len(self.x.values()), len(self.y.values()))

    def _complete_rows(self, names):
        """Rows with every chosen cell filled and not excluded (what the engine uses), counted without reading
        numbers."""
        if not names:
            return 0
        filled = np.ones(len(self.data), dtype=bool)
        for name in names:
            if name in self.data.columns:
                filled &= engine._filled(self.data[name])
        excluded = engine._excluded_cells(self.data)
        for name in names:
            rows = [row for row in excluded.get(name, ()) if 0 <= row < len(filled)]
            filled[rows] = False
        return int(filled.sum())

    def _sync_roles(self):
        x, y = self.x.values(), self.y.values()
        none = tr("cca.hint.roles_none")
        lines = [tr("cca.hint.roles", x=", ".join(x) or none, y=", ".join(y) or none, pairs=self._roots())]
        if x and y:
            lines.append(tr("cca.hint.roles_rows", rows=localized_count(f"{self._complete_rows([*x, *y]):,}"),
                            needed_minus=len(x) + len(y)))
        self.roles.setText("\n".join(lines))

    def _set_changed(self, source, other, field):
        self.dialog.clear_field_error(engine.X_VARIABLES)
        self.dialog.clear_field_error(engine.Y_VARIABLES)
        if other.untick(set(source.values())):
            other.changed.emit()
            return
        self._fill_pairs(self.pairs.currentData(), self.graph_pair.currentData())
        self._fill_mapping()
        self._sync_roles()
        self._enable()

    # -- options -----------------------------------------------------------------------------------------------------
    def _fill_pairs(self, wanted, wanted_graph):
        roots = self._roots()
        self.pairs.blockSignals(True)
        self.pairs.clear()
        self.pairs.addItem(tr("cca.caption.all_pairs", count=roots), 0)
        for pair in range(1, roots + 1):
            self.pairs.addItem(str(pair), pair)
        wanted = wanted if isinstance(wanted, int) and not isinstance(wanted, bool) else 0
        _select(self.pairs, wanted, missing=lambda value: str(value))
        self.pairs.blockSignals(False)
        self._fill_graph_pairs(wanted_graph)

    def _shown(self):
        pairs = self.pairs.currentData()
        return pairs if isinstance(pairs, int) and pairs > 0 else self._roots()

    def _fill_graph_pairs(self, wanted):
        self.graph_pair.blockSignals(True)
        self.graph_pair.clear()
        for pair in range(1, self._shown() + 1):
            self.graph_pair.addItem(tr("cca.caption.pair", pair=pair), pair)
        wanted = wanted if isinstance(wanted, int) and not isinstance(wanted, bool) else 1
        _select(self.graph_pair, wanted, missing=lambda value: tr("cca.caption.pair", pair=value))
        self.graph_pair.blockSignals(False)

    def _pairs_changed(self, _index=None):
        self.dialog.clear_field_error(engine.PAIRS)
        self.dialog.clear_field_error(engine.GRAPH_PAIR)
        self._fill_graph_pairs(self.graph_pair.currentData())

    def _graph_changed(self, _checked=False):
        self.dialog.clear_field_error(engine.GRAPH)
        self._enable()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.sheet_labels.currentData():
            self.sheet_labels.clear()
            self._fill_sheet_labels()

    # -- projection --------------------------------------------------------------------------------------------------
    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _keep_mapping(self):
        for row in range(self.mapping.rowCount()):
            name = self.mapping.item(row, 0).text() if self.mapping.item(row, 0) else None
            box = self.mapping.cellWidget(row, 2)
            if name and box is not None:
                self.mapping_saved[name] = box.currentData()

    def _fill_mapping(self):
        self._keep_mapping()
        columns = self._sheet_columns()
        variables = [(name, "X") for name in self.x.values()] + [(name, "Y") for name in self.y.values()]
        self.mapping.blockSignals(True)
        self.mapping.setRowCount(len(variables))
        for row, (name, block) in enumerate(variables):
            self.mapping.text(row, 0, name)
            self.mapping.text(row, 1, block)
            box = _combo(f"ccaColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('cca.field.column')}")
            box.addItem(tr("cca.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing else is guessed
            _select(box, wanted if columns or wanted else "",
                    missing=lambda column: tr("cca.caption.missing_column", column=column))
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.COLUMNS))
            self.mapping.put(row, 2, box)
            self.mapping.setColumnWidth(2, max(self.mapping.columnWidth(2), box.sizeHint().width()))
        self.mapping.blockSignals(False)
        self.mapping.fit_rows(6)

    def _fill_sheet_labels(self):
        previous = self.sheet_labels.currentData() if self.sheet_labels.count() else self.sheet_labels_saved
        columns = self._sheet_columns()
        if previous in (None, ""):
            estimation = self.labels.currentData()
            previous = estimation if estimation and estimation in columns else ""
        self.sheet_labels.blockSignals(True)
        self.sheet_labels.clear()
        self.sheet_labels.addItem(tr("cca.caption.none_column"), "")
        for column in columns:
            self.sheet_labels.addItem(column, column)
        _select(self.sheet_labels, previous if self.sheet.currentData() else "",
                missing=lambda column: tr("cca.caption.missing_column", column=column))
        self.sheet_labels.blockSignals(False)

    def _sheet_changed(self, _index=None):
        self.dialog.clear_field_error(engine.SHEET)
        self.dialog.clear_field_error(engine.COLUMNS)
        self._fill_mapping()
        self.sheet_labels.clear()
        self.sheet_labels_saved = None
        self._fill_sheet_labels()
        self._enable()

    def _enable(self):
        self.sheet.setEnabled(bool(self.sources) or bool(self.sheet.currentData()))
        mapped = bool(self.sheet.currentData())
        self.mapping.setEnabled(mapped)
        self.sheet_labels.setEnabled(mapped)
        self.graph_pair.setEnabled(self.graph.isChecked())

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.X_VARIABLES: self.x.values(), engine.Y_VARIABLES: self.y.values(),
                   engine.PAIRS: int(self.pairs.currentData() or 0), engine.SCORES: self.scores.isChecked(),
                   engine.GRAPH: self.graph.isChecked()}
        if self.graph.isChecked():
            options[engine.GRAPH_PAIR] = int(self.graph_pair.currentData() or 1)
        labels = self.labels.currentData()
        if labels:
            options[engine.ROW_LABELS] = labels
        sheet = self.sheet.currentData()
        if sheet:
            options[engine.SHEET] = sheet
            options[engine.COLUMNS] = {self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 2).currentData()
                                       or "" for row in range(self.mapping.rowCount())}
            if self.sheet_labels.currentData():
                options[engine.SHEET_LABELS] = self.sheet_labels.currentData()
        return options

    def check(self, options):
        """The checks that need no fit: the recipe, the projection sheet and its columns."""
        engine.check_dialog_options(self.data, options)
        sheet = options.get(engine.SHEET)
        if sheet:
            if sheet not in self.sources:
                raise FieldError(engine.SHEET, engine.message("sheet_missing", name=sheet))
            available = {str(name) for name in self.sources[sheet]}
            for name, column in options[engine.COLUMNS].items():
                if column and column not in available:
                    raise FieldError(engine.COLUMNS, engine.message("column_absent", name=name, column=column,
                                                                    sheet=sheet))
            labels = options.get(engine.SHEET_LABELS)
            if labels and labels not in available:
                raise FieldError(engine.SHEET_LABELS, engine.message("labels_absent", column=labels, sheet=sheet))

    # -- errors ------------------------------------------------------------------------------------------------------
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
        if field == engine.COLUMNS:
            boxes = [self.mapping.cellWidget(row, 2) for row in range(self.mapping.rowCount())]
            boxes = [box for box in boxes if box is not None]
            empty = [box for box in boxes if not box.currentData()]
            target_box = (empty or boxes or [None])[0]
            if target_box is not None:
                target_box.setFocus()
                return True
        if isinstance(widget, SetList):
            widget.list.setFocus()
            return True
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows Canonical correlation, else None."""
    if dialog.method != engine.METHOD:
        return None
    return CanonicalEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["CanonicalEditor", "SetList", "attach", "message", "page_specs"]
