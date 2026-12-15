"""Compose or edit a layout on Qt: name, paper, columns, background and up to twelve graph panels."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from PySide6.QtGui import QColor, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QPolygonF, QShortcut
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QPushButton, QScrollArea, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from analisi.family_workflow import MAX_PREFIX
from analisi.i18n import tr, ui
from analisi.layout_arrangement import PanelArrangement
from analisi.layout_graph_link import LayoutGraphLink
from analisi.layout_geometry import AUTO_PAPER, AXIS_ALIGNMENTS, PANEL_LIMIT, PANEL_SIZES, PAPER_SIZES, WHITE
from analisi.layout_legend import (COMMON_LEGEND_MAX_COLUMNS, COMMON_LEGEND_MAX_LABEL, COMMON_LEGEND_ORIENTATIONS,
                                   COMMON_LEGEND_PLACEMENTS, appearance_differences, build_default_entries,
                                   format_differences, legend_overlay_figure, legend_space_problem,
                                   measure_common_legend, primary_appearance_color, resolve_common_legend,
                                   unresolved_reason_text)
from analisi.layout_panels import EMPTY_PANEL
from analisi.presentation import Layout
from analisi.legacy_layout_edit import edited_layout_preview
from analisi.legacy_zip_xy import ZIP_SPARSE_XY

from . import theme
from .graph_preview import GraphPreview
from .strings import qt
from .theme import fit_dialog

def _swatch_icon(appearance, dpr=1.0):
    """Paint a crisp legend symbol swatch icon for the common-legend table."""
    w, h = 24, 16
    pix = QPixmap(round(w * dpr), round(h * dpr))
    pix.setDevicePixelRatio(dpr)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    kind = appearance.get("kind", "line")
    cy = h / 2.0
    if kind == "patch":
        fc = QColor(appearance.get("facecolor", "#4c78a8"))
        ec = QColor(appearance.get("edgecolor", "#4c78a8"))
        painter.setBrush(fc if fc.isValid() else QColor("#4c78a8"))
        painter.setPen(QPen(ec if ec.isValid() else fc, 1.2))
        painter.drawRect(QRectF(4.0, 3.0, 16.0, 10.0))
    else:
        col_hex = primary_appearance_color(appearance)
        color = QColor(col_hex) if QColor(col_hex).isValid() else QColor("#000000")
        ls = appearance.get("linestyle", "-")
        marker = appearance.get("marker", "None")
        if ls in ("None", "", "none") and marker in ("None", "", "none"):
            ls = "-"
        if kind != "collection" and ls not in ("None", "", "none"):
            pen = QPen(color, 1.8)
            if ls == "--":
                pen.setStyle(Qt.PenStyle.DashLine)
            elif ls == ":":
                pen.setStyle(Qt.PenStyle.DotLine)
            elif ls == "-.":
                pen.setStyle(Qt.PenStyle.DashDotLine)
            painter.setPen(pen)
            painter.drawLine(QPointF(2.0, cy), QPointF(22.0, cy))
        if marker not in ("None", "", "none") or kind == "collection":
            mfc = QColor(appearance.get("markerfacecolor", appearance.get("facecolor", col_hex)))
            mec = QColor(appearance.get("markeredgecolor", appearance.get("edgecolor", col_hex)))
            if not mfc.isValid():
                mfc = color
            if not mec.isValid():
                mec = color
            painter.setBrush(mfc)
            painter.setPen(QPen(mec, 1.1))
            r = 4.0
            cx = 12.0
            if marker == "s":
                painter.drawRect(QRectF(cx - r, cy - r, 2 * r, 2 * r))
            elif marker == "^":
                painter.drawPolygon(QPolygonF([QPointF(cx, cy - r), QPointF(cx + r, cy + r), QPointF(cx - r, cy + r)]))
            elif marker == "v":
                painter.drawPolygon(QPolygonF([QPointF(cx - r, cy - r), QPointF(cx + r, cy - r), QPointF(cx, cy + r)]))
            elif marker == "D":
                painter.drawPolygon(QPolygonF([QPointF(cx, cy - r), QPointF(cx + r, cy), QPointF(cx, cy + r), QPointF(cx - r, cy)]))
            elif marker in ("+", "x", "*"):
                painter.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
                painter.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
            else:
                painter.drawEllipse(QPointF(cx, cy), r, r)
    painter.end()
    return QIcon(pix)


class LayoutDialog(QDialog):
    """``runs`` are the graphs that can be panels; ``result`` is the new ``Layout`` after OK."""

    def __init__(self, parent, runs, current=None, *, table_specs=(), linked_figures=None):
        super().__init__(parent)
        self.setWindowTitle(tr("layout.edit" if current else "layout.create"))
        self.runs, self.current, self.result = runs, current, None
        self.table_specs = tuple(table_specs)
        self.linked_figures = dict(linked_figures or {})
        by_reference = {run.reference: index for index, run in enumerate(runs)}
        self.order = [by_reference.get(ref) for ref in current.panels] if current else ([] if runs else [None])
        self.original_panels = list(range(len(self.order))) if current else [None] * len(self.order)
        QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        counts, self.labels = {}, []
        for run in runs:
            counts[run.name] = counts.get(run.name, 0) + 1
            self.labels.append(run.name if counts[run.name] == 1 else f"{run.name} ({counts[run.name]})")

        existing_legend = current.legend if current is not None and current.legend is not None else None
        self._legend_entries = deepcopy(existing_legend["entries"]) if existing_legend else []
        self._next_entry_seq = len(self._legend_entries) + 1
        self._last_preview_resolved = None
        self._last_preview_plan = None

        root = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        body = QWidget()
        outer = QVBoxLayout(body)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        page = QGroupBox(tr("layout.page"))
        form = QFormLayout(page)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.name = QLineEdit(current.name if current else "Figure 1")
        form.addRow(tr("layout.name"), self.name)
        self.paper = QComboBox()
        for paper in PAPER_SIZES:
            self.paper.addItem(tr(f"layout.paper.{paper}"), paper)
        self.paper.setCurrentIndex(max(0, self.paper.findData(current.paper if current else AUTO_PAPER)))
        self.paper.currentIndexChanged.connect(self._on_page_changed)
        self.columns = QComboBox()
        self.columns.addItems(["1", "2", "3", "4"])
        self.columns.setCurrentText(str(current.columns if current else 2))
        self.columns.currentIndexChanged.connect(self._on_page_changed)
        row = QHBoxLayout()
        row.addWidget(self.paper, 1)
        row.addWidget(QLabel(tr("layout.columns")))
        row.addWidget(self.columns)
        form.addRow(tr("layout.paper"), row)
        self.background = QLineEdit(current.background if current else WHITE)
        self.background.setMaximumWidth(120)
        self.swatch = QLabel()
        self.swatch.setFixedSize(22, 22)
        choose = QPushButton(tr("layout.choose"))
        choose.clicked.connect(self.choose_background)
        self.background.textChanged.connect(self._swatch)
        row = QHBoxLayout()
        row.addWidget(self.background)
        row.addWidget(self.swatch)
        row.addWidget(choose)
        row.addStretch(1)
        form.addRow(tr("layout.background"), row)
        self.panel_size = self.arrangement_choice(
            form, "panel_size", PANEL_SIZES, current.panel_size if current else "original")
        self.axis_alignment = self.arrangement_choice(
            form, "axis_alignment", AXIS_ALIGNMENTS, current.axis_alignment if current else "none")
        outer.addWidget(page)

        panels = QGridLayout()
        available = QGroupBox(tr("layout.available"))
        QVBoxLayout(available)
        self.available = QListWidget()
        self.available.setAccessibleName(available.title())
        self.available.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.available.addItems(self.labels)
        self.available.itemDoubleClicked.connect(lambda _item: self.add_selected())
        available.layout().addWidget(self.available)
        chosen = QGroupBox(tr("layout.panels"))
        QVBoxLayout(chosen)
        self.panels = QListWidget()
        self.panels.setAccessibleName(chosen.title())
        chosen.layout().addWidget(self.panels)
        commands = QVBoxLayout()
        empty = QHBoxLayout()
        self.empty_count = QSpinBox()
        self.empty_count.setRange(1, PANEL_LIMIT)
        self.empty_count.setAccessibleName(qt("qt.layout_empty_count"))
        self.empty_count.setToolTip(qt("qt.layout_empty_count"))
        empty.addWidget(self.empty_count)
        add_empty = QPushButton(qt("qt.layout_add_empty"))
        add_empty.clicked.connect(self.add_empty)
        empty.addWidget(add_empty, 1)
        commands.addLayout(empty)
        for label, handler in ((tr("layout.add"), self.add_selected), (tr("layout.remove"), self.remove_selected),
                               (tr("layout.up"), lambda: self.move_selected(-1)),
                               (tr("layout.down"), lambda: self.move_selected(1))):
            button = QPushButton(label)
            button.clicked.connect(handler)
            commands.addWidget(button)
        commands.addStretch(1)
        panels.addWidget(available, 0, 0)
        panels.addLayout(commands, 0, 1)
        panels.addWidget(chosen, 0, 2)
        outer.addLayout(panels, 1)

        self.legend_group = QGroupBox(tr("layout.legend.section"))
        legend_layout = QVBoxLayout(self.legend_group)
        self.legend_enabled = QCheckBox(tr("layout.legend.enable"))
        self.legend_enabled.setChecked(bool(existing_legend and existing_legend.get("enabled")))
        self.legend_enabled.toggled.connect(self._on_legend_toggled)
        legend_layout.addWidget(self.legend_enabled)

        self.legend_body = QWidget()
        body_layout = QVBoxLayout(self.legend_body)
        body_layout.setContentsMargins(0, 0, 0, 0)

        ctrl_row = QHBoxLayout()
        ctrl_row.addWidget(QLabel(tr("layout.legend.placement")))
        self.legend_placement = QComboBox()
        for val in COMMON_LEGEND_PLACEMENTS:
            self.legend_placement.addItem(tr(f"layout.legend.placement.{val}"), val)
        self.legend_placement.setCurrentIndex(
            max(0, self.legend_placement.findData(existing_legend["placement"] if existing_legend else "bottom"))
        )
        self.legend_placement.currentIndexChanged.connect(lambda _idx: self._refresh_legend_ui(clear_problem=True))
        ctrl_row.addWidget(self.legend_placement)

        ctrl_row.addWidget(QLabel(tr("layout.legend.orientation")))
        self.legend_orientation = QComboBox()
        for val in COMMON_LEGEND_ORIENTATIONS:
            self.legend_orientation.addItem(tr(f"layout.legend.orientation.{val}"), val)
        self.legend_orientation.setCurrentIndex(
            max(0, self.legend_orientation.findData(existing_legend["orientation"] if existing_legend else "horizontal"))
        )
        self.legend_orientation.currentIndexChanged.connect(lambda _idx: self._refresh_legend_ui(clear_problem=True))
        ctrl_row.addWidget(self.legend_orientation)

        ctrl_row.addWidget(QLabel(tr("layout.legend.columns")))
        self.legend_columns = QSpinBox()
        self.legend_columns.setRange(1, COMMON_LEGEND_MAX_COLUMNS)
        self.legend_columns.setValue(existing_legend["columns"] if existing_legend else 2)
        self.legend_columns.valueChanged.connect(lambda _val: self._refresh_legend_ui(clear_problem=True))
        ctrl_row.addWidget(self.legend_columns)
        ctrl_row.addStretch(1)
        body_layout.addLayout(ctrl_row)

        entries_area = QHBoxLayout()
        self.legend_entries_table = QTableWidget(0, 3)
        self.legend_entries_table.setAccessibleName(tr("layout.legend.entries"))
        self.legend_entries_table.setHorizontalHeaderLabels([
            tr("layout.legend.col.label"),
            tr("layout.legend.col.sources"),
            tr("layout.legend.col.status"),
        ])
        self.legend_entries_table.verticalHeader().setVisible(False)
        self.legend_entries_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.legend_entries_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.legend_entries_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.legend_entries_table.setMinimumHeight(110)
        self.legend_entries_table.setMaximumHeight(165)
        self.legend_entries_table.setIconSize(QSize(24, 16))
        hdr = self.legend_entries_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.legend_entries_table.itemDoubleClicked.connect(lambda _item: self.rename_selected_legend_entry())
        entries_area.addWidget(self.legend_entries_table, 1)

        btn_col = QVBoxLayout()
        self.legend_up_btn = QPushButton(tr("layout.legend.up"))
        self.legend_up_btn.clicked.connect(lambda: self.move_selected_legend_entry(-1))
        self.legend_down_btn = QPushButton(tr("layout.legend.down"))
        self.legend_down_btn.clicked.connect(lambda: self.move_selected_legend_entry(1))
        self.legend_rename_btn = QPushButton(tr("layout.legend.rename"))
        self.legend_rename_btn.clicked.connect(lambda: self.rename_selected_legend_entry())
        self.legend_remove_btn = QPushButton(tr("layout.legend.remove"))
        self.legend_remove_btn.clicked.connect(self.remove_selected_legend_entries)
        self.legend_merge_btn = QPushButton(tr("layout.legend.merge"))
        self.legend_merge_btn.clicked.connect(self.merge_selected_legend_entries)
        self.legend_split_btn = QPushButton(tr("layout.legend.split"))
        self.legend_split_btn.clicked.connect(self.split_selected_legend_entry)
        self.legend_reset_btn = QPushButton(tr("layout.legend.reset"))
        self.legend_reset_btn.clicked.connect(self.reset_legend_entries)
        for btn in (self.legend_up_btn, self.legend_down_btn, self.legend_rename_btn,
                    self.legend_remove_btn, self.legend_merge_btn, self.legend_split_btn, self.legend_reset_btn):
            btn_col.addWidget(btn)
        btn_col.addStretch(1)
        entries_area.addLayout(btn_col)
        body_layout.addLayout(entries_area)

        self.legend_status_banner = QLabel()
        self.legend_status_banner.setObjectName("infoBanner")
        self.legend_status_banner.setWordWrap(True)
        self.legend_status_banner.setVisible(False)
        body_layout.addWidget(self.legend_status_banner)

        preview_row = QHBoxLayout()
        preview_lbl = QLabel(tr("layout.legend.preview"))
        preview_row.addWidget(preview_lbl)
        self.legend_preview = QLabel()
        self.legend_preview.setAccessibleName(tr("layout.legend.preview"))
        self.legend_preview.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.legend_preview.setMinimumHeight(44)
        preview_row.addWidget(self.legend_preview, 1)
        body_layout.addLayout(preview_row)

        legend_layout.addWidget(self.legend_body)
        outer.addWidget(self.legend_group)

        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.setVisible(False)
        root.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("language.ok"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setAutoDefault(True)
        ok.setDefault(True)
        self._swatch()
        self.fill_panels()
        self._on_legend_toggled(self.legend_enabled.isChecked(), initial=True)
        fit_dialog(self, 820, 680)

    def arrangement_choice(self, form, key, values, current):
        label = tr(f"layout.{key}")
        choice = QComboBox()
        choice.setAccessibleName(label)
        choice.setToolTip(tr(f"layout.{key}.tip"))
        choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        choice.setMinimumContentsLength(12)
        for value in values:
            choice.addItem(tr(f"layout.{key}.{value}"), value)
        choice.setCurrentIndex(choice.findData(current))
        form.addRow(label, choice)
        return choice

    def _swatch(self, *_):
        color = QColor(self.background.text().strip())
        self.swatch.setStyleSheet(f"background: {color.name() if color.isValid() else WHITE};"
                                  " border: 1px solid #8a9aa6; border-radius: 3px;")
        if hasattr(self, "legend_body"):
            self._refresh_legend_ui()

    def _on_page_changed(self, *_):
        if hasattr(self, "legend_body"):
            self._refresh_legend_ui(clear_problem=True)

    def _current_panel_refs_and_figures(self):
        links = dict(self.current.graph_links) if self.current else {}
        refs, figures = [], []
        for idx, run_idx in enumerate(self.order):
            origin = self.original_panels[idx]
            if run_idx is not None:
                run = self.runs[run_idx]
                refs.append(run.reference)
                fig = run.result.figure if run.result is not None and run.result.figure is not None else EMPTY_PANEL
                figures.append(fig)
            elif origin is not None and origin in links:
                link_uid = links[origin]
                refs.append(link_uid)
                view = self.linked_figures.get(link_uid)
                figures.append(view.figure if view is not None and view.figure is not None else EMPTY_PANEL)
            else:
                refs.append(None)
                figures.append(EMPTY_PANEL)
        return tuple(refs), tuple(figures)

    def _build_legend_spec(self):
        if not self.legend_enabled.isChecked():
            return None
        return {
            "enabled": True,
            "placement": self.legend_placement.currentData(),
            "orientation": self.legend_orientation.currentData(),
            "columns": int(self.legend_columns.value()),
            "entries": deepcopy(self._legend_entries),
        }

    def _next_id(self):
        used = {entry["id"] for entry in self._legend_entries}
        while f"e{self._next_entry_seq}" in used:
            self._next_entry_seq += 1
        token = f"e{self._next_entry_seq}"
        self._next_entry_seq += 1
        return token

    def _on_legend_toggled(self, checked, *, initial=False):
        self.legend_body.setVisible(bool(checked))
        if checked and not self._legend_entries and not initial:
            refs, figures = self._current_panel_refs_and_figures()
            self._legend_entries = build_default_entries(refs, figures)
        self._refresh_legend_ui(clear_problem=not initial)

    def _selected_legend_rows(self):
        return sorted({index.row() for index in self.legend_entries_table.selectedIndexes()})

    def _member_label(self, member, panel_slot, run_titles):
        if panel_slot is not None:
            letter = chr(ord("A") + panel_slot)
            src = member.source_label or member.key
            return f"{letter} · {src}"
        panel = member.panel
        if isinstance(panel, tuple) and len(panel) == 2:
            name = run_titles.get(panel, panel[0])
            return f"[{name}] · {member.source_label or member.key}"
        return member.source_label or member.key

    def _refresh_legend_ui(self, *, selection=None, clear_problem=False):
        if not hasattr(self, "legend_entries_table"):
            return
        if clear_problem:
            self.show_problem("")
        if not self.legend_enabled.isChecked():
            self.legend_status_banner.setVisible(False)
            self._last_preview_resolved = None
            self._last_preview_plan = None
            return

        refs, figures = self._current_panel_refs_and_figures()
        run_titles = {run.reference: self.labels[idx] for idx, run in enumerate(self.runs)}
        spec = self._build_legend_spec()
        resolved = resolve_common_legend(spec, refs, figures)
        plan = measure_common_legend(resolved)
        self._last_preview_resolved = resolved
        self._last_preview_plan = plan

        by_id = {item.entry_id: item for item in resolved.items}
        broken_by_id = {item.entry_id: item for item in resolved.unresolvable}

        if selection is None:
            selection = self._selected_legend_rows()
        blocker = QSignalBlocker(self.legend_entries_table)
        self.legend_entries_table.setRowCount(len(self._legend_entries))
        dpr = max(1.0, float(self.devicePixelRatioF()))
        banner_notes = []
        for row, entry in enumerate(self._legend_entries):
            eid = entry["id"]
            if eid in by_id:
                item = by_id[eid]
                appearance = item.appearance
                sources_text = ", ".join(
                    self._member_label(m, m.slot, run_titles) for m in (*item.members, *item.unresolved)
                )
                if item.conflicts:
                    diff_text = format_differences(item.conflicts)
                    status_text = tr("layout.legend.conflict", diffs=diff_text)
                    banner_notes.append(f"{entry['label']}: {status_text}")
                elif item.unresolved:
                    status_text = tr("layout.legend.status_partial", count=len(item.unresolved))
                    banner_notes.append(f"{entry['label']}: {status_text}")
                else:
                    status_text = tr("layout.legend.status_ok")
            else:
                broken = broken_by_id.get(eid)
                first_member = entry["members"][0] if entry["members"] else {}
                appearance = first_member.get("appearance") or {"kind": "line", "color": "#888888"}
                if broken is not None:
                    sources_text = ", ".join(self._member_label(m, m.slot, run_titles) for m in broken.members)
                    status_text = unresolved_reason_text(broken.reason)
                else:
                    sources_text = ", ".join(str(m.get("source_label") or m.get("key", "")) for m in entry["members"])
                    status_text = tr("layout.legend.status_missing_panel")
                banner_notes.append(f"{entry['label']}: {status_text}")

            label_item = QTableWidgetItem(_swatch_icon(appearance, dpr), entry["label"])
            label_item.setData(Qt.ItemDataRole.UserRole, eid)
            sources_item = QTableWidgetItem(sources_text)
            status_item = QTableWidgetItem(status_text)
            self.legend_entries_table.setItem(row, 0, label_item)
            self.legend_entries_table.setItem(row, 1, sources_item)
            self.legend_entries_table.setItem(row, 2, status_item)
        del blocker
        if selection and self._legend_entries:
            for r in selection:
                if 0 <= r < len(self._legend_entries):
                    self.legend_entries_table.selectRow(r)
                    break

        if banner_notes:
            self.legend_status_banner.setText("; ".join(banner_notes[:3]))
            self.legend_status_banner.setVisible(True)
        else:
            self.legend_status_banner.setVisible(False)

        self._render_legend_preview(resolved, plan)

        cols = int(self.columns.currentText()) if hasattr(self, "columns") else 2
        paper = self.paper.currentData() if hasattr(self, "paper") else AUTO_PAPER
        problem = legend_space_problem(cols, max(1, len(refs)), paper, resolved, tables=self.table_specs)
        if problem:
            self.show_problem(problem)
        elif clear_problem:
            self.show_problem("")

    def _render_legend_preview(self, resolved, plan):
        if not resolved.enabled or not resolved.items or plan.width_in <= 0 or plan.height_in <= 0:
            self.legend_preview.clear()
            return
        bg_text = self.background.text().strip()
        bg = bg_text if QColor(bg_text).isValid() else WHITE
        pad_in = 0.08
        fig_w = max(1.0, plan.width_in + 2 * pad_in)
        fig_h = max(0.38, plan.height_in + 2 * pad_in)
        fig = legend_overlay_figure((fig_w, fig_h), resolved, plan, background=bg)
        fig.patch.set_facecolor(bg)
        fig.patch.set_alpha(1.0)
        dpr = max(1.0, float(self.devicePixelRatioF()))
        fig.set_dpi(96.0 * dpr)
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        buf = bytes(canvas.buffer_rgba())
        w_px, h_px = canvas.get_width_height()
        img = QImage(buf, w_px, h_px, 4 * w_px, QImage.Format.Format_RGBA8888).copy()
        img.setDevicePixelRatio(dpr)
        pix = QPixmap.fromImage(img)
        max_w = max(240, self.legend_preview.width() or 480)
        if pix.width() / dpr > max_w:
            pix = pix.scaledToWidth(round(max_w * dpr), Qt.TransformationMode.SmoothTransformation)
            pix.setDevicePixelRatio(dpr)
        self.legend_preview.setPixmap(pix)

    def move_selected_legend_entry(self, step):
        rows = self._selected_legend_rows()
        if len(rows) != 1:
            return
        idx = rows[0]
        target = idx + step
        if 0 <= idx < len(self._legend_entries) and 0 <= target < len(self._legend_entries):
            self._legend_entries[idx], self._legend_entries[target] = (
                self._legend_entries[target], self._legend_entries[idx]
            )
            self._refresh_legend_ui(selection=[target], clear_problem=True)

    def rename_selected_legend_entry(self, new_label=None):
        rows = self._selected_legend_rows()
        if not rows:
            return
        idx = rows[0]
        entry = self._legend_entries[idx]
        if new_label is None:
            text, ok = QInputDialog.getText(
                self, tr("layout.legend.rename"), tr("layout.legend.rename_prompt"), text=entry["label"]
            )
            if not ok:
                return
        else:
            text = new_label
        cleaned = str(text).strip()
        if not cleaned or len(cleaned) > COMMON_LEGEND_MAX_LABEL or "\n" in cleaned:
            self.show_problem(tr("layout.legend.rename_prompt"))
            return
        entry["label"] = cleaned
        self._refresh_legend_ui(selection=[idx], clear_problem=True)

    def remove_selected_legend_entries(self):
        rows = set(self._selected_legend_rows())
        if not rows:
            return
        self._legend_entries = [entry for i, entry in enumerate(self._legend_entries) if i not in rows]
        self._refresh_legend_ui(clear_problem=True)

    def _entry_appearance(self, entry, resolved):
        if resolved is not None:
            for item in resolved.items:
                if item.entry_id == entry["id"]:
                    return item.appearance
        if entry["members"] and "appearance" in entry["members"][0]:
            return entry["members"][0]["appearance"]
        return None

    def merge_selected_legend_entries(self):
        rows = self._selected_legend_rows()
        if len(rows) < 2:
            self.show_problem(tr("layout.legend.merge_select"))
            return
        refs, figures = self._current_panel_refs_and_figures()
        resolved = resolve_common_legend(self._build_legend_spec(), refs, figures)
        by_id = {item.entry_id: item for item in resolved.items}
        selected = [self._legend_entries[r] for r in rows]
        appearances = []
        for entry in selected:
            item = by_id.get(entry["id"])
            if item is not None:
                appearances.extend(m.appearance for m in item.members)
            else:
                app = self._entry_appearance(entry, resolved)
                if app is not None:
                    appearances.append(app)
        if not appearances:
            return
        base = appearances[0]
        diffs = []
        for other in appearances[1:]:
            for diff in appearance_differences(base, other):
                if diff not in diffs:
                    diffs.append(diff)
        if diffs:
            self.show_problem(tr("layout.legend.merge_diff", diffs=format_differences(diffs)))
            return
        merged_members = []
        seen_members = set()
        for entry in selected:
            for m in entry["members"]:
                token = (tuple(m["panel"]) if isinstance(m["panel"], list) else m["panel"],
                         m.get("occurrence", 0), m["key"])
                if token not in seen_members:
                    seen_members.add(token)
                    merged_members.append(deepcopy(m))
        labels = [e["label"].strip() for e in selected if e["label"].strip()]
        if labels and all(lbl == labels[0] for lbl in labels):
            merged_label = labels[0]
        else:
            merged_label = " / ".join(dict.fromkeys(labels))[:COMMON_LEGEND_MAX_LABEL] or selected[0]["label"]
        merged_entry = {
            "id": selected[0]["id"],
            "label": merged_label,
            "members": merged_members,
        }
        row_set = set(rows)
        first = rows[0]
        rebuilt = []
        for idx, entry in enumerate(self._legend_entries):
            if idx == first:
                rebuilt.append(merged_entry)
            elif idx not in row_set:
                rebuilt.append(entry)
        self._legend_entries = rebuilt
        self._refresh_legend_ui(selection=[first], clear_problem=True)

    def split_selected_legend_entry(self):
        rows = self._selected_legend_rows()
        if len(rows) != 1:
            return
        idx = rows[0]
        entry = self._legend_entries[idx]
        if len(entry["members"]) <= 1:
            return
        split_entries = []
        for member in entry["members"]:
            split_entries.append({
                "id": self._next_id(),
                "label": member.get("source_label") or entry["label"],
                "members": [deepcopy(member)],
            })
        self._legend_entries = [
            *self._legend_entries[:idx],
            *split_entries,
            *self._legend_entries[idx + 1:],
        ]
        self._refresh_legend_ui(selection=[idx], clear_problem=True)

    def reset_legend_entries(self):
        refs, figures = self._current_panel_refs_and_figures()
        self._legend_entries = build_default_entries(refs, figures)
        self._refresh_legend_ui(clear_problem=True)

    def choose_background(self):
        color = QColorDialog.getColor(QColor(self.background.text().strip() or WHITE), self)
        if color.isValid():
            self.background.setText(color.name())

    def show_problem(self, text):
        self.problem.setText(text)
        self.problem.setVisible(bool(text))

    def fill_panels(self, selection=None):
        self.panels.clear()
        for i, graph in enumerate(self.order):
            original = self.original_panels[i]
            if graph is not None:
                label = self.labels[graph]
            elif original is not None and (link := self.current.graph_link(original)) is not None:
                label = qt("qt.layout_linked_graph", file=Path(link.path).name)
            elif original is not None and self.current.arrangement.picture(original) is not None:
                label = qt("qt.layout_picture")
            else:
                label = qt("qt.layout_empty_slot")
            self.panels.addItem(f"{chr(ord('A') + i)} · {label}")
        if selection is not None and self.order:
            self.panels.setCurrentRow(min(selection, len(self.order) - 1))
        self.show_problem("")
        self._refresh_legend_ui()

    def add_selected(self):
        chosen = sorted(self.available.row(item) for item in self.available.selectedItems())
        if len(self.order) + len(chosen) > PANEL_LIMIT:
            self.show_problem(tr("layout.panel_limit"))
            return
        if chosen:
            self.order.extend(chosen)
            self.original_panels.extend([None] * len(chosen))
            self.fill_panels(len(self.order) - 1)

    def add_empty(self):
        count = self.empty_count.value()
        if len(self.order) + count > PANEL_LIMIT:
            self.show_problem(tr("layout.panel_limit"))
            return
        self.order.extend([None] * count)
        self.original_panels.extend([None] * count)
        self.fill_panels(len(self.order) - 1)

    def remove_selected(self):
        index = self.panels.currentRow()
        if 0 <= index < len(self.order):
            del self.order[index]
            del self.original_panels[index]
            self.fill_panels(index)

    def move_selected(self, step):
        index = self.panels.currentRow()
        target = index + step
        if 0 <= index < len(self.order) and 0 <= target < len(self.order):
            self.order[index], self.order[target] = self.order[target], self.order[index]
            origins = self.original_panels
            origins[index], origins[target] = origins[target], origins[index]
            self.fill_panels(target)

    def accept(self):
        if not self.order:
            self.show_problem(qt("qt.layout_needs_slot"))
            self.empty_count.setFocus()
            return
        arrangement = self.current.arrangement.remap(self.original_panels) if self.current else PanelArrangement()
        links = dict(self.current.graph_links) if self.current else {}
        legend = self._build_legend_spec()
        if legend is not None:
            if not legend["entries"]:
                self.show_problem(tr("layout.legend.empty_entries"))
                self.legend_entries_table.setFocus()
                return
            refs, figures = self._current_panel_refs_and_figures()
            resolved = resolve_common_legend(legend, refs, figures)
            problem = legend_space_problem(
                int(self.columns.currentText()), max(1, len(refs)), self.paper.currentData(),
                resolved, tables=self.table_specs,
            )
            if problem:
                self.show_problem(problem)
                self.legend_columns.setFocus()
                return
        try:
            self.result = Layout(self.name.text().strip(), int(self.columns.currentText()),
                                 [self.runs[i].reference if i is not None else None for i in self.order],
                                 self.paper.currentData(), self.background.text().strip(), self.panel_size.currentData(),
                                 self.axis_alignment.currentData(), self.current.tables if self.current else [],
                                 arrangement, tuple((index, links[origin]) for index, origin in enumerate(
                                     self.original_panels) if origin in links),
                                 legend=legend)
        except ValueError as error:
            self.show_problem(str(error))
            return
        super().accept()


class LayoutGraphDialog(QDialog):
    """Choose a graph for an empty or occupied panel on the active layout."""

    EDIT_GEOMETRY = 2
    GO_ORIGIN = 3
    CURRENT_PICTURE = "current-picture"
    CURRENT_IMPORTED = "current-imported"

    def __init__(self, parent, layout, runs, panel=None, *, imported_slots=None, occupied_layout=None):
        super().__init__(parent)
        self.runs = {run.reference: run for run in runs}
        self.local_runs = self.runs
        self.source_project = self.source_figure = None
        self.pending = None
        self.poll = QTimer(self, interval=40)
        self.poll.timeout.connect(self._receive_source)
        self.finished.connect(self._discard_source_request)
        self.imported = imported_slots is not None
        self.occupied_layout = occupied_layout
        self.picture = layout.arrangement.picture(panel) if layout is not None else None
        self.current_link = layout.graph_link(panel) if layout is not None else None
        self.clear_background = layout is not None and panel in layout.arrangement.clear_backgrounds
        self.source_path = None
        self.current = (self.CURRENT_PICTURE if self.picture else
                        layout.panels[panel] if layout is not None and panel is not None else None)
        if self.occupied_layout is not None:
            self.current = self.CURRENT_IMPORTED
        self.setWindowTitle(qt("qt.layout_replace_graph" if self.current else "qt.layout_place_graph").rstrip("…"))
        QShortcut(QKeySequence("F1"), self, self.show_shortcuts)
        body = theme.scroll_body(self)
        self.form = form = QFormLayout()
        body.addLayout(form, 1)
        key = "qt.imported_layout_fit_hint" if self.imported else "qt.layout_drag_hint"
        if hasattr(parent, "layout_hint"):
            hint = parent.layout_hint(key, self)
        else:
            hint = QLabel(qt(key))
            hint.setObjectName("contextHint")
            hint.setWordWrap(True)
        form.addRow(hint)
        self.panels = QComboBox()
        self.panels.setAccessibleName(qt("qt.layout_panel"))
        if self.imported:
            for index in (panel,) if panel is not None else imported_slots:
                self.panels.addItem(str(index + 1), index)
        else:
            for index in (panel,) if panel is not None else layout.empty_panels:
                if index not in layout.arrangement.locked:
                    self.panels.addItem(chr(ord("A") + index), index)
        form.addRow(qt("qt.layout_panel"), self.panels)
        self.panels.setEnabled(panel is None)
        self.sources = QComboBox()
        self.sources.setAccessibleName(qt("qt.layout_source"))
        self.sources.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.sources.setMinimumContentsLength(18)
        self.sources.addItem(qt("qt.layout_current_source"))
        if self.current_link is not None:
            self.sources.addItem(Path(self.current_link.path).name, self.current_link)
            self.sources.setItemData(1, self.current_link.path, Qt.ItemDataRole.ToolTipRole)
            self.sources.setCurrentIndex(1)
        for session, (caption, tip) in zip(parent.sessions, parent.sessions.labels(), strict=True):
            if session is not parent.sessions.active:
                self.sources.addItem(caption, session)
                self.sources.setItemData(self.sources.count() - 1, tip, Qt.ItemDataRole.ToolTipRole)
        browse = QPushButton(qt("qt.layout_source_browse"))
        browse.setAutoDefault(False)
        browse.clicked.connect(self._browse)
        source_row = QHBoxLayout()
        source_row.addWidget(self.sources, 1)
        source_row.addWidget(browse)
        form.addRow(qt("qt.layout_source"), source_row)
        if self.imported:
            form.setRowVisible(source_row, False)
        self.graphs = QComboBox()
        self.graphs.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.graphs.setMinimumContentsLength(24)
        self.graphs.setAccessibleName(qt("qt.layout_graph"))
        self.origin_button = QPushButton(qt("qt.layout_go_origin_short"))
        self.origin_button.setAccessibleName(qt("qt.layout_go_origin"))
        self.origin_button.setAutoDefault(False)
        self.origin_button.clicked.connect(self._go_origin)
        self.origin = None
        graph_row = QHBoxLayout()
        graph_row.addWidget(self.graphs, 1)
        graph_row.addWidget(self.origin_button)
        form.addRow(qt("qt.layout_graph"), graph_row)
        self.embed = QCheckBox(qt("qt.layout_picture_create"))
        self.embed.setToolTip(qt("qt.layout_picture_tip"))
        form.addRow(self.embed)
        self.method = QComboBox()
        self.method.setAccessibleName(qt("qt.layout_transfer_method"))
        self.method.addItem(qt("qt.layout_transfer_picture"), "picture")
        self.method.addItem(qt("qt.layout_transfer_editable"), "family")
        form.addRow(qt("qt.layout_transfer_method"), self.method)
        self.prefix = QLineEdit()
        self.prefix.setMaxLength(MAX_PREFIX)
        self.prefix.setAccessibleName(qt("qt.layout_transfer_prefix"))
        self.prefix.setToolTip(qt("qt.layout_transfer_prefix_tip"))
        form.addRow(qt("qt.layout_transfer_prefix"), self.prefix)
        self.mode_note = QLabel()
        self.mode_note.setObjectName("layoutGraphMode")
        self.mode_note.setWordWrap(True)
        form.addRow(self.mode_note)
        self.preview = GraphPreview(145)
        self.preview.setObjectName("layoutGraphPreview")
        self.preview.setAccessibleName(qt("qt.layout_graph_preview"))
        form.addRow(self.preview)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel.setText(tr("setup.cancel"))
        cancel.setAutoDefault(False)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.geometry_button = None
        if layout is not None and self.current is not None and len(layout.arrangement.objects((panel,))[0]) == 1:
            self.geometry_button = buttons.addButton(qt("qt.layout_position"), QDialogButtonBox.ButtonRole.ActionRole)
            self.geometry_button.setAutoDefault(False)
            self.geometry_button.clicked.connect(lambda: self.done(self.EDIT_GEOMETRY))
        self.ok_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.layout().addWidget(buttons)
        self.sources.currentIndexChanged.connect(self._change_source)
        if self.occupied_layout is not None:
            self.panels.currentIndexChanged.connect(self._change_source)
        self.method.currentIndexChanged.connect(self._show_transfer_options)
        self.embed.toggled.connect(self._update_mode_note)
        self.graphs.currentIndexChanged.connect(self.update_preview)
        fit_dialog(self, 740, 550)
        self._change_source()
        self.graphs.setFocus()

    def _browse(self):
        from .project import PROJECT_SUFFIXES

        extensions = " ".join(f"*{suffix}" for suffix in sorted(PROJECT_SUFFIXES))
        name, _ = QFileDialog.getOpenFileName(self, qt("qt.layout_source_files"), "",
                                             f'{qt("qt.layout_source_files")} ({extensions})')
        if not name:
            return
        sessions = self.parentWidget().sessions
        session = sessions.find(name)
        if session is sessions.active:
            self.sources.setCurrentIndex(0)
        elif session is not None:
            self.sources.setCurrentIndex(next(i for i in range(self.sources.count())
                                              if self.sources.itemData(i) is session))
        else:
            path = Path(name)
            index = next((i for i in range(self.sources.count()) if self.sources.itemData(i) == path), -1)
            if index < 0:
                self.sources.addItem(path.name, path)
                index = self.sources.count() - 1
                self.sources.setItemData(index, str(path), Qt.ItemDataRole.ToolTipRole)
            self.sources.setCurrentIndex(index)

    def _show_transfer_options(self, *_):
        source = self.sources.currentData()
        external = source is not None and not isinstance(source, LayoutGraphLink)
        self.form.setRowVisible(self.embed, source is None)
        self.form.setRowVisible(self.method, external)
        self.form.setRowVisible(self.prefix, external and self.method.currentData() == "family")
        self._update_mode_note()

    def _current_imported_panel(self):
        from analisi.legacy_zip_layout import ZIP_LAYOUT

        return self.occupied_layout.options[ZIP_LAYOUT]["panels"][self.panels.currentData()]

    def _current_imported_graph(self):
        return self.parentWidget().project.layout_panel_graphs(self.occupied_layout).get(
            str(self.panels.currentData() + 1))

    def _update_mode_note(self, *_):
        graph = self.graphs.currentData()
        source = self.sources.currentData()
        product = self.method.currentData() if source is not None else "picture" if self.embed.isChecked() else "live"
        if graph == self.CURRENT_PICTURE:
            product = "live" if self.current_link is not None else "picture"
        elif graph == self.CURRENT_IMPORTED:
            product = "picture" if "picture" in self._current_imported_panel() else "live"
        self.mode_note.setVisible(graph is not None)
        if graph is None:
            return
        self.mode_note.setText(qt(f"qt.layout_mode_{product}"))
        if self.mode_note.property("mode") != product:
            self.mode_note.setProperty("mode", product)
            self.mode_note.style().unpolish(self.mode_note)
            self.mode_note.style().polish(self.mode_note)

    def _fill_graphs(self, runs, *, local=False, linked=False):
        self.runs = runs
        with QSignalBlocker(self.graphs):
            self.graphs.clear()
            if (local or linked) and self.current is not None:
                self.graphs.addItem(qt("qt.layout_no_assigned_graph"), None)
                if linked:
                    link = self.current_link
                    label = link.label or f"{link.title} · {ui(link.method)}"
                    self.graphs.addItem(label, self.CURRENT_PICTURE)
                elif self.picture is not None and self.current_link is None:
                    label = qt("qt.layout_picture")
                    self.graphs.addItem(label, self.CURRENT_PICTURE)
                elif self.occupied_layout is not None:
                    self.graphs.addItem(qt("qt.imported_layout_current_panel", name=self._current_imported_panel()["title"]),
                                        self.CURRENT_IMPORTED)
            for run in runs.values():
                self.graphs.addItem(theme.classic_icon("graph", "kind_graph"),
                                    f"{run.name} · {run.title} ({run.slot + 1})", run.reference)
            if (local or linked) and self.current is not None:
                match = next((i for i in range(self.graphs.count()) if self.graphs.itemData(i) == self.current), 0)
                self.graphs.setCurrentIndex(match)
        self.graphs.setEnabled(bool(self.graphs.count()))
        self.origin_button.setEnabled(False)
        self._update_mode_note()

    def _change_source(self, *_):
        from .layout_transfer import read_source

        self._discard_source_request()
        self.source_project = self.source_figure = None
        source = self.sources.currentData()
        linked = isinstance(source, LayoutGraphLink)
        self.source_path = source if isinstance(source, Path) else (
            source.project.path or source.project.origin if source is not None and not linked else None)
        live = self.method.findData("live")
        if self.source_path is not None and live < 0:
            self.method.addItem(qt("qt.layout_transfer_live"), "live")
        elif self.source_path is None and live >= 0:
            self.method.removeItem(live)
        self._show_transfer_options()
        if self.geometry_button is not None:
            self.geometry_button.setEnabled(False)
        if source is None:
            self._fill_graphs(self.local_runs, local=True)
            self.update_preview()
            return
        if linked:
            self._fill_graphs({}, linked=True)
            self.update_preview()
            return
        self._fill_graphs({})
        try:
            snapshot = None if isinstance(source, Path) else source.project.snapshot()
        except Exception as error:
            self._show_source_error(error)
            return
        self._request_source(lambda _: read_source(source, snapshot), self._source_loaded)

    def _request_source(self, job, ready):
        from .project import CalculationControl

        self._discard_source_request()
        control = CalculationControl()
        self.pending = (self.parentWidget().worker.submit(job, control), control, ready)
        self.ok_button.setEnabled(False)
        self.origin_button.setEnabled(False)
        self.preview.setToolTip("")
        self.preview.setText(qt("qt.layout_source_loading"))
        self.poll.start()

    def _discard_source_request(self, *_):
        if self.pending is not None:
            future, control, _ = self.pending
            control.cancel.set()
            future.cancel()
            self.pending = None
        self.poll.stop()

    def _receive_source(self):
        future, _, ready = self.pending
        if not future.done():
            return
        self.pending = None
        self.poll.stop()
        try:
            ready(future.result())
        except Exception as error:
            self._show_source_error(error)

    def _show_source_error(self, error):
        self.ok_button.setEnabled(False)
        self.preview.setToolTip(str(error))
        self.preview.setText(qt("qt.layout_source_error", error=str(error)[:160]))

    def _source_loaded(self, outcome):
        self.source_project, runs = outcome
        self._fill_graphs({run.reference: run for run in runs})
        self.update_preview()

    def _external_preview(self, figure):
        self.preview.set_figure(figure)
        self.source_figure = figure
        self.ok_button.setEnabled(True)
        self.origin_button.setEnabled(self.graphs.currentData() != self.CURRENT_IMPORTED
                                      or self._current_imported_graph() is not None)

    def _go_origin(self):
        if not self.origin_button.isEnabled():
            return
        graph = self.graphs.currentData()
        selected = self.sources.currentData()
        if graph == self.CURRENT_PICTURE:
            self.origin = (self.current_link, None)
        elif graph == self.CURRENT_IMPORTED:
            source = self._current_imported_graph()
            if source is None:
                return
            self.origin = (source.reference, self.parentWidget().sessions.active)
        elif isinstance(selected, Path):
            from .layout_transfer import make_graph_link

            try:
                self.origin = (make_graph_link(self.source_project, selected, graph), None)
            except ValueError as error:
                self.preview.setText(qt("qt.layout_go_origin_failed", error=error))
                return
        else:
            self.origin = (graph, selected or self.parentWidget().sessions.active)
        self.done(self.GO_ORIGIN)

    def show_shortcuts(self):
        self.parentWidget().show_shortcuts()
        self.ok_button.setDefault(True)

    def update_preview(self, *_):
        if self.imported:
            self._discard_source_request()
            self.source_figure = None
        self.preview.clear()
        self.preview.setToolTip("")
        graph = self.graphs.currentData()
        if self.occupied_layout is not None:
            self.form.setRowVisible(self.embed, graph not in (None, self.CURRENT_IMPORTED))
        self._update_mode_note()
        self.graphs.setToolTip(self.graphs.currentText())
        external = self.source_project is not None
        if self.geometry_button is not None:
            self.geometry_button.setEnabled(self.source_project is None and graph == self.current)
        run = self.runs.get(graph)
        self.ok_button.setEnabled(not external and bool(self.graphs.count()))
        self.origin_button.setEnabled(not external and (run is not None
                                      or (graph == self.CURRENT_PICTURE and self.current_link is not None)))
        if graph == self.CURRENT_IMPORTED:
            from analisi.legacy_zip_layout import ZIP_LAYOUT, positioned_panel_figure

            project = self.parentWidget().project
            source = self.occupied_layout
            try:
                frame, data = project.input_frame(source), project.layout_panel_data(source)
                layout, index = source.options[ZIP_LAYOUT], self.panels.currentData()
                self._request_source(lambda _: positioned_panel_figure(frame, layout, index, data),
                                     self._external_preview)
            except (ValueError, KeyError, TypeError) as error:
                self._show_source_error(error)
            return
        if external:
            from .layout_transfer import prepare_preview

            self.source_figure = None
            if run is None:
                self.preview.setText(qt("qt.layout_source_empty"))
            else:
                source = self.source_project
                self._request_source(lambda control: prepare_preview(source, run, control), self._external_preview)
            return
        if self.imported and run is not None:
            from .project import compute

            picture_only = ZIP_SPARSE_XY not in run.options
            if not picture_only and self.embed.toolTip() == qt("qt.imported_layout_picture_only"):
                self.embed.setChecked(False)
            if picture_only:
                self.embed.setChecked(True)
            self.embed.setEnabled(not picture_only)
            self.embed.setToolTip(qt("qt.imported_layout_picture_only" if picture_only else "qt.layout_picture_tip"))
            if run.result is None:
                project = self.parentWidget().project
                frame = project.input_frame(run)
                xy_sources = project.xy_sources_snapshot(run)
                self._request_source(
                    lambda control, xy_sources=xy_sources: compute(run, frame, control, xy_sources=xy_sources).figure,
                    self._external_preview,
                )
                return
        else:
            self.embed.setEnabled(run is not None and run.result is not None and run.result.figure is not None
                                  and not run.calculation_error)
        if self.graphs.count() == 0:
            self.preview.setText(qt("qt.layout_no_graph"))
            return
        if graph is None and self.current is not None:
            self.preview.setText(qt("qt.layout_clear_preview"))
            return
        try:
            if graph == self.CURRENT_PICTURE:
                from analisi.layout_picture import picture_figure
                view = self.parentWidget().project.linked_graph_views.get(self.current_link)
                figure = (view.figure if view and view.figure is not None
                          else picture_figure(self.picture, transparent=self.clear_background))
            elif run is not None and run.result is not None:
                figure = run.result.figure
            else:
                figure = None
            if figure is not None:
                self.preview.set_figure(figure)
                if self.imported:
                    self.source_figure = figure
        except (ValueError, RuntimeError):
            self.preview.setText(qt("qt.layout_graph_no_preview"))


class ImportedPanelDialog(QDialog):
    """Edit one panel's rectangle in its original layout units."""

    def __init__(self, parent, preview, panels, edits):
        super().__init__(parent)
        self.setWindowTitle(ui("Edit imported layout panel"))
        self.preview, self.panels, self.edits = preview, panels, edits
        self.result = None
        form = QFormLayout(self)
        self.selector = QComboBox()
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(22)
        for panel in panels:
            self.selector.addItem(f'{panel["id"]} · {panel.get("title") or ui("Panel")}')
        form.addRow(ui("Panel"), self.selector)
        self.fields = []
        for label in ("Left", "Top", "Width", "Height"):
            entry = QLineEdit()
            entry.setMaxLength(12)
            entry.setAccessibleName(ui(label))
            form.addRow(ui(label), entry)
            self.fields.append(entry)
        self.restore = QPushButton(ui("Restore original position"))
        self.restore.clicked.connect(lambda: self.load_bounds(original=True))
        form.addRow(self.restore)
        note = QLabel(ui("Coordinates use the original layout units.\nApply one panel at a time."))
        note.setWordWrap(True)
        form.addRow(note)
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.hide()
        form.addRow(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(ui("Apply"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.selector.currentIndexChanged.connect(lambda _: self.load_bounds())
        self.load_bounds()
        fit_dialog(self, 460, 320)

    def load_bounds(self, *, original=False):
        panel = self.panels[self.selector.currentIndex()]
        left, top, right, bottom = panel["bounds"] if original else self.edits.get(panel["id"], panel["bounds"])
        for entry, value in zip(self.fields, (left, top, right - left, bottom - top), strict=True):
            entry.setText(str(value))
        self.problem.clear()
        self.problem.hide()

    def accept(self):
        values = []
        for entry in self.fields:
            try:
                values.append(int(entry.text()))
            except ValueError:
                self.problem.setText(ui("Enter whole numbers for the position and size."))
                self.problem.show()
                entry.setFocus()
                return
        left, top, width, height = values
        panel = self.panels[self.selector.currentIndex()]
        edits = dict(self.edits)
        bounds = [left, top, left + width, top + height]
        if bounds == panel["bounds"]:
            edits.pop(panel["id"], None)
        else:
            edits[panel["id"]] = bounds
        try:
            edited_layout_preview(self.preview, self.panels, edits)
        except ValueError as error:
            self.problem.setText(ui(str(error)))
            self.problem.show()
            return
        self.result = edits
        super().accept()
