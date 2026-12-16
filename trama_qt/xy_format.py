"""X and Y controls on the first page of Format data table."""
import pandas as pd
from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QDateEdit, QGridLayout, QLabel, QLineEdit, QSpinBox, QWidget

from analisi.data import MAX_COLUMNS, MAX_CELLS
from analisi.i18n import active_language
from analisi.xy_axis import AXIS, SECONDS, unit
from .strings import qt
from .xy_structure import SUMMARIES, YLayout, change_axis, field_label, replicates, y_structure


class XYOptions(QWidget):
    changed = Signal()

    def __init__(self, dataset, x_block, x_error):
        super().__init__()
        self.dataset = dataset
        self.x = x_block[0]
        self.initial = dataset.raw.attrs.get(AXIS, {"mode": "manual"})
        self.layout_grid = grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        self.mode = self.combo(("manual", "series", "elapsed", "dates"))
        self.mode.setCurrentIndex(self.mode.findData(self.initial["mode"]))
        self.field(0, 0, "X", self.mode)
        grid.addWidget(x_error, 0, 2, 1, 2)
        self.start = QLineEdit(self.initial.get("start", "0"))
        self.step = QLineEdit(self.initial.get("step", "1"))
        for edit in (self.start, self.step):
            edit.setMaxLength(128)
            edit.textChanged.connect(self.changed)
        self.field(1, 0, qt("qt.xy_start"), self.start)
        self.field(1, 2, qt("qt.xy_step"), self.step)
        self.units = self.combo(tuple(SECONDS))
        self.units.insertItem(0, "", "auto")
        self.units.setCurrentIndex(self.units.findData(self.initial.get("unit", "auto")))
        self.field(2, 0, qt("qt.xy_units"), self.units)
        self.origin = self.combo(("first", "fixed"))
        self.origin.setCurrentIndex(int(bool(self.initial.get("origin"))))
        self.field(3, 0, qt("qt.xy_origin"), self.origin)
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd/MM/yyyy" if active_language() == "it" else "yyyy-MM-dd")
        self.date.setDate(QDate.fromString(self.initial["origin"], "yyyy-MM-dd")
                          if self.initial.get("origin") else QDate.currentDate())
        self.date.setAccessibleName(qt("qt.xy_fixed"))
        grid.addWidget(self.date, 3, 2, 1, 2)
        self.confirm = QCheckBox()
        self.hint = QLabel()
        self.hint.setObjectName("infoBanner")
        self.hint.setWordWrap(True)
        grid.addWidget(self.confirm, 4, 0, 1, 4)
        grid.addWidget(self.hint, 5, 0, 1, 4)

        structure = y_structure(dataset)
        self.original_y = structure[0] if structure else None
        self.count = None
        if structure:
            self.y = self.combo(("single", "replicates", "summary"))
            self.y.setCurrentIndex(self.y.findData(self.original_y.family))
            self.field(6, 0, "Y", self.y)
            self.count = QSpinBox()
            groups = len(structure[1])
            fixed = len(dataset.columns) - groups * len(self.original_y.fields)
            limit = (min(MAX_COLUMNS, MAX_CELLS // max(1, len(dataset.raw))) - fixed) // groups
            self.count.setRange(2, max(2, min(limit, 256)))
            if self.original_y.family == "replicates":
                self.count.setValue(len(self.original_y.fields))
            self.field(6, 2, qt("qt.replicate_count"), self.count)
            self.summary = QComboBox()
            for fields in SUMMARIES:
                caption = (qt("qt.xy_center_errors") if "Plus" in fields else
                           qt("qt.xy_center_limits") if "Upper" in fields else ", ".join(map(field_label, fields)))
                self.summary.addItem(caption)
            if self.original_y.family == "summary":
                self.summary.setCurrentIndex(SUMMARIES.index(self.original_y.fields))
            self.summary.setAccessibleName(qt("qt.xy_fields"))
            grid.addWidget(self.summary, 6, 2, 1, 2)
            self.note = QLabel(qt("qt.xy_y_note"))
            self.note.setWordWrap(True)
            grid.addWidget(self.note, 8, 0, 1, 4)
            self.y.currentIndexChanged.connect(self.update_controls)
            self.summary.currentIndexChanged.connect(self.changed)
        self.mode.currentIndexChanged.connect(self.update_controls)
        self.mode.currentIndexChanged.connect(lambda: self.confirm.setChecked(False))
        self.origin.currentIndexChanged.connect(self.update_controls)
        self.date.dateChanged.connect(self.changed)
        self.units.currentIndexChanged.connect(self.changed)
        self.update_controls()

    @staticmethod
    def combo(keys):
        combo = QComboBox()
        for key in keys:
            combo.addItem(qt("qt.xy_" + key), key)
        return combo

    def field(self, row, column, label, widget):
        caption = QLabel(label)
        caption.setBuddy(widget)
        widget.setAccessibleName(label)
        self.layout_grid.addWidget(caption, row, column)
        self.layout_grid.addWidget(widget, row, column + 1)

    def visible(self, row, start, end, show):
        for col in range(start, end):
            self.layout_grid.itemAtPosition(row, col).widget().setVisible(show)

    def update_controls(self):
        mode = self.mode.currentData()
        self.visible(1, 0, 4, mode == "series")
        self.visible(2, 0, 2, mode in ("dates", "elapsed"))
        self.visible(3, 0, 3, mode == "dates")
        self.date.setEnabled(bool(self.origin.currentIndex()))
        default = unit({"mode": mode, "unit": "auto"})
        self.units.setItemText(0, qt("qt.xy_auto", unit=qt("qt.xy_" + default)))
        values = self.dataset.raw[self.x]
        replace = ((mode == "series" and self.initial["mode"] != "series") or
                   (mode in ("dates", "elapsed") and pd.api.types.is_numeric_dtype(values)))
        self.confirm.setText(qt("qt.xy_overwrite" if mode == "series" else "qt.xy_clear"))
        self.confirm.setVisible(replace and bool(values.notna().any()))
        self.hint.setText(qt("qt.xy_" + mode + "_hint"))
        self.hint.setVisible(mode != "manual" or self.initial["mode"] in ("dates", "elapsed"))
        if self.original_y:
            family = self.y.currentData()
            self.visible(6, 2, 4, family == "replicates")
            self.summary.setVisible(family == "summary")
            self.note.setVisible(family != self.original_y.family or family != "single")
        self.changed.emit()

    def y_layout(self):
        if not self.original_y:
            return None
        if self.y.currentData() == "replicates":
            return replicates(self.count.value())
        if self.y.currentData() == "summary":
            return YLayout("summary", SUMMARIES[self.summary.currentIndex()])
        return YLayout("single", ("",))

    def axis(self):
        mode = self.mode.currentData()
        if mode == "series":
            return dict(mode=mode, start=self.start.text().strip(), step=self.step.text().strip())
        if mode == "dates":
            origin = self.date.date().toString("yyyy-MM-dd") if self.origin.currentIndex() else ""
            return dict(mode=mode, unit=self.units.currentData(), origin=origin)
        if mode == "elapsed":
            return dict(mode=mode, unit=self.units.currentData())
        return dict(mode=mode)

    def preview(self, rows):
        from analisi.xy_axis import coordinates
        axis = self.axis()
        frame = self.dataset.raw.iloc[:rows][[self.x]].copy()
        if axis != self.initial:
            change_axis(frame, self.x, axis, True)
        if axis["mode"] in ("dates", "elapsed"):
            return coordinates(frame[self.x], axis), qt("qt.xy_" + unit(axis))
        return frame[self.x], ""
