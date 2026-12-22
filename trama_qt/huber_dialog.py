"""Huber robust regression in the Qt analysis dialog.

Four pages hold the recipe: Data (the numeric response, the predictors as a ticked list in the order the results use,
the row labels, and how many rows are usable or discarded), Model (the constant k), Prediction (another worksheet of
the project, the column each predictor reads there, its row labels) and Graph (the linked graph of the weights). The
wiring follows the elastic net dialog.

The response is never also a predictor: choosing it unticks it from the list, ticking it clears the response. A text
column is offered when most of its first cells read as numbers, so that a sheet with a few invalid cells can be used:
the row summary counts them. A column of the prediction sheet with the name of the predictor is proposed; the button
proposes the names again. The recipe keeps the canonical English field names of ``analisi.huber_regression``. Nothing
here fits: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QPushButton

from analisi import huber_regression as engine
from analisi.field_error import FieldError
from analisi.huber_regression_labels import describe_error
from analisi.i18n import localized_count, tr
from analisi.multinomial_logit import is_text_column

from .canonical_dialog import SetList
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .ridge_dialog import _line, _saved_list, read_number, shown_number

PAGES = (("variables", "huber.tab.data"), ("options", "huber.tab.model"), ("prediction", "huber.tab.prediction"),
         ("graph", "huber.tab.graph"))
SAMPLE = 200  # cells read to decide whether a text column is offered as a predictor


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


def _numeric_columns(data, saved):
    """The columns offered as predictors: numeric, text that mostly reads as numbers, and any saved one still there."""
    return [str(name) for name in data.columns
            if str(name) in saved or not is_text_column(data, name)
            or engine.mostly_numbers(data[name].dropna().head(SAMPLE))]


class HuberEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        mapping = saved.get(engine.COLUMNS)
        self.mapping_saved = dict(mapping) if isinstance(mapping, dict) else {}
        self.forms = {}
        data_form, model_form = pages["variables"], pages["options"]
        prediction_form, graph_form = pages["prediction"], pages["graph"]
        response = saved.get(engine.RESPONSE) if isinstance(saved.get(engine.RESPONSE), str) else ""
        predictors = [name for name in _saved_list(saved, engine.PREDICTORS) if name != response]
        columns = [str(name) for name in self.data.columns]

        # ---- Data
        data_form.addRow(_note(tr("huber.hint.data")))
        self.response = self._columns_box("huberResponse", "huber.caption.choose", columns, response,
                                          "huber.field.response")
        data_form.addRow(_caption(tr("huber.field.response")), self.response)
        self.predictors = SetList("huberPredictors", _numeric_columns(self.data, predictors), predictors)
        self.predictors.up.setText(tr("huber.order.up"))
        self.predictors.down.setText(tr("huber.order.down"))
        self.predictors.setAccessibleName(tr("huber.field.predictors"))
        self.predictors.list.setAccessibleName(tr("huber.field.predictors"))
        data_form.addRow(_caption(tr("huber.field.predictors")), self.predictors)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = self._columns_box("huberLabels", "huber.caption.none_column", columns,
                                        saved.get(engine.ROW_LABELS) or "", "huber.field.labels")
        data_form.addRow(_caption(tr("huber.field.labels")), self.labels)
        data_form.addRow(_note(tr("huber.hint.labels")))

        # ---- Model
        self.k = _line("huberK", shown_number(saved.get(engine.K, engine.DEFAULTS[engine.K])), 14)
        self.k.setAccessibleName(tr("huber.field.k"))
        model_form.addRow(_caption(tr("huber.field.k")), self.k)
        for key in ("k", "scale", "limits"):
            model_form.addRow(_note(tr(f"huber.hint.{key}")))

        # ---- Prediction
        prediction_form.addRow(_note(tr("huber.hint.prediction")))
        self.sheet = _combo("huberSheet")
        self.sheet.addItem(tr("huber.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("huber.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("huber.field.sheet"))
        prediction_form.addRow(_caption(tr("huber.field.sheet")), self.sheet)
        self.mapping = Grid("huberMapping", [tr("huber.header.Predictor"), tr("huber.field.column")])
        self.mapping.setAccessibleName(tr("huber.field.columns"))
        prediction_form.addRow(self.mapping)
        self.match = QPushButton(tr("huber.match"))
        self.match.setObjectName("huberMatch")
        self.match.setAutoDefault(False)
        prediction_form.addRow("", self.match)
        self.sheet_labels = _combo("huberSheetLabels", contents=14)
        self.sheet_labels.setAccessibleName(tr("huber.field.sheet_labels"))
        prediction_form.addRow(_caption(tr("huber.field.sheet_labels")), self.sheet_labels)
        prediction_form.addRow(_note(tr("huber.hint.mapping" if self.sources else "huber.hint.no_sheet")))
        prediction_form.addRow(_note(tr("huber.hint.prediction_changed")))

        # ---- Graph
        graph_form.addRow(_note(tr("huber.hint.linked")))
        self.linked = QCheckBox()
        self.linked.setObjectName("huberLinked")
        self.linked.setChecked(True)
        self.linked.setAccessibleName(tr("huber.field.linked"))
        graph_form.addRow(_caption(tr("huber.field.linked")), self.linked)

        self.forms = {engine.RESPONSE: (data_form, self.response), engine.PREDICTORS: (data_form, self.predictors),
                      engine.ROW_LABELS: (data_form, self.labels), engine.K: (model_form, self.k),
                      engine.SHEET: (prediction_form, self.sheet), engine.COLUMNS: (prediction_form, self.mapping),
                      engine.SHEET_LABELS: (prediction_form, self.sheet_labels),
                      engine.LINKED: (graph_form, self.linked)}
        for form in (data_form, model_form, prediction_form, graph_form):
            _stretch(form)
        self._fill_mapping()
        self._fill_sheet_labels(saved.get(engine.SHEET_LABELS))
        self._sync_roles()
        self._enable()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(self._labels_changed)
        self.k.textChanged.connect(lambda _text: dialog.clear_field_error(engine.K))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.match.clicked.connect(self._match_names)
        self.sheet_labels.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.SHEET_LABELS))

    @staticmethod
    def _columns_box(name, empty, columns, value, caption):
        box = _combo(name, contents=14)
        box.addItem(tr(empty), "")
        for column in columns:
            box.addItem(column, column)
        _select(box, value, missing=lambda column: tr("huber.caption.missing_column", column=column))
        box.setAccessibleName(tr(caption))
        return box

    # -- roles -------------------------------------------------------------------------------------------------------
    def _sync_roles(self):
        response, predictors = self.response.currentData() or "", self.predictors.values()
        none = tr("huber.hint.roles_none")
        lines = [tr("huber.hint.roles", response=response or none, predictors=", ".join(predictors) or none)]
        if response in self.data.columns and predictors and self.data.columns.is_unique:
            counts = engine.row_counts(self.data, response, predictors)
            shown = {word: localized_count(f"{count:,}") for word, count in counts.items()}
            lines.append(tr("huber.hint.rows", used=shown[engine.USED], incomplete=shown[engine.INCOMPLETE],
                            invalid=shown[engine.INVALID], excluded=shown[engine.EXCLUDED]))
            needed = len(predictors) + 2
            if counts[engine.USED] < needed:
                lines.append(tr("huber.hint.rows_few", needed=needed))
        self.roles.setText("\n".join(lines))

    def _response_changed(self, _index=None):
        for field in (engine.RESPONSE, engine.PREDICTORS):
            self.dialog.clear_field_error(field)
        response = self.response.currentData()
        if response and self.predictors.untick({response}):
            self.predictors.changed.emit()
            return
        self._sync_roles()

    def _predictors_changed(self):
        for field in (engine.PREDICTORS, engine.COLUMNS):
            self.dialog.clear_field_error(field)
        if self.response.currentData() in self.predictors.values():
            self.response.blockSignals(True)
            _select(self.response, "")
            self.response.blockSignals(False)
        self._sync_roles()
        self._fill_mapping()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.sheet_labels.currentData():
            self._fill_sheet_labels()

    # -- prediction --------------------------------------------------------------------------------------------------
    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _boxes(self):
        return {self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 1)
                for row in range(self.mapping.rowCount())}

    def _fill_mapping(self):
        """One row per predictor: the column chosen earlier, else the one with the same name; nothing else is
        guessed."""
        self.mapping_saved.update({name: box.currentData() for name, box in self._boxes().items()})
        columns, predictors = self._sheet_columns(), self.predictors.values()
        self.mapping.setRowCount(0)
        self.mapping.setRowCount(len(predictors))
        for row, name in enumerate(predictors):
            self.mapping.text(row, 0, name)
            wanted = self.mapping_saved.get(name) or (name if name in columns else "")
            box = self._columns_box(f"huberColumn{row + 1}", "huber.caption.choose", columns, wanted,
                                    "huber.field.column")
            box.setAccessibleName(f"{name} · {tr('huber.field.column')}")
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.COLUMNS))
            self.mapping.put(row, 1, box)
            self.mapping.setColumnWidth(1, max(self.mapping.columnWidth(1), box.sizeHint().width()))
        self.mapping.fit_rows(6)

    def _match_names(self):
        columns = self._sheet_columns()
        for name, box in self._boxes().items():
            _select(box, name if name in columns else "")

    def _fill_sheet_labels(self, wanted=None):
        """The label column of the prediction sheet; the one of the estimation sheet is proposed when it is there."""
        columns, sheet = self._sheet_columns(), self.sheet.currentData()
        if not wanted and self.labels.currentData() in columns:
            wanted = self.labels.currentData()
        self.sheet_labels.blockSignals(True)
        self.sheet_labels.clear()
        self.sheet_labels.addItem(tr("huber.caption.none_column"), "")
        for column in columns:
            self.sheet_labels.addItem(column, column)
        _select(self.sheet_labels, wanted if sheet and wanted else "",
                missing=lambda column: tr("huber.caption.missing_column", column=column))
        self.sheet_labels.blockSignals(False)

    def _sheet_changed(self, _index=None):
        for field in (engine.SHEET, engine.COLUMNS, engine.SHEET_LABELS):
            self.dialog.clear_field_error(field)
        columns = self._sheet_columns()
        self.mapping_saved.update({name: box.currentData() for name, box in self._boxes().items()})
        self.mapping_saved = {name: column for name, column in self.mapping_saved.items() if column in columns}
        self.mapping.setRowCount(0)  # a column of the previous sheet is not carried over as missing
        self._fill_mapping()
        self._fill_sheet_labels()
        self._enable()

    def _enable(self):
        self.sheet.setEnabled(bool(self.sources) or bool(self.sheet.currentData()))
        for widget in (self.mapping, self.match, self.sheet_labels):
            widget.setEnabled(bool(self.sheet.currentData()))

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.RESPONSE: self.response.currentData() or "", engine.PREDICTORS: self.predictors.values(),
                   engine.K: read_number(self.k.text())}
        if self.labels.currentData():
            options[engine.ROW_LABELS] = self.labels.currentData()
        if self.linked.isChecked():
            options[engine.LINKED] = True  # the graph is added once (when missing); the project drops the request
        if self.sheet.currentData():
            options[engine.SHEET] = self.sheet.currentData()
            options[engine.COLUMNS] = {name: box.currentData() or "" for name, box in self._boxes().items()}
            if self.sheet_labels.currentData():
                options[engine.SHEET_LABELS] = self.sheet_labels.currentData()
        return options

    def check(self, options):
        """The checks that need no fit: the recipe, the prediction sheet and its columns."""
        engine.read_recipe(self.data, options)
        sheet = options.get(engine.SHEET)
        if not sheet:
            return
        if sheet not in self.sources:
            raise engine.missing_sheet(sheet)
        available = self._sheet_columns()
        for name, column in options[engine.COLUMNS].items():
            if column not in available:
                raise FieldError(engine.COLUMNS, engine.message("column_absent", name=name, column=column,
                                                                sheet=sheet))
        labels = options.get(engine.SHEET_LABELS)
        if labels and labels not in available:
            raise FieldError(engine.SHEET_LABELS, engine.message("labels_absent", column=labels, sheet=sheet))

    # -- errors ------------------------------------------------------------------------------------------------------
    def focus(self, field, error=None):
        if field not in self.forms:
            return False
        form, widget = self.forms[field]
        tabs = self.dialog.tabs
        for index in range(tabs.count()):
            scroll = tabs.widget(index)
            if scroll.widget().layout() is form:
                tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        if field == engine.COLUMNS and self.mapping.rowCount():
            boxes = list(self._boxes().values())
            widget = next((box for box in boxes if not box.currentData()), boxes[0])
        elif isinstance(widget, SetList):
            widget = widget.list
        widget.setFocus()
        if isinstance(widget, QLineEdit):
            widget.selectAll()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the Huber robust regression, else None."""
    return HuberEditor(dialog, pages, saved) if dialog.method == engine.METHOD else None


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["HuberEditor", "attach", "message", "page_specs"]
