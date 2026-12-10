"""Pivot table in Classica Qt: the recipe editor of the analysis dialog and the source rows of a result cell.

Editor
    Keys page: the ordered row keys (1 to 3, checked from top to bottom), the optional column key, the missing-key
    choice and the two totals. Measures page: one line per measure, statistic, column and name in the result, with
    move and remove buttons and Add measure. A new measure proposes a name ("Mean of Weight", "Rows") that follows
    the statistic and the column until the user types one. The Preview page shows the size of the result, the rows
    used and omitted and its first 25 rows and 12 columns, on a short timer, from the same checks as the calculation
    (``analisi.pivot_table.preview``). The recipe keeps the canonical English keys; captions and messages are
    translated.

Source rows
    In the Pivot table sheet, Show source rows… (cell menu, page button, Enter or double click) opens the records a
    cell is made of, from the provenance kept with the result: every row with valid keys for Row count and for the
    key cells, the rows whose value was used for the other statistics, the union of the rows for a total. Every
    record is followed by its row identity, so after the worksheet is sorted or rows are inserted Go to source row
    still selects the same record; a record whose row was deleted shows that state and is never replaced by another
    row.
"""
import numpy as np
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSizePolicy, QTableView,
                               QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from analisi import pivot_table as engine
from analisi.i18n import active_language, localized_count, tr, translate_message, ui
from analisi.worksheet_row_identity import current_spans, rows_of

from . import theme
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch
from .reshape_long_wide import OrderedColumns

METHOD = engine.METHOD
PAGES = (("variables", "pivot.tab.data"), ("options", "pivot.tab.measures"))
PREVIEW_DELAY_MS = 150
CHOICE_KEYS = {engine.OMIT: "pivot.choice.omit", engine.INCLUDE: "pivot.choice.include"}
FIELD_KEYS = {engine.ROW_KEYS: "pivot.field.rows", engine.COLUMN_KEY: "pivot.field.column",
              engine.MEASURES: "pivot.field.measures", engine.MISSING_KEYS: "pivot.field.missing",
              engine.TOTAL_ROW: "pivot.field.total_row", engine.TOTAL_COLUMN: "pivot.field.total_column"}
_COUNTS = ("count", "limit", "rows", "columns")


def aggregation_label(aggregation):
    return tr(f"pivot.aggregation.{aggregation}")


def message(error, field=None):
    """An engine or dialog message in the active language; numbers get the Italian thousands separator."""
    shown = translate_message(str(error), "pivot.error.", {name: localized_count for name in _COUNTS})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


def _number(value):
    text = f"{value:,}"
    return text.replace(",", ".") if active_language() == "it" else text


def _plural(key, count):
    return tr(f"{key}_one" if count == 1 else f"{key}_many", count=_number(count))


def _cell_text(value):
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, float, np.integer, np.floating)):
        return engine.number_text(value) if float(value).is_integer() else repr(float(value))
    return str(value)


def proposed_alias(aggregation, column):
    """The name a new measure proposes, in the language of the window."""
    if aggregation == engine.ROW_COUNT or not column:
        return tr("pivot.alias.count")
    return tr("pivot.alias.measure", aggregation=aggregation_label(aggregation), column=column)


class MeasureLine:
    """One measure: statistic, column, name, and its move/remove buttons, on a row of the measures grid."""

    def __init__(self, editor, columns, measure):
        self.editor = editor
        self.aggregation = _combo("pivotAggregation", contents=9)
        for value in engine.AGGREGATIONS:
            self.aggregation.addItem(aggregation_label(value), value)
        self.aggregation.setCurrentIndex(max(0, self.aggregation.findData(measure.get(engine.AGGREGATION))))
        self.column = _combo("pivotMeasureColumn", contents=6)
        self.column.addItem(tr("pivot.caption.no_column"), "")
        for name in columns:
            self.column.addItem(name, name)
        _select(self.column, measure.get(engine.COLUMN) or "",
                missing=lambda name: tr("pivot.caption.missing_column", column=name))
        self.alias = QLineEdit()
        self.alias.setObjectName("pivotAlias")
        self.alias.setMaxLength(engine.MAX_ALIAS)
        self.alias.setMinimumWidth(100)
        saved = measure.get(engine.ALIAS)
        self.automatic = not (isinstance(saved, str) and saved.strip()) or saved == proposed_alias(
            self.aggregation.currentData(), self.column.currentData())
        self.alias.setText(saved if isinstance(saved, str) and saved.strip()
                           else proposed_alias(self.aggregation.currentData(), self.column.currentData()))
        self.number = QLabel()
        self.up, self.down, self.remove = QToolButton(), QToolButton(), QToolButton()
        for button, icon in ((self.up, "chevron-up"), (self.down, "chevron-down"), (self.remove, "x")):
            button.setIcon(theme.icon(icon))
            button.setAutoRaise(True)
        self.up.clicked.connect(lambda: editor.move(self, -1))
        self.down.clicked.connect(lambda: editor.move(self, 1))
        self.remove.clicked.connect(lambda: editor.remove(self))
        self.aggregation.currentIndexChanged.connect(self._statistic_changed)
        self.column.currentIndexChanged.connect(self._statistic_changed)
        self.alias.textEdited.connect(self._alias_edited)
        self._sync_column()

    def widgets(self):
        return (self.number, self.aggregation, self.column, self.alias, self.up, self.down, self.remove)

    def _sync_column(self):
        counting = self.aggregation.currentData() == engine.ROW_COUNT
        self.column.setEnabled(not counting)

    def _statistic_changed(self, *_args):
        self._sync_column()
        if self.automatic:
            self.alias.setText(proposed_alias(self.aggregation.currentData(), self.column.currentData()))
        self.editor.schedule()

    def _alias_edited(self, text):
        self.automatic = not text.strip()
        self.editor.schedule()

    def value(self):
        aggregation = self.aggregation.currentData()
        column = None if aggregation == engine.ROW_COUNT else (self.column.currentData() or None)
        return {engine.COLUMN: column, engine.AGGREGATION: aggregation, engine.ALIAS: self.alias.text().strip()}

    def caption(self, number, count):
        self.number.setText(tr("pivot.caption.measure", number=number))
        for widget, key in ((self.aggregation, "pivot.caption.aggregation"), (self.column, "pivot.caption.column"),
                            (self.alias, "pivot.caption.alias")):
            widget.setAccessibleName(f"{tr('pivot.caption.measure', number=number)}: {tr(key)}")
        self.up.setAccessibleName(tr("pivot.caption.move_measure_up", number=number))
        self.down.setAccessibleName(tr("pivot.caption.move_measure_down", number=number))
        self.remove.setAccessibleName(tr("pivot.caption.remove_measure", number=number))
        self.up.setToolTip(self.up.accessibleName())
        self.down.setToolTip(self.down.accessibleName())
        self.remove.setToolTip(self.remove.accessibleName())
        self.up.setEnabled(number > 1)
        self.down.setEnabled(number < count)
        self.remove.setEnabled(count > 1)


class PivotEditor:
    """Binds the recipe of the pivot table in an AnalysisDialog: pages, values, checks, focus and preview."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        columns = [str(name) for name in self.data.columns]
        numeric = [str(name) for name in self.data.select_dtypes(include="number").columns]
        text = [name for name in columns if name not in numeric]
        if engine.ROW_KEYS not in saved and engine.MEASURES not in saved:
            first = (text or columns)[:1]
            value = next((name for name in reversed(numeric) if name not in first), None)
            saved = {**saved, engine.ROW_KEYS: first,
                     engine.MEASURES: [{engine.COLUMN: None, engine.AGGREGATION: engine.ROW_COUNT, engine.ALIAS: None}]
                     + ([{engine.COLUMN: value, engine.AGGREGATION: engine.MEAN, engine.ALIAS: None}] if value else [])}
        keys_form, measures_form = pages["variables"], pages["options"]
        self.forms = {}

        # ---- Keys
        keys_form.addRow(_note(tr("pivot.note.data")))
        rows = [name for name in saved.get(engine.ROW_KEYS) or [] if isinstance(name, str)]
        offered = list(dict.fromkeys([*rows, *columns]))
        self.rows = OrderedColumns(offered, rows, "pivotRowKeys")
        self.rows.list.setAccessibleName(tr("pivot.field.rows"))
        keys_form.addRow(_caption(tr("pivot.field.rows")), self.rows)
        keys_form.addRow(_note(tr("pivot.note.rows")))
        self.column_key = _combo("pivotColumnKey")
        self.column_key.addItem(tr("pivot.caption.none"), "")
        for name in columns:
            self.column_key.addItem(name, name)
        _select(self.column_key, saved.get(engine.COLUMN_KEY) or "",
                missing=lambda name: tr("pivot.caption.missing_column", column=name))
        self.column_key.setAccessibleName(tr("pivot.field.column"))
        keys_form.addRow(_caption(tr("pivot.field.column")), self.column_key)
        self.missing = _combo("pivotMissingKeys", contents=26)
        for value in engine.MISSING_CHOICES:
            self.missing.addItem(tr(CHOICE_KEYS[value]), value)
        self.missing.setCurrentIndex(max(0, self.missing.findData(saved.get(engine.MISSING_KEYS, engine.OMIT))))
        self.missing.setAccessibleName(tr("pivot.field.missing"))
        keys_form.addRow(_caption(tr("pivot.field.missing")), self.missing)
        keys_form.addRow(_note(tr("pivot.note.missing")))
        self.total_row = QCheckBox(tr("pivot.field.total_row"))
        self.total_row.setObjectName("pivotTotalRow")
        self.total_row.setChecked(bool(saved.get(engine.TOTAL_ROW, False)))
        self.total_column = QCheckBox(tr("pivot.field.total_column"))
        self.total_column.setObjectName("pivotTotalColumn")
        self.total_column.setChecked(bool(saved.get(engine.TOTAL_COLUMN, False)))
        keys_form.addRow(self.total_row)
        keys_form.addRow(self.total_column)
        keys_form.addRow(_note(tr("pivot.note.totals")))
        self.summary = _note("")
        self.summary.setObjectName("pivotSummary")
        keys_form.addRow(self.summary)
        _stretch(keys_form)
        self.forms.update({engine.ROW_KEYS: (keys_form, self.rows), engine.COLUMN_KEY: (keys_form, self.column_key),
                           engine.MISSING_KEYS: (keys_form, self.missing),
                           engine.TOTAL_ROW: (keys_form, self.total_row),
                           engine.TOTAL_COLUMN: (keys_form, self.total_column)})

        # ---- Measures
        measures_form.addRow(_note(tr("pivot.note.measures")))
        self.grid_widget = QWidget()
        self.grid_widget.setObjectName("pivotMeasures")
        self.grid = QGridLayout(self.grid_widget)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(6)
        self.grid.setVerticalSpacing(6)
        for column, stretch in ((1, 2), (2, 2), (3, 3)):
            self.grid.setColumnStretch(column, stretch)
        measures_form.addRow(self.grid_widget)
        self.add = QPushButton(tr("pivot.caption.add"))
        self.add.setObjectName("pivotAddMeasure")
        self.add.setAutoDefault(False)
        self.add.setIcon(theme.icon("plus"))
        self.add.clicked.connect(lambda: self.append({engine.COLUMN: next(iter(numeric[-1:]), None),
                                                      engine.AGGREGATION: engine.MEAN, engine.ALIAS: None},
                                                     focus=True))
        add_row = QHBoxLayout()
        add_row.addWidget(self.add)
        add_row.addStretch(1)
        measures_form.addRow(add_row)
        _stretch(measures_form)
        self.columns = columns
        self.lines = []
        for measure in saved.get(engine.MEASURES) or []:
            if isinstance(measure, dict):
                self.append(measure, layout=False)
        self._layout_lines()
        self.forms[engine.MEASURES] = (measures_form, self.grid_widget)

        self._build_preview()
        self.timer = QTimer(dialog)
        self.timer.setSingleShot(True)
        self.timer.setInterval(PREVIEW_DELAY_MS)
        self.timer.timeout.connect(lambda: self.refresh_preview(edited=True))
        self.rows.callbacks.append(self.schedule)
        self.rows.checked.append(self._row_checked)
        for box in (self.column_key, self.missing):
            box.currentIndexChanged.connect(self.schedule)
        for box in (self.total_row, self.total_column):
            box.toggled.connect(self.schedule)
        self.column_key.currentIndexChanged.connect(self._sync_totals)
        self._sync_totals()
        self.refresh_preview()

    # -- measures -------------------------------------------------------------------------------------------
    def append(self, measure, *, layout=True, focus=False):
        if len(self.lines) >= engine.MAX_MEASURES:
            return None
        line = MeasureLine(self, self.columns, measure)
        self.lines.append(line)
        if layout:
            self._layout_lines()
            self.schedule()
        if focus:
            line.aggregation.setFocus()
        return line

    def remove(self, line):
        if len(self.lines) <= 1 or line not in self.lines:
            return
        position = self.lines.index(line)
        self.lines.remove(line)
        for widget in line.widgets():
            self.grid.removeWidget(widget)
            widget.deleteLater()
        self._layout_lines()
        self.lines[min(position, len(self.lines) - 1)].aggregation.setFocus()
        self.schedule()

    def move(self, line, step):
        position = self.lines.index(line)
        target = position + step
        if not 0 <= target < len(self.lines):
            return
        self.lines[position], self.lines[target] = self.lines[target], self.lines[position]
        self._layout_lines()
        (line.up if step < 0 and line.up.isEnabled() else line.down if line.down.isEnabled() else line.alias).setFocus()
        self.schedule()

    def _layout_lines(self):
        for line in self.lines:
            for widget in line.widgets():
                self.grid.removeWidget(widget)
        previous = self.add if hasattr(self, "add") else None
        for row, line in enumerate(self.lines):
            for column, widget in enumerate(line.widgets()):
                self.grid.addWidget(widget, row, column)
            line.caption(row + 1, len(self.lines))
        order = [widget for line in self.lines for widget in line.widgets()[1:]]
        for first, second in zip(order, order[1:]):
            QWidget.setTabOrder(first, second)
        if previous is not None and order:
            QWidget.setTabOrder(order[-1], previous)
        if hasattr(self, "add"):
            self.add.setEnabled(len(self.lines) < engine.MAX_MEASURES)

    # -- state ----------------------------------------------------------------------------------------------
    def _row_checked(self, column):
        if self.column_key.currentData() == column:
            self.column_key.setCurrentIndex(0)

    def _sync_totals(self, *_args):
        self.total_column.setEnabled(bool(self.column_key.currentData()))

    def schedule(self, *_args):
        if hasattr(self, "timer"):
            self.timer.start()

    def options(self):
        return {engine.ROW_KEYS: self.rows.values(), engine.COLUMN_KEY: self.column_key.currentData() or None,
                engine.MEASURES: [line.value() for line in self.lines],
                engine.MISSING_KEYS: self.missing.currentData(),
                engine.TOTAL_ROW: self.total_row.isChecked(),
                engine.TOTAL_COLUMN: self.total_column.isChecked() and bool(self.column_key.currentData())}

    def check(self, options):
        """Every check of the calculation on keys, levels and sizes; the statistics are calculated on the worker."""
        engine.plan(self.data, options)

    # -- preview --------------------------------------------------------------------------------------------
    def _build_preview(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        title = QLabel(tr("pivot.preview.title"))
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        self.preview_summary = _note("")
        self.preview_summary.setObjectName("pivotPreviewSummary")
        layout.addWidget(self.preview_summary)
        self.preview_error = QLabel()
        self.preview_error.setObjectName("errorBanner")
        self.preview_error.setWordWrap(True)
        self.preview_error.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_error.setVisible(False)
        layout.addWidget(self.preview_error)
        self.table = QTableWidget(0, 0)
        self.table.setObjectName("pivotPreview")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setDefaultSectionSize(120)
        layout.addWidget(self.table, 1)
        self.hidden_note = _note("")
        self.hidden_note.setObjectName("pivotPreviewHidden")
        layout.addWidget(self.hidden_note)
        layout.addWidget(_note(tr("pivot.preview.limit", rows=engine.PREVIEW_ROWS, columns=engine.PREVIEW_COLUMNS)))
        self.preview_page = page
        self.dialog.tabs.addTab(page, tr("pivot.tab.preview"))

    def refresh_preview(self, *, edited=False):
        """Recount and redraw the preview; after an edit a recipe that passes the checks clears an earlier error."""
        self.timer.stop()
        try:
            result = engine.preview(self.data, self.options())
        except (engine.FieldError, ValueError, OverflowError) as error:
            text = tr("pivot.preview.error", message=message(error))
            self.preview_error.setText(text)
            self.preview_error.setVisible(True)
            self.preview_summary.setText("")
            self.summary.setText(text)
            self.hidden_note.setText("")
            self.table.clear()
            self.table.setRowCount(0)
            self.table.setColumnCount(0)
            self.last_preview = None
            return None
        self.preview_error.setVisible(False)
        if edited:
            self.dialog.banner.setVisible(False)
        summary = tr("pivot.preview.summary", rows=_plural("pivot.preview.rows", result.rows),
                     columns=_plural("pivot.preview.columns", result.columns), used=_number(result.used),
                     omitted=_number(result.omitted))
        self.preview_summary.setText(summary)
        self.summary.setText(summary)
        notes = []
        if result.hidden_rows:
            notes.append(_plural("pivot.preview.hidden_rows", result.hidden_rows))
        if result.hidden_columns:
            notes.append(_plural("pivot.preview.hidden_columns", result.hidden_columns))
        self.hidden_note.setText(" ".join(notes) or tr("pivot.preview.complete"))
        from analisi import pivot_table_labels as labels
        table = labels.cells(engine.PIVOT, result.table)
        self.table.clear()
        self.table.setRowCount(len(table))
        self.table.setColumnCount(len(table.columns))
        self.table.setHorizontalHeaderLabels([_header(name) for name in table.columns])
        for column, name in enumerate(table.columns):
            for row, value in enumerate(table[name].tolist()):
                item = QTableWidgetItem(_cell_text(value))
                if not isinstance(value, str) and item.text():
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, column, item)
        # Titles are read whole: each column is as wide as its title and cells (at most 25 rows), within a cap.
        self.table.resizeColumnsToContents()
        cap = 3 * self.table.horizontalHeader().defaultSectionSize()
        for column in range(self.table.columnCount()):
            if self.table.columnWidth(column) > cap:
                self.table.setColumnWidth(column, cap)
        self.last_preview = result
        return result

    # -- errors ---------------------------------------------------------------------------------------------
    def focus(self, field, error=None):
        target = self.forms.get(field)
        if target is None:
            return False
        form, widget = target
        tabs = self.dialog.tabs
        for index in range(tabs.count()):
            scroll = tabs.widget(index)
            inner = scroll.widget() if hasattr(scroll, "widget") else None
            if inner is not None and inner.layout() is form:
                tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        if field == engine.MEASURES and self.lines:
            number = _measure_number(str(error or ""))
            line = self.lines[min(max(number - 1, 0), len(self.lines) - 1)] if number else self.lines[0]
            target = line.alias if "name" in str(error or "") else (
                line.column if "column" in str(error or "") else line.aggregation)
            target.setFocus()
            return True
        widget.setFocus()
        return True


def _measure_number(text):
    import re
    match = re.search(r"Measures? (\d+)", text)
    return int(match.group(1)) if match else 0


def _header(name):
    if active_language() == "en" or not isinstance(name, str):
        return str(name)
    from analisi.pivot_table_text import WORDS
    for label in (engine.TOTAL_LABEL, engine.MISSING_LABEL):
        if name.endswith(f" · {label}"):
            return name[:-len(label)] + WORDS[label]
    return name


def attach(dialog, pages, saved):
    """The pivot editor when the dialog shows the pivot table, else None."""
    if dialog.method != METHOD:
        return None
    return PivotEditor(dialog, pages, saved)


# -- source rows ----------------------------------------------------------------------------------------------
class SourceRowsModel(QAbstractTableModel):
    """The records of one cell: current row, state, the keys and the value used; read lazily (a total may hold every
    row of the worksheet)."""

    def __init__(self, provenance, cell, current):
        super().__init__()
        self.provenance = provenance
        self.cell = cell
        self.current = current  # current 0-based position per record, None when the row is gone
        self.headers = [tr("pivot.rows.header.row"), tr("pivot.rows.header.state"), *provenance.rows_keys]
        if provenance.column_key is not None:
            self.headers.append(provenance.column_key)
        self.measure = cell.measure if cell.measure is not None and cell.measure.column is not None else None
        if self.measure is not None:
            self.headers.append(tr("pivot.rows.header.value", column=self.measure.column))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.cell.indices)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.headers[section]
        return None

    def state(self, row):
        index = int(self.cell.indices[row])
        original = int(self.provenance.positions[index]) + 1
        current = self.current[row]
        if current is None:
            return tr("pivot.rows.state.gone", row=original)
        if current + 1 != original:
            return tr("pivot.rows.state.moved", row=original)
        return tr("pivot.rows.state.found")

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, column = index.row(), index.column()
        record = int(self.cell.indices[row])
        if role == Qt.ItemDataRole.TextAlignmentRole:
            numeric = column == 0 or (self.measure is not None and column == len(self.headers) - 1)
            return int((Qt.AlignmentFlag.AlignRight if numeric else Qt.AlignmentFlag.AlignLeft)
                       | Qt.AlignmentFlag.AlignVCenter)
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        if column == 0:
            current = self.current[row]
            return "—" if current is None else str(current + 1)
        if column == 1:
            return self.state(row)
        keys = len(self.provenance.rows_keys)
        if column - 2 < keys:
            level = self.provenance.row_levels[int(self.provenance.row_codes[record])][column - 2]
            return _shown_label(level.label)
        if self.provenance.column_key is not None and column - 2 == keys:
            return _shown_label(self.provenance.column_levels[int(self.provenance.column_codes[record])].label)
        value = self.provenance.values[self.measure.column][record]
        return repr(float(value)) if not float(value).is_integer() else engine.number_text(value)


def _shown_label(label):
    if active_language() == "en":
        return label
    from analisi.pivot_table_text import WORDS
    return WORDS.get(label, label) if label in (engine.TOTAL_LABEL, engine.MISSING_LABEL) else label


def _cell_caption(provenance, cell):
    row_level = provenance.row_level(cell.row)
    if row_level == engine._ALL:
        row = _shown_label(engine.TOTAL_LABEL)
    else:
        row = " · ".join(_shown_label(level.label) for level in provenance.row_levels[row_level])
    if cell.measure is None:
        return tr("pivot.rows.key_cell", row=row)
    if provenance.column_key is None:
        column = cell.measure.alias
    else:
        label = engine.TOTAL_LABEL if cell.column_level == engine._ALL else \
            provenance.column_levels[cell.column_level].label
        column = f"{cell.measure.alias} · {_shown_label(label)}"
    return tr("pivot.rows.cell", row=row, column=column)


class SourceRowsDialog(QDialog):
    """The records behind one cell, and Go to source row."""

    def __init__(self, window, sheet, provenance, cell, parent=None):
        super().__init__(parent if parent is not None else window)
        self.window = window
        self.sheet = sheet
        self.provenance = provenance
        self.cell = cell
        self.setWindowTitle(tr("pivot.rows.title"))
        self.setObjectName("pivotSourceRows")
        tokens = [provenance.tokens[int(index)] for index in cell.indices]
        dataset = window.project.tables.get(sheet) if getattr(window, "project", None) is not None else None
        spans = current_spans(dataset.raw) if dataset is not None else None
        self.current = rows_of(spans, tokens) if spans is not None and tokens else [None] * len(tokens)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        title = QLabel(_cell_caption(provenance, cell))
        title.setObjectName("sectionTitle")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        measure = cell.measure
        if measure is not None:
            if measure.column is None:
                described = aggregation_label(engine.ROW_COUNT)
                statistic = (described if measure.alias == described
                             else tr("pivot.rows.count_statistic", alias=measure.alias))
            else:
                described = tr("pivot.alias.measure", aggregation=aggregation_label(measure.aggregation),
                               column=measure.column)
                statistic = (described if measure.alias == described else tr(
                    "pivot.rows.statistic", alias=measure.alias, aggregation=aggregation_label(measure.aggregation),
                    column=measure.column))
            layout.addWidget(_note(statistic))
        if measure is None:
            summary = tr("pivot.rows.summary_key", used=_number(len(cell.indices)))
        elif measure.column is None:
            summary = tr("pivot.rows.summary_count", used=_number(len(cell.indices)))
        else:
            summary = tr("pivot.rows.summary_measure", used=_number(len(cell.indices)), all=_number(cell.combination),
                         column=measure.column)
        self.summary = _note(summary)
        self.summary.setObjectName("pivotSourceSummary")
        layout.addWidget(self.summary)
        if cell.row_level == engine._ALL or (measure is not None and cell.column_level == engine._ALL
                                             and provenance.column_key is not None):
            layout.addWidget(_note(tr("pivot.rows.total_note")))
        self.model = SourceRowsModel(provenance, cell, self.current)
        self.view = QTableView()
        self.view.setObjectName("pivotSourceRowsTable")
        self.view.setModel(self.model)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.verticalHeader().setVisible(False)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.view.horizontalHeader().setDefaultSectionSize(120)
        self.view.horizontalHeader().setStretchLastSection(True)
        # The State column fits its longest text without measuring every record (a total can list 50,000).
        largest = int(provenance.positions.max()) + 1 if len(provenance.positions) else 1
        states = (tr("pivot.rows.state.found"), tr("pivot.rows.state.moved", row=largest),
                  tr("pivot.rows.state.gone", row=largest), tr("pivot.rows.state.unknown"))
        metrics = self.view.fontMetrics()
        self.view.setColumnWidth(1, max(metrics.horizontalAdvance(text) for text in states) + 24)
        self.view.activated.connect(lambda _index: self.go())
        layout.addWidget(self.view, 1)
        self.message = QLabel()
        self.message.setObjectName("infoBanner")
        self.message.setWordWrap(True)
        self.message.setVisible(False)
        layout.addWidget(self.message)
        layout.addWidget(_note(tr("pivot.rows.hint")))
        buttons = QDialogButtonBox()
        self.go_button = buttons.addButton(tr("pivot.rows.go"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.go_button.setObjectName("pivotGoToRow")
        close = buttons.addButton(tr("pivot.rows.close"), QDialogButtonBox.ButtonRole.RejectRole)
        close.setAutoDefault(False)
        self.go_button.setDefault(True)
        self.go_button.clicked.connect(self.go)
        close.clicked.connect(self.reject)
        layout.addWidget(buttons)
        if self.model.rowCount():
            self.view.selectRow(0)
        self.go_button.setEnabled(bool(self.model.rowCount()))
        self.view.setFocus()
        self.selected_row = None
        theme.fit_dialog(self, 760, 520)

    def go(self):
        """Select the current record in the worksheet by its identity; a row that is gone is never replaced."""
        index = self.view.currentIndex()
        if not index.isValid():
            return False
        current = self.current[index.row()]
        original = int(self.provenance.positions[int(self.cell.indices[index.row()])]) + 1
        if current is None:
            self.message.setText(tr("pivot.rows.gone", row=original, sheet=self.sheet))
            self.message.setVisible(True)
            return False
        self.selected_row = current
        self.accept()
        return True


def _pivot_provenance(window, run):
    result = getattr(run, "result", None)
    if result is None or getattr(run, "calculation_error", None):
        return None
    project = getattr(window, "project", None)
    if project is not None and hasattr(project, "frozen") and project.frozen(run):
        return None
    return engine.provenance(result)


def show_source_rows(window, run, row, column, *, exec_dialog=True):
    """Open the source rows of cell (row, column) of the Pivot table sheet of ``run``; returns the dialog."""
    provenance = _pivot_provenance(window, run)
    if provenance is None:
        window.status(tr("pivot.rows.stale"))
        return None
    cell = engine.cell_rows(provenance, row, column)
    if cell is None:
        window.status(tr("pivot.rows.none"))
        return None
    dialog = SourceRowsDialog(window, run.title, provenance, cell)
    if not exec_dialog:
        return dialog
    if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_row is not None:
        select_source_row(window, run.title, dialog.selected_row)
    dialog.deleteLater()
    return dialog


def select_source_row(window, sheet, row):
    from .gage_rr import select_rows
    if select_rows(window, sheet, [row]):
        window.status(tr("pivot.rows.selected", row=row + 1, sheet=sheet))
        return True
    return False


def attach_result_interactions(window, page, results, run):
    """Pivot table sheet: Show source rows… in the cell menu, on the page button, with Enter and double click."""
    titles = list(run.result.tables) if run.result is not None else []

    def open_current(view=None):
        position = results.tabs.currentIndex() if view is None else -1
        if view is None:
            view = results.tabs.currentWidget()
            title = titles[position] if 0 <= position < len(titles) else None
        else:
            title = engine.PIVOT
        if title != engine.PIVOT:
            window.status(tr("pivot.rows.wrong_sheet"))
            return None
        index = view.currentIndex() if view is not None else None
        if index is None or not index.isValid():
            window.status(tr("pivot.rows.none"))
            return None
        # Column 0 of a result view is the row number: it opens the rows of the whole result row.
        return show_source_rows(window, run, index.row(), max(index.column() - 1, 0))

    action = getattr(page, "pivot_rows_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: open_current())
    for position in range(results.tabs.count()):
        view = results.tabs.widget(position)
        if position < len(titles) and titles[position] == engine.PIVOT and hasattr(view, "activated"):
            menu_action = QAction(tr("pivot.rows.action"), view)
            menu_action.setObjectName("pivotShowRows")
            menu_action.triggered.connect(lambda _checked=False, view=view: open_current(view))
            view.context_actions = lambda _index, menu_action=menu_action: [menu_action]
            view.activated.connect(lambda _index, view=view: open_current(view))


__all__ = ["METHOD", "MeasureLine", "PivotEditor", "SourceRowsDialog", "attach", "attach_result_interactions",
           "message", "page_specs", "show_source_rows"]
