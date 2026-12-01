"""Enlarged interactive single-panel scatter detail dialog for Correlation Matrix scatter matrices."""
from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from analisi.scatter_matrix import (
    build_zoom_pair_figure,
    format_coefficient,
    scatter_text,
)

from . import theme


def scatter_pair_entries(figure) -> list[tuple[int, int, str, str]]:
    """Return all canonical lower-triangle scatter pairs ``(row_idx, col_idx, y_name, x_name)``."""
    data = getattr(figure, "_trama_scatter_data", None)
    if not data:
        return []
    names = data["names"]
    return [
        (i, j, names[i], names[j])
        for i in range(1, len(names))
        for j in range(i)
    ]


class ScatterPanelDialog(QDialog):
    """Modal zoom inspection dialog for one scatter pair, reading precomputed results with zero recalculation."""

    def __init__(
        self,
        parent,
        scatter_data: dict,
        row_idx: int,
        col_idx: int,
        *,
        shortcuts_callback=None,
    ):
        super().__init__(parent)
        self.scatter_data = scatter_data
        self._pairs = [
            (i, j, scatter_data["names"][i], scatter_data["names"][j])
            for i in range(1, len(scatter_data["names"]))
            for j in range(i)
        ]
        self._current_index = next(
            (idx for idx, pair in enumerate(self._pairs) if pair[0] == row_idx and pair[1] == col_idx),
            0,
        )
        self.info_meta: dict = {}

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        nav = QHBoxLayout()
        nav.setSpacing(6)
        nav.addWidget(QLabel(f"{scatter_text('zoom_pair_label')}:"))

        self.pair_combo = QComboBox()
        self.pair_combo.setObjectName("scatterZoomPairCombo")
        self.pair_combo.setAccessibleName(scatter_text("zoom_pair_label"))
        for r_i, c_j, y_name, x_name in self._pairs:
            self.pair_combo.addItem(f"{y_name} vs {x_name}", (r_i, c_j))
        nav.addWidget(self.pair_combo, 1)

        self.prev_button = QPushButton(scatter_text("zoom_prev"))
        self.prev_button.setAutoDefault(False)
        self.prev_button.clicked.connect(lambda: self._step(-1))
        nav.addWidget(self.prev_button)

        self.next_button = QPushButton(scatter_text("zoom_next"))
        self.next_button.setAutoDefault(False)
        self.next_button.clicked.connect(lambda: self._step(1))
        nav.addWidget(self.next_button)
        layout.addLayout(nav)

        self.summary_banner = QLabel()
        self.summary_banner.setObjectName("infoBanner")
        self.summary_banner.setWordWrap(True)
        layout.addWidget(self.summary_banner)

        self.canvas = FigureCanvasQTAgg(build_zoom_pair_figure(scatter_data, *self._active_pair())[0])
        self.canvas.setMinimumSize(520, 340)
        layout.addWidget(self.canvas, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.close_button = buttons.button(QDialogButtonBox.StandardButton.Close)
        self.close_button.setText(scatter_text("zoom_close"))
        self.close_button.setDefault(True)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

        if shortcuts_callback is not None:
            QShortcut(QKeySequence("F1"), self, activated=shortcuts_callback)

        self.pair_combo.currentIndexChanged.connect(self._combo_changed)
        self._render_current()
        theme.fit_dialog(self, 740, 560)
        self.close_button.setFocus()

    def _active_pair(self) -> tuple[int, int]:
        if not self._pairs:
            return 1, 0
        pair = self._pairs[self._current_index]
        return pair[0], pair[1]

    def _step(self, delta: int):
        if not self._pairs:
            return
        self._current_index = (self._current_index + delta) % len(self._pairs)
        self._render_current()

    def _combo_changed(self, index: int):
        if 0 <= index < len(self._pairs) and index != self._current_index:
            self._current_index = index
            self._render_current()

    def _render_current(self):
        if not self._pairs:
            return
        self.pair_combo.blockSignals(True)
        self.pair_combo.setCurrentIndex(self._current_index)
        self.pair_combo.blockSignals(False)
        multiple = len(self._pairs) > 1
        self.prev_button.setEnabled(multiple)
        self.next_button.setEnabled(multiple)

        row_idx, col_idx = self._active_pair()
        fig, meta = build_zoom_pair_figure(self.scatter_data, row_idx, col_idx)
        self.info_meta = meta
        self.setWindowTitle(scatter_text("zoom_title", y=meta["y_name"], x=meta["x_name"]))

        missing = self.scatter_data["missing"]
        policy_key = "policy.listwise" if "Listwise" in missing else "policy.pairwise"
        policy_label = scatter_text(policy_key)
        metric = meta["metric"]
        n_pair = meta["n"]
        if meta["reason"] == "ok":
            line = scatter_text(
                "zoom_stats_ok",
                policy=policy_label,
                metric=metric,
                coef=format_coefficient(meta["coef"], metric).split("=", 1)[1].strip(),
                n=n_pair,
            )
        else:
            line = scatter_text(
                "zoom_stats_na",
                policy=policy_label,
                metric=metric,
                reason=scatter_text(meta["reason"]).replace("\n", " "),
                n=n_pair,
            )
        if meta["plotted"] < n_pair:
            line += "\n" + scatter_text("zoom_sampled", plotted=meta["plotted"], n=n_pair, metric=metric)
        self.summary_banner.setText(line)

        old_fig = self.canvas.figure
        self.canvas.figure = fig
        fig.set_canvas(self.canvas)
        if old_fig is not None and old_fig is not fig:
            old_fig.clear()
        self.canvas.draw()
