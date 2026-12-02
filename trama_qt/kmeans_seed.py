"""Seed selection for reproducible clustering recipes."""
from secrets import randbelow

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QRadioButton, QVBoxLayout, QWidget

from analisi import kmeans_options as km
from analisi.field_error import FieldError
from .strings import qt


class SeedEditor(QWidget):
    def __init__(self, saved, *, editing):
        super().__init__()
        mode = saved.get(km.SEED_MODE, km.FIXED_SEED if editing else km.AUTO_SEED)
        seed = saved.get("Seed", 42)
        self.automatic_value = seed if editing and mode == km.AUTO_SEED else None
        self.allow_saved_zero = seed == 0 and (editing or mode == km.FIXED_SEED)
        self.automatic = QRadioButton(qt("qt.kmeans_auto_seed"))
        self.fixed = QRadioButton(qt("qt.kmeans_match_seed"))
        self.number = QLineEdit()
        self.number.setAccessibleName(qt("qt.kmeans_seed_value"))
        row = QHBoxLayout()
        row.addWidget(self.fixed)
        row.addWidget(self.number, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.automatic)
        layout.addLayout(row)
        self.fixed.setChecked(True)
        self.number.setText(str(seed) if editing or mode == km.FIXED_SEED else "")
        self.automatic.toggled.connect(self._select_mode)
        self.automatic.setChecked(mode == km.AUTO_SEED)
        self.setFocusProxy(self.automatic if self.automatic.isChecked() else self.number)

    def _select_mode(self, automatic):
        if automatic:
            if self.automatic_value is None:
                self.automatic_value = 1 + randbelow(2**31 - 1)
            self.automatic.setText(qt("qt.kmeans_auto_seed_used", seed=self.automatic_value))
            if not self.number.text():
                self.number.setText(str(self.automatic_value))
        self.number.setEnabled(not automatic)
        self.setFocusProxy(self.automatic if automatic else self.number)

    def values(self):
        if self.automatic.isChecked():
            return {km.SEED_MODE: km.AUTO_SEED, "Seed": self.automatic_value}
        try:
            seed = int(self.number.text().strip())
        except ValueError:
            seed = -1
        if seed < 0 or (seed == 0 and not self.allow_saved_zero):
            raise FieldError("Seed", qt("qt.kmeans_seed_error"))
        return {km.SEED_MODE: km.FIXED_SEED, "Seed": seed}
