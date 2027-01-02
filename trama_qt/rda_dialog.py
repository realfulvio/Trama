"""Regularized discriminant analysis in the dialog: the four pages of the linear analysis with ``a`` and ``b``.

``a`` and ``b`` sit on Options and are read only while they are fixed; the automatic choice and its graph sit on
Validation, below the folds they need. A control that has no effect is disabled and keeps what was typed.
"""
from PySide6.QtWidgets import QCheckBox

from analisi import lda, rda as engine
from analisi.i18n import tr
from analisi.rda_labels import describe_error

from .lda_dialog import DiscriminantEditor
from .multinomial_dialog import _caption, _note
from .ridge_dialog import _line


def _shown(value):
    """Every digit of a saved parameter, with the decimal mark of the language; any other text as it is."""
    from .ancova_panels import shown_number
    number = engine.parameter(value)
    return str(value) if number is None else shown_number(number)


def _read(text):
    """The number, or the text itself when it is not one from 0 to 1 (the engine says why)."""
    number = engine.parameter(text)
    return text.strip() if number is None else number


class RegularizedEditor(DiscriminantEditor):
    preview_cell_limit = 50_000
    model_hint = "rda.hint.model"
    graph_hint = "rda.hint.linked"
    graph_caption = "rda.caption.linked"

    def __init__(self, dialog, pages, saved):
        self.automatic = None  # the base class calls _enable before these fields exist
        super().__init__(dialog, pages, saved)
        options_form, validation_form = pages["options"], pages["validation"]
        self.share = _line("rdaShare", _shown(saved.get(engine.SHARE, engine.DEFAULTS[engine.SHARE])), 12)
        self.sphere = _line("rdaSphere", _shown(saved.get(engine.SPHERE, engine.DEFAULTS[engine.SPHERE])), 12)
        for row, (edit, caption) in enumerate(((self.share, "rda.field.share"), (self.sphere, "rda.field.sphere"))):
            edit.setAccessibleName(tr(caption))
            options_form.insertRow(2 + row, _caption(tr(caption)), edit)
        self.chosen_hint = _note(tr("rda.hint.chosen"))
        options_form.insertRow(4, self.chosen_hint)
        # The graph shows the automatic choice, so it is asked where the choice is.
        graph = options_form.takeRow(self.linked)
        for item in (graph.labelItem, graph.fieldItem):
            item.widget().hide()
        graph.labelItem.widget().deleteLater()
        note = options_form.itemAt(options_form.rowCount() - 2, options_form.ItemRole.SpanningRole).widget()
        options_form.removeRow(note)
        self.automatic = QCheckBox(tr("rda.caption.automatic"))
        self.automatic.setObjectName("rdaAutomatic")
        self.automatic.setChecked(saved.get(engine.AUTOMATIC) is True)
        self.automatic.setAccessibleName(tr("rda.field.automatic"))
        last = validation_form.rowCount() - 1  # above the stretch
        validation_form.insertRow(last, _caption(tr("rda.field.automatic")), self.automatic)
        validation_form.insertRow(last + 1, _note(tr("rda.hint.automatic")))
        validation_form.insertRow(last + 2, _caption(tr(self.graph_caption)), self.linked)
        validation_form.insertRow(last + 3, _note(tr(self.graph_hint)))
        self.linked.show()
        self.setTabOrder(self.fold, self.automatic, self.linked)
        self.forms.update({engine.SHARE: (options_form, self.share), engine.SPHERE: (options_form, self.sphere),
                           engine.AUTOMATIC: (validation_form, self.automatic),
                           lda.LINKED: (validation_form, self.linked)})
        self.share.textChanged.connect(lambda _text: dialog.clear_field_error(engine.SHARE))
        self.sphere.textChanged.connect(lambda _text: dialog.clear_field_error(engine.SPHERE))
        self.automatic.toggled.connect(self._automatic_toggled)
        self._enable()

    def setTabOrder(self, *widgets):
        for first, second in zip(widgets, widgets[1:]):
            self.dialog.setTabOrder(first, second)

    def _automatic_toggled(self, _checked=False):
        for field in (engine.AUTOMATIC, engine.SHARE, engine.SPHERE, lda.FOLD):
            self.dialog.clear_field_error(field)
        self._enable()

    def _validate_toggled(self, checked=False):
        self.dialog.clear_field_error(engine.AUTOMATIC)
        super()._validate_toggled(checked)

    def _chooses(self):
        return self.validate.isChecked() and self.automatic.isChecked()

    def _enable(self):
        super()._enable()
        if self.automatic is None:
            return
        self.automatic.setEnabled(self.validate.isChecked())
        self.linked.setEnabled(self._chooses())
        self.chosen_hint.setVisible(self._chooses())
        for edit in (self.share, self.sphere):
            edit.setEnabled(not self._chooses())

    def options(self):
        fields = super().options()
        fields.update({engine.SHARE: _read(self.share.text()), engine.SPHERE: _read(self.sphere.text()),
                       engine.AUTOMATIC: self._chooses()})
        if not self._chooses():
            fields.pop(lda.LINKED, None)
        return fields

    def check(self, options):
        super().check(options)
        engine.read_parameters(options)


def message(error, field=None):
    return describe_error(error, field)


__all__ = ["RegularizedEditor", "message"]
