"""Classic Qt parts of the Krippendorff's alpha dialog: category order, notes, live hints and the field behaviour.

Two pages: Ratings, Interval and graph. The Period field belongs to the circular metric: it is shown and enabled only
then, and kept in the recipe like the other hidden fields. The rater columns are a ticked list in order (as in Cochran's Q and Fleiss'
kappa). With the ordinal metric the Category order editor shows every category of the subjects with two or more
ratings, in automatic order until the user moves one; Up and Down (or Alt+Up and Alt+Down) move the current
category, Reverse turns the whole list around and Automatic goes back to the automatic order. The order and the
bootstrap fields are saved in the recipe even while hidden, so a reopened analysis comes back exactly as it was.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget

from analisi import krippendorff_alpha as engine
from analisi.cohen_kappa_options import read_typed
from analisi.field_error import FieldError
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.krippendorff_alpha_text import ERROR_PREFIX

from .cochran_q_dialog import ConditionOrder

KEEP_HIDDEN = (engine.RATERS, engine.ORDER, *engine.TYPED_FIELDS)  # saved even while their row is hidden
OMIT = object()  # read_option: leave the field out of the recipe


def _note(text, name="muted"):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setObjectName(name)
    return label


def _listed(labels, limit=6):
    shown = ", ".join(labels[:limit])
    return shown + (" …" if len(labels) > limit else "")


class _OrderList(QListWidget):
    """Alt+Up and Alt+Down move the current category; Return and Enter are left to the dialog's default button."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def keyPressEvent(self, event):
        alt = event.modifiers() & Qt.KeyboardModifier.AltModifier
        if alt and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.owner.move(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class CategoryOrder(QWidget):
    """The whole list of categories in the order of the ordinal metric; ``values()`` is [] while automatic."""

    changed = Signal()

    def __init__(self, saved):
        super().__init__()
        try:
            self.saved = engine.read_order(saved)
        except FieldError:
            self.saved = [str(item) for item in saved] if isinstance(saved, (list, tuple)) else []
        self.explicit = bool(self.saved)
        self.items = list(self.saved)
        self.observed = None
        self.fresh, self.stale, self.problem = [], [], ""
        self.list = _OrderList(self)
        self.list.setMinimumHeight(5 * self.list.fontMetrics().lineSpacing() + 18)
        self.list.setMaximumHeight(170)
        self.setFocusProxy(self.list)
        buttons = QVBoxLayout()
        self.buttons = {}
        for name, action in (("up", lambda: self.move(-1)), ("down", lambda: self.move(1)),
                             ("reverse", self.reverse), ("automatic", self.automatic)):
            button = QPushButton(tr("kripp.order." + name))
            button.setAutoDefault(False)
            button.clicked.connect(action)
            buttons.addWidget(button)
            self.buttons[name] = button
        buttons.addStretch()
        self.list.currentRowChanged.connect(self._sync_buttons)
        row = QHBoxLayout()
        row.addWidget(self.list, 1)
        row.addLayout(buttons)
        self.note = _note("")
        self.note.setObjectName("")
        self.hint = _note("")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(row)
        layout.addWidget(self.note)
        layout.addWidget(self.hint)
        self._render()

    def values(self):
        return list(self.items) if self.explicit else []

    def labels(self):
        """The categories as listed on screen (automatic order included)."""
        return list(self.items)

    def sync(self, observed, problem=""):
        """New categories of the data: automatic order follows them; a hand-made order keeps its own and adds the
        new ones at the end (with a note), the ones no longer in the data stay listed (no effect on alpha)."""
        self.observed, self.problem = observed, problem
        if observed is None:
            self.fresh, self.stale = [], []
            if not self.explicit:
                self.items = []
        elif not self.explicit:
            self.items, self.fresh, self.stale = list(observed), [], []
        else:
            base = list(self.items)
            self.fresh = [name for name in observed if name not in base]
            self.stale = [name for name in base if name not in observed]
            self.items = base + self.fresh
        self._render(self.list.currentRow())

    def _render(self, selected=0):
        self.list.clear()
        self.list.addItems(self.items)
        if self.items:
            self.list.setCurrentRow(max(0, min(selected, len(self.items) - 1)))
        lines = []
        if self.problem:
            lines.append(tr("kripp.order.problem", reason=self.problem))
        if self.fresh:
            lines.append(tr("kripp.order.new", levels=_listed(self.fresh)))
        if self.stale:
            lines.append(tr("kripp.order.stale", levels=_listed(self.stale)))
        self.note.setText("\n".join(lines))
        self.note.setVisible(bool(lines))
        state = tr("kripp.order.state.manual" if self.explicit else "kripp.order.state.automatic")
        self.hint.setText(f"{state}\n{tr('kripp.order.keys')}")
        self._sync_buttons()

    def _sync_buttons(self, *_):
        row = self.list.currentRow()
        self.buttons["up"].setEnabled(row > 0)
        self.buttons["down"].setEnabled(0 <= row < len(self.items) - 1)
        self.buttons["reverse"].setEnabled(len(self.items) > 1)
        self.buttons["automatic"].setEnabled(self.explicit)

    def move(self, step):
        row = self.list.currentRow()
        target = row + step
        if 0 <= row < len(self.items) and 0 <= target < len(self.items):
            self.items[row], self.items[target] = self.items[target], self.items[row]
            self.explicit = True
            self._render(target)
            self.changed.emit()

    def reverse(self):
        if len(self.items) > 1:
            self.items.reverse()
            self.explicit = True
            self._render(len(self.items) - 1 - max(0, self.list.currentRow()))
            self.changed.emit()

    def automatic(self):
        self.explicit = False
        self.items = list(self.observed or [])
        self.fresh, self.stale = [], []
        self._render()
        self.changed.emit()

    def set_values(self, labels):
        """A hand-made order (tests and the smoke); an empty list is the automatic order."""
        if not labels:
            self.automatic()
            return
        self.explicit = True
        self.items = list(labels)
        self.sync(self.observed, self.problem)
        self.changed.emit()


def read_option(name, control):
    """The value of a field kept while hidden: ticked columns or categories in list order, or a typed number.

    A recipe saved before the period existed gets none while the period is unused and untouched (OMIT), so an old
    analysis reopened and confirmed keeps exactly its options."""
    if isinstance(control, (ConditionOrder, CategoryOrder)):
        return control.values()
    value = read_typed(control.text())
    if (name == engine.PERIOD and getattr(control, "kripp_legacy", False) and not control.isEnabled()
            and value == engine.DEFAULTS[engine.PERIOD]):
        return OMIT
    return value


def attach(dialog, pages):
    """Metric and interval visibility, the category order preview, the notes of each page and the live hints."""
    metric, interval = (dialog.controls[name][1] for name in (engine.METRIC, engine.INTERVAL))
    raters, order, period = (dialog.controls[name][1] for name in (engine.RATERS, engine.ORDER, engine.PERIOD))
    current = getattr(dialog, "current", None)
    period.kripp_legacy = bool(current and current[0] == engine.METHOD and isinstance(current[1], dict)
                               and current[1] and engine.PERIOD not in current[1])
    variables = pages["variables"]
    variables.addRow(_note(tr("kripp.note.data")))
    metric_note = _note("")
    variables.addRow(metric_note)
    hint = _note("", "infoBanner")
    variables.addRow(hint)
    pages["options"].addRow(_note(tr("kripp.note.interval")))
    dialog.kripp_hint = hint

    def refresh_hint(*_):
        lines = [tr("kripp.hint." + key, **values)
                 for key, values in engine.hints(dialog.data, {engine.RATERS: raters.values()})]
        hint.setText("\n".join(lines))
        hint.setVisible(bool(lines))

    def refresh_order(*_):
        if metric.currentData() != engine.ORDINAL:
            return
        try:
            observed, problem = engine.observed_categories(dialog.data, {engine.RATERS: raters.values()}), ""
        except (FieldError, ValueError, KeyError, TypeError) as error:
            observed, problem = None, message(error)
        order.sync(observed, problem)

    def refresh(*_):
        dialog._set_field_visibility(engine.visibility(metric.currentData(), interval.currentData()))
        period.setEnabled(metric.currentData() == engine.CIRCULAR)  # only the circular metric reads the period
        metric_note.setText(tr("kripp.note.metric." + str(metric.currentData())))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)
        refresh_order()

    for name, (_kind, control) in dialog.controls.items():  # a correction clears the banner that named the field
        signal = (control.changed if isinstance(control, (ConditionOrder, CategoryOrder)) else
                  control.toggled if hasattr(control, "toggled") else
                  control.currentIndexChanged if hasattr(control, "currentIndexChanged") else
                  control.textChanged if hasattr(control, "textChanged") else None)
        if signal is not None:
            signal.connect(lambda *_, field=name: dialog.clear_field_error(field))
    metric.currentIndexChanged.connect(refresh)
    interval.currentIndexChanged.connect(refresh)
    raters.changed.connect(refresh_hint)
    raters.changed.connect(refresh_order)
    refresh_hint()
    refresh()


def message(error):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, "other": caption, "limit": localized_count,
                                                          "count": localized_count, "high": localized_count})
    return ui(shown) if shown == str(error) else shown
