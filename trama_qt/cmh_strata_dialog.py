"""Stratified 2×2 tables in the Qt analysis dialog.

Two pages hold the recipe: Data (counts or one row per subject, the 2×2 orientation, swap) and Options
(automatic, exact conditional or asymptotic; two-sided, less or greater). The recipe keeps the canonical
English field names. The checks of the engine run before the dialog closes. The convolution runs on the worker.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QMessageBox, QTableWidget, QTableWidgetItem

from analisi import cmh_strata as engine
from analisi.cmh_strata_text import EN
from analisi.field_error import FieldError
from analisi.i18n import tr

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "cmh.tab.data"), ("options", "cmh.tab.options"))


def _item(text):
    item = QTableWidgetItem(text)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


class CmhStrataEditor:
    """Binds the recipe fields: pages, the mini-table, checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        if engine.INPUT not in saved:
            saved = {**engine.defaults(self.data), **saved}
        columns = [str(name) for name in self.data.columns]
        data_form, options_form = pages["variables"], pages["options"]
        self.forms = {}
        self._count_rows = []
        self._observation_rows = []

        data_form.addRow(_note(tr("cmh.note.data")))
        self.input = self._choices("cmhInput", engine.INPUT, engine.INPUTS, saved, data_form)
        self.stratum = self._column("cmhStratum", engine.STRATUM, columns, saved, data_form)

        self.exposed_event = self._column("cmhA", engine.A, columns, saved, data_form, self._count_rows)
        self.exposed_other = self._column("cmhB", engine.B, columns, saved, data_form, self._count_rows)
        self.control_event = self._column("cmhC", engine.C, columns, saved, data_form, self._count_rows)
        self.control_other = self._column("cmhD", engine.D, columns, saved, data_form, self._count_rows)

        self.group = self._column("cmhGroup", engine.GROUP, columns, saved, data_form, self._observation_rows)
        self.outcome = self._column("cmhOutcome", engine.OUTCOME, columns, saved, data_form, self._observation_rows)
        self.exposed = self._levels("cmhExposed", engine.EXPOSED, saved, data_form, self._observation_rows)
        self.event = self._levels("cmhEvent", engine.EVENT, saved, data_form, self._observation_rows)

        self.swap = QCheckBox(tr(engine.LABEL_KEYS[engine.SWAP]))
        self.swap.setObjectName("cmhSwap")
        self.swap.setAccessibleName(tr(engine.LABEL_KEYS[engine.SWAP]))
        self.swap.setChecked(bool(saved.get(engine.SWAP, False)))
        data_form.addRow(self.swap)
        self.forms[engine.SWAP] = (data_form, self.swap)

        self.preview = QTableWidget(2, 2)
        self.preview.setObjectName("cmhPreview")
        self.preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.preview.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.preview.verticalHeader().setDefaultSectionSize(28)
        self.preview.horizontalHeader().setStretchLastSection(True)
        self.preview.setMinimumHeight(96)
        self.preview.setMaximumHeight(120)
        data_form.addRow(self.preview)
        data_form.addRow(_note(tr("cmh.note.table")))
        self.direction = _note("")
        self.direction.setObjectName("cmhDirection")
        data_form.addRow(self.direction)
        _stretch(data_form)

        options_form.addRow(_note(tr("cmh.note.options")))
        self.method = self._choices("cmhMethod", engine.P_METHOD, engine.P_METHODS, saved, options_form, contents=26)
        self.alternative = self._choices("cmhAlternative", engine.ALTERNATIVE, engine.ALTERNATIVES, saved,
                                         options_form, contents=22)
        self.homogeneity = QCheckBox(tr(engine.LABEL_KEYS[engine.HOMOGENEITY]))
        self.homogeneity.setObjectName("cmhHomogeneity")
        self.homogeneity.setAccessibleName(tr(engine.LABEL_KEYS[engine.HOMOGENEITY]))
        self.homogeneity.setChecked(bool(saved.get(engine.HOMOGENEITY, False)))
        options_form.addRow(self.homogeneity)
        self.forms[engine.HOMOGENEITY] = (options_form, self.homogeneity)
        options_form.addRow(_note(tr("cmh.note.homogeneity")))
        self.direction_options = _note("")
        self.direction_options.setObjectName("cmhDirectionOptions")
        options_form.addRow(self.direction_options)
        _stretch(options_form)

        self.input.currentIndexChanged.connect(self._sync)
        self.stratum.currentIndexChanged.connect(lambda _index: self._changed(engine.STRATUM))
        for box, field in ((self.exposed_event, engine.A), (self.exposed_other, engine.B),
                           (self.control_event, engine.C), (self.control_other, engine.D),
                           (self.group, engine.GROUP), (self.outcome, engine.OUTCOME),
                           (self.exposed, engine.EXPOSED), (self.event, engine.EVENT)):
            box.currentIndexChanged.connect(lambda _index, name=field: self._changed(name))
        self.group.currentIndexChanged.connect(self._refill_levels)
        self.outcome.currentIndexChanged.connect(self._refill_levels)
        self.method.currentIndexChanged.connect(lambda _index: self._changed(engine.P_METHOD))
        self.alternative.currentIndexChanged.connect(lambda _index: self._changed(engine.ALTERNATIVE))
        self.swap.toggled.connect(self._sync)
        self.homogeneity.toggled.connect(lambda _checked: self._changed(engine.HOMOGENEITY))
        self._saved_levels = {engine.EXPOSED: saved.get(engine.EXPOSED), engine.EVENT: saved.get(engine.EVENT)}
        self._sync()

    def _choices(self, name, field, choices, saved, form, contents=18):
        box = _combo(name, contents=contents)
        for choice in choices:
            box.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(box, saved.get(field, engine.DEFAULTS.get(field)))
        box.setAccessibleName(tr(engine.LABEL_KEYS[field]))
        form.addRow(_caption(tr(engine.LABEL_KEYS[field])), box)
        self.forms[field] = (form, box)
        return box

    def _column(self, name, field, columns, saved, form, bucket=None):
        box = _combo(name)
        for column in columns:
            box.addItem(column, column)
        _select(box, saved.get(field) or "", missing=lambda column: tr("cmh.caption.missing_column", column=column))
        box.setAccessibleName(tr(engine.LABEL_KEYS[field]))
        form.addRow(_caption(tr(engine.LABEL_KEYS[field])), box)
        self.forms[field] = (form, box)
        if bucket is not None:
            bucket.append(box)
        return box

    def _levels(self, name, field, saved, form, bucket):
        box = _combo(name)
        box.setAccessibleName(tr(engine.LABEL_KEYS[field]))
        form.addRow(_caption(tr(engine.LABEL_KEYS[field])), box)
        self.forms[field] = (form, box)
        bucket.append(box)
        _select(box, saved.get(field) or "")
        return box

    def _changed(self, field):
        self.dialog.clear_field_error(field)
        if field in (engine.A, engine.B, engine.C, engine.D, engine.GROUP, engine.OUTCOME, engine.SWAP):
            self._refresh_preview()

    def _sync(self):
        counts = self.input.currentData() == engine.COUNTS
        form = self.forms[engine.A][0]
        for box in self._count_rows:
            form.setRowVisible(box, counts)
        for box in self._observation_rows:
            form.setRowVisible(box, not counts)
        self.dialog.clear_field_error(engine.INPUT)
        self._refill_levels()
        self._refresh_preview()

    def _refill_levels(self):
        groups, outcomes = engine.factor_levels(
            self.data, self.stratum.currentData(), self.group.currentData(), self.outcome.currentData())
        self._fill(self.exposed, groups, self._saved_levels.get(engine.EXPOSED) or self.exposed.currentData())
        self._fill(self.event, outcomes, self._saved_levels.get(engine.EVENT) or self.event.currentData())
        self._saved_levels[engine.EXPOSED] = None
        self._saved_levels[engine.EVENT] = None
        self._refresh_preview()

    def _fill(self, box, levels, selected):
        box.blockSignals(True)
        box.clear()
        for level in levels[:40]:
            box.addItem(str(level), level)
        _select(box, selected or "", missing=lambda level: tr("cmh.caption.missing_level", level=level))
        box.blockSignals(False)

    def _refresh_preview(self):
        swapped = self.swap.isChecked()
        event, other = tr("cmh.preview.event"), tr("cmh.preview.other")
        if self.input.currentData() == engine.COUNTS:
            if swapped:
                cells = ((self.control_event.currentText(), self.control_other.currentText()),
                         (self.exposed_event.currentText(), self.exposed_other.currentText()))
                exposed, control = engine.ORIGINAL_CONTROL, engine.ORIGINAL_EXPOSED
            else:
                cells = ((self.exposed_event.currentText(), self.exposed_other.currentText()),
                         (self.control_event.currentText(), self.control_other.currentText()))
                exposed, control = engine.EXPOSED_ROW, engine.CONTROL_ROW
            event_name = engine.EVENT_WORD
        else:
            event, other = tr("cmh.preview.event"), tr("cmh.preview.other")
            groups, outcomes = engine.factor_levels(
                self.data, self.stratum.currentData(), self.group.currentData(), self.outcome.currentData())
            exposed_level = self.exposed.currentData()
            event_level = self.event.currentData()
            control_level = next((level for level in groups if level != exposed_level), "")
            other_level = next((level for level in outcomes if level != event_level), "")
            if swapped:
                exposed_level, control_level = control_level, exposed_level
            cells = ((f"{exposed_level} · {event_level}", f"{exposed_level} · {other_level}"),
                     (f"{control_level} · {event_level}", f"{control_level} · {other_level}"))
            exposed, control, event_name = exposed_level or engine.EXPOSED_ROW, control_level or engine.CONTROL_ROW, event_level or engine.EVENT_WORD
        self.preview.setHorizontalHeaderLabels([event, other])
        self.preview.setVerticalHeaderLabels([tr("cmh.preview.exposed"), tr("cmh.preview.control")])
        for row, pair in enumerate(cells):
            for column, text in enumerate(pair):
                self.preview.setItem(row, column, _item("" if text is None else str(text)))
        self.preview.resizeColumnsToContents()
        sentence = tr("cmh.sentence.odds", exposed=self._token(exposed), control=self._token(control),
                      event=self._token(event_name))
        self.direction.setText(sentence)
        self.direction_options.setText(sentence)

    def _token(self, value):
        key = {
            engine.EXPOSED_ROW: "cmh.word.exposed_row",
            engine.CONTROL_ROW: "cmh.word.control_row",
            engine.ORIGINAL_CONTROL: "cmh.word.original_control",
            engine.ORIGINAL_EXPOSED: "cmh.word.original_exposed",
            engine.EVENT_WORD: "cmh.word.event",
        }.get(value)
        return tr(key) if key else str(value)

    def options(self):
        values = {
            engine.INPUT: self.input.currentData(),
            engine.STRATUM: self.stratum.currentData(),
            engine.SWAP: self.swap.isChecked(),
            engine.HOMOGENEITY: self.homogeneity.isChecked(),
            engine.P_METHOD: self.method.currentData(),
            engine.ALTERNATIVE: self.alternative.currentData(),
        }
        if values[engine.INPUT] == engine.COUNTS:
            values.update({
                engine.A: self.exposed_event.currentData(),
                engine.B: self.exposed_other.currentData(),
                engine.C: self.control_event.currentData(),
                engine.D: self.control_other.currentData(),
            })
        else:
            values.update({
                engine.GROUP: self.group.currentData(),
                engine.OUTCOME: self.outcome.currentData(),
                engine.EXPOSED: self.exposed.currentData(),
                engine.EVENT: self.event.currentData(),
            })
        return values

    def _confirm(self, options):
        if options.get(engine.INPUT) != engine.OBSERVATIONS:
            return
        groups, outcomes = engine.factor_levels(
            self.data, options.get(engine.STRATUM), options.get(engine.GROUP), options.get(engine.OUTCOME))
        for field, box, levels in ((engine.EXPOSED, self.exposed, groups), (engine.EVENT, self.event, outcomes)):
            chosen = options.get(field)
            if chosen in levels or len(levels) != 2:
                continue
            replacement = levels[0]
            answer = QMessageBox.question(
                self.dialog, tr("cmh.confirm.title"),
                tr("cmh.confirm.body", name=chosen, field=tr(engine.LABEL_KEYS[field]), replacement=replacement),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                raise FieldError(field, EN["cmh.error.level_gone"].format(field=field, name=chosen))
            box.setCurrentIndex(max(box.findData(replacement), 0))
            options[field] = replacement

    def check(self, options):
        self._confirm(options)
        engine.validate(self.data, options)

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
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows stratified 2×2 tables, else None."""
    if dialog.method != engine.METHOD:
        return None
    return CmhStrataEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; field names inside it become the dialog captions."""
    from analisi.i18n import localized_count, translate_message, ui
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(str(error), "cmh.error.", convert={"field": caption, "count": localized_count})
    return ui(shown) if shown == str(error) else shown


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["CmhStrataEditor", "attach", "message", "page_specs"]
