"""Quadratic model options using the same four-page recipe as linear discrimination."""
from analisi import qda as engine
from analisi import lda, lda_labels
from analisi.i18n import tr, translate_message

from .lda_dialog import DiscriminantEditor


class QuadraticEditor(DiscriminantEditor):
    preview_cell_limit = 50_000
    model_hint = "qda.hint.model"
    graph_hint = "qda.hint.linked"
    graph_caption = "qda.linked"

    def _sync_roles(self):
        super()._sync_roles()
        enabled = len(self.predictors.values()) == 2
        self.linked.setEnabled(enabled)
        self.linked.setToolTip(tr(self.graph_hint if enabled else "qda.note.no_graph"))

    def options(self):
        fields = super().options()
        if not self.linked.isEnabled():
            fields.pop(lda.LINKED, None)
        return fields


def message(error, field=None):
    text = translate_message(error, "qda.error.", {"problem": lda_labels.translate_error})
    return lda_labels.describe_error(text, getattr(error, "field", field))
