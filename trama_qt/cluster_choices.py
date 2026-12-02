"""Radio-button fields for clustering recipes."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QLabel, QRadioButton, QSizePolicy, QWidget

from analisi import kmeans_options as km
from .labels import choice_label
from .strings import qt

# The extra Lloyd method remains available for new analyses and existing recipes.
KMEANS_ROWS = {
    km.SCALE: ((km.UNSCALED,), (km.STANDARDIZED,), (km.CENTERED,)),
    km.DISTANCE: ((km.EUCLIDEAN, km.PEARSON), (km.MANHATTAN, km.COSINE)),
    km.ALGORITHM: ((km.HARTIGAN,), (km.FORGY_LLOYD,), (km.MACQUEEN,), (km.LLOYD,)),
}

SCALE_DETAILS = {
    km.UNSCALED: "qt.kmeans_choice_raw",
    km.STANDARDIZED: "qt.kmeans_choice_standardized",
    km.CENTERED: "qt.kmeans_choice_centered",
}


HIERARCHY_ROWS = {
    "Direction": (("Rows",), ("Columns",), ("Rows and columns",)),
    "Distance": (("euclidean", "cityblock", "correlation", "cosine"), ("chebyshev",)),
    "Linkage": (("complete", "single", "weighted", "centroid-linear"),
                ("median-linear", "average", "ward-linear"),
                ("centroid", "median", "ward")),
}


class ClusterChoices(QWidget):
    currentIndexChanged = Signal(int)

    def __init__(self, choices, selected, title, *, rows, details=None, label_prefix=None):
        super().__init__()
        self.setAccessibleName(title)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.group = QButtonGroup(self)
        self.values = []
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(2)
        shown = {value for row in rows for value in row}
        extra_rows = [(value,) for value in choices if value not in shown]
        # Keep unsupported saved values visible so validation can identify the field.
        if selected not in choices:
            extra_rows.append((selected,))
        for row, values in enumerate([*rows, *extra_rows]):
            for column, value in enumerate(values):
                caption = choice_label(str(value))
                if label_prefix and value in choices:
                    caption = qt(label_prefix + str(value))
                button = QRadioButton(caption)
                button.setObjectName("clusterChoice")
                self.group.addButton(button, len(self.values))
                self.values.append(value)
                grid.addWidget(button, row, column)
                if details and value in details:
                    description = qt(details[value])
                    note = QLabel(description)
                    note.setObjectName("muted")
                    note.setWordWrap(True)
                    button.setAccessibleDescription(description)
                    grid.addWidget(note, row, 1)
        grid.setColumnStretch(max(len(row) for row in rows), 1)
        self.group.idToggled.connect(self._selection_changed)
        self.setCurrentIndex(self.findData(selected))

    def _selection_changed(self, index, checked):
        if checked:
            self.setFocusProxy(self.group.button(index))
            self.currentIndexChanged.emit(index)

    def currentData(self):
        return self.values[self.group.checkedId()]

    def currentText(self):
        return self.group.checkedButton().text()

    def findData(self, value):
        return self.values.index(value) if value in self.values else -1

    def setCurrentIndex(self, index):
        button = self.group.button(index)
        if button is not None:
            button.setChecked(True)
