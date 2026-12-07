"""Modeless Formula Dependencies inspector panel for Classica Qt."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QItemSelectionModel, QSignalBlocker, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from analisi.formula_dependencies import (
    ColumnDependencies,
    DraftPreview,
    SheetDependencyIndex,
    filter_dependencies,
    format_dependencies_tsv,
    format_dependency_path,
)
from analisi.grid_headings import column_label
from analisi.i18n import active_language, ui

from . import theme
from .strings import qt

_BADGE_TOKENS = {
    "formula": ("sigma", "toolbar_blue", "toolbar_softblue", "qt.formula_deps_badge_formula"),
    "source": ("table", "toolbar_mint", "toolbar_softmint", "qt.formula_deps_badge_source"),
    "missing": ("triangle-alert", "error", "error_bg", "qt.formula_deps_badge_missing"),
    "draft": ("history", "warning", "warning_bg", "qt.formula_deps_badge_draft"),
}


class FormulaDependenciesDialog(QDialog):
    """Bidirectional formula dependency inspector with navigation, cycle diagnosis, and draft preview."""

    def __init__(self, window):
        super().__init__(window)
        self.host = window
        self.setObjectName("formulaDependenciesPanel")
        self.setModal(False)
        self._index = SheetDependencyIndex()
        self._sheet_identity: tuple[str, str] | None = None
        self._initial_column: str | None = None
        self._initial_cell: tuple[int, int] | None = None
        self._current_column: str | None = None
        self._current_inspection: ColumnDependencies | None = None
        self._current_draft: DraftPreview | None = None
        self._nav_trees: tuple[QTreeWidget, ...] = ()
        self._build_ui()
        self._apply_theme()
        self._retranslate()
        theme.SIGNALS.changed.connect(self._on_theme_changed)
        QShortcut(QKeySequence("F1"), self, activated=window.show_shortcuts)
        theme.fit_dialog(self, 780, 620)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        # Header: sheet + current column + accessible badge + edit button.
        header = QHBoxLayout()
        header.setSpacing(8)
        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        self.sheet_label = QLabel()
        self.sheet_label.setObjectName("muted")
        self.sheet_label.setTextFormat(Qt.TextFormat.PlainText)
        col_row = QHBoxLayout()
        col_row.setSpacing(6)
        self.column_label = QLabel()
        font = self.column_label.font()
        font.setBold(True)
        self.column_label.setFont(font)
        self.column_label.setTextFormat(Qt.TextFormat.PlainText)
        self.column_badge = QLabel()
        self.column_badge.setObjectName("formulaDepBadge")
        self.column_badge.setTextFormat(Qt.TextFormat.PlainText)
        col_row.addWidget(self.column_label)
        col_row.addWidget(self.column_badge)
        col_row.addStretch(1)
        info_col.addWidget(self.sheet_label)
        info_col.addLayout(col_row)
        header.addLayout(info_col, 1)

        self.edit_formula_button = QPushButton()
        self.edit_formula_button.setAutoDefault(False)
        self.edit_formula_button.clicked.connect(self._edit_current_formula)
        header.addWidget(self.edit_formula_button)
        root.addLayout(header)

        # Visible, selectable formula display (or source note).
        formula_row = QVBoxLayout()
        formula_row.setSpacing(3)
        self.formula_title = QLabel()
        self.formula_title.setObjectName("muted")
        self.formula_box = QPlainTextEdit()
        self.formula_box.setReadOnly(True)
        self.formula_box.setTabChangesFocus(True)
        self.formula_box.setMinimumHeight(34)
        self.formula_box.setMaximumHeight(48)
        self.formula_title.setBuddy(self.formula_box)
        formula_row.addWidget(self.formula_title)
        formula_row.addWidget(self.formula_box)
        root.addLayout(formula_row)

        # Search + visual legend (theme color + icon + text).
        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._render_lists)
        tools.addWidget(self.search, 1)

        self.legend = QWidget()
        legend_layout = QHBoxLayout(self.legend)
        legend_layout.setContentsMargins(0, 0, 0, 0)
        legend_layout.setSpacing(4)
        self.legend_label = QLabel()
        self.legend_label.setObjectName("muted")
        legend_layout.addWidget(self.legend_label)
        self._legend_pills: dict[str, tuple[QFrame, QLabel, QLabel]] = {}
        for kind in ("formula", "source", "missing", "draft"):
            pill = QFrame()
            pill.setObjectName("formulaLegendPill")
            pill_layout = QHBoxLayout(pill)
            pill_layout.setContentsMargins(5, 2, 6, 2)
            pill_layout.setSpacing(4)
            icon_lbl = QLabel()
            text_lbl = QLabel()
            text_lbl.setTextFormat(Qt.TextFormat.PlainText)
            pill_layout.addWidget(icon_lbl)
            pill_layout.addWidget(text_lbl)
            legend_layout.addWidget(pill)
            self._legend_pills[kind] = (pill, icon_lbl, text_lbl)
        tools.addWidget(self.legend)
        root.addLayout(tools)

        # Empty sheet / no active sheet notice.
        self.empty_sheet_banner = QLabel()
        self.empty_sheet_banner.setObjectName("infoBanner")
        self.empty_sheet_banner.setWordWrap(True)
        self.empty_sheet_banner.setTextFormat(Qt.TextFormat.PlainText)
        self.empty_sheet_banner.hide()
        root.addWidget(self.empty_sheet_banner)

        # Stored unresolved / cycle diagnostic banner.
        self.diagnostic_banner = QLabel()
        self.diagnostic_banner.setObjectName("errorBanner")
        self.diagnostic_banner.setWordWrap(True)
        self.diagnostic_banner.setTextFormat(Qt.TextFormat.PlainText)
        self.diagnostic_banner.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.diagnostic_banner.hide()
        root.addWidget(self.diagnostic_banner)

        # Bidirectional lists: Uses / Used by.
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)

        self.uses_section, self.uses_header, self.uses_empty, self.uses_tree = self._make_section("uses")
        self.used_by_section, self.used_by_header, self.used_by_empty, self.used_by_tree = self._make_section("used_by")
        self.splitter.addWidget(self.uses_section)
        self.splitter.addWidget(self.used_by_section)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        root.addWidget(self.splitter, 1)

        # Optional editor draft preview, visually separated from confirmed dependencies.
        self.draft_container = QWidget()
        draft_outer = QVBoxLayout(self.draft_container)
        draft_outer.setContentsMargins(0, 2, 0, 0)
        draft_outer.setSpacing(4)
        self.draft_checkbox = QCheckBox()
        self.draft_checkbox.setChecked(True)
        self.draft_checkbox.toggled.connect(self._update_draft_visibility)
        draft_outer.addWidget(self.draft_checkbox)

        self.draft_box = QFrame()
        self.draft_box.setObjectName("formulaDraftBox")
        draft_layout = QVBoxLayout(self.draft_box)
        draft_layout.setContentsMargins(8, 6, 8, 6)
        draft_layout.setSpacing(4)
        self.draft_heading = QLabel()
        draft_font = self.draft_heading.font()
        draft_font.setBold(True)
        self.draft_heading.setFont(draft_font)
        self.draft_heading.setTextFormat(Qt.TextFormat.PlainText)
        self.draft_status = QLabel()
        self.draft_status.setWordWrap(True)
        self.draft_status.setTextFormat(Qt.TextFormat.PlainText)
        self.draft_status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.draft_tree = self._configure_tree(QTreeWidget())
        self.draft_tree.setMaximumHeight(78)
        self.draft_tree.itemDoubleClicked.connect(lambda item, _col: self._activate_item(item))
        self._nav_trees = (self.uses_tree, self.used_by_tree, self.draft_tree)
        for tree in self._nav_trees:
            tree.installEventFilter(self)
        draft_layout.addWidget(self.draft_heading)
        draft_layout.addWidget(self.draft_status)
        draft_layout.addWidget(self.draft_tree)
        draft_outer.addWidget(self.draft_box)
        self.draft_container.hide()
        root.addWidget(self.draft_container)

        # Bottom action bar.
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.back_button = QPushButton()
        self.back_button.setAutoDefault(False)
        self.back_button.clicked.connect(self.go_back_to_initial)
        self.copy_button = QPushButton()
        self.copy_button.setAutoDefault(False)
        self.copy_button.clicked.connect(self.copy_list)
        self.close_button = QPushButton()
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.close)
        buttons.addWidget(self.back_button)
        buttons.addWidget(self.copy_button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        root.addLayout(buttons)

    def _configure_tree(self, tree: QTreeWidget) -> QTreeWidget:
        tree.setColumnCount(4)
        tree.setRootIsDecorated(False)
        tree.setIndentation(0)
        tree.setUniformRowHeights(True)
        tree.setAlternatingRowColors(False)
        tree.setAllColumnsShowFocus(True)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = tree.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        tree.setColumnWidth(2, 180)
        return tree

    def _make_section(self, key: str):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        header = QLabel()
        font = header.font()
        font.setBold(True)
        header.setFont(font)
        header.setTextFormat(Qt.TextFormat.PlainText)
        empty = QLabel()
        empty.setObjectName("muted")
        empty.setWordWrap(True)
        empty.setTextFormat(Qt.TextFormat.PlainText)
        empty.hide()
        tree = self._configure_tree(QTreeWidget())
        tree.setObjectName(f"formulaDepsTree_{key}")
        tree.itemDoubleClicked.connect(lambda item, _col: self._activate_item(item))
        layout.addWidget(header)
        layout.addWidget(empty)
        layout.addWidget(tree, 1)
        return container, header, empty, tree

    def _on_theme_changed(self):
        self._apply_theme()
        self._render()

    def _apply_theme(self):
        t = theme.T
        self.setStyleSheet(
            f"QFrame#formulaDraftBox {{ background: {t['panel2']}; border: 1px dashed {t['hint_edge']}; "
            f"border-left: 3px solid {t['hint_edge']}; border-radius: 0px; }}"
        )
        for kind, (pill, icon_lbl, text_lbl) in self._legend_pills.items():
            icon_name, fg_tok, bg_tok, text_key = _BADGE_TOKENS[kind]
            pill.setStyleSheet(
                f"QFrame#formulaLegendPill {{ background: {t[bg_tok]}; border: 1px solid {t[fg_tok]}; border-radius: 0px; }}"
            )
            icon_lbl.setPixmap(theme.icon(icon_name, fg_tok).pixmap(12, 12))
            text_lbl.setStyleSheet(f"color: {t[fg_tok]};")
            text_lbl.setText(qt(text_key))
            pill.setAccessibleName(qt(text_key))

    def _retranslate(self):
        self.setWindowTitle(qt("qt.formula_deps_title"))
        self.formula_title.setText(qt("qt.formula_deps_formula_label"))
        self.search.setPlaceholderText(qt("qt.formula_deps_search"))
        self.search.setAccessibleName(qt("qt.formula_deps_search_name"))
        self.legend_label.setText(qt("qt.formula_deps_legend"))
        for kind, (_pill, _icon_lbl, text_lbl) in self._legend_pills.items():
            text_lbl.setText(qt(_BADGE_TOKENS[kind][3]))
        headers = [
            qt("qt.formula_deps_col_level"),
            qt("qt.formula_deps_col_kind"),
            qt("qt.formula_deps_col_column"),
            qt("qt.formula_deps_col_path"),
        ]
        for tree in (self.uses_tree, self.used_by_tree, self.draft_tree):
            tree.setHeaderLabels(headers)
        self.uses_tree.setAccessibleName(qt("qt.formula_deps_uses"))
        self.used_by_tree.setAccessibleName(qt("qt.formula_deps_used_by"))
        self.draft_checkbox.setText(qt("qt.formula_deps_draft_toggle"))
        self.back_button.setText(qt("qt.formula_deps_back"))
        self.edit_formula_button.setText(qt("qt.formula_deps_edit"))
        self.copy_button.setText(qt("qt.formula_deps_copy"))
        self.close_button.setText(ui("Close"))

    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.Type.KeyPress
            and watched in self._nav_trees
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        ):
            item = watched.currentItem()
            if item is not None:
                self._activate_item(item)
                return True
        return super().eventFilter(watched, event)

    def hideEvent(self, event):
        # Release cached inspection state so closed projects are never retained.
        self._current_inspection = None
        self._current_draft = None
        super().hideEvent(event)

    def _active_dataset(self):
        if self.host.gallery is not None or not self.host.selected or self.host.selected[0] != "data":
            return None, None
        title = self.host.selected[1]
        dataset = self.host.project.tables.get(title)
        if dataset is None:
            return None, None
        return title, dataset

    def present(self, *, column: int | None = None, column_name: str | None = None):
        """Open or focus the inspector on the active worksheet column."""
        self._retranslate()
        self._apply_theme()
        title, dataset = self._active_dataset()
        if dataset is not None:
            identity = (self.host.project.recovery_key, title)
            columns = dataset.columns
            chosen = None
            row_hint = 0
            if self.host.sheet is not None and self.host.sheet.currentIndex().isValid():
                cur = self.host.sheet.currentIndex()
                row_hint = cur.row()
                if column is None and column_name is None and 0 <= cur.column() < len(columns):
                    chosen = columns[cur.column()]
            if column_name is not None and column_name in columns:
                chosen = column_name
            elif column is not None and 0 <= column < len(columns):
                chosen = columns[column]
            if chosen is None and columns:
                chosen = columns[0]
            self._sheet_identity = identity
            self._initial_column = chosen
            self._initial_cell = (row_hint, columns.index(chosen)) if chosen in columns else None
            self._current_column = chosen
        else:
            self._sheet_identity = None
            self._initial_column = None
            self._initial_cell = None
            self._current_column = None
        self.sync_from_window(force_refresh_draft=True)
        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus()

    def sync_from_window(self, *, force_refresh_draft: bool = False):
        """Follow the active worksheet, project, and schema changes without retaining closed projects."""
        self._retranslate()
        title, dataset = self._active_dataset()
        if dataset is None:
            self._sheet_identity = None
            self._initial_column = None
            self._initial_cell = None
            self._current_column = None
            self._current_inspection = None
            self._current_draft = None
            self._render()
            return

        identity = (self.host.project.recovery_key, title)
        columns = dataset.columns
        if self._sheet_identity != identity:
            self._sheet_identity = identity
            chosen = None
            row_hint = 0
            if self.host.sheet is not None and self.host.sheet.currentIndex().isValid():
                cur = self.host.sheet.currentIndex()
                row_hint = cur.row()
                if 0 <= cur.column() < len(columns):
                    chosen = columns[cur.column()]
            if chosen is None and columns:
                chosen = columns[0]
            self._initial_column = chosen
            self._initial_cell = (row_hint, columns.index(chosen)) if chosen in columns else None
            self._current_column = chosen
        elif self._current_column not in columns:
            # Column may have been renamed or deleted; follow active selection or first column.
            chosen = None
            if self.host.sheet is not None and self.host.sheet.currentIndex().isValid():
                col = self.host.sheet.currentIndex().column()
                if 0 <= col < len(columns):
                    chosen = columns[col]
            if chosen is None and columns:
                chosen = columns[0]
            self._current_column = chosen

        if self._current_column is None:
            self._current_inspection = None
        else:
            self._current_inspection = self._index.inspect(dataset, self._current_column)
        self._compute_draft(dataset)
        self._render()

    def refresh_draft(self):
        """Update only the draft preview while typing in FormulaEditor."""
        if not self.isVisible():
            return
        _title, dataset = self._active_dataset()
        if dataset is None:
            self._current_draft = None
        else:
            self._compute_draft(dataset)
        self._render_draft()

    def _compute_draft(self, dataset):
        editor = getattr(self.host, "formula_editor", None)
        if editor is None or getattr(editor, "dataset", None) is not dataset:
            self._current_draft = None
            return
        target = editor.target_name()
        if not target:
            self._current_draft = None
            return
        expr = editor.expression.toPlainText()
        graph = self._index.get(dataset)
        self._current_draft = graph.inspect_draft(
            target,
            expr,
            worksheet_columns=editor._worksheet_columns(),
        )

    def _update_draft_visibility(self):
        has_draft = self._current_draft is not None
        self.draft_container.setVisible(has_draft)
        self.draft_box.setVisible(has_draft and self.draft_checkbox.isChecked())

    def _render(self):
        title, dataset = self._active_dataset()
        inspection = self._current_inspection
        if dataset is None or inspection is None:
            self.sheet_label.setText("")
            self.column_label.setText("")
            self.column_badge.hide()
            self.formula_box.setPlainText("")
            self.edit_formula_button.setEnabled(False)
            self.back_button.setEnabled(False)
            self.copy_button.setEnabled(False)
            self.empty_sheet_banner.setText(qt("qt.formula_deps_no_sheet"))
            self.empty_sheet_banner.show()
            self.diagnostic_banner.hide()
            self.uses_tree.clear()
            self.used_by_tree.clear()
            self.uses_empty.hide()
            self.used_by_empty.hide()
            self.uses_header.setText(qt("qt.formula_deps_uses"))
            self.used_by_header.setText(qt("qt.formula_deps_used_by"))
            self._update_draft_visibility()
            return

        self.sheet_label.setText(qt("qt.formula_deps_sheet", name=title))
        if inspection.letter:
            self.column_label.setText(qt("qt.formula_deps_column", letter=inspection.letter, name=inspection.column))
        else:
            self.column_label.setText(qt("qt.formula_deps_column_plain", name=inspection.column))

        self._style_header_badge(inspection.kind)
        if inspection.formula is not None:
            self.formula_box.setPlainText(inspection.formula)
        elif inspection.kind == "missing":
            self.formula_box.setPlainText(qt("qt.formula_deps_missing_note"))
        else:
            self.formula_box.setPlainText(qt("qt.formula_deps_source_note"))

        locked = bool(self.host.selected and self.host.project.sheet_locked(self.host.selected))
        can_edit = (
            self.host.job is None
            and not locked
            and inspection.column_index is not None
            and dataset.can_enter_formula(inspection.column_index)
        )
        self.edit_formula_button.setEnabled(can_edit)
        self.back_button.setEnabled(
            bool(self._initial_column) and self._current_column != self._initial_column
        )
        self.copy_button.setEnabled(bool(inspection.uses or inspection.used_by))

        if not inspection.has_formulas:
            self.empty_sheet_banner.setText(qt("qt.formula_deps_empty_sheet"))
            self.empty_sheet_banner.show()
        else:
            self.empty_sheet_banner.hide()

        self._render_diagnostics(inspection)
        self._render_lists()
        self._render_draft()

    def _style_header_badge(self, kind: str):
        t = theme.T
        _icon_name, fg_tok, bg_tok, text_key = _BADGE_TOKENS.get(kind, _BADGE_TOKENS["source"])
        label = qt(text_key)
        self.column_badge.setText(label)
        self.column_badge.setAccessibleName(label)
        self.column_badge.setStyleSheet(
            f"QLabel#formulaDepBadge {{ background: {t[bg_tok]}; color: {t[fg_tok]}; "
            f"border: 1px solid {t[fg_tok]}; border-radius: 0px; padding: 1px 6px; font-weight: 600; }}"
        )
        self.column_badge.show()

    def _render_diagnostics(self, inspection: ColumnDependencies):
        messages = []
        for source, err in inspection.syntax_errors:
            messages.append(qt("qt.formula_deps_diag_syntax", source=source, error=err))
        for item in inspection.unresolved:
            messages.append(
                qt(
                    "qt.formula_deps_diag_unresolved",
                    missing=item.missing_column,
                    source=item.source_formula,
                    path=format_dependency_path(item.path),
                )
            )
        for cycle in inspection.cycles:
            messages.append(
                qt(
                    "qt.formula_deps_diag_cycle",
                    path=format_dependency_path(cycle.path),
                    members=", ".join(cycle.members),
                )
            )
        if messages:
            self.diagnostic_banner.setText("\n".join(messages))
            self.diagnostic_banner.show()
        else:
            self.diagnostic_banner.hide()

    def _populate_tree(self, tree: QTreeWidget, entries, header_label: QLabel, empty_label: QLabel, empty_text: str, total_entries):
        t = theme.T
        tree.clear()
        total = len(total_entries)
        direct_count = sum(1 for entry in total_entries if entry.distance == 1)
        indirect_count = total - direct_count
        base_title = qt("qt.formula_deps_uses" if tree is self.uses_tree else "qt.formula_deps_used_by")
        header_label.setText(
            qt(
                "qt.formula_deps_section_count",
                title=base_title,
                total=total,
                direct=direct_count,
                indirect=indirect_count,
            )
        )
        if not entries:
            msg = qt("qt.formula_deps_empty_filter") if self.search.text().strip() and total > 0 else empty_text
            empty_label.setText(msg)
            empty_label.show()
            tree.hide()
            return
        empty_label.hide()
        tree.show()
        for entry in entries:
            level_text = (
                qt("qt.formula_deps_direct")
                if entry.distance == 1
                else qt("qt.formula_deps_indirect", distance=entry.distance)
            )
            icon_name, fg_tok, bg_tok, badge_key = _BADGE_TOKENS[entry.kind]
            badge_text = qt(badge_key)
            path_text = format_dependency_path(entry.path)
            item = QTreeWidgetItem([level_text, badge_text, entry.column, path_text])
            item.setData(0, Qt.ItemDataRole.UserRole, (entry.column, entry.kind, entry.path))
            item.setIcon(1, theme.icon(icon_name, fg_tok))
            item.setForeground(1, theme.color(fg_tok))
            item.setBackground(1, theme.color(bg_tok))
            item.setData(1, Qt.ItemDataRole.AccessibleTextRole, badge_text)
            item.setData(2, Qt.ItemDataRole.AccessibleTextRole, f"{entry.column} ({badge_text})")
            col_tip = f"{entry.letter} · {entry.column}" if entry.letter else entry.column
            item.setToolTip(2, col_tip)
            item.setToolTip(3, path_text)
            tree.addTopLevelItem(item)
        if tree.topLevelItemCount() > 0:
            tree.setCurrentItem(tree.topLevelItem(0))

    def _render_lists(self):
        inspection = self._current_inspection
        if inspection is None:
            return
        uses, used_by = filter_dependencies(inspection, self.search.text())
        self._populate_tree(
            self.uses_tree,
            uses,
            self.uses_header,
            self.uses_empty,
            qt("qt.formula_deps_empty_uses"),
            inspection.uses,
        )
        self._populate_tree(
            self.used_by_tree,
            used_by,
            self.used_by_header,
            self.used_by_empty,
            qt("qt.formula_deps_empty_used_by"),
            inspection.used_by,
        )
        if not uses and used_by:
            self.splitter.setSizes([56, 420])
        elif uses and not used_by:
            self.splitter.setSizes([420, 56])
        else:
            self.splitter.setSizes([220, 220])

    def _render_draft(self):
        draft = self._current_draft
        self._update_draft_visibility()
        if draft is None:
            self.draft_tree.clear()
            return
        t = theme.T
        self.draft_heading.setText(qt("qt.formula_deps_draft_heading", name=draft.target))
        self.draft_tree.clear()
        for entry in draft.uses:
            level_text = (
                qt("qt.formula_deps_direct")
                if entry.distance == 1
                else qt("qt.formula_deps_indirect", distance=entry.distance)
            )
            icon_name, fg_tok, bg_tok, badge_key = _BADGE_TOKENS[entry.kind]
            badge_text = qt(badge_key)
            path_text = format_dependency_path(entry.path)
            item = QTreeWidgetItem([level_text, badge_text, entry.column, path_text])
            item.setData(0, Qt.ItemDataRole.UserRole, (entry.column, entry.kind, entry.path))
            item.setIcon(1, theme.icon(icon_name, fg_tok))
            item.setForeground(1, theme.color(fg_tok))
            item.setBackground(1, theme.color(bg_tok))
            self.draft_tree.addTopLevelItem(item)

        self.draft_tree.setVisible(bool(draft.uses))
        notes = []
        has_error = False
        if draft.syntax_error:
            has_error = True
            notes.append(qt("qt.formula_deps_draft_syntax", error=draft.syntax_error))
        if draft.missing:
            has_error = True
            notes.append(qt("qt.formula_deps_draft_missing", names=", ".join(draft.missing)))
        for item in draft.indirect_missing:
            has_error = True
            notes.append(
                qt(
                    "qt.formula_deps_diag_unresolved",
                    missing=item.missing_column,
                    source=item.source_formula,
                    path=format_dependency_path(item.path),
                )
            )
        for cycle in draft.cycles:
            has_error = True
            notes.append(
                qt(
                    "qt.formula_deps_draft_cycle",
                    path=format_dependency_path(cycle.path),
                    target=draft.target,
                )
            )
        if not draft.expression.strip():
            notes.append(qt("qt.formula_deps_draft_empty"))
        elif not notes:
            notes.append(qt("qt.formula_deps_draft_clean"))

        if has_error:
            self.draft_status.setStyleSheet(
                f"background: {t['error_bg']}; color: {t['error']}; padding: 4px 6px; border-radius: 0px;"
            )
        else:
            self.draft_status.setStyleSheet(
                f"background: {t['hint_bg']}; color: {t['hint_ink']}; padding: 4px 6px; border-radius: 0px;"
            )
        self.draft_status.setText("\n".join(notes))

    def _activate_item(self, item: QTreeWidgetItem):
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if not payload:
            return
        column_name, kind, path = payload
        if kind == "missing":
            source = path[-2] if len(path) >= 2 else (self._current_column or "")
            self.host.status(qt("qt.formula_deps_missing_nav", name=column_name, source=source))
            return
        self.navigate_to_column(column_name)

    def navigate_to_column(self, column_name: str, *, row_hint: int | None = None) -> bool:
        """Select and scroll the target worksheet column into view, then inspect it."""
        title, dataset = self._active_dataset()
        if dataset is None or self.host.sheet is None or column_name not in dataset.columns:
            return False
        col_idx = dataset.columns.index(column_name)
        sheet = self.host.sheet
        model = sheet.model()
        if model.rowCount() > 0:
            if row_hint is not None and 0 <= row_hint < model.rowCount():
                row = row_hint
            elif sheet.currentIndex().isValid() and 0 <= sheet.currentIndex().row() < model.rowCount():
                row = sheet.currentIndex().row()
            else:
                row = 0
            idx = model.index(row, col_idx)
            selection = sheet.selectionModel()
            if selection is not None:
                selection.select(
                    idx,
                    QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Columns,
                )
            sheet.setCurrentIndex(idx)
            sheet.scrollTo(idx, QAbstractItemView.ScrollHint.PositionAtCenter)
        self._current_column = column_name
        self._current_inspection = self._index.inspect(dataset, column_name)
        self._compute_draft(dataset)
        self._render()
        return True

    def go_back_to_initial(self):
        """Return selection and inspector context to the initial column."""
        if not self._initial_column:
            return
        row_hint = self._initial_cell[0] if self._initial_cell is not None else None
        if not self.navigate_to_column(self._initial_column, row_hint=row_hint):
            self.host.status(qt("qt.formula_deps_missing_initial", name=self._initial_column))

    def _edit_current_formula(self):
        title, dataset = self._active_dataset()
        if dataset is None or not self._current_column or self._current_column not in dataset.columns:
            return
        col_idx = dataset.columns.index(self._current_column)
        if not dataset.can_enter_formula(col_idx):
            return
        self.host.edit_formula_in_column(col_idx)

    def copy_list(self):
        """Copy the dependency list as 4-column TSV without evaluating any formula or reading cells."""
        if self._current_inspection is None:
            return
        tsv = format_dependencies_tsv(
            self._current_inspection,
            query=self.search.text(),
            language=active_language(),
        )
        QGuiApplication.clipboard().setText(tsv)
        self.host.status(qt("qt.formula_deps_copied"))
