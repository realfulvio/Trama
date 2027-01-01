"""Linear discriminant analysis in the Qt analysis dialog.

Four pages hold the recipe: Data (the class column, the predictors as a ticked list in the order the results use, the
row labels, and how many rows and which classes are usable), Options (the prior probabilities and the linked graph),
Validation (whether to classify out of fold and the column that holds the folds) and New cases (another worksheet of
the project, the column each predictor reads there, its row labels). The wiring follows the Huber regression dialog.

A column has one role: choosing it as class or fold unticks it from the predictors, ticking it as a predictor clears
the other role. The fold column stays in the recipe when the validation is turned off, so that turning it on again finds
it. A column of the new cases sheet with the name of the predictor is proposed; the button proposes the names again. The
recipe keeps the canonical English field names of ``analisi.lda``. Nothing here fits: the cheap checks of the engine run
before the dialog closes, the fits run on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton

from analisi import lda as engine
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr
from analisi.lda_labels import describe_error
from analisi.multinomial_logit import is_text_column

from .canonical_dialog import SetList
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .ridge_dialog import _saved_list

PAGES = (("variables", "lda.tab.data"), ("options", "lda.tab.options"), ("validation", "lda.tab.validation"),
         ("prediction", "lda.tab.new"))
SAMPLE = 200  # cells read to decide whether a text column is offered as a predictor


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


def _numeric_columns(data, saved):
    """The columns offered as predictors: numeric, text that mostly reads as numbers, and any saved one still there."""
    return [str(name) for name in data.columns
            if str(name) in saved or not is_text_column(data, name)
            or engine.mostly_numbers(data[name].dropna().head(SAMPLE))]


def _named(saved, field):
    return saved.get(field) if isinstance(saved.get(field), str) else ""


class DiscriminantEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    preview_cell_limit = None
    model_hint = "lda.hint.model"
    graph_hint = "lda.hint.linked"
    graph_caption = "lda.field.linked"

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        mapping = saved.get(engine.COLUMNS)
        self.mapping_saved = dict(mapping) if isinstance(mapping, dict) else {}
        data_form, options_form = pages["variables"], pages["options"]
        validation_form, new_form = pages["validation"], pages["prediction"]
        target, fold = _named(saved, engine.CLASS), _named(saved, engine.FOLD)
        predictors = [name for name in _saved_list(saved, engine.PREDICTORS) if name != target]
        columns = [str(name) for name in self.data.columns]

        # ---- Data
        data_form.addRow(_note(tr("lda.hint.data")))
        self.target = self._columns_box("ldaClass", "lda.caption.choose", columns, target, "lda.field.class")
        data_form.addRow(_caption(tr("lda.field.class")), self.target)
        self.predictors = SetList("ldaPredictors", _numeric_columns(self.data, predictors), predictors)
        self.predictors.up.setText(tr("lda.order.up"))
        self.predictors.down.setText(tr("lda.order.down"))
        self.predictors.setAccessibleName(tr("lda.field.predictors"))
        self.predictors.list.setAccessibleName(tr("lda.field.predictors"))
        data_form.addRow(_caption(tr("lda.field.predictors")), self.predictors)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = self._columns_box("ldaLabels", "lda.caption.none_column", columns,
                                        _named(saved, engine.ROW_LABELS), "lda.field.labels")
        data_form.addRow(_caption(tr("lda.field.labels")), self.labels)
        data_form.addRow(_note(tr("lda.hint.labels")))

        # ---- Options
        self.priors = _combo("ldaPriors", contents=14)
        for choice in engine.PRIOR_CHOICES:
            self.priors.addItem(tr(f"lda.value.{choice}"), choice)
        _select(self.priors, saved.get(engine.PRIORS, engine.DEFAULTS[engine.PRIORS]), missing=str)
        self.priors.setAccessibleName(tr("lda.field.priors"))
        options_form.addRow(_caption(tr("lda.field.priors")), self.priors)
        options_form.addRow(_note(tr("lda.hint.priors")))
        options_form.addRow(_note(tr(self.model_hint)))
        self.linked = QCheckBox()
        self.linked.setObjectName("ldaLinked")
        # Proposed for a new analysis; later it is what was asked, so a graph that was declined or deleted stays out.
        self.linked.setChecked(engine.CLASS not in saved or saved.get(engine.LINKED) is True)
        self.linked.setAccessibleName(tr(self.graph_caption))
        options_form.addRow(_caption(tr(self.graph_caption)), self.linked)
        options_form.addRow(_note(tr(self.graph_hint)))

        # ---- Validation
        validation_form.addRow(_note(tr("lda.hint.validation")))
        self.validate = QCheckBox()
        self.validate.setObjectName("ldaValidate")
        self.validate.setChecked(saved.get(engine.VALIDATE) is True)
        self.validate.setAccessibleName(tr("lda.field.validate"))
        validation_form.addRow(_caption(tr("lda.field.validate")), self.validate)
        self.fold = self._columns_box("ldaFold", "lda.caption.choose", columns, fold, "lda.field.fold")
        validation_form.addRow(_caption(tr("lda.field.fold")), self.fold)
        validation_form.addRow(_note(tr("lda.hint.fold")))

        # ---- New cases
        new_form.addRow(_note(tr("lda.hint.new")))
        self.sheet = _combo("ldaSheet")
        self.sheet.addItem(tr("lda.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, _named(saved, engine.SHEET),
                missing=lambda title: tr("lda.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("lda.field.sheet"))
        new_form.addRow(_caption(tr("lda.field.sheet")), self.sheet)
        self.mapping = Grid("ldaMapping", [tr("lda.header.Predictor"), tr("lda.field.column")])
        self.mapping.setAccessibleName(tr("lda.field.columns"))
        new_form.addRow(self.mapping)
        self.match = QPushButton(tr("lda.match"))
        self.match.setObjectName("ldaMatch")
        self.match.setAutoDefault(False)
        new_form.addRow("", self.match)
        self.sheet_labels = _combo("ldaSheetLabels", contents=14)
        self.sheet_labels.setAccessibleName(tr("lda.field.sheet_labels"))
        new_form.addRow(_caption(tr("lda.field.sheet_labels")), self.sheet_labels)
        new_form.addRow(_note(tr("lda.hint.mapping" if self.sources else "lda.hint.no_sheet")))
        new_form.addRow(_note(tr("lda.hint.new_changed")))

        self.forms = {engine.CLASS: (data_form, self.target), engine.PREDICTORS: (data_form, self.predictors),
                      engine.ROW_LABELS: (data_form, self.labels), engine.PRIORS: (options_form, self.priors),
                      engine.LINKED: (options_form, self.linked), engine.VALIDATE: (validation_form, self.validate),
                      engine.FOLD: (validation_form, self.fold), engine.SHEET: (new_form, self.sheet),
                      engine.COLUMNS: (new_form, self.mapping), engine.SHEET_LABELS: (new_form, self.sheet_labels)}
        for form in (data_form, options_form, validation_form, new_form):
            _stretch(form)
        self._fill_mapping()
        self._fill_sheet_labels(_named(saved, engine.SHEET_LABELS))
        self._sync_roles()
        self._enable()
        self.target.currentIndexChanged.connect(self._class_changed)
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(self._labels_changed)
        self.priors.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.PRIORS))
        self.validate.toggled.connect(self._validate_toggled)
        self.fold.currentIndexChanged.connect(self._fold_changed)
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.match.clicked.connect(self._match_names)
        self.sheet_labels.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.SHEET_LABELS))

    @staticmethod
    def _columns_box(name, empty, columns, value, caption):
        box = _combo(name, contents=14)
        box.addItem(tr(empty), "")
        for column in columns:
            box.addItem(column, column)
        _select(box, value, missing=lambda column: tr("lda.caption.missing_column", column=column))
        box.setAccessibleName(tr(caption))
        return box

    # -- roles -------------------------------------------------------------------------------------------------------
    def _sync_roles(self):
        target, predictors = self.target.currentData() or "", self.predictors.values()
        none = tr("lda.hint.roles_none")
        lines = [tr("lda.hint.roles", target=target or none, predictors=", ".join(predictors) or none)]
        if self.preview_cell_limit and len(self.data) * (1 + len(predictors)) > self.preview_cell_limit:
            lines.append(tr("qda.hint.counts"))
        elif target in self.data.columns and predictors and self.data.columns.is_unique:
            counts, classes, found = engine.row_counts(self.data, target, predictors)
            shown = {word: localized_count(f"{count:,}") for word, count in counts.items()}
            lines.append(tr("lda.hint.rows", used=shown[engine.USED], incomplete=shown[engine.INCOMPLETE],
                            invalid=shown[engine.INVALID], excluded=shown[engine.EXCLUDED]))
            if found > engine.MAX_CLASSES:
                lines.append(tr("lda.hint.classes_many", count=localized_count(f"{found:,}")))
            elif found:
                names = ", ".join(f"{label} ({localized_count(f'{size:,}')})" for label, size in classes)
                lines.append(tr("lda.hint.classes", names=names))
        self.roles.setText("\n".join(lines))

    @staticmethod
    def _clear(box):
        box.blockSignals(True)
        _select(box, "")
        box.blockSignals(False)

    def _class_changed(self, _index=None):
        for field in (engine.CLASS, engine.PREDICTORS, engine.FOLD):
            self.dialog.clear_field_error(field)
        target = self.target.currentData()
        if target and target == self.fold.currentData():
            self._clear(self.fold)
        if target and self.predictors.untick({target}):
            self.predictors.changed.emit()
            return
        self._sync_roles()

    def _fold_changed(self, _index=None):
        for field in (engine.FOLD, engine.PREDICTORS, engine.CLASS):
            self.dialog.clear_field_error(field)
        fold = self.fold.currentData()
        if fold and fold == self.target.currentData():
            self._clear(self.target)
            self._sync_roles()
        if fold and self.predictors.untick({fold}):
            self.predictors.changed.emit()

    def _predictors_changed(self):
        for field in (engine.PREDICTORS, engine.COLUMNS, engine.FOLD):
            self.dialog.clear_field_error(field)
        for box in (self.target, self.fold):
            if box.currentData() in self.predictors.values():
                self._clear(box)
        self._sync_roles()
        self._fill_mapping()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.sheet_labels.currentData():
            self._fill_sheet_labels()

    def _validate_toggled(self, _checked=False):
        for field in (engine.VALIDATE, engine.FOLD):
            self.dialog.clear_field_error(field)
        self._enable()

    # -- new cases ---------------------------------------------------------------------------------------------------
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
            box = self._columns_box(f"ldaColumn{row + 1}", "lda.caption.choose", columns, wanted, "lda.field.column")
            box.setAccessibleName(f"{name} · {tr('lda.field.column')}")
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.COLUMNS))
            self.mapping.put(row, 1, box)
            self.mapping.setColumnWidth(1, max(self.mapping.columnWidth(1), box.sizeHint().width()))
        self.mapping.fit_rows(6)

    def _match_names(self):
        columns = self._sheet_columns()
        for name, box in self._boxes().items():
            _select(box, name if name in columns else "")

    def _fill_sheet_labels(self, wanted=None):
        """The label column of the new cases; the one of the estimation sheet is proposed when it is there."""
        columns, sheet = self._sheet_columns(), self.sheet.currentData()
        if not wanted and self.labels.currentData() in columns:
            wanted = self.labels.currentData()
        self.sheet_labels.blockSignals(True)
        self.sheet_labels.clear()
        self.sheet_labels.addItem(tr("lda.caption.none_column"), "")
        for column in columns:
            self.sheet_labels.addItem(column, column)
        _select(self.sheet_labels, wanted if sheet and wanted else "",
                missing=lambda column: tr("lda.caption.missing_column", column=column))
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
        self.fold.setEnabled(self.validate.isChecked())
        self.sheet.setEnabled(bool(self.sources) or bool(self.sheet.currentData()))
        for widget in (self.mapping, self.match, self.sheet_labels):
            widget.setEnabled(bool(self.sheet.currentData()))

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        options = {engine.CLASS: self.target.currentData() or "", engine.PREDICTORS: self.predictors.values(),
                   engine.PRIORS: self.priors.currentData(), engine.VALIDATE: self.validate.isChecked()}
        if self.labels.currentData():
            options[engine.ROW_LABELS] = self.labels.currentData()
        if self.fold.currentData():
            options[engine.FOLD] = self.fold.currentData()
        if self.linked.isChecked():
            options[engine.LINKED] = True  # the graph is added once (when missing); the project drops the request
        if self.sheet.currentData():
            options[engine.SHEET] = self.sheet.currentData()
            options[engine.COLUMNS] = {name: box.currentData() or "" for name, box in self._boxes().items()}
            if self.sheet_labels.currentData():
                options[engine.SHEET_LABELS] = self.sheet_labels.currentData()
        return options

    def check(self, options):
        """The checks that need no fit: the recipe, the new cases sheet and its columns."""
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
            available, boxes = self._sheet_columns(), list(self._boxes().values())
            widget = next((box for box in boxes if box.currentData() not in available), boxes[0])
        elif isinstance(widget, SetList):
            widget = widget.list
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the linear discriminant analysis, else None."""
    return DiscriminantEditor(dialog, pages, saved) if dialog.method == engine.METHOD else None


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["DiscriminantEditor", "attach", "message", "page_specs"]
