"""Time-dependent ROC in the Qt analysis dialog.

Three pages hold the recipe: Data (time, status, event and censor codes, score, direction and the optional subject ID),
Horizons and graphs (the horizons, the ROC graph and the linked AUC graph) and Bootstrap (on or off, replicates, seed
and confidence level).

The recipe keeps the canonical English field names of ``analisi.time_roc``; only the captions are translated. Nothing
here estimates: the cheap checks of the engine (recipe, roles, codes, scores, IDs, bootstrap load) run before the
dialog closes, the estimate and the bootstrap run on the worker.
"""
from PySide6.QtWidgets import QCheckBox, QLineEdit

from analisi import time_roc as engine
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.time_roc_text import ERROR_PREFIX

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch
from .strings import qt


def _values_text(values):
    return "; ".join(str(value) for value in values)


def _number_text(value):
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value) if isinstance(value, float) else str(value)


class TimeRocEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, cheap checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.columns = [str(name) for name in self.data.columns]
        self.forms = {}
        data_form, horizons_form, bootstrap_form = pages["variables"], pages["options"], pages["bootstrap"]
        new = engine.TIME not in saved

        # ---- Data
        data_form.addRow(_note(tr("troc.note.data")))
        self.time = self._column_box("trocTime", saved.get(engine.TIME) or self._default_time(), "troc.field.time")
        data_form.addRow(_caption(tr("troc.field.time")), self.time)
        self.status = self._column_box("trocStatus", saved.get(engine.STATUS) or self._default_status(),
                                       "troc.field.status")
        data_form.addRow(_caption(tr("troc.field.status")), self.status)
        if new:
            event, censor = engine.proposed_codes(self.data, self.status.currentData())
        else:
            event = saved.get(engine.EVENT, engine.DEFAULTS[engine.EVENT])
            censor = saved.get(engine.CENSOR, engine.DEFAULTS[engine.CENSOR])
        self.event = self._line("trocEvent", event, "troc.field.event")
        data_form.addRow(_caption(tr("troc.field.event")), self.event)
        self.censor = self._line("trocCensor", censor, "troc.field.censor")
        data_form.addRow(_caption(tr("troc.field.censor")), self.censor)
        self.score = self._column_box("trocScore", saved.get(engine.SCORE) or self._default_score(), "troc.field.score")
        data_form.addRow(_caption(tr("troc.field.score")), self.score)
        self.direction = _combo("trocDirection", contents=28)
        self.direction.setAccessibleName(tr("troc.field.direction"))
        self.direction.addItem(tr("troc.direction.higher"), engine.HIGHER)
        self.direction.addItem(tr("troc.direction.lower"), engine.LOWER)
        _select(self.direction, saved.get(engine.DIRECTION, engine.DEFAULTS[engine.DIRECTION]))
        data_form.addRow(_caption(tr("troc.field.direction")), self.direction)
        data_form.addRow(_note(tr("troc.note.direction")))
        self.subject = _combo("trocSubject")
        self.subject.setAccessibleName(tr("troc.field.id"))
        self.subject.addItem(tr("troc.caption.none"), "")
        for column in self.columns:
            self.subject.addItem(column, column)
        _select(self.subject, saved.get(engine.ID) or ("" if not new else self._default_subject()),
                missing=lambda column: tr("troc.caption.missing_column", column=column))
        data_form.addRow(_caption(tr("troc.field.id")), self.subject)
        self.forms.update({engine.TIME: (data_form, self.time), engine.STATUS: (data_form, self.status),
                           engine.EVENT: (data_form, self.event), engine.CENSOR: (data_form, self.censor),
                           engine.SCORE: (data_form, self.score), engine.DIRECTION: (data_form, self.direction),
                           engine.ID: (data_form, self.subject)})

        # ---- Horizons and graphs
        horizons_form.addRow(_note(tr("troc.note.horizons")))
        horizons = saved.get(engine.HORIZONS) or []
        self.horizons = self._line("trocHorizons", _values_text(_number_text(value) for value in horizons)
                                   if isinstance(horizons, (list, tuple)) else str(horizons), "troc.field.horizons")
        horizons_form.addRow(_caption(tr("troc.field.horizons")), self.horizons)
        self.graph = self._check("trocGraph", saved.get(engine.SHOW_GRAPH, engine.DEFAULTS[engine.SHOW_GRAPH]),
                                 "troc.field.show_graph")
        horizons_form.addRow(_caption(tr("troc.field.show_graph")), self.graph)
        self.linked = self._check("trocLinkedAuc", saved.get(engine.LINKED_AUC, new), "troc.field.linked_auc")
        horizons_form.addRow(_caption(tr("troc.field.linked_auc")), self.linked)
        horizons_form.addRow(_note(tr("troc.note.graphs")))
        self.forms.update({engine.HORIZONS: (horizons_form, self.horizons),
                           engine.SHOW_GRAPH: (horizons_form, self.graph),
                           engine.LINKED_AUC: (horizons_form, self.linked)})

        # ---- Bootstrap
        bootstrap_form.addRow(_note(tr("troc.note.bootstrap")))
        self.bootstrap = self._check("trocBootstrap", saved.get(engine.BOOTSTRAP, engine.DEFAULTS[engine.BOOTSTRAP]),
                                     "troc.field.bootstrap")
        bootstrap_form.addRow(_caption(tr("troc.field.bootstrap")), self.bootstrap)
        self.replicates = self._line("trocReplicates", saved.get(engine.REPLICATES, engine.DEFAULTS[engine.REPLICATES]),
                                     "troc.field.replicates")
        bootstrap_form.addRow(_caption(tr("troc.field.replicates")), self.replicates)
        self.seed = self._line("trocSeed", saved.get(engine.SEED, engine.DEFAULTS[engine.SEED]), "troc.field.seed")
        bootstrap_form.addRow(_caption(tr("troc.field.seed")), self.seed)
        self.level = self._line("trocLevel", _number_text(saved.get(engine.LEVEL, engine.DEFAULTS[engine.LEVEL])),
                                "troc.field.level")
        bootstrap_form.addRow(_caption(tr("troc.field.level")), self.level)
        self.forms.update({engine.BOOTSTRAP: (bootstrap_form, self.bootstrap),
                           engine.REPLICATES: (bootstrap_form, self.replicates),
                           engine.SEED: (bootstrap_form, self.seed), engine.LEVEL: (bootstrap_form, self.level)})

        for form in (data_form, horizons_form, bootstrap_form):
            _stretch(form)
        self._bootstrap_toggled(self.bootstrap.isChecked())
        self.time.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.TIME))
        self.status.currentIndexChanged.connect(self._status_changed)
        self.score.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.SCORE))
        self.subject.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.ID))
        self.direction.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(engine.DIRECTION))
        for name, widget in ((engine.EVENT, self.event), (engine.CENSOR, self.censor),
                             (engine.HORIZONS, self.horizons), (engine.REPLICATES, self.replicates),
                             (engine.SEED, self.seed), (engine.LEVEL, self.level)):
            widget.textChanged.connect(lambda _text, field=name: dialog.clear_field_error(field))
        self.bootstrap.toggled.connect(self._bootstrap_toggled)

    # -- widgets -------------------------------------------------------------------------------------------------
    def _column_box(self, name, wanted, caption):
        box = _combo(name)
        for column in self.columns:
            box.addItem(column, column)
        _select(box, wanted, missing=lambda column: tr("troc.caption.missing_column", column=column))
        box.setAccessibleName(tr(caption))
        return box

    @staticmethod
    def _line(name, value, caption):
        line = QLineEdit(str(value))
        line.setObjectName(name)
        line.setAccessibleName(tr(caption))
        return line

    @staticmethod
    def _check(name, checked, caption):
        box = QCheckBox()
        box.setObjectName(name)
        box.setChecked(bool(checked))
        box.setAccessibleName(tr(caption))
        return box

    # -- defaults ----------------------------------------------------------------------------------------------
    def _numeric_columns(self):
        from analisi.fine_gray import is_text_column
        return [name for name in self.columns if not is_text_column(self.data, name)]

    def _default_time(self):
        numeric = self._numeric_columns()
        for name in numeric:
            if name.casefold() in ("time", "tempo", "t", "months", "mesi", "days", "giorni", "follow-up", "durata"):
                return name
        return numeric[0] if numeric else (self.columns[0] if self.columns else "")

    def _default_status(self):
        for name in self.columns:
            if name.casefold() in ("status", "stato", "event", "evento", "esito", "outcome", "censura", "censor"):
                return name
        small = [name for name in self.columns if self.data[name].dropna().nunique() == 2]
        return small[0] if small else (self.columns[1] if len(self.columns) > 1 else "")

    def _default_score(self):
        taken = {self._default_time(), self._default_status()}
        numeric = [name for name in self._numeric_columns() if name not in taken]
        for name in numeric:
            if name.casefold() in ("score", "punteggio", "marker", "marcatore", "risk", "rischio"):
                return name
        return numeric[0] if numeric else ""

    def _default_subject(self):
        for name in self.columns:
            if name.casefold() in ("id", "subject", "soggetto", "paziente", "patient"):
                return name
        return ""

    # -- reactions -----------------------------------------------------------------------------------------------
    def _status_changed(self, _index=None):
        """A different status column proposes its own codes."""
        self.dialog.clear_field_error(engine.STATUS)
        event, censor = engine.proposed_codes(self.data, self.status.currentData())
        self.event.setText(event)
        self.censor.setText(censor)

    def _bootstrap_toggled(self, checked):
        self.dialog.clear_field_error(engine.BOOTSTRAP)
        for widget in (self.replicates, self.seed, self.level):
            widget.setEnabled(bool(checked))

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        horizons = []
        for position, text in enumerate(engine.split_values(self.horizons.text()), 1):
            try:
                horizons.append(float(decimal_comma(text)))
            except ValueError:
                raise FieldError(engine.HORIZONS, engine.MESSAGES["horizon_value"].format(position=position,
                                                                                         value=text)) from None
        number = self.level.text().strip()
        try:
            level = float(decimal_comma(number))
        except ValueError:
            raise FieldError(engine.LEVEL, qt("qt.number", name=tr("troc.field.level"))) from None
        options = {engine.TIME: self.time.currentData() or "", engine.STATUS: self.status.currentData() or "",
                   engine.EVENT: self.event.text().strip(), engine.CENSOR: self.censor.text().strip(),
                   engine.SCORE: self.score.currentData() or "", engine.DIRECTION: self.direction.currentData(),
                   engine.ID: self.subject.currentData() or "", engine.HORIZONS: horizons,
                   engine.BOOTSTRAP: self.bootstrap.isChecked(), engine.REPLICATES: self.replicates.text().strip(),
                   engine.SEED: self.seed.text().strip(), engine.LEVEL: level,
                   engine.SHOW_GRAPH: self.graph.isChecked()}
        for name in (engine.REPLICATES, engine.SEED):  # exact whole numbers, kept as int in the recipe
            text = options[name]
            if text.isdigit():
                options[name] = int(text)
        if self.linked.isChecked():
            options[engine.LINKED_AUC] = True
        return options

    def check(self, options):
        """The checks that need no estimate: recipe, roles, codes, scores, IDs and the bootstrap load."""
        engine.check_options(self.data, options)

    # -- errors ----------------------------------------------------------------------------------------------------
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
        if not widget.isEnabled() and field in (engine.REPLICATES, engine.SEED, engine.LEVEL):
            widget = self.bootstrap
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows the time-dependent ROC, else None."""
    if dialog.method != engine.METHOD:
        return None
    return TimeRocEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language; competing-risks reader messages keep their own catalog."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    counts = {name: localized_count for name in ("limit", "count", "replicates", "rows", "work")}
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, **counts})
    if shown == str(error):
        shown = translate_message(error, "cr.error.", convert={"role": caption, "field": caption})
    return ui(shown) if shown == str(error) else shown


__all__ = ["TimeRocEditor", "attach", "message"]
