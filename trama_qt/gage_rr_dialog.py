"""Crossed Gage R&R study in the Qt analysis dialog.

Two pages hold the recipe: Data (measurement, part, operator, optional replicate and row identifier, with a live grid
of the valid measurements of every part × operator combination, zero included) and Model (interaction or additive
model, study variation multiplier k and optional specification limits). The grid marks the combinations that break the
balance and the line above it says why, so a design that cannot be estimated leads to its faulty combination; nothing
is filled in or corrected. The recipe keeps the canonical English field names of ``analisi.gage_rr``; only the
captions are translated. k and the limits accept a decimal comma. The checks of the engine run before the dialog
closes; the tables are built on the worker.
"""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QLineEdit, QTableView

from analisi import gage_rr as engine
from analisi.gage_rr_plot import number_text
from analisi.gage_rr_text import ERROR_PREFIX
from analisi.i18n import active_language, localized_count, tr, translate_message, ui

from . import theme
from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "grr.tab.data"), ("options", "grr.tab.model"))
DESIGN_FIELDS = (engine.VALUES, engine.PART, engine.OPERATOR, engine.REPLICATE)


class DesignModel(QAbstractTableModel):
    """Valid measurements per combination: parts in rows, operators in columns; the faulty combinations marked."""

    def __init__(self):
        super().__init__()
        self.design = None

    def show(self, design):
        self.beginResetModel()
        self.design = design
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() or self.design is None else len(self.design.parts)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() or self.design is None else len(self.design.operators)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if self.design is None or not index.isValid():
            return None
        count = int(self.design.counts[index.row(), index.column()])
        faulty = (index.row(), index.column()) in self.design.defects
        if role == Qt.ItemDataRole.DisplayRole:
            return str(count)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.BackgroundRole and faulty:
            return _color("error_bg")
        if role == Qt.ItemDataRole.ForegroundRole and faulty:
            return _color("error")
        if role == Qt.ItemDataRole.ToolTipRole:
            return f"{self.design.parts[index.row()]} / {self.design.operators[index.column()]}: {count}"
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if self.design is None or role != Qt.ItemDataRole.DisplayRole:
            return None
        names = self.design.operators if orientation == Qt.Orientation.Horizontal else self.design.parts
        return names[section] if 0 <= section < len(names) else None


def _count(value):
    return localized_count(f"{value:,}")


def _color(token):
    from PySide6.QtGui import QColor
    return QColor(theme.color(token))


def _shown(value):
    """A saved number as the field shows it: every digit, with a decimal comma in Italian."""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    text = number_text(value)
    return text.replace(".", ",") if active_language() == "it" else text


class GageEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, design grid, checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.VALUES not in saved:
            saved = {**engine.defaults(self.data), **saved}  # a new study proposes its columns
        self.saved = saved
        columns = [str(name) for name in self.data.columns]
        data_form, model_form = pages["variables"], pages["options"]
        self.forms = {}
        missing_column = lambda column: tr("grr.caption.missing_column", column=column)  # noqa: E731

        def row(form, name, widget):
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            caption.setBuddy(widget)
            widget.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            form.addRow(caption, widget)
            self.forms[name] = (form, widget)

        # ---- Data
        data_form.addRow(_note(tr("grr.note.data")))
        self.boxes = {}
        for name, object_name, choices, optional in (
                (engine.VALUES, "grrValues", engine.numeric_columns(self.data), False),
                (engine.PART, "grrPart", columns, False), (engine.OPERATOR, "grrOperator", columns, False),
                (engine.REPLICATE, "grrReplicate", columns, True), (engine.ID, "grrIdentifier", columns, True)):
            box = _combo(object_name)
            if optional:
                box.addItem(tr("grr.caption.none"), "")
            for column in choices:
                box.addItem(column, column)
            _select(box, saved.get(name) or "", missing=missing_column)
            row(data_form, name, box)
            self.boxes[name] = box
        data_form.addRow(_note(tr("grr.note.replicate")))
        self.grid_title = QLabel(tr("grr.design.title"))
        self.grid = QTableView()
        self.grid.setObjectName("grrDesign")
        self.grid.setAccessibleName(tr("grr.design.title"))
        self.grid_model = DesignModel()
        self.grid.setModel(self.grid_model)
        self.grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.grid.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Tab goes from field to field, not into the grid
        # Fixed sizes measured once from the names (not ResizeToContents, which reads every cell: 5,000 combinations
        # of a large study would make the dialog wait).
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.grid.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        for header in (self.grid.horizontalHeader(), self.grid.verticalHeader()):
            header.setResizeContentsPrecision(64)
        self.grid.setFixedHeight(150)
        self.grid_title.setBuddy(self.grid)
        self.grid_state = QLabel()  # above the grid, so the reason of a faulty combination is always in view
        self.grid_state.setObjectName("infoBanner")
        self.grid_state.setWordWrap(True)
        self.grid_state.setTextFormat(Qt.TextFormat.PlainText)
        data_form.addRow(self.grid_title)
        data_form.addRow(self.grid_state)
        data_form.addRow(self.grid)

        # ---- Model
        model_form.addRow(_note(tr("grr.note.model")))
        self.model = _combo("grrModel", contents=22)
        for choice in engine.MODELS:
            self.model.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.model, saved.get(engine.MODEL, engine.DEFAULTS[engine.MODEL]))
        row(model_form, engine.MODEL, self.model)
        self.fields = {}
        for name, object_name in ((engine.K, "grrK"), (engine.LSL, "grrLSL"), (engine.USL, "grrUSL")):
            edit = QLineEdit(_shown(saved.get(name, engine.DEFAULTS.get(name))))
            edit.setObjectName(object_name)
            if name != engine.K:
                edit.setPlaceholderText(tr("grr.placeholder.limit"))
            row(model_form, name, edit)
            self.fields[name] = edit
        model_form.addRow(_note(tr("grr.note.components")))
        for form in (data_form, model_form):
            _stretch(form)

        for name, box in self.boxes.items():
            box.currentIndexChanged.connect(lambda _index, field=name: self._changed(field))
        self.model.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.MODEL))
        for name, edit in self.fields.items():
            edit.textEdited.connect(lambda _text, field=name: self._edited(field))
        self.refresh()

    # -- reactions -----------------------------------------------------------------------------------------------
    def _changed(self, field):
        for name in (field, engine.VALUES, engine.PART, engine.OPERATOR, engine.REPLICATE, engine.ID):
            self.dialog.clear_field_error(name)
        if field in DESIGN_FIELDS or field == engine.ID:
            self.refresh()

    def _edited(self, field):
        for name in (field, engine.LSL, engine.USL) if field != engine.K else (field,):
            self.dialog.clear_field_error(name)

    def refresh(self):
        """The grid and its line for the columns chosen now (a column choice that is not complete says so)."""
        design, problem = engine.preview(self.data, self.options())
        self.design = design
        self.grid_model.show(design)
        if design is not None:
            metrics = self.grid.fontMetrics()
            widest = max([metrics.horizontalAdvance(name) for name in design.operators]
                         + [metrics.horizontalAdvance(str(int(design.counts.max())) if design.counts.size else "0")])
            self.grid.horizontalHeader().setDefaultSectionSize(max(widest + 18, 44))
        if design is None:
            self.grid_state.setText(tr("grr.design.pending") if problem is None or problem.field in DESIGN_FIELDS
                                    else message(problem, problem.field))
            return
        if problem is not None:
            text = message(problem, problem.field)
        else:
            text = tr("grr.design.ok", parts=_count(len(design.parts)), operators=_count(len(design.operators)),
                      trials=_count(design.trials))
        if design.omitted:
            text += " " + tr("grr.design.omitted", count=_count(len(design.omitted)))
        self.grid_state.setText(text)
        if design.defects:
            part, operator = min(design.defects)
            if part >= 0:
                self.grid.scrollTo(self.grid_model.index(part, max(operator, 0)))

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        options = {}
        for name, box in self.boxes.items():
            if box.currentData():
                options[name] = box.currentData()
        options[engine.MODEL] = self.model.currentData()
        text = self.fields[engine.K].text()
        value = engine.number(text)
        options[engine.K] = value if value is not None else text
        for name in (engine.LSL, engine.USL):
            value = engine.number(self.fields[name].text())
            if value is not None:
                options[name] = value
        options[engine.LINKED] = True  # the two graphs are added once (only those missing); the project drops it
        return options

    def check(self, options):
        """Every check of the input: recipe and design; no table is built."""
        engine.check(self.data, options)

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
        if field in DESIGN_FIELDS:
            self.refresh()
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the Gage R&R study, else None."""
    if dialog.method != engine.METHOD:
        return None
    return GageEditor(dialog, pages, saved)


def _caption_of(text):
    key = engine.NAME_KEYS.get(text) or engine.LABEL_KEYS.get(text)
    return tr(key) if key else text


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    shown = translate_message(error, ERROR_PREFIX, convert={"field": _caption_of, "limit": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["GageEditor", "attach", "message", "page_specs"]
