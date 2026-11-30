"""Dialog parts of the comparison of two multiple linear regression models (Classica Qt).

The Compare tab of Multiple regression holds the switch, the second model's predictors and the
interactions between them. The interaction list offers every pair of the checked second-model
predictors; the pairs the user ticked survive while a predictor is unticked and ticked again.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel, QListWidget, QListWidgetItem

from analisi import ols_compare
from analisi.i18n import tr

MAX_PAIRS = 300


def checked(widget):
    return [widget.item(i).text() for i in range(widget.count()) if widget.item(i).checkState() == Qt.CheckState.Checked]


class InteractionList(QListWidget):
    """Check list of ``A × B`` pairs among the checked predictors of the second model."""

    def __init__(self, predictors, saved=()):
        super().__init__()
        self.setObjectName("secondModelInteractions")
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._predictors = predictors
        self._wanted = {tuple(pair) for pair in (saved or ()) if isinstance(pair, (list, tuple)) and len(pair) == 2}
        self._shown = []
        predictors.itemChanged.connect(self.refresh)
        self.refresh()

    def _ticked(self):
        return {self._shown[row] for row in range(self.count())
                if row < len(self._shown) and self.item(row).checkState() == Qt.CheckState.Checked}

    def refresh(self, *_args):
        self._wanted = (self._wanted - set(self._shown)) | self._ticked()
        names = checked(self._predictors)
        pairs = [(names[i], names[j]) for i in range(len(names)) for j in range(i + 1, len(names))]
        self.blockSignals(True)
        self.clear()
        self._shown = []
        if len(pairs) > MAX_PAIRS:
            item = QListWidgetItem(tr("mlr.cmp.too_many_pairs"))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.addItem(item)
        else:
            for pair in pairs:
                item = QListWidgetItem(f"{pair[0]} × {pair[1]}")
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if pair in self._wanted else Qt.CheckState.Unchecked)
                self.addItem(item)
                self._shown.append(pair)
        self.setMaximumHeight(max(70, min(170, 24 * max(self.count(), 1) + 8)))
        self.blockSignals(False)

    def values(self):
        return [list(self._shown[row]) for row in range(self.count())
                if row < len(self._shown) and self.item(row).checkState() == Qt.CheckState.Checked]


def configure(dialog, form, scroll):
    """Visibility of the Compare tab: Linear family only; the second model's fields only while the
    switch is on; with weights the switch is off and a banner says why."""
    from analisi import mlr_weighting

    note = QLabel(tr("mlr.cmp.weights"))
    note.setObjectName("infoBanner")
    note.setWordWrap(True)
    form.insertRow(0, note)
    dialog._compare_note = note
    dialog._compare_scroll = scroll
    family = dialog.controls["Family"][1]
    weighting = dialog.controls[mlr_weighting.GAUSSIAN_WEIGHTING][1]
    switch = dialog.controls[ols_compare.COMPARE][1]
    only_intercept = dialog.controls[ols_compare.SECOND_INTERCEPT_ONLY][1]

    def sync(*_args):
        linear = family.currentData() == "Linear"
        weighted = linear and weighting.currentData() not in (None, "", mlr_weighting.UNWEIGHTED)
        on = linear and not weighted and switch.isChecked()
        shown = {ols_compare.COMPARE: linear, ols_compare.SECOND_INTERCEPT_ONLY: on}
        shown.update({name: on and not only_intercept.isChecked() for name in (
            ols_compare.SECOND_PREDICTORS, ols_compare.SECOND_CATEGORICAL, ols_compare.SECOND_INTERACTIONS)})
        dialog._set_field_visibility(shown)
        index = dialog.tabs.indexOf(scroll)
        if index >= 0:
            if not linear and dialog.tabs.currentWidget() is scroll:
                dialog.tabs.setCurrentIndex(0)
            dialog.tabs.setTabVisible(index, linear)
        switch.setEnabled(linear and not weighted)
        form.setRowVisible(note, weighted)
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)

    for control in (family, weighting):
        control.currentIndexChanged.connect(sync)
    switch.toggled.connect(sync)
    only_intercept.toggled.connect(sync)
    sync()
