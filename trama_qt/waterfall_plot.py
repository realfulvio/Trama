"""Individual response waterfall binding for the Classica Qt analysis dialog.

The generic dialog builds controls from ``analisi.waterfall_plot.OPTIONS``. This binding toggles
``Value`` vs ``Initial``/``Final`` according to ``Value mode``, enables ``Color by group`` only when a
``Group`` column is chosen, proposes sensible numeric defaults on a fresh dialog, normalizes options
into canonical EN form, runs pre-flight checks, and translates engine messages into the active language.
"""
import numpy as np
import pandas as pd
from PySide6.QtWidgets import QComboBox, QLabel

from analisi.i18n import tr, translate_message
from analisi.waterfall_plot import (
    COLOR_BY_GROUP,
    ERROR_PREFIX,
    FINAL,
    GROUP,
    ID_COL,
    INITIAL,
    LOWER_THRESHOLD,
    METHOD,
    ORIENTATION,
    PRECALCULATED,
    SORT_ORDER,
    UPPER_THRESHOLD,
    VALUE,
    VALUE_MODE,
    check_options,
    normalize_options,
)

from .labels import field_label


def _format_threshold(value):
    if value in ("", None):
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:g}"
    return str(value)


class WaterfallPlotBinding:
    """Manage conditional fields, defaults, canonical normalization, and EN/IT validation errors."""

    def __init__(self, dialog, saved):
        self.dialog = dialog
        self.mode_box = dialog.controls[VALUE_MODE][1]
        self.mode_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mode_box.setMinimumContentsLength(16)
        self.value_box = dialog.controls[VALUE][1]
        self.initial_box = dialog.controls[INITIAL][1]
        self.final_box = dialog.controls[FINAL][1]
        self.id_box = dialog.controls[ID_COL][1]
        self.group_box = dialog.controls[GROUP][1]
        self.color_group_box = dialog.controls[COLOR_BY_GROUP][1]
        self.sort_box = dialog.controls[SORT_ORDER][1]
        self.orient_box = dialog.controls[ORIENTATION][1]
        self.lower_edit = dialog.controls[LOWER_THRESHOLD][1]
        self.upper_edit = dialog.controls[UPPER_THRESHOLD][1]
        for box in (self.value_box, self.initial_box, self.final_box, self.id_box, self.group_box, self.sort_box, self.orient_box):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(10)
        for edit in (self.lower_edit, self.upper_edit):
            edit.setMinimumWidth(64)

        if not saved:
            self._choose_defaults()
            self.lower_edit.setText("")
            self.upper_edit.setText("")
        else:
            if LOWER_THRESHOLD in saved:
                self.lower_edit.setText(_format_threshold(saved[LOWER_THRESHOLD]))
            if UPPER_THRESHOLD in saved:
                self.upper_edit.setText(_format_threshold(saved[UPPER_THRESHOLD]))

        note = QLabel(tr("waterfall.help.text"))
        note.setObjectName("muted")
        note.setWordWrap(True)
        note.setMinimumWidth(0)
        _, _, options_form = dialog.rows[UPPER_THRESHOLD]
        options_form.addRow(QLabel(tr("waterfall.help.caption")), note)

        self.mode_box.currentIndexChanged.connect(self._sync_mode_visibility)
        self.group_box.currentIndexChanged.connect(self._sync_group_color_state)
        self._sync_mode_visibility()
        self._sync_group_color_state()

        for field_name, signal in (
            (VALUE_MODE, self.mode_box.currentIndexChanged),
            (VALUE, self.value_box.currentIndexChanged),
            (INITIAL, self.initial_box.currentIndexChanged),
            (FINAL, self.final_box.currentIndexChanged),
            (ID_COL, self.id_box.currentIndexChanged),
            (GROUP, self.group_box.currentIndexChanged),
            (COLOR_BY_GROUP, self.color_group_box.toggled),
            (SORT_ORDER, self.sort_box.currentIndexChanged),
            (ORIENTATION, self.orient_box.currentIndexChanged),
        ):
            signal.connect(lambda _v=None, name=field_name: dialog.clear_field_error(name))

        for edit in (self.lower_edit, self.upper_edit):
            edit.textEdited.connect(self._clear_threshold_errors)

    def _choose_defaults(self):
        frame = self.dialog.data
        numeric = [str(col) for col in frame.columns if pd.api.types.is_numeric_dtype(frame[col])]
        if len(numeric) >= 2:
            for box, col in ((self.value_box, numeric[0]), (self.initial_box, numeric[0]), (self.final_box, numeric[1])):
                idx = box.findData(col)
                if idx >= 0:
                    box.setCurrentIndex(idx)
        elif len(numeric) == 1:
            idx = self.value_box.findData(numeric[0])
            if idx >= 0:
                self.value_box.setCurrentIndex(idx)

    def _clear_threshold_errors(self, _text=None):
        self.dialog.clear_field_error(LOWER_THRESHOLD)
        self.dialog.clear_field_error(UPPER_THRESHOLD)

    def _sync_mode_visibility(self):
        precalc = self.mode_box.currentData() == PRECALCULATED
        self.dialog._set_field_visibility({
            VALUE: precalc,
            INITIAL: not precalc,
            FINAL: not precalc,
        })
        if self.dialog.error_field in self.dialog.hidden:
            self.dialog.clear_field_error(self.dialog.error_field)

    def _sync_group_color_state(self):
        has_group = bool(self.group_box.currentData())
        self.color_group_box.setEnabled(has_group)
        if not has_group and self.color_group_box.isChecked():
            self.color_group_box.setChecked(False)

    def canonical(self, options):
        return normalize_options(options)

    def check(self, options):
        check_options(self.dialog.data, options)

    def message(self, error):
        return translate_message(str(error), ERROR_PREFIX, convert={"field": field_label})


def attach(dialog, saved):
    """Attach the waterfall binding when ``dialog.method`` is ``Individual response waterfall``."""
    return WaterfallPlotBinding(dialog, saved) if dialog.method == METHOD else None
