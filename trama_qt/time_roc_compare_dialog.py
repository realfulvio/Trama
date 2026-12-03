"""Paired comparison of two time-dependent AUCs in the Qt analysis dialog.

The same three pages as the single-score time-dependent ROC: Data (time, status, codes, score A and its direction,
score B and its direction, optional subject ID), Horizons and graphs (horizons, difference graph, linked graph of
both AUCs) and Bootstrap (on or off, replicates, seed, level). The widgets, defaults, status proposals and focus rules
are those of ``time_roc_dialog``; only the second score and the captions are added.

Nothing here estimates: the cheap checks of the engine (recipe, roles, codes, both scores, IDs, bootstrap load for
two scores) run before the dialog closes, the estimates and the bootstrap run on the worker.
"""
from analisi import time_roc as single
from analisi import time_roc_compare as engine
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.time_roc_compare_text import ERROR_PREFIX
from analisi.time_roc_text import ERROR_PREFIX as SINGLE_PREFIX

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch
from .time_roc_dialog import TimeRocEditor, _number_text, _values_text


class TimeRocCompareEditor(TimeRocEditor):
    """Binds the recipe of the paired comparison; ``score`` and ``direction`` are score A, as in the single ROC."""

    def __init__(self, dialog, pages, saved):  # noqa: PLR0915 - one form per page, laid out in reading order
        self.dialog = dialog
        self.data = dialog.data
        self.columns = [str(name) for name in self.data.columns]
        self.forms = {}
        data_form, horizons_form, bootstrap_form = pages["variables"], pages["options"], pages["bootstrap"]
        new = single.TIME not in saved

        # ---- Data
        data_form.addRow(_note(tr("trocc.note.data")))
        self.time = self._column_box("trocTime", saved.get(single.TIME) or self._default_time(), "troc.field.time")
        data_form.addRow(_caption(tr("troc.field.time")), self.time)
        self.status = self._column_box("trocStatus", saved.get(single.STATUS) or self._default_status(),
                                       "troc.field.status")
        data_form.addRow(_caption(tr("troc.field.status")), self.status)
        if new:
            event, censor = single.proposed_codes(self.data, self.status.currentData())
        else:
            event = saved.get(single.EVENT, engine.DEFAULTS[single.EVENT])
            censor = saved.get(single.CENSOR, engine.DEFAULTS[single.CENSOR])
        self.event = self._line("trocEvent", event, "troc.field.event")
        data_form.addRow(_caption(tr("troc.field.event")), self.event)
        self.censor = self._line("trocCensor", censor, "troc.field.censor")
        data_form.addRow(_caption(tr("troc.field.censor")), self.censor)
        first, second = self._default_scores()
        self.score = self._column_box("troccScoreA", saved.get(engine.SCORE_A) or first, "trocc.field.score_a")
        data_form.addRow(_caption(tr("trocc.field.score_a")), self.score)
        self.direction = self._direction("troccDirectionA", saved.get(engine.DIRECTION_A), "trocc.field.direction_a")
        data_form.addRow(_caption(tr("trocc.field.direction_a")), self.direction)
        self.score_b = self._column_box("troccScoreB", saved.get(engine.SCORE_B) or second, "trocc.field.score_b")
        data_form.addRow(_caption(tr("trocc.field.score_b")), self.score_b)
        self.direction_b = self._direction("troccDirectionB", saved.get(engine.DIRECTION_B),
                                           "trocc.field.direction_b")
        data_form.addRow(_caption(tr("trocc.field.direction_b")), self.direction_b)
        data_form.addRow(_note(tr("troc.note.direction")))
        self.subject = _combo("trocSubject")
        self.subject.setAccessibleName(tr("troc.field.id"))
        self.subject.addItem(tr("troc.caption.none"), "")
        for column in self.columns:
            self.subject.addItem(column, column)
        _select(self.subject, saved.get(single.ID) or ("" if not new else self._default_subject()),
                missing=lambda column: tr("troc.caption.missing_column", column=column))
        data_form.addRow(_caption(tr("troc.field.id")), self.subject)
        self.forms.update({single.TIME: (data_form, self.time), single.STATUS: (data_form, self.status),
                           single.EVENT: (data_form, self.event), single.CENSOR: (data_form, self.censor),
                           engine.SCORE_A: (data_form, self.score), engine.DIRECTION_A: (data_form, self.direction),
                           engine.SCORE_B: (data_form, self.score_b),
                           engine.DIRECTION_B: (data_form, self.direction_b), single.ID: (data_form, self.subject)})

        # ---- Horizons and graphs
        horizons_form.addRow(_note(tr("troc.note.horizons")))
        horizons = saved.get(single.HORIZONS) or []
        self.horizons = self._line("trocHorizons", _values_text(_number_text(value) for value in horizons)
                                   if isinstance(horizons, (list, tuple)) else str(horizons), "troc.field.horizons")
        horizons_form.addRow(_caption(tr("troc.field.horizons")), self.horizons)
        self.graph = self._check("trocGraph", saved.get(single.SHOW_GRAPH, engine.DEFAULTS[single.SHOW_GRAPH]),
                                 "trocc.field.show_graph")
        horizons_form.addRow(_caption(tr("trocc.field.show_graph")), self.graph)
        self.linked = self._check("trocLinkedAuc", saved.get(engine.LINKED_AUC, False), "trocc.field.linked_auc")
        horizons_form.addRow(_caption(tr("trocc.field.linked_auc")), self.linked)
        horizons_form.addRow(_note(tr("trocc.note.graphs")))
        self.forms.update({single.HORIZONS: (horizons_form, self.horizons),
                           single.SHOW_GRAPH: (horizons_form, self.graph),
                           engine.LINKED_AUC: (horizons_form, self.linked)})

        # ---- Bootstrap
        bootstrap_form.addRow(_note(tr("trocc.note.bootstrap")))
        self.bootstrap = self._check("trocBootstrap", saved.get(single.BOOTSTRAP, engine.DEFAULTS[single.BOOTSTRAP]),
                                     "troc.field.bootstrap")
        bootstrap_form.addRow(_caption(tr("troc.field.bootstrap")), self.bootstrap)
        self.replicates = self._line("trocReplicates", saved.get(single.REPLICATES,
                                                                 engine.DEFAULTS[single.REPLICATES]),
                                     "troc.field.replicates")
        bootstrap_form.addRow(_caption(tr("troc.field.replicates")), self.replicates)
        self.seed = self._line("trocSeed", saved.get(single.SEED, engine.DEFAULTS[single.SEED]), "troc.field.seed")
        bootstrap_form.addRow(_caption(tr("troc.field.seed")), self.seed)
        self.level = self._line("trocLevel", _number_text(saved.get(single.LEVEL, engine.DEFAULTS[single.LEVEL])),
                                "troc.field.level")
        bootstrap_form.addRow(_caption(tr("troc.field.level")), self.level)
        self.forms.update({single.BOOTSTRAP: (bootstrap_form, self.bootstrap),
                           single.REPLICATES: (bootstrap_form, self.replicates),
                           single.SEED: (bootstrap_form, self.seed), single.LEVEL: (bootstrap_form, self.level)})

        for form in (data_form, horizons_form, bootstrap_form):
            _stretch(form)
        self._bootstrap_toggled(self.bootstrap.isChecked())
        self.time.currentIndexChanged.connect(lambda _index: dialog.clear_field_error(single.TIME))
        self.status.currentIndexChanged.connect(self._status_changed)
        for name, box in ((engine.SCORE_A, self.score), (engine.SCORE_B, self.score_b),
                          (engine.DIRECTION_A, self.direction), (engine.DIRECTION_B, self.direction_b),
                          (single.ID, self.subject)):
            box.currentIndexChanged.connect(lambda _index, field=name: dialog.clear_field_error(field))
        for name, widget in ((single.EVENT, self.event), (single.CENSOR, self.censor),
                             (single.HORIZONS, self.horizons), (single.REPLICATES, self.replicates),
                             (single.SEED, self.seed), (single.LEVEL, self.level)):
            widget.textChanged.connect(lambda _text, field=name: dialog.clear_field_error(field))
        self.bootstrap.toggled.connect(self._bootstrap_toggled)

    # -- widgets and defaults -------------------------------------------------------------------------------------
    @staticmethod
    def _direction(name, value, caption):
        box = _combo(name, contents=28)
        box.setAccessibleName(tr(caption))
        box.addItem(tr("troc.direction.higher"), single.HIGHER)
        box.addItem(tr("troc.direction.lower"), single.LOWER)
        _select(box, value or single.HIGHER)
        return box

    def _default_scores(self):
        """The first two numeric columns that are not the time or the status, a score-like name first."""
        taken = {self._default_time(), self._default_status()}
        numeric = [name for name in self._numeric_columns() if name not in taken]
        first = self._default_score()
        rest = [name for name in numeric if name != first]
        return first, (rest[0] if rest else "")

    # -- values ----------------------------------------------------------------------------------------------------
    def options(self):
        options = super().options()
        options.pop(single.SCORE)
        options.pop(single.DIRECTION)
        options.update({engine.SCORE_A: self.score.currentData() or "", engine.DIRECTION_A: self.direction.currentData(),
                        engine.SCORE_B: self.score_b.currentData() or "",
                        engine.DIRECTION_B: self.direction_b.currentData()})
        ordered = (single.TIME, single.STATUS, single.EVENT, single.CENSOR, engine.SCORE_A, engine.DIRECTION_A,
                   engine.SCORE_B, engine.DIRECTION_B)
        return {**{name: options[name] for name in ordered}, **options}

    def check(self, options):
        """Recipe, roles, codes, both scores, IDs and the bootstrap load for two scores."""
        engine.check_options(self.data, options)


def attach(dialog, pages, saved):
    """The editor when the dialog shows the paired comparison, else None."""
    if dialog.method != engine.METHOD:
        return None
    return TimeRocCompareEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language: own catalog, then the single ROC, then competing risks."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    counts = {name: localized_count for name in ("limit", "count", "replicates", "rows", "work")}
    for prefix in (ERROR_PREFIX, SINGLE_PREFIX):
        shown = translate_message(error, prefix, convert={"field": caption, **counts})
        if shown != str(error):
            return shown
    shown = translate_message(error, "cr.error.", convert={"role": caption, "field": caption})
    return ui(shown) if shown == str(error) else shown


__all__ = ["TimeRocCompareEditor", "attach", "message"]
