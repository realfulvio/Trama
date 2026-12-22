"""Binary elastic net logistic regression in the Qt analysis dialog.

Five pages hold the recipe: Data (the response, its event class, the predictors as a ticked list in the order the
results use, the row labels), Penalty (the objective always shown, α, the choice of λ, the fixed λ or the list tried by
cross-validation, the unit of λ declared next to the fields), Validation (stratified folds dealt with a seed, or read
from a fold column reserved to the validation), Predictions (another worksheet of the project, the column each predictor
reads there, its row labels) and Graph (the linked log-loss–λ graph of the cross-validation). The wiring follows the
binary ridge logistic regression and the elastic net regression dialogs.

The response is never also a predictor: choosing it unticks it from the list, ticking it clears the response. The fold
column is neither. The event class lists the classes of the response in the rows the analysis would use; a saved class
that is no longer there stays visible as missing. The fields that do not apply stay visible, disabled, with their values
kept. α and λ are typed as text (decimal point or comma; λ lists separated by semicolons or spaces) and stored as the
doubles they read as. The recipe keeps the canonical English field names of ``analisi.enet_logit``; only the captions are
translated. Nothing here fits: the cheap checks of the engine run before the dialog closes, the fit runs on the worker.
"""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit

from analisi import enet_logit as engine
from analisi.elastic_net import complete_rows
from analisi.enet_logit_labels import describe_error
from analisi.field_error import FieldError
from analisi.i18n import active_language, localized_count, tr
from analisi.multinomial_logit import is_text_column

from .canonical_dialog import SetList
from .multinomial_dialog import Grid, _caption, _combo, _note, _select, _stretch
from .ridge_dialog import _line, _saved_list, _spin, _whole, read_list, read_number, shown_number

PAGES = (("variables", "elogit.tab.data"), ("options", "elogit.tab.penalty"), ("validation", "elogit.tab.validation"),
         ("prediction", "elogit.tab.prediction"), ("graph", "elogit.tab.graph"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class PredictorList(SetList):
    """The ticked, ordered list of predictors with the captions of this analysis."""

    def __init__(self, columns, saved):
        super().__init__("elogitPredictors", columns, saved)
        self.up.setText(tr("elogit.order.up"))
        self.down.setText(tr("elogit.order.down"))


def _numeric_columns(data, saved):
    """The numeric columns of the worksheet, and any saved column that is still there (shown even if it became text,
    so the engine can say why)."""
    columns = [str(name) for name in data.columns]
    kept = {str(name) for name in saved if str(name) in columns}
    return [name for name in columns if name in kept or not is_text_column(data, name)]


def shown_share(value):
    """A saved α as text with every digit (decimal comma in Italian, 0 included); other text stays as typed."""
    number = engine.share(value)
    if number is None:
        return str(value)
    text = engine.number_text(number)
    return text.replace(".", ",") if active_language() == "it" else text


def read_share(text):
    """The double a typed α reads as (0 included), or the text itself when it is not a number (the engine says why)."""
    text = text.strip()
    number = engine.share(text)
    return number if number is not None else text


class EnetLogitEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.sources = dict(dialog.join_sources or {})
        self.saved = saved
        self.event_saved = saved.get(engine.EVENT)
        self.mapping_saved = dict(saved.get(engine.COLUMNS) or {}) if isinstance(saved.get(engine.COLUMNS), dict) \
            else {}
        self.forms = {}
        data_form, penalty_form = pages["variables"], pages["options"]
        validation_form, prediction_form, graph_form = pages["validation"], pages["prediction"], pages["graph"]
        saved_response = saved.get(engine.RESPONSE) if isinstance(saved.get(engine.RESPONSE), str) else ""
        saved_predictors = [name for name in _saved_list(saved, engine.PREDICTORS) if name != saved_response]
        all_columns = [str(name) for name in self.data.columns]
        columns = _numeric_columns(self.data, saved_predictors)
        missing_column = lambda name: tr("elogit.caption.missing_column", column=name)  # noqa: E731

        # ---- Data
        data_form.addRow(_note(tr("elogit.hint.data")))
        self.response = _combo("elogitResponse", contents=14)
        self.response.addItem(tr("elogit.caption.choose"), "")
        for name in all_columns:
            self.response.addItem(name, name)
        _select(self.response, saved_response or "", missing=missing_column)
        self.response.setAccessibleName(tr("elogit.field.response"))
        data_form.addRow(_caption(tr("elogit.field.response")), self.response)
        self.event = _combo("elogitEvent", contents=14)
        self.event.setAccessibleName(tr("elogit.field.event"))
        data_form.addRow(_caption(tr("elogit.field.event")), self.event)
        self.event_note = _note(tr("elogit.hint.event"))
        data_form.addRow(self.event_note)
        self.predictors = PredictorList(columns, saved_predictors)
        self.predictors.setAccessibleName(tr("elogit.field.predictors"))
        self.predictors.list.setAccessibleName(tr("elogit.field.predictors"))
        data_form.addRow(_caption(tr("elogit.field.predictors")), self.predictors)
        self.roles = QLabel()
        self.roles.setObjectName("muted")
        self.roles.setWordWrap(True)
        self.roles.setTextFormat(Qt.TextFormat.PlainText)
        self.roles.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_form.addRow(self.roles)
        self.labels = _combo("elogitLabels", contents=14)
        self.labels.addItem(tr("elogit.caption.none_column"), "")
        for name in all_columns:
            self.labels.addItem(name, name)
        _select(self.labels, saved.get(engine.ROW_LABELS) or "", missing=missing_column)
        self.labels.setAccessibleName(tr("elogit.field.labels"))
        data_form.addRow(_caption(tr("elogit.field.labels")), self.labels)
        data_form.addRow(_note(tr("elogit.hint.labels")))
        self.forms[engine.RESPONSE] = (data_form, self.response)
        self.forms[engine.EVENT] = (data_form, self.event)
        self.forms[engine.PREDICTORS] = (data_form, self.predictors)
        self.forms[engine.ROW_LABELS] = (data_form, self.labels)

        # ---- Penalty
        penalty_form.addRow(_note(tr("elogit.hint.objective")))
        self.alpha = _line("elogitAlpha", shown_share(saved.get(engine.ALPHA, engine.DEFAULTS[engine.ALPHA])), 14)
        self.alpha.setAccessibleName(tr("elogit.field.alpha"))
        penalty_form.addRow(_caption(tr("elogit.field.alpha")), self.alpha)
        penalty_form.addRow(_note(tr("elogit.hint.alpha")))
        self.choice = _combo("elogitChoice", contents=16)
        for value in engine.CHOICES:
            self.choice.addItem(tr(f"elogit.choice.{value}"), value)
        choice = saved.get(engine.CHOICE)
        _select(self.choice, choice if choice in engine.CHOICES else engine.DEFAULTS[engine.CHOICE])
        self.choice.setAccessibleName(tr("elogit.field.choice"))
        penalty_form.addRow(_caption(tr("elogit.field.choice")), self.choice)
        self.lambda_ = _line("elogitLambda", shown_number(saved.get(engine.LAMBDA, engine.DEFAULTS[engine.LAMBDA])),
                             14)
        self.lambda_.setAccessibleName(tr("elogit.field.lambda"))
        penalty_form.addRow(_caption(tr("elogit.field.lambda")), self.lambda_)
        penalty_form.addRow(_note(tr("elogit.hint.fixed")))
        values = saved.get(engine.LAMBDAS, engine.DEFAULTS[engine.LAMBDAS])
        values = values if isinstance(values, (list, tuple)) else engine.DEFAULTS[engine.LAMBDAS]
        self.lambdas = _line("elogitLambdas", "; ".join(shown_number(value) for value in values), 30)
        self.lambdas.setAccessibleName(tr("elogit.field.lambdas"))
        penalty_form.addRow(_caption(tr("elogit.field.lambdas")), self.lambdas)
        penalty_form.addRow(_note(tr("elogit.hint.lambdas")))
        self.unit_note = _note(tr("elogit.hint.lambda_unit"))
        self.unit_note.setObjectName("elogitLambdaUnit")
        penalty_form.addRow(self.unit_note)
        self.choice_note = _note("")
        penalty_form.addRow(self.choice_note)
        self.forms.update({engine.ALPHA: (penalty_form, self.alpha), engine.CHOICE: (penalty_form, self.choice),
                           engine.LAMBDA: (penalty_form, self.lambda_), engine.LAMBDAS: (penalty_form, self.lambdas)})

        # ---- Validation
        self.validation_note = _note(tr("elogit.hint.validation_fixed"))
        validation_form.addRow(self.validation_note)
        self.assignment = _combo("elogitAssignment", contents=16)
        for value in engine.ASSIGNMENTS:
            self.assignment.addItem(tr(f"elogit.choice.{value}"), value)
        assignment = saved.get(engine.ASSIGNMENT)
        _select(self.assignment, assignment if assignment in engine.ASSIGNMENTS else engine.DEFAULTS[engine.ASSIGNMENT])
        self.assignment.setAccessibleName(tr("elogit.field.assignment"))
        validation_form.addRow(_caption(tr("elogit.field.assignment")), self.assignment)
        self.folds = _spin("elogitFolds", engine.MIN_FOLDS, engine.MAX_FOLDS,
                           _whole(saved.get(engine.FOLDS), engine.DEFAULTS[engine.FOLDS]))
        self.folds.setAccessibleName(tr("elogit.field.folds"))
        validation_form.addRow(_caption(tr("elogit.field.folds")), self.folds)
        self.seed = _spin("elogitSeed", 0, engine.MAX_SEED,
                          _whole(saved.get(engine.SEED), engine.DEFAULTS[engine.SEED]))
        self.seed.setAccessibleName(tr("elogit.field.seed"))
        validation_form.addRow(_caption(tr("elogit.field.seed")), self.seed)
        validation_form.addRow(_note(tr("elogit.hint.stratified")))
        self.fold_column = _combo("elogitFoldColumn", contents=14)
        self.fold_column.addItem(tr("elogit.caption.choose"), "")
        for name in all_columns:
            self.fold_column.addItem(name, name)
        _select(self.fold_column, saved.get(engine.FOLD_COLUMN) or "", missing=missing_column)
        self.fold_column.setAccessibleName(tr("elogit.field.fold_column"))
        validation_form.addRow(_caption(tr("elogit.field.fold_column")), self.fold_column)
        validation_form.addRow(_note(tr("elogit.hint.fold_column")))
        self.forms.update({engine.ASSIGNMENT: (validation_form, self.assignment),
                           engine.FOLDS: (validation_form, self.folds), engine.SEED: (validation_form, self.seed),
                           engine.FOLD_COLUMN: (validation_form, self.fold_column)})

        # ---- Predictions
        prediction_form.addRow(_note(tr("elogit.hint.prediction")))
        self.sheet = _combo("elogitSheet")
        self.sheet.addItem(tr("elogit.caption.none_sheet"), "")
        for title in self.sources:
            self.sheet.addItem(title, title)
        _select(self.sheet, saved.get(engine.SHEET) or "",
                missing=lambda title: tr("elogit.caption.missing_sheet", sheet=title))
        self.sheet.setAccessibleName(tr("elogit.field.sheet"))
        prediction_form.addRow(_caption(tr("elogit.field.sheet")), self.sheet)
        self.mapping = Grid("elogitMapping", [tr("elogit.header.Predictor"), tr("elogit.field.column")])
        self.mapping.setAccessibleName(tr("elogit.field.columns"))
        prediction_form.addRow(self.mapping)
        self.sheet_labels = _combo("elogitSheetLabels", contents=14)
        self.sheet_labels.setAccessibleName(tr("elogit.field.sheet_labels"))
        self.sheet_labels_saved = saved.get(engine.SHEET_LABELS)
        prediction_form.addRow(_caption(tr("elogit.field.sheet_labels")), self.sheet_labels)
        self.sheet_note = _note(tr("elogit.hint.mapping" if self.sources else "elogit.hint.no_sheet"))
        prediction_form.addRow(self.sheet_note)
        prediction_form.addRow(_note(tr("elogit.hint.prediction_changed")))
        self.forms[engine.SHEET] = (prediction_form, self.sheet)
        self.forms[engine.COLUMNS] = (prediction_form, self.mapping)
        self.forms[engine.SHEET_LABELS] = (prediction_form, self.sheet_labels)

        # ---- Graph
        self.graph_note = _note("")
        graph_form.addRow(self.graph_note)
        self.linked = QCheckBox()
        self.linked.setObjectName("elogitLinked")
        self.linked.setChecked(True)
        self.linked.setAccessibleName(tr("elogit.field.linked"))
        graph_form.addRow(_caption(tr("elogit.field.linked")), self.linked)
        self.forms[engine.LINKED] = (graph_form, self.linked)

        self.markers = {}
        for name, (form, widget) in self.forms.items():
            row, _role = form.getWidgetPosition(widget)
            if row < 0:
                continue
            marker = QLabel(tr("elogit.marker"))  # the field the message above is about
            marker.setObjectName("errorText")
            marker.setWordWrap(True)
            marker.hide()
            form.insertRow(row + 1, "", marker)
            form.setRowVisible(marker, False)
            self.markers[name] = (form, marker)
        self._watch = _BannerWatch(self)
        dialog.banner.installEventFilter(self._watch)
        for form in (data_form, penalty_form, validation_form, prediction_form, graph_form):
            _stretch(form)
        self._sync_outcomes(first=True)
        self._fill_mapping()
        self._fill_sheet_labels()
        self._sync_roles()
        self._sync_choice()
        self.response.currentIndexChanged.connect(self._response_changed)
        self.event.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.EVENT))
        self.predictors.changed.connect(self._predictors_changed)
        self.labels.currentIndexChanged.connect(self._labels_changed)
        self.alpha.textChanged.connect(lambda _text: dialog.clear_field_error(engine.ALPHA))
        self.choice.currentIndexChanged.connect(self._choice_changed)
        self.lambda_.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDA))
        self.lambdas.textChanged.connect(lambda _text: dialog.clear_field_error(engine.LAMBDAS))
        self.assignment.currentIndexChanged.connect(self._assignment_changed)
        for spin, name in ((self.folds, engine.FOLDS), (self.seed, engine.SEED)):
            spin.valueChanged.connect(lambda _value, name=name: dialog.clear_field_error(name))
        self.fold_column.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.FOLD_COLUMN))
        self.sheet.currentIndexChanged.connect(self._sheet_changed)
        self.sheet_labels.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.SHEET_LABELS))
        self._enable()

    # -- roles -------------------------------------------------------------------------------------------------------
    def _sync_roles(self):
        response, predictors = self.response.currentData() or "", self.predictors.values()
        none = tr("elogit.hint.roles_none")
        lines = [tr("elogit.hint.roles", response=response or none, predictors=", ".join(predictors) or none)]
        if response and predictors:
            rows = complete_rows(self.data, [response, *predictors])
            lines.append(tr("elogit.hint.roles_rows", rows=localized_count(f"{rows:,}")))
        self.roles.setText("\n".join(lines))

    def _sync_outcomes(self, first=False):
        """The classes of the response in the rows used; the chosen event stays chosen while it is one of them."""
        response = self.response.currentData() or ""
        outcomes = engine.proposed_outcomes(self.data, response, self.predictors.values()) if response else []
        keep = self.event_saved if first else self.event.currentData()
        if keep in (None, "") or (not first and keep not in outcomes):
            keep = engine.default_event(outcomes)
        if keep is not None and not isinstance(keep, str):
            keep = engine.label_of(keep)
        self.event.blockSignals(True)
        self.event.clear()
        for label in outcomes:
            self.event.addItem(label, label)
        _select(self.event, keep, missing=lambda label: tr("elogit.caption.missing_level", level=label))
        self.event.blockSignals(False)
        if not response or not outcomes:
            self.event_note.setText(tr("elogit.hint.event_empty"))
        elif len(outcomes) != 2:
            self.event_note.setText(tr("elogit.hint.event_count", count=len(outcomes)))
        else:
            self.event_note.setText(tr("elogit.hint.event"))

    def _response_changed(self, _index=None):
        for name in (engine.RESPONSE, engine.EVENT, engine.PREDICTORS, engine.FOLD_COLUMN):
            self.dialog.clear_field_error(name)
        response = self.response.currentData()
        if response and self.predictors.untick({response}):
            self.predictors.changed.emit()
            return
        self._sync_outcomes()
        self._sync_roles()

    def _predictors_changed(self):
        for name in (engine.PREDICTORS, engine.COLUMNS, engine.FOLD_COLUMN):
            self.dialog.clear_field_error(name)
        response = self.response.currentData()
        if response and response in self.predictors.values():
            self.response.blockSignals(True)
            _select(self.response, "")
            self.response.blockSignals(False)
        self._sync_outcomes()
        self._sync_roles()
        self._fill_mapping()

    def _labels_changed(self, _index=None):
        self.dialog.clear_field_error(engine.ROW_LABELS)
        if not self.sheet_labels.currentData():
            self.sheet_labels.clear()
            self._fill_sheet_labels()

    # -- penalty and validation --------------------------------------------------------------------------------------
    def _cross(self):
        return self.choice.currentData() == engine.CROSS_VALIDATION

    def _sync_choice(self):
        cross = self._cross()
        self.choice_note.setText(tr("elogit.hint.cv" if cross else "elogit.hint.fixed"))
        self.validation_note.setVisible(not cross)
        self.graph_note.setText(tr("elogit.hint.linked" if cross else "elogit.hint.graph_fixed"))

    def _choice_changed(self, _index=None):
        for name in (engine.CHOICE, engine.LAMBDA, engine.LAMBDAS, engine.ASSIGNMENT, engine.FOLDS, engine.SEED,
                     engine.FOLD_COLUMN):
            self.dialog.clear_field_error(name)
        self._sync_choice()
        self._enable()

    def _assignment_changed(self, _index=None):
        for name in (engine.ASSIGNMENT, engine.FOLDS, engine.SEED, engine.FOLD_COLUMN):
            self.dialog.clear_field_error(name)
        self._enable()

    # -- prediction --------------------------------------------------------------------------------------------------
    def _sheet_columns(self):
        return [str(name) for name in self.sources.get(self.sheet.currentData(), ())]

    def _keep_mapping(self):
        for row in range(self.mapping.rowCount()):
            name = self.mapping.item(row, 0).text() if self.mapping.item(row, 0) else None
            box = self.mapping.cellWidget(row, 1)
            if name and box is not None:
                self.mapping_saved[name] = box.currentData()

    def _fill_mapping(self):
        self._keep_mapping()
        columns = self._sheet_columns()
        predictors = self.predictors.values()
        self.mapping.blockSignals(True)
        self.mapping.setRowCount(len(predictors))
        for row, name in enumerate(predictors):
            self.mapping.text(row, 0, name)
            box = _combo(f"elogitColumn{row + 1}", contents=14)
            box.setAccessibleName(f"{name} · {tr('elogit.field.column')}")
            box.addItem(tr("elogit.caption.unmapped"), "")
            for column in columns:
                box.addItem(column, column)
            wanted = self.mapping_saved.get(name)
            if wanted in (None, ""):
                wanted = name if name in columns else ""  # the same name only; nothing else is guessed
            _select(box, wanted if columns or wanted else "",
                    missing=lambda column: tr("elogit.caption.missing_column", column=column))
            box.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.COLUMNS))
            self.mapping.put(row, 1, box)
            self.mapping.setColumnWidth(1, max(self.mapping.columnWidth(1), box.sizeHint().width()))
        self.mapping.blockSignals(False)
        self.mapping.fit_rows(6)
        self._enable()

    def _fill_sheet_labels(self):
        previous = self.sheet_labels.currentData() if self.sheet_labels.count() else self.sheet_labels_saved
        columns = self._sheet_columns()
        if previous in (None, ""):
            estimation = self.labels.currentData()
            previous = estimation if estimation and estimation in columns else ""
        self.sheet_labels.blockSignals(True)
        self.sheet_labels.clear()
        self.sheet_labels.addItem(tr("elogit.caption.none_column"), "")
        for column in columns:
            self.sheet_labels.addItem(column, column)
        _select(self.sheet_labels, previous if self.sheet.currentData() else "",
                missing=lambda column: tr("elogit.caption.missing_column", column=column))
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
        if not hasattr(self, "linked"):
            return
        cross = self._cross()
        stratified = self.assignment.currentData() == engine.STRATIFIED
        self.lambda_.setEnabled(not cross)
        for widget in (self.lambdas, self.assignment, self.linked):
            widget.setEnabled(cross)
        for widget in (self.folds, self.seed):
            widget.setEnabled(cross and stratified)
        self.fold_column.setEnabled(cross and not stratified)
        self.sheet.setEnabled(bool(self.sources) or bool(self.sheet.currentData()))
        mapped = bool(self.sheet.currentData())
        self.mapping.setEnabled(mapped)
        self.sheet_labels.setEnabled(mapped)

    # -- values ------------------------------------------------------------------------------------------------------
    def options(self):
        choice = self.choice.currentData()
        options = {engine.RESPONSE: self.response.currentData() or "", engine.PREDICTORS: self.predictors.values(),
                   engine.ALPHA: read_share(self.alpha.text()), engine.CHOICE: choice}
        event = self.event.currentData()
        if event not in (None, ""):
            options[engine.EVENT] = event
        if choice == engine.CROSS_VALIDATION:
            options[engine.LAMBDAS] = read_list(self.lambdas.text())
            assignment = self.assignment.currentData()
            options[engine.ASSIGNMENT] = assignment
            if assignment == engine.STRATIFIED:
                options[engine.FOLDS] = int(self.folds.value())
                options[engine.SEED] = int(self.seed.value())
            else:
                options[engine.FOLD_COLUMN] = self.fold_column.currentData() or ""
            if self.linked.isChecked():
                options[engine.LINKED] = True  # the graph is added once (when missing); the project drops it
        else:
            options[engine.LAMBDA] = read_number(self.lambda_.text())
        labels = self.labels.currentData()
        if labels:
            options[engine.ROW_LABELS] = labels
        sheet = self.sheet.currentData()
        if sheet:
            options[engine.SHEET] = sheet
            options[engine.COLUMNS] = {self.mapping.item(row, 0).text(): self.mapping.cellWidget(row, 1).currentData()
                                       or "" for row in range(self.mapping.rowCount())}
            if self.sheet_labels.currentData():
                options[engine.SHEET_LABELS] = self.sheet_labels.currentData()
        return options

    def check(self, options):
        """The checks that need no fit: the recipe, the classes the dialog shows, the prediction sheet and columns."""
        engine.check_dialog_options(self.data, options)
        response = options.get(engine.RESPONSE)
        observed = engine.proposed_outcomes(self.data, response, options.get(engine.PREDICTORS) or [])
        if len(observed) == 1:
            raise FieldError(engine.RESPONSE, engine.message("one_outcome", name=response, value=observed[0]))
        if len(observed) > 2:
            raise FieldError(engine.RESPONSE, engine.message("outcomes_many", name=response, count=len(observed)))
        if len(observed) == 2 and options.get(engine.EVENT) not in observed:
            raise FieldError(engine.EVENT, engine.message("event_class", name=str(options.get(engine.EVENT)),
                                                          first=observed[0], second=observed[1]))
        sheet = options.get(engine.SHEET)
        if sheet:
            if sheet not in self.sources:
                raise engine.missing_sheet(sheet)
            available = {str(name) for name in self.sources[sheet]}
            for name, column in options[engine.COLUMNS].items():
                if column and column not in available:
                    raise FieldError(engine.COLUMNS, engine.message("column_absent", name=name, column=column,
                                                                    sheet=sheet))
            labels = options.get(engine.SHEET_LABELS)
            if labels and labels not in available:
                raise FieldError(engine.SHEET_LABELS, engine.message("labels_absent", column=labels, sheet=sheet))

    # -- errors ------------------------------------------------------------------------------------------------------
    def mark(self, name=None):
        """Show the marker under the field ``name`` (None: hide every marker)."""
        for field, (form, marker) in self.markers.items():
            form.setRowVisible(marker, field == name)

    def focus(self, name, error=None):
        target = self.forms.get(name)
        if target is None:
            return False
        self.mark(name)
        form, widget = target
        tabs = self.dialog.tabs
        for index in range(tabs.count()):
            scroll = tabs.widget(index)
            if scroll.widget().layout() is form:
                tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        if name == engine.COLUMNS:
            boxes = [self.mapping.cellWidget(row, 1) for row in range(self.mapping.rowCount())]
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
        if isinstance(widget, QLineEdit):
            widget.selectAll()
        return True


class _BannerWatch(QObject):
    """Hides the field marker when the dialog hides its error banner (the field was corrected)."""
    def __init__(self, editor):
        super().__init__(editor.dialog)
        self.editor = editor

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Hide:
            self.editor.mark(None)
        return False


def attach(dialog, pages, saved):
    """The editor when the dialog shows the binary elastic net logistic regression, else None."""
    if dialog.method != engine.METHOD:
        return None
    return EnetLogitEditor(dialog, pages, saved)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["EnetLogitEditor", "PredictorList", "attach", "message", "page_specs", "read_share", "shown_share"]
