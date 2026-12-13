"""Import text data on Qt: delimiter, decimals, header, row and column ranges, missing code and a live preview.

The shared reader in ``analisi.text_import`` parses
and filters the file. *Link to the source file* keeps these choices with the worksheet, with an optional key
column, so that File → Update from file… can read the file again (``analisi.source_link``).
"""
import hashlib
import re

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QRadioButton, QSizePolicy, QTableView, QTabWidget,
                               QSpinBox, QVBoxLayout, QWidget)

from analisi.data import _headers
from analisi.i18n import active_language, ui
from analisi.source_link import LinkSpec, bind_placement, column_sources, key_problem
from analisi.text_import import (CONDITION_KINDS, DECIMAL_MARKS, DELIMITERS, TESTS, TEXT_SUFFIXES,
                                 ImportOptions, RowCondition, TextImport, read_text_bytes)

from . import theme
from .strings import qt
from .text_info import InfoImport
from .text_placement import PlacementPane
from .text_preview import FIRST_ROWS, FileLines, FilteredFields

_ITALIAN = {
    "Choose distinct data and group columns.": "Scegli due colonne diverse per valori e gruppi.",
    "The grouped data exceed the worksheet size limit.": "I dati raggruppati superano il limite di celle del foglio.",
    "Enter a value for the row condition.": "Inserisci un valore per il filtro righe.",
    "Enter a finite number for the row condition.": "Inserisci un numero finito per il filtro righe.",
    "Invalid row condition.": "Condizione del filtro righe non valida.",
    "Invalid row or column arrangement.": "Disposizione delle righe o delle colonne non valida.",
    "The group numbers changed. Choose Change source… to review the layout.":
        "I numeri dei gruppi sono cambiati. Scegli Cambia origine… per verificare la disposizione.",
    "A linked input column is missing or ambiguous. Review the saved column order.":
        "Una colonna collegata manca o è ambigua. Controlla l’ordine salvato delle colonne.",
    "The arranged data exceed the worksheet size limit.": "La nuova disposizione supera il limite di celle del foglio.",
    "No row matches the start condition.": "Nessuna riga soddisfa la condizione iniziale.",
    "No row matches the end condition.": "Nessuna riga soddisfa la condizione finale.",
    "The row conditions leave no data to import.": "I filtri sulle righe non lasciano dati da importare.",
    "The filter column is missing or ambiguous. Check the row conditions.":
        "Colonna del filtro assente o ambigua. Controlla i filtri sulle righe.",
    "Import text data": "Importa dati di testo", "Source": "Origine", "Delimiter": "Separatore",
    "Decimals": "Decimali", "First record is a header": "Il primo record è l'intestazione", "Rows": "Righe",
    "Columns": "Colonne", "First": "Prima", "Last": "Ultima", "Last (blank = all)": "Ultima (vuoto = tutte)",
    "Skip after each": "Salta dopo ciascuna", "Values": "Valori", "Missing code": "Codice mancante",
    "Exclude with *": "Escludi con *", "Filtered preview": "Anteprima filtrata",
    "Before or after": "Prima o dopo", "After only": "Solo dopo",
    "Asterisk position": "Posizione dell’asterisco",
    "Import": "Importa", "Cancel": "Annulla", "Automatic": "Automatico", "Comma": "Virgola",
    "Semicolon": "Punto e virgola", "Tab": "Tabulazione", "Dot": "Punto",
    "{rows} rows × {columns} columns": "{rows} righe × {columns} colonne",
    "Showing {rows} × {columns}": "Mostrate {rows} × {columns}",
    "Enter a whole number for {field}.": "Inserisci un numero intero per {field}.",
    "first row": "prima riga", "last row": "ultima riga", "skip rows": "righe da saltare",
    "first column": "prima colonna", "last column": "ultima colonna", "skip columns": "colonne da saltare",
    "The number of rows to skip must be zero or more.": "Le righe da saltare devono essere zero o più.",
    "The number of columns to skip must be zero or more.": "Le colonne da saltare devono essere zero o più.",
    "Choose a delimiter from the list.": "Scegli un separatore dall'elenco.",
    "Choose a decimal separator from the list.": "Scegli un separatore decimale dall'elenco.",
    "Could not read the delimited file. Check the quoted fields.":
        "Impossibile leggere il file delimitato. Controlla i campi tra virgolette.",
    "The file contains no delimited data.": "Il file non contiene dati delimitati.",
    "The text file exceeds the worksheet size limit.": "Il file di testo supera il limite del foglio.",
    "Link": "Collegamento", "Link to the source file": "Collega al file sorgente",
    "Key column": "Colonna chiave", "(none)": "(nessuna)",
    "The worksheet keeps the imported copy. File → Update from file… reads this file again with these choices "
    "and shows the changes before applying them. A key column keeps each row's identity (styles, exclusions, "
    "labelled points) when rows move or change.":
        "Il foglio conserva la copia importata. File → Aggiorna da file… rilegge questo file con queste scelte e "
        "mostra le modifiche prima di applicarle. Una colonna chiave mantiene l'identità di ogni riga (stili, "
        "esclusioni, punti etichettati) quando le righe si spostano o cambiano.",
    "Read into the worksheet": "Leggi nel foglio",
}
_RANGE = re.compile(r"Choose a (row|column) range between 1 and (\d+)\.")
_COLUMNS = re.compile(r"Choose no more than (\d+) columns\.")


def t(text):
    return _ITALIAN.get(text, ui(text)) if active_language() == "it" else text


def translate_error(message):
    """Messages of ``analisi.text_import`` in the active language."""
    if active_language() != "it":
        return message
    if match := _RANGE.fullmatch(message):
        axis = "un intervallo di righe" if match[1] == "row" else "un intervallo di colonne"
        return f"Scegli {axis} tra 1 e {match[2]}."
    if match := _COLUMNS.fullmatch(message):
        return f"Scegli al massimo {match[1]} colonne."
    if match := re.fullmatch(r"Expected an integer group number in data row (\d+)\.", message):
        return f"Inserisci un numero di gruppo intero nella riga dati {match[1]}."
    return t(message)


class ColumnPicker(QSpinBox):
    """Show file positions while retaining unambiguous header names for later refreshes."""

    def __init__(self, caption, position=1):
        super().__init__()
        self.pending = None
        self.setRange(1, position)
        self.setValue(position)
        self.setAccessibleName(caption)
        self.name = QLabel()
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def bind(self, source, header):
        # A missing saved header needs an explicit choice, never the first column by default.
        with QSignalBlocker(self):
            position = self.value() - 1
            if self.pending is not None:
                position = self.pending
                if isinstance(position, str):
                    position = header.index(position) if header.count(position) == 1 else -1
                self.pending = None
            unresolved = not 0 <= position < source.width
            self.setRange(0 if unresolved else 1, source.width)
            self.setSpecialValueText("—" if unresolved else "")
            self.setValue(0 if unresolved else position + 1)
        self.key = None if unresolved else position
        if not unresolved and position < len(header) and header[position] and header.count(header[position]) == 1:
            self.key = header[position]
        name = self.key if isinstance(self.key, str) else qt("qt.row_missing" if unresolved else "qt.row_position")
        self.name.setToolTip(name)
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 155))


class UnstackBox(QGroupBox):
    def __init__(self):
        super().__init__(qt("qt.indexed"))
        self.setCheckable(True)
        grid = QGridLayout(self)
        self.data_column = ColumnPicker(qt("qt.indexed_values"))
        self.group_column = ColumnPicker(qt("qt.indexed_groups"), 2)
        for i, picker in enumerate((self.data_column, self.group_column)):
            grid.addWidget(QLabel(picker.accessibleName()), i, 0)
            grid.addWidget(picker, i, 1)
            grid.addWidget(picker.name, i, 2)
        grid.setColumnStretch(2, 1)
        self.setChecked(False)

    def preset(self, columns):
        if columns is not None:
            self.data_column.pending, self.group_column.pending = columns
            self.setChecked(True)

    def columns(self, source, header):
        self.data_column.bind(source, header)
        self.group_column.bind(source, header)
        if self.isChecked():
            return self.data_column.key, self.group_column.key

    def watch(self, timer):
        for signal in (self.toggled, self.data_column.valueChanged, self.group_column.valueChanged):
            signal.connect(lambda: timer.start())


class ConditionBox(QGroupBox):
    """Choose a file column, even one outside the range imported into the sheet."""

    def __init__(self, kind, clipboard=False):
        super().__init__(qt("qt.row_" + kind))
        self.kind = kind
        self.setCheckable(True)
        grid = QGridLayout(self)
        self.column = ColumnPicker(qt("qt.paste_col" if clipboard else "qt.row_col"))
        self.operator = QComboBox()
        self.operator.setAccessibleName(qt("qt.row_compare"))
        for op in TESTS:
            self.operator.addItem(qt("qt.row_" + op), op)
        self.value = QLineEdit()
        self.value.setMaxLength(200)
        self.value.setAccessibleName(qt("qt.row_value"))
        self.value.setPlaceholderText(qt("qt.row_value"))
        self.operator.currentIndexChanged.connect(
            lambda: self.value.setEnabled(self.operator.currentData() not in ("empty", "filled")))
        grid.addWidget(QLabel(self.column.accessibleName()), 0, 0)
        grid.addWidget(self.column, 0, 1)
        grid.addWidget(self.column.name, 0, 2)
        grid.addWidget(self.operator, 1, 0, 1, 2)
        grid.addWidget(self.value, 1, 2)
        grid.setColumnStretch(2, 1)
        self.setChecked(False)

    def preset(self, rule):
        self.setChecked(True)
        self.operator.setCurrentIndex(self.operator.findData(rule.operator))
        self.value.setText(rule.value)
        self.column.pending = rule.column

    def rule(self):
        if self.column.key is None:
            raise ValueError("The filter column is missing or ambiguous. Check the row conditions.")
        op = self.operator.currentData()
        return RowCondition(self.kind, self.column.key, op, "" if op in ("empty", "filled") else self.value.text())


def filter_page(content):
    area = theme.FitScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(area.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(content)
    return area


def filter_hint(key):
    hint = QLabel(qt(key))
    hint.setWordWrap(True)
    hint.setMaximumWidth(315)
    return hint


def add_conditions(tabs, *, clipboard=False):
    tabs.tabBar().setObjectName("textImportTabs")
    tabs.setUsesScrollButtons(False)
    filters = QWidget()
    rules = QVBoxLayout(filters)
    boxes = {kind: ConditionBox(kind, clipboard) for kind in CONDITION_KINDS}
    for box in boxes.values():
        rules.addWidget(box)
    rules.addWidget(filter_hint("qt.row_hint"))
    rules.addStretch()
    tabs.addTab(filter_page(filters), qt("qt.row_conditions"))
    return boxes


def watch_conditions(conditions, timer):
    for box in conditions.values():
        for signal in (box.toggled, box.operator.currentIndexChanged, box.column.valueChanged, box.value.textChanged):
            signal.connect(lambda: timer.start())


class TextImportDialog(QDialog):
    """``result`` is the imported frame after Import, ``link_spec`` the link to create (or None). Reading the file
    may raise ValueError.

    ``preset`` (an ``analisi.source_link.SourceLink``) starts from the choices of a link; ``relink`` is Change
    source…: the link is kept, and the frame is not built here (the worker reads the file again)."""

    def __init__(self, parent, path, *, preset=None, relink=False):
        super().__init__(parent)
        self.setWindowTitle(t("Import text data"))
        self.path, self.result, self.link_spec, self.names, self.relink = path, None, None, [], relink
        data, self.content = read_text_bytes(path)
        self.size, self.sha256 = len(data), hashlib.sha256(data).hexdigest()
        self.source = self._source_key = None
        self.imported_info, self.table_title = None, path.stem
        self.info = None if relink else InfoImport(parent, self.content)
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, lambda: parent.show_shortcuts())
        self.key_names = []
        outer = QVBoxLayout(self)
        title = QLabel(path.name)
        title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        title.setToolTip(path.name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setObjectName("dialogTitle")
        outer.addWidget(title)
        panes = QHBoxLayout()
        outer.addLayout(panes, 1)
        # A long settings page must not push the independent preview controls off screen.
        fields = QWidget()
        settings = QVBoxLayout(fields)
        settings.setContentsMargins(5, 5, 5, 5)
        settings.setSpacing(4)

        self.tabs = QTabWidget()
        self.tabs.addTab(filter_page(fields), qt("qt.text_data"))
        if self.info is not None:
            self.tabs.addTab(filter_page(self.info), qt("qt.text_info"))
            if self.info.structured.isChecked():
                self.tabs.setCurrentIndex(1)
        columns = QWidget()
        column_settings = QVBoxLayout(columns)
        self.unstack = UnstackBox()
        column_settings.addWidget(self.unstack)
        column_settings.addWidget(filter_hint("qt.indexed_hint"))
        column_settings.addStretch()
        self.tabs.addTab(filter_page(columns), t("Columns"))
        self.conditions = add_conditions(self.tabs)
        self.placement = PlacementPane()
        self.tabs.addTab(filter_page(self.placement), qt("qt.placement"))
        panes.addWidget(self.tabs)

        group = QGroupBox(t("Source"))
        form = QFormLayout(group)
        self.delimiter = QComboBox()
        for name in DELIMITERS:
            self.delimiter.addItem(t(name), name)
        form.addRow(t("Delimiter"), self.delimiter)
        self.decimal = QComboBox()
        for name in DECIMAL_MARKS:
            self.decimal.addItem(t(name), name)
        form.addRow(t("Decimals"), self.decimal)
        self.header = QCheckBox(t("First record is a header"))
        self.header.setChecked(True)
        form.addRow(self.header)
        settings.addWidget(group)

        self.bounds = {}
        group = QGroupBox()
        grid = QGridLayout(group)
        for column, axis in enumerate(("rows", "columns"), 1):
            caption = t(axis.capitalize())
            grid.addWidget(QLabel(caption), 0, column)
            for row, (field, label, default) in enumerate(((f"first_{axis[:-1]}", "First", "1"),
                                                          (f"last_{axis[:-1]}", "Last (blank = all)", ""),
                                                          (f"skip_{axis}", "Skip after each", "0")), 1):
                if column == 1:
                    grid.addWidget(QLabel(t(label)), row, 0)
                entry = self.bounds[field] = QLineEdit(default)
                entry.setAccessibleName(f"{caption} · {t(label)}")
                entry.setMaximumWidth(90)
                grid.addWidget(entry, row, column)
        self.use_link_columns = QCheckBox(qt("qt.arrange_saved"))
        self.use_link_columns.hide()
        grid.addWidget(self.use_link_columns, 4, 0, 1, 3)
        self.saved_inputs = ()
        self.saved_header = None
        self.unstack.toggled.connect(self._column_controls)
        self.header.toggled.connect(self._column_controls)
        self.placement.mode.currentIndexChanged.connect(self._column_controls)
        self.placement.skip_empty.toggled.connect(self._column_controls)
        self.use_link_columns.toggled.connect(self._column_controls)
        settings.addWidget(group)

        group = QGroupBox(t("Values"))
        form = QFormLayout(group)
        self.missing = QLineEdit()
        self.missing.setMaximumWidth(90)
        form.addRow(t("Missing code"), self.missing)
        self.mark_excluded = QCheckBox(t("Exclude with *"))
        self.star_position = QComboBox()
        self.star_position.setAccessibleName(t("Asterisk position"))
        self.star_position.addItem(t("Before or after"), True)
        self.star_position.addItem(t("After only"), False)
        self.star_position.setEnabled(False)
        self.mark_excluded.toggled.connect(self.star_position.setEnabled)
        form.addRow(self.mark_excluded, self.star_position)
        settings.addWidget(group)

        group = QGroupBox(t("Link"))
        form = QFormLayout(group)
        self.link = QCheckBox(t("Link to the source file"))
        self.link.setObjectName("linkSource")
        form.addRow(self.link)
        self.key = QComboBox()
        self.key.setObjectName("linkKey")
        self.key.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.key.addItem(t("(none)"), None)
        form.addRow(t("Key column"), self.key)
        note = QLabel(t("The worksheet keeps the imported copy. File → Update from file… reads this file again with "
                        "these choices and shows the changes before applying them. A key column keeps each row's "
                        "identity (styles, exclusions, labelled points) when rows move or change."))
        note.setWordWrap(True)
        note.setMaximumWidth(300)
        group.setToolTip(note.text())
        form.addRow(note)
        note.setVisible(relink)
        self.link.toggled.connect(note.setVisible)
        self.link.toggled.connect(self.key.setEnabled)
        self.key.setEnabled(False)
        if relink:
            self.link.setChecked(True)
            self.link.setEnabled(False)
        settings.addWidget(group)
        settings.addStretch(1)
        for box in fields.findChildren(QGroupBox):
            box.layout().setVerticalSpacing(3)

        right = QVBoxLayout()
        panes.addLayout(right, 1)
        self.views = QTabWidget()
        right.addWidget(self.views, 1)
        filtered = QWidget()
        self.views.addTab(filtered, t("Filtered preview"))
        preview = QVBoxLayout(filtered)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setWordWrap(True)
        preview.addWidget(self.summary)
        if self.info is not None:
            self.link_note = QLabel(qt("qt.text_static"))
            self.link_note.setObjectName("infoBanner")
            self.link_note.setWordWrap(True)
            preview.addWidget(self.link_note)
            preview.addWidget(self.info.preview)
        self.table = QTableView()
        self.table.setModel(FilteredFields(self.table))
        self.table.setAccessibleName(t("Filtered preview"))
        self.table.setToolTip(qt("qt.preview_fields"))
        self.table.horizontalHeader().setDefaultSectionSize(96)
        preview.addWidget(self.table, 1)
        self.raw_page = QWidget()
        self.views.addTab(self.raw_page, qt("qt.preview_file"))
        raw = QVBoxLayout(self.raw_page)
        self.raw_table = QTableView()
        self.raw_table.setAccessibleName(qt("qt.text_rows"))
        self.raw_table.setModel(FileLines(self.raw_table, self.content, qt("qt.text_rows")))
        self.raw_table.horizontalHeader().setStretchLastSection(True)
        self.raw_table.setHorizontalScrollMode(QTableView.ScrollMode.ScrollPerPixel)
        raw.addWidget(self.raw_table, 1)
        self.raw_line = QLineEdit()
        self.raw_line.setAccessibleName(qt("qt.preview_line"))
        self.raw_line.setPlaceholderText(qt("qt.preview_line"))
        self.raw_line.setReadOnly(True)
        self.raw_line.setMaxLength(2 * len(self.content))  # Qt counts UTF-16 code units.
        raw.addWidget(self.raw_line)
        self.raw_table.selectionModel().currentChanged.connect(self._display_line)
        self.raw_table.model().modelReset.connect(self.raw_line.clear)
        for view in (self.table, self.raw_table):
            view.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
            view.setAlternatingRowColors(True)
            view.setWordWrap(False)
        file_row = QHBoxLayout()
        self.open_file = QPushButton(qt("qt.preview_open"))
        self.open_file.setAutoDefault(False)
        self.open_file.clicked.connect(self._open_source)
        file_row.addWidget(self.open_file)
        location = QLineEdit(str(path.absolute()))
        location.setAccessibleName(qt("qt.preview_file"))
        location.setReadOnly(True)
        file_row.addWidget(location, 1)
        raw.addLayout(file_row)
        hint = QLabel(qt("qt.preview_snapshot"))
        hint.setWordWrap(True)
        raw.addWidget(hint)
        self.open_error = QLabel(qt("qt.preview_open_error"))
        self.open_error.setObjectName("errorBanner")
        self.open_error.setWordWrap(True)
        self.open_error.hide()
        raw.addWidget(self.open_error)
        limits = QHBoxLayout()
        self.first_rows = QRadioButton(qt("qt.preview_first", count=FIRST_ROWS))
        self.all_rows = QRadioButton(qt("qt.preview_all"))
        self.first_rows.setChecked(True)
        limits.addWidget(self.first_rows)
        limits.addWidget(self.all_rows)
        limits.addStretch()
        right.addLayout(limits)
        self.views.currentChanged.connect(self._show_file)
        self.all_rows.toggled.connect(self._show_file)
        self.all_rows.toggled.connect(self.refresh_preview)

        if preset is not None:
            self._preset(preset)
        buttons = QDialogButtonBox()
        buttons.addButton(t("Read into the worksheet" if relink else "Import"),
                          QDialogButtonBox.ButtonRole.AcceptRole).setDefault(True)
        buttons.addButton(t("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.layout().addWidget(buttons)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(160)
        self.timer.timeout.connect(self.refresh_preview)
        watch_conditions(self.conditions, self.timer)
        self.placement.watch(self.timer)
        self.use_link_columns.toggled.connect(lambda: self.timer.start())
        self.unstack.watch(self.timer)
        if self.info is not None:
            self.info.changed.connect(self.timer.start)
            self.link.toggled.connect(lambda: self.timer.start())
        for signal in (self.delimiter.currentIndexChanged, self.decimal.currentIndexChanged, self.header.toggled,
                       self.mark_excluded.toggled, self.star_position.currentIndexChanged, self.missing.textChanged,
                       *(entry.textChanged for entry in self.bounds.values())):
            signal.connect(lambda: self.timer.start())
        self.refresh_preview()
        hint = self.sizeHint()
        theme.fit_dialog(self, max(880, hint.width()), max(620, hint.height()))

    def _preset(self, link):
        """Start from the choices saved with a link."""
        name = next((name for name, char in DELIMITERS.items() if char == link.delimiter), "Automatic")
        self.delimiter.setCurrentIndex(max(0, self.delimiter.findData(name)))
        self.decimal.setCurrentIndex(max(0, self.decimal.findData(link.options.decimal)))
        self.header.setChecked(link.options.header)
        for field, entry in self.bounds.items():
            value = getattr(link.options, field)
            entry.setText("" if value is None else str(value))
        self.missing.setText(link.options.missing_code)
        self.mark_excluded.setChecked(link.options.mark_excluded)
        if link.options.mark_excluded:
            self.star_position.setCurrentIndex(self.star_position.findData(link.options.leading_star))
        self.link.setChecked(True)
        self.preset_key = link.key
        self.unstack.preset(link.options.unstack)
        self.placement.preset(link.options.placement)
        if link.options.placement and not link.options.unstack:
            self.saved_inputs = link.options.placement.inputs
            self.saved_header = link.options.header
            self.use_link_columns.setChecked(bool(self.saved_inputs))
        for rule in link.options.row_conditions:
            self.conditions[rule.kind].preset(rule)

    def _column_controls(self):
        indexed = self.unstack.isChecked()
        available = bool(self.saved_inputs and not indexed and self.header.isChecked() == self.saved_header
                         and self.placement.options())
        self.use_link_columns.setVisible(available)
        for field in ("first_column", "last_column", "skip_columns"):
            self.bounds[field].setDisabled(indexed or (available and self.use_link_columns.isChecked()))

    def options(self):
        delimiter = self.delimiter.currentData()
        selection = self.info.selection() if self.info is not None else ()
        cache_key = delimiter, selection, self.link.isChecked() if any(selection[:-1]) else False
        if cache_key != self._source_key:
            self._source_key = self.imported_info = None
            content = self.content
            sheet, title = None, self.path.stem
            if self.info is not None:
                active = any(selection[:-1])
                self.info.preview.clear()
                self.info.preview.setVisible(active)
                self.link_note.setVisible(active)
                self.link.setEnabled(not active or self.link.isChecked())
                if active:
                    if self.link.isChecked():
                        raise ValueError(qt("qt.text_link_error"))
                    content, title, sheet = self.info.read(title)
            self.source = TextImport.parse(content, self.path.suffix.lower(), delimiter)
            self.imported_info, self.table_title = sheet, title
            self._source_key = cache_key
        header = [s.strip() for s in self.source.records[0]] if self.header.isChecked() else []
        for box in self.conditions.values():
            box.column.bind(self.source, header)
        unstack = self.unstack.columns(self.source, header)
        conditions = tuple(box.rule() for box in self.conditions.values() if box.isChecked())
        bounds = {}
        for field, entry in self.bounds.items():
            if unstack and field in ("first_column", "last_column", "skip_columns"):
                continue
            text = entry.text().strip()
            try:
                bounds[field] = None if not text and field.startswith("last_") else int(text)
            except ValueError:
                raise ValueError(t("Enter a whole number for {field}.").format(
                    field=t(field.replace("_", " ")))) from None
        mark = self.mark_excluded.isChecked()
        inputs = self.saved_inputs if not self.use_link_columns.isHidden() and self.use_link_columns.isChecked() else ()
        return ImportOptions(header=self.header.isChecked(), decimal=self.decimal.currentData(),
                             missing_code=self.missing.text(), mark_excluded=mark,
                             leading_star=mark and self.star_position.currentData(), row_conditions=conditions,
                             unstack=unstack, placement=self.placement.options(inputs), **bounds)

    def _problem(self, error):
        self.summary.setObjectName("errorBanner")
        self.summary.setText(translate_error(str(error)))
        self.summary.style().polish(self.summary)

    def _open_source(self):
        opened = (self.path.suffix.lower() in TEXT_SUFFIXES and self.path.is_file()
                  and QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.absolute()))))
        self.open_error.setVisible(not opened)

    def _show_file(self):
        if self.views.currentWidget() is self.raw_page:
            self.raw_table.model().show_lines(self.all_rows.isChecked())

    def _display_line(self, index):
        self.raw_line.setText(index.data() or "")
        self.raw_line.setCursorPosition(0)

    def refresh_preview(self):
        self.timer.stop()
        try:
            options = self.options()
            selection = self.source.plan(options)
        except ValueError as error:
            self.table.model().reset_fields()
            self._problem(error)
            return
        self._key_choices(options, selection)
        model = self.table.model()
        model.reset_fields(self.source, options, selection, self.key_names, show_all=self.all_rows.isChecked())
        if options.placement and model.columnCount() <= 8 and model.rowCount() <= 30:
            self.table.resizeColumnsToContents()

        def count(n):
            return f"{n:,}".replace(",", ".") if active_language() == "it" else f"{n:,}"

        text = t("{rows} rows × {columns} columns").format(rows=count(len(selection.rows)),
                                                           columns=count(len(selection.columns)))
        if model.rowCount() < len(selection.rows):
            text += "  ·  " + t("Showing {rows} × {columns}").format(rows=count(model.rowCount()),
                                                                      columns=count(model.columnCount()))
        self.summary.setObjectName("")
        self.summary.setText(text)
        self.summary.style().polish(self.summary)

    def _key_choices(self, options, selection):
        """Every chosen column can be the key."""
        header = selection.headers(self.source.records, options)
        names = _headers([header[col] if col < len(header) and header[col].strip() else f"Column {col + 1}"
                          for col in selection.columns])
        wanted = self.key.currentData()
        preset = getattr(self, "preset_key", None)
        if preset is not None:  # The key of a link, by its source: header text or position.
            sources = column_sources(self.source, options, selection.columns, selection=selection)
            wanted = names[sources.index(preset)] if preset in sources else None
            self.preset_key = None
        if names == self.key_names and wanted == self.key.currentData():
            return
        self.key_names = names
        self.key.blockSignals(True)
        self.key.clear()
        self.key.addItem(t("(none)"), None)
        for name in names:
            self.key.addItem(name, name)
        self.key.setCurrentIndex(max(0, self.key.findData(wanted)))
        self.key.blockSignals(False)

    def accept(self):
        try:
            options = self.options()
            selection = self.source.plan(options)
            self._key_choices(options, selection)
            key = self.key.currentData() if self.link.isChecked() else None
            if self.relink:  # The worker reads the file: only the choices are needed here.
                self.names, self.result = list(self.key_names), list(self.key_names)
            else:
                self.result = self.source.table(options, selection=selection)
                if (problem := key_problem(self.result, key)) is not None:
                    from .source_link import translate
                    raise ValueError(translate(problem))
            if self.link.isChecked():
                options = bind_placement(self.source, options, selection)
                sources = column_sources(self.source, options, selection.columns, selection=selection)
                self.link_spec = LinkSpec(self.path, self.size, self.sha256, self.source.delimiter, options, sources,
                                          sources[self.key_names.index(key)] if key is not None else None)
        except ValueError as error:
            self.result = self.link_spec = None
            self.views.setCurrentIndex(0)
            self._problem(error)
            return
        super().accept()

    def source_table(self):
        options = self.options()
        return self.source.table(options)
