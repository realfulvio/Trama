"""Legend formatting on Qt: title, columns, order, frame, entry labels, samples and an isolated preview."""
from copy import deepcopy
from math import isfinite

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from analisi.data import decimal_comma
from analisi.graph_legend import (MAX_LEGEND_BORDER_WIDTH, MAX_LEGEND_COLUMNS, MAX_LEGEND_TEXT_LENGTH,
                                  collect_legend_entries, is_non_native_figure, legend_entry_key,
                                  validate_legend_options, visible_legends)
from analisi.i18n import tr, translate_message

from . import theme
from .graph_format import Choice, _color_button
from .legend_preview import (LegendPreview, describe_handle, figure_background, neutral_handle, neutral_sample,
                             normalize_search, render_handle_sample, render_handle_samples, render_legend_image)
from .strings import qt

FRAME_DEFAULT, FRAME_SHOWN, FRAME_HIDDEN = "Analysis default", "shown", "hidden"
FRAME_LABELS = {FRAME_DEFAULT: "legend_editor.frame.default", FRAME_SHOWN: "legend_editor.frame.shown",
                FRAME_HIDDEN: "legend_editor.frame.hidden"}


def translate_legend_error(error):
    text = str(error)
    translated = translate_message(text, "legend_editor.error.")
    return translated if translated != text else translate_message(text, "graph.error.")


def legend_summary(options):
    return tr("legend_editor.summary_custom") if options else tr("legend_editor.summary_none")


def legend_at(event):
    """Return the clicked legend and the key of the clicked text, if any."""
    canvas = event.canvas
    renderer = getattr(canvas, "renderer", None)
    if renderer is None:
        return None
    point = event.x, event.y
    for legend in reversed(visible_legends(canvas.figure)):
        if legend.get_window_extent(renderer).contains(*point):
            for label in legend.get_texts():
                if label.get_visible() and label.get_window_extent(renderer).contains(*point):
                    return legend, legend_entry_key(canvas.figure, legend, label)
            return legend, None
    return None


def _optional(text, low, high, message, integer=False):
    cleaned = text.strip()
    if not cleaned:
        return None
    try:
        value = int(cleaned) if integer else float(decimal_comma(cleaned))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(message) from None
    if "_" in cleaned or not isfinite(value) or not low <= value <= high:
        raise ValueError(message)
    return value


class LegendFieldError(ValueError):
    """Validation failure tied to the widget that should receive focus."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


class LegendEditor(QDialog):
    """``result`` is the canonical ``legend_options`` dictionary after Apply (``{}`` for the defaults)."""

    WIDE_LAYOUT = 860
    PREVIEW_DELAY_MS = 120

    def __init__(self, parent, figure, options=None, *, entry=None):
        super().__init__(parent)
        self.figure = figure
        self.setWindowTitle(tr("legend_editor.dialog_title"))
        self.initial, self.result = deepcopy(options or {}), None
        self.non_native = is_non_native_figure(figure)
        self.entries = [] if self.non_native else collect_legend_entries(figure)
        self.entries_index = {item.key: index + 1 for index, item in enumerate(self.entries)}
        self.default_title = ""
        if self.entries:
            legend = self.entries[0].legend
            snapshot = getattr(legend, "_tramastat_legend_snapshot", None)
            self.default_title = snapshot.get("title", "") if snapshot is not None else legend.get_title().get_text()
        self.title_overridden = "title" in self.initial
        keys = {key for entry in self.entries for key in (entry.key, entry.caption_key)}
        initial_labels = self.initial.get("labels", {})
        self.grouped_order = self.initial.get("grouped_order")
        self.hidden_labels = {key: value for key, value in initial_labels.items() if key not in keys}
        self.problem_message = ""
        self.preview_order = []
        self.preview_by_scope = {}
        self.preview_state = None
        self.preview_message = ""
        self.sample_images = {}
        self.sample_labels = {}
        self.handle_descriptions = {}
        self.unsupported_samples = set()
        self.rows = {}
        self.labels = {}
        self.fields = {}
        self._wide_layout = None
        self._theme_connected = False
        self._background = figure_background(figure)
        self._dpr = max(1.0, float(QGuiApplication.primaryScreen().devicePixelRatio()
                                   if QGuiApplication.primaryScreen() is not None else 1.0))
        self._build_samples()
        outer = QVBoxLayout(self)
        if self.non_native:
            note = QLabel(tr("legend_editor.hint.non_native"))
            note.setObjectName("errorBanner")
            note.setWordWrap(True)
            outer.addWidget(note)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        self._build_general(body_layout)
        self._build_frame(body_layout)
        self._build_entries(body_layout, initial_labels)
        hint = QLabel(tr("legend_editor.hint.literal"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        body_layout.addWidget(hint)
        body_layout.addStretch(1)
        self.fields_scroll = QScrollArea()
        self.fields_scroll.setObjectName("legendFieldsScroll")
        self.fields_scroll.setWidgetResizable(True)
        self.fields_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.fields_scroll.setWidget(body)

        self.preview_group = QGroupBox(qt("qt.legend_preview"))
        preview_layout = QVBoxLayout(self.preview_group)
        preview_layout.setContentsMargins(6, 6, 6, 6)
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("legendPreviewScroll")
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.preview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.preview = LegendPreview()
        self.preview_scroll.setWidget(self.preview)
        if self.non_native:
            note = tr("legend_editor.hint.non_native")
            self.preview.set_content([], self._background, note)
            self.preview_message = note
        preview_layout.addWidget(self.preview_scroll, 1)

        self.content = QWidget()
        self.content_layout = QGridLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setHorizontalSpacing(10)
        self.content_layout.setVerticalSpacing(10)
        outer.addWidget(self.content, 1)

        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.setVisible(False)
        outer.addWidget(self.problem)
        buttons = QDialogButtonBox()
        self.reset_button = buttons.addButton(tr("legend_editor.btn.reset"), QDialogButtonBox.ButtonRole.ResetRole)
        self.apply_button = buttons.addButton(tr("legend_editor.btn.apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = buttons.addButton(tr("legend_editor.btn.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        self.reset_button.clicked.connect(self.reset_fields)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.apply_button.setEnabled(not self.non_native)
        self.apply_button.setDefault(True)
        self.apply_button.setAutoDefault(True)
        if hasattr(parent, "show_shortcuts"):
            self._shortcut = QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(self.PREVIEW_DELAY_MS)
        self._preview_timer.timeout.connect(self._refresh_preview_now)
        self._connect_fields()
        theme.SIGNALS.changed.connect(self._theme_changed)
        self._theme_connected = True
        self._apply_filter()
        theme.fit_dialog(self, 1080, 700)
        self._reflow(force=True)
        self._refresh_preview_now()
        field = self.labels.get(entry, self.title)
        field.setFocus()
        field.selectAll()
        QTimer.singleShot(0, self, lambda: self.fields_scroll.ensureWidgetVisible(field))

    # -- construction -----------------------------------------------------------------------------
    @staticmethod
    def _sample_pixmap(image):
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(image.devicePixelRatio() or 1.0)
        return pixmap

    def _build_samples(self):
        background = self._background
        groups = {}
        for entry in self.entries:
            legend = entry.legend
            snapshot = getattr(legend, "_tramastat_legend_snapshot", None)
            if snapshot is None:
                continue
            item = next((candidate for candidate in snapshot["entries"] if candidate["key"] == entry.key), None)
            if item is None:
                continue
            self.handle_descriptions[entry.key] = describe_handle(item["proxy"])
            groups.setdefault((id(legend), legend), (legend, snapshot, []))[2].append((entry.key, item["proxy"]))
        for legend, snapshot, entries in groups.values():
            proxies = [proxy for _key, proxy in entries]
            batch = render_handle_samples(legend, snapshot, proxies, background, dpi=144.0 * self._dpr)
            if batch is None or len(batch) != len(entries):
                batch = [render_handle_sample(legend, snapshot, proxy, background, dpi=144.0 * self._dpr)
                         for proxy in proxies]
            for (key, _proxy), image in zip(entries, batch, strict=True):
                if image is not None:
                    image.setDevicePixelRatio(self._dpr)
                    self.sample_images[key] = image
                else:
                    self.unsupported_samples.add(key)
                    self.sample_images[key] = neutral_sample(background, self._dpr)

    def _build_general(self, body):
        general = QGroupBox(tr("legend_editor.section.general"))
        form = QFormLayout(general)
        self.title = QLineEdit(self.initial.get("title", self.default_title))
        form.addRow(tr("legend_editor.field.title"), self.title)
        self.columns = QLineEdit(str(self.initial.get("columns", "")))
        form.addRow(tr("legend_editor.field.columns"), self.columns)
        self.reverse = QCheckBox(tr("legend_editor.field.reverse"))
        self.reverse.setChecked(bool(self.initial.get("reverse", False)))
        form.addRow(self.reverse)
        self.fields.update(title=self.title, columns=self.columns, reverse=self.reverse)
        body.addWidget(general)

    def _build_frame(self, body):
        frame = QGroupBox(tr("legend_editor.section.frame"))
        form = QFormLayout(frame)
        initial = FRAME_DEFAULT if "frame" not in self.initial else FRAME_SHOWN if self.initial["frame"] else FRAME_HIDDEN
        self.frame = Choice(tuple(FRAME_LABELS), FRAME_LABELS, initial)
        form.addRow(tr("legend_editor.field.frame"), self.frame)
        self.colors = {}
        for key in ("facecolor", "edgecolor"):
            self.colors[key] = QLineEdit(self.initial.get(key, ""))
            row = QHBoxLayout()
            row.addWidget(self.colors[key], 1)
            row.addWidget(_color_button(self.colors[key]))
            form.addRow(tr(f"legend_editor.field.{key}"), row)
        self.width = QLineEdit("" if "width" not in self.initial else f"{self.initial['width']:g}")
        form.addRow(tr("legend_editor.field.width"), self.width)
        self.alpha = QLineEdit("" if "alpha" not in self.initial else f"{self.initial['alpha']:g}")
        form.addRow(tr("legend_editor.field.alpha"), self.alpha)
        self.fields.update(frame=self.frame, width=self.width, alpha=self.alpha,
                           facecolor=self.colors["facecolor"], edgecolor=self.colors["edgecolor"])
        body.addWidget(frame)

    def _build_entries(self, body, initial_labels):
        self.entries_group = QGroupBox(tr("legend_editor.section.entries"))
        entries_layout = QVBoxLayout(self.entries_group)
        self.search_bar = QWidget()
        search_layout = QVBoxLayout(self.search_bar)
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.setSpacing(4)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("legendSearch")
        self.search.setPlaceholderText(qt("qt.legend_search_placeholder"))
        self.search.setAccessibleName(qt("qt.legend_search_placeholder"))
        self.search.setClearButtonEnabled(True)
        self.clear_search = QPushButton(qt("qt.legend_search_clear"))
        self.clear_search.setAutoDefault(False)
        row.addWidget(self.search, 1)
        row.addWidget(self.clear_search)
        search_layout.addLayout(row)
        count_row = QHBoxLayout()
        self.search_count = QLabel()
        self.search_count.setObjectName("muted")
        self.no_matches = QLabel(qt("qt.legend_search_none"))
        self.no_matches.setObjectName("muted")
        self.no_matches.setVisible(False)
        count_row.addWidget(self.search_count, 1)
        count_row.addWidget(self.no_matches)
        search_layout.addLayout(count_row)
        entries_layout.addWidget(self.search_bar)
        if self.non_native or not self.entries:
            self.search_bar.setVisible(False)

        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(4)
        entries_layout.addLayout(self.rows_layout)
        for item in self.entries:
            caption = initial_labels.get(item.key, initial_labels.get(item.caption_key, ""))
            row_widget = QWidget()
            layout = QHBoxLayout(row_widget)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            sample = QLabel(row_widget)
            sample.setObjectName("legendSample")
            sample.setFixedSize(54, 26)
            sample.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image = self.sample_images.get(item.key)
            if image is not None:
                sample.setPixmap(self._sample_pixmap(image))
            if item.key in self.unsupported_samples:
                sample.setToolTip(qt("qt.legend_sample_unsupported"))
            else:
                sample.setToolTip(qt("qt.legend_sample_tooltip", name=item.display_name))
            sample.setAccessibleName(qt("qt.legend_sample_accessible", name=item.display_name))
            name = QLabel(item.display_name)
            name.setObjectName("legendEntryName")
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setFixedWidth(160)
            name.setToolTip(item.display_name)
            name.setAccessibleName(item.display_name)
            field = QLineEdit(caption)
            field.setPlaceholderText(item.label)
            field.setAccessibleName(item.display_name)
            field.setToolTip(item.display_name)
            layout.addWidget(sample)
            layout.addWidget(name)
            layout.addWidget(field, 1)
            self.rows_layout.addWidget(row_widget)
            self.rows[item.key] = row_widget
            self.sample_labels[item.key] = sample
            self.labels[item.key] = field
        if not self.entries:
            hint = QLabel(tr("legend_editor.hint.no_legend"))
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            self.rows_layout.addWidget(hint)
        self.unsupported_hint = QLabel(qt("qt.legend_sample_unsupported_hint"))
        self.unsupported_hint.setObjectName("muted")
        self.unsupported_hint.setWordWrap(True)
        self.unsupported_hint.setVisible(bool(self.unsupported_samples))
        self.rows_layout.addWidget(self.unsupported_hint)
        body.addWidget(self.entries_group)

    def _connect_fields(self):
        for field in (self.title, self.columns, self.width, self.alpha, *self.colors.values()):
            field.textChanged.connect(self._field_changed)
        self.reverse.toggled.connect(self._field_changed)
        self.frame.currentIndexChanged.connect(self._field_changed)
        for key, field in self.labels.items():
            field.textChanged.connect(self._field_changed)
            field.editingFinished.connect(self._apply_filter)
            self.fields[f"entry:{key}"] = field
        self.search.textChanged.connect(self._search_changed)
        self.clear_search.clicked.connect(self.search.clear)

    # -- search -----------------------------------------------------------------------------------
    def _entry_matches(self, item, query):
        if not query:
            return True
        texts = (item.label, item.display_name, self.labels[item.key].text())
        return any(query in normalize_search(text) for text in texts)

    def _apply_filter(self, *_args):
        query = normalize_search(self.search.text())
        shown = 0
        for item in self.entries:
            visible = self._entry_matches(item, query)
            self.rows[item.key].setVisible(visible)
            shown += int(visible)
        total = len(self.entries)
        if not total:
            self.search_count.setText("")
            self.no_matches.setVisible(False)
        elif not query:
            self.search_count.setText(qt("qt.legend_search_count_all", total=total))
            self.no_matches.setVisible(False)
        else:
            self.search_count.setText(qt("qt.legend_search_count", shown=shown, total=total))
            self.no_matches.setVisible(shown == 0)
        self.clear_search.setEnabled(bool(self.search.text()))

    def _search_changed(self, *_args):
        self._apply_filter()

    # -- preview ----------------------------------------------------------------------------------
    def _field_changed(self, *_args):
        self._clear_problem()
        self._schedule_preview()

    def _schedule_preview(self):
        if hasattr(self, "_preview_timer"):
            self._preview_timer.start()

    def flush_preview(self):
        """Render the current valid options immediately (used by tests and resize/show)."""
        if hasattr(self, "_preview_timer"):
            self._preview_timer.stop()
        self._refresh_preview_now()

    def _scope_legends(self):
        groups = {}
        order = []
        for item in self.entries:
            if item.scope not in groups:
                groups[item.scope] = item.legend
                order.append(item.scope)
        return [(scope, groups[scope]) for scope in order]

    def _refresh_preview_now(self):
        options = None
        try:
            options = self.read_options()
        except ValueError:
            options = None
        if options is None:
            return
        legends = []
        preview_order = []
        by_scope = {}
        try:
            scopes = self._scope_legends()
            if not scopes:
                message = qt("qt.legend_preview_empty")
                self.preview.set_content([], self._background, message)
                self.preview_message = message
                self.preview_order = []
                self.preview_by_scope = {}
                self.preview_state = {"options": deepcopy(options), "order": (), "by_scope": {},
                                      "sizes": (), "message": message}
                return
            for position, (scope, source_legend) in enumerate(scopes, 1):
                snapshot = getattr(source_legend, "_tramastat_legend_snapshot", None)
                if snapshot is None:
                    continue
                ordered = []
                for item in snapshot["entries"]:
                    field = self.labels.get(item["key"])
                    label = (field.text() if field is not None and field.text() else item["label"])
                    proxy = (neutral_handle() if item["key"] in self.unsupported_samples
                             else item["proxy"])
                    ordered.append({"key": item["key"], "proxy": proxy, "label": label})
                names = getattr(source_legend, "_trama_grouped_names", ())
                order = options.get("grouped_order")
                if order and names and len(names) == len(ordered):
                    ranks = {name: index for index, name in enumerate(order)}
                    ordered = [item for _, item in sorted(zip(names, ordered, strict=True),
                                                         key=lambda pair: ranks.get(pair[0], len(ranks)))]
                if options.get("reverse", False):
                    ordered.reverse()
                scope_order = [item["key"] for item in ordered]
                preview_order.extend(scope_order)
                by_scope[scope] = scope_order
                image = render_legend_image(source_legend, snapshot, ordered, options, dpi=110.0 * self._dpr)
                if image is not None:
                    image.setDevicePixelRatio(self._dpr)
                if scope.startswith("qq:"):
                    caption = tr("legend_editor.panel." + scope.split(":", 1)[1])
                else:
                    caption = tr("legend_editor.legend", number=position)
                legends.append((caption if len(scopes) > 1 else "", image))
            message = ""
            self.preview.set_content(legends, self._background, message)
            self.preview_message = message
            self.preview_order = preview_order
            self.preview_by_scope = by_scope
            self.preview_state = {
                "options": deepcopy(options), "order": tuple(preview_order),
                "by_scope": {key: tuple(value) for key, value in by_scope.items()},
                "sizes": tuple((caption, image.width(), image.height()) for caption, image in legends),
                "message": message,
            }
        except Exception:  # noqa: BLE001 - a malformed transient preview keeps the previous valid one.
            return

    def _theme_changed(self, *_args):
        if not self.isVisible():
            return
        for key, sample in self.sample_labels.items():
            if key in self.unsupported_samples:
                self.sample_images[key] = neutral_sample(self._background, self._dpr)
            image = self.sample_images.get(key)
            if image is not None:
                sample.setPixmap(self._sample_pixmap(image))
        self._refresh_preview_now()

    # -- validation and apply ---------------------------------------------------------------------
    def read_options(self):
        if self.non_native:
            raise LegendFieldError("title", tr("legend_editor.error.non_native"))
        options = {}
        title = self.title.text()
        if len(title) > MAX_LEGEND_TEXT_LENGTH:
            raise LegendFieldError("title", tr("legend_editor.error.title"))
        if title != self.default_title or self.title_overridden:
            options["title"] = title
        try:
            columns = _optional(self.columns.text(), 1, MAX_LEGEND_COLUMNS, tr("legend_editor.error.columns"), True)
        except ValueError as error:
            raise LegendFieldError("columns", str(error)) from error
        if columns is not None:
            options["columns"] = columns
        if self.frame.value() != FRAME_DEFAULT:
            options["frame"] = self.frame.value() == FRAME_SHOWN
        for key, field in self.colors.items():
            text = field.text().strip()
            if text:
                try:
                    validate_legend_options({key: text})
                except ValueError as error:
                    message = tr(f"legend_editor.error.{key}")
                    raise LegendFieldError(key, message) from error
                options[key] = text
        try:
            width = _optional(self.width.text(), 0.0, MAX_LEGEND_BORDER_WIDTH, tr("legend_editor.error.width"))
        except ValueError as error:
            raise LegendFieldError("width", str(error)) from error
        if width is not None:
            options["width"] = width
        try:
            alpha = _optional(self.alpha.text(), 0.0, 1.0, tr("legend_editor.error.alpha"))
        except ValueError as error:
            raise LegendFieldError("alpha", str(error)) from error
        if alpha is not None:
            options["alpha"] = alpha
        if self.grouped_order:
            options["grouped_order"] = list(self.grouped_order)
        if self.reverse.isChecked():
            options["reverse"] = True
        labels = dict(self.hidden_labels)
        for entry in self.entries:
            value = self.labels[entry.key].text()
            if not value:
                continue
            if len(value) > MAX_LEGEND_TEXT_LENGTH or value.startswith("_"):
                raise LegendFieldError(f"entry:{entry.key}", tr("legend_editor.error.entry_label"))
            try:
                validate_legend_options({"labels": {entry.caption_key: value}})
            except ValueError as error:
                raise LegendFieldError(f"entry:{entry.key}", tr("legend_editor.error.entry_label")) from error
            labels[entry.caption_key] = value
        if labels:
            options["labels"] = labels
        try:
            return validate_legend_options(options)
        except ValueError as error:
            raise LegendFieldError(None, translate_legend_error(error)) from error

    def _clear_problem(self):
        self.problem_message = ""
        self.problem.clear()
        self.problem.setVisible(False)

    def _show_problem(self, field, message):
        self.problem_message = message
        self.problem.setText(message)
        self.problem.setVisible(True)
        if field and field.startswith("entry:"):
            key = field[6:]
            row = self.rows.get(key)
            if row is not None and row.isHidden():
                if self.search.text():
                    self.search.blockSignals(True)
                    self.search.clear()
                    self.search.blockSignals(False)
                    self._apply_filter()
                row.setVisible(True)
            widget = self.labels.get(key)
            if widget is not None:
                widget.setFocus()
                self.fields_scroll.ensureWidgetVisible(widget)
        else:
            widget = self.fields.get(field)
            if widget is not None:
                widget.setFocus()

    def reset_fields(self):
        self.grouped_order = None
        self.title_overridden, self.hidden_labels = False, {}
        self.title.setText(self.default_title)
        for field in (self.columns, self.width, self.alpha, *self.colors.values(), *self.labels.values()):
            field.clear()
        self.frame.set(FRAME_DEFAULT)
        self.reverse.setChecked(False)
        self._apply_filter()
        self._clear_problem()
        self.flush_preview()

    def accept(self):
        try:
            self.result = self.read_options()
        except LegendFieldError as error:
            self.result = None
            self._show_problem(error.field, translate_legend_error(error))
            return
        except ValueError as error:
            self.result = None
            self._show_problem(None, translate_legend_error(error))
            return
        self._clear_problem()
        super().accept()

    def done(self, result):
        if hasattr(self, "_preview_timer"):
            self._preview_timer.stop()
        if self._theme_connected:
            try:
                theme.SIGNALS.changed.disconnect(self._theme_changed)
            except (RuntimeError, TypeError):
                pass
            self._theme_connected = False
        try:
            self.preview.set_content([], self._background, self.preview_message)
        except RuntimeError:
            pass
        self.sample_images.clear()
        self.handle_descriptions.clear()
        super().done(result)

    # -- responsive layout ------------------------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def _reflow(self, *, force=False):
        wide = self.size().width() >= self.WIDE_LAYOUT
        if not force and wide == self._wide_layout:
            return
        self._wide_layout = wide
        for widget in (self.fields_scroll, self.preview_group):
            self.content_layout.removeWidget(widget)
        if wide:
            self.content_layout.addWidget(self.fields_scroll, 0, 0)
            self.content_layout.addWidget(self.preview_group, 0, 1)
            self.content_layout.setColumnStretch(0, 3)
            self.content_layout.setColumnStretch(1, 2)
            self.content_layout.setRowStretch(0, 1)
            self.content_layout.setRowStretch(1, 0)
            self.preview_group.setMinimumWidth(260)
        else:
            self.content_layout.addWidget(self.fields_scroll, 0, 0)
            self.content_layout.addWidget(self.preview_group, 1, 0)
            self.content_layout.setColumnStretch(0, 1)
            self.content_layout.setColumnStretch(1, 0)
            self.content_layout.setRowStretch(0, 3)
            self.content_layout.setRowStretch(1, 2)
            self.preview_group.setMinimumWidth(0)
