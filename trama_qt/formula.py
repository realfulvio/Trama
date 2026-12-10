"""Edit calculated columns beside the Qt worksheet."""
from copy import copy

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QScrollArea, QTextEdit, QVBoxLayout, QWidget)

from analisi.data import bind_worksheet_letters, formula_column_references
from analisi.formula_reference import draft_reference_spans, function_references, matching_references, variable_references
from analisi.grid_headings import column_label, new_variable_name
from analisi.i18n import active_language, tr, translate_message, ui

from . import theme
from .formula_help import FUNCTION_EXAMPLES, TRIG_SYNTAX
from .strings import qt

_ITALIAN = {"Edit formula": "Modifica formula", "Choose a new column name.": "Scegli un nuovo nome di colonna.",
            "Enter a formula.": "Inserisci una formula.",
            "The worksheet columns changed. Close the editor and reopen the formula.":
                "Le colonne del foglio sono cambiate. Chiudi l’editor e riapri la formula.",
            "Example": "Esempio",
            "A calculated column cannot depend on itself, directly or indirectly.":
                "Una colonna calcolata non può dipendere da sé stessa, direttamente o indirettamente."}

def t(text):
    return _ITALIAN.get(text, ui(text)) if active_language() == "it" else text


class FormulaReferenceList(QWidget):
    """Filter and insert entries while keeping the other reference list independent."""

    insert_requested = Signal(object)

    def __init__(self, entries, *, functions=False, exclude=None):
        super().__init__()
        self.entries = entries
        self.functions = functions
        self.exclude = exclude
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        title = tr("worksheet.formula.functions" if functions else "worksheet.formula.columns")
        label = QLabel(title)
        layout.addWidget(label)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr("worksheet.formula.search_functions" if functions else "worksheet.formula.find"))
        self.search.setAccessibleName(self.search.placeholderText())
        label.setBuddy(self.search)
        self.insert_button = QPushButton(tr("worksheet.formula.insert"))
        self.insert_button.setAutoDefault(False)
        action = qt("qt.formula_insert_function" if functions else "qt.formula_insert_column")
        self.insert_button.setAccessibleName(action)
        self.insert_button.setToolTip(action)
        bar.addWidget(self.search, 1)
        bar.addWidget(self.insert_button)
        layout.addLayout(bar)
        self.results = QListWidget()
        self.results.setAccessibleName(title)
        layout.addWidget(self.results)
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.setObjectName("muted")
        layout.addWidget(self.detail)
        self.search.textChanged.connect(self.filter_references)
        self.results.currentRowChanged.connect(self.show_reference)
        self.results.itemDoubleClicked.connect(self.insert_selected)
        self.insert_button.clicked.connect(self.insert_selected)
        self.search.installEventFilter(self)
        self.results.installEventFilter(self)
        self.filter_references()

    def exclude_column(self, name):
        self.exclude = name.strip()
        self.filter_references()

    def filter_references(self):
        query = self.search.text()
        self.matches = matching_references(self.entries, query, exclude=self.exclude)
        if self.functions and (needle := query.strip().casefold()):
            self.matches.sort(key=lambda reference: (reference.name.casefold() != needle,
                                                     not reference.name.casefold().startswith(needle)))
        with QSignalBlocker(self.results):
            self.results.clear()
            self.results.addItems([reference.label for reference in self.matches])
            self.results.setCurrentRow(0)
        row_height = max(self.results.sizeHintForRow(0), self.results.fontMetrics().lineSpacing())
        visible_rows = max(1, min(4, len(self.matches)))
        self.results.setFixedHeight(visible_rows * row_height + 2 * self.results.frameWidth())
        self.show_reference(self.results.currentRow())

    def insert_selected(self):
        row = self.results.currentRow()
        if row >= 0:
            self.insert_requested.emit(self.matches[row])

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.insert_selected()
                return True
            if (watched is self.search and self.matches and event.modifiers() == Qt.KeyboardModifier.NoModifier
                    and key in (Qt.Key.Key_Up, Qt.Key.Key_Down)):
                direction = -1 if key == Qt.Key.Key_Up else 1
                row = self.results.currentRow() + direction
                self.results.setCurrentRow(max(0, min(len(self.matches) - 1, row)))
                return True
        return super().eventFilter(watched, event)

    def show_reference(self, row):
        self.insert_button.setEnabled(row >= 0)
        if row < 0:
            self.detail.setText(tr("worksheet.formula.no_matches"))
            return
        reference = self.matches[row]
        detail = reference.detail
        if reference.open_arguments and reference.name in FUNCTION_EXAMPLES:
            english, italian, expression, result = FUNCTION_EXAMPLES[reference.name]
            description = italian if active_language() == "it" else english
            detail += f"\n{description}"
            columns = formula_column_references(expression)
            if columns:
                inputs = [qt(f"qt.formula_example_{name.lower()}") for name in sorted(columns)]
                detail += "\n" + qt("qt.formula_example_first", inputs=" · ".join(inputs))
            elif reference.name == "INFO":
                detail += "\n" + qt("qt.formula_example_info")
            detail += f"\n{t('Example')} · {expression} → {result}"
        if self.functions and reference.name in TRIG_SYNTAX:
            excel, r = TRIG_SYNTAX[reference.name]
            detail += "\n" + qt("qt.formula_excel_syntax", formula=excel) + f"\nR · {r}"
        self.detail.setText(detail)


class FormulaEditor(QWidget):
    """Keep edits in this panel until the window commits a validated formula."""

    apply_requested = Signal()
    cancelled = Signal()
    dependencies_requested = Signal()

    def __init__(self, dataset, name="", *, column=None):
        super().__init__()
        self.setMinimumWidth(252)
        self.dataset = dataset
        self.columns = dataset.columns
        self.column = column
        self.replace_values = column is not None and dataset.column_has_values(column)
        if column is not None:
            name = dataset.columns[column]
        layout = QVBoxLayout(self)
        heading_row = QHBoxLayout()
        heading = QLabel(tr("worksheet.formula.title"))
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        heading_row.addWidget(heading, 1)
        self.dependencies_button = QPushButton(qt("qt.formula_dependencies"))
        self.dependencies_button.setAutoDefault(False)
        self.dependencies_button.setToolTip(qt("qt.formula_dependencies_tip"))
        self.dependencies_button.clicked.connect(self.dependencies_requested)
        heading_row.addWidget(self.dependencies_button)
        layout.addLayout(heading_row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        contents = QWidget()
        form = QVBoxLayout(contents)
        form.setContentsMargins(0, 0, 6, 0)
        self.scroll.setWidget(contents)
        layout.addWidget(self.scroll, 1)
        self.name = QLineEdit(name, self)
        self.default_name = ""
        if column is None and not name and dataset.table_format == "multivariable":
            self.default_name = new_variable_name(len(self.columns), self.columns)
        self.name.setPlaceholderText(self.default_name or ui("New or existing calculated column name"))
        if column is not None:
            position = QLabel(tr("worksheet.formula.position", letter=column_label(column), name=name))
            position.setTextFormat(Qt.TextFormat.PlainText)
            position.setWordWrap(True)
            form.addWidget(position)
            self.name.hide()
        else:
            caption = (qt("qt.formula_new_variable", letter=column_label(len(self.columns)))
                       if self.default_name else ui("Calculated column"))
            name_label = QLabel(caption)
            name_label.setBuddy(self.name)
            form.addWidget(name_label)
            form.addWidget(self.name)
        self.expression = QPlainTextEdit(dataset.formulas.get(name, ""))
        self.expression.setTabChangesFocus(True)
        self.expression.setMinimumHeight(70)
        self.expression.setMaximumHeight(92)
        expression_label = QLabel(ui("Formula"))
        expression_label.setBuddy(self.expression)
        form.addWidget(expression_label)
        form.addWidget(self.expression)
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setWordWrap(True)
        self.problem.setVisible(False)
        form.addWidget(self.problem)
        self.name.returnPressed.connect(self.expression.setFocus)
        self.name.textChanged.connect(lambda: self.show_problem(""))
        self.expression.textChanged.connect(lambda: self.show_problem(""))
        examples = QLabel(tr("worksheet.formula.examples"))
        examples.setObjectName("muted")
        examples.setWordWrap(True)
        if self.dataset.table_format == "multivariable":
            letters = QLabel(tr("worksheet.formula.letters"))
            letters.setWordWrap(True)
            form.addWidget(letters)
        if self.replace_values:
            warning = QLabel(tr("worksheet.formula.replace_warning"))
            warning.setWordWrap(True)
            warning.setObjectName("infoBanner")
            form.addWidget(warning)
        self.column_list = FormulaReferenceList(variable_references(dataset), exclude=name.strip())
        self.function_list = FormulaReferenceList(function_references(), functions=True)
        for picker in (self.column_list, self.function_list):
            picker.insert_requested.connect(self.insert_reference)
            form.addWidget(picker)
        self.name.textChanged.connect(self.column_list.exclude_column)
        form.addWidget(examples)
        form.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.apply_button = buttons.addButton(
            tr("worksheet.formula.replace" if self.replace_values else "graph.format.apply"),
            QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.setObjectName("primary")
        self.apply_button.setAutoDefault(False)
        self.expression.installEventFilter(self)
        self.apply_button.installEventFilter(self)
        self.expression.setToolTip(qt("qt.formula_replace_keys" if self.replace_values else "qt.formula_edit_keys"))
        self.cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.cancel_button.setText(tr("setup.cancel"))
        buttons.accepted.connect(self.apply_requested)
        buttons.rejected.connect(self.cancelled)
        layout.addWidget(buttons)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.cancelled.emit,
                  Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.name.textEdited.connect(self.load_existing)

    def focus_input(self):
        (self.expression if self.column is not None or self.target_name() else self.name).setFocus()

    def target_name(self):
        return self.name.text().strip() or self.default_name

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.KeyPress and watched in (self.expression, self.apply_button)
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier)):
            if not event.isAutoRepeat() and self.apply_button.isEnabled():
                if self.replace_values and watched is self.expression:
                    self.apply_button.setFocus()
                else:
                    self.apply_button.click()
            return True
        return super().eventFilter(watched, event)

    def insert_reference(self, reference):
        cursor = self.expression.textCursor()
        cursor.insertText(reference.text)
        if reference.open_arguments:
            cursor.movePosition(QTextCursor.MoveOperation.Left)
        self.expression.setTextCursor(cursor)
        self.expression.setFocus()

    def load_existing(self, text):
        """Typing the name of a calculated column shows its expression to change."""
        existing = self.dataset.formulas.get(text.strip())
        if existing is not None:
            self.expression.setPlainText(existing)

    def show_problem(self, text):
        self.problem.setText(text)
        self.problem.setVisible(bool(text))
        if text:
            self.scroll.ensureWidgetVisible(self.problem, 0, 0)

    def _worksheet_columns(self):
        if self.dataset.table_format != "multivariable":
            return None
        name = self.target_name()
        return (*self.columns, name) if name and name not in self.columns else self.columns

    def highlight_references(self):
        """Use one colour per input in both the expression and the worksheet, in encounter order."""
        expression = self.expression.toPlainText()
        spans = (draft_reference_spans(expression, self.columns, worksheet_columns=self._worksheet_columns())
                 if self.dataset.columns == self.columns else ())
        slots = {}
        selections = []
        document = self.expression.document()

        def position(location):
            line, offset = location
            block = document.findBlockByNumber(line - 1)
            # QTextCursor counts UTF-16 code units, including two for a supplementary character.
            return block.position() + len(block.text()[:offset].encode("utf-16-le")) // 2

        for start, end, column in spans:
            slot = slots.setdefault(column, len(slots))
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(document)
            selection.cursor.setPosition(position(start))
            selection.cursor.setPosition(position(end), QTextCursor.MoveMode.KeepAnchor)
            selection.format.setForeground(theme.formula_reference_color(slot))
            selections.append(selection)
        self.expression.setExtraSelections(selections)
        return tuple(slots)

    def destination_column(self):
        if self.dataset.columns != self.columns:
            return None
        name = self.target_name()
        if name in self.columns:
            return self.columns.index(name)
        if self.dataset.table_format == "multivariable" and self.column is None:
            return len(self.columns)
        return None

    def validated_formula(self):
        if self.dataset.columns != self.columns:
            self.show_problem(t("The worksheet columns changed. Close the editor and reopen the formula."))
            return None
        name, expression = self.target_name(), self.expression.toPlainText().strip()
        if not name:
            self.show_problem(t("Choose a new column name."))
            self.name.setFocus()
            return None
        if not expression:
            self.show_problem(t("Enter a formula."))
            self.expression.setFocus()
            return None
        try:
            candidate = copy(self.dataset)
            if self.column is None:
                columns = self._worksheet_columns()
                if columns is not None:
                    expression = bind_worksheet_letters(expression, columns)
                candidate.set_formula(name, expression)
            else:
                candidate.set_worksheet_formula(self.column, expression, replace_values=self.replace_values)
        except (ValueError, TypeError, OverflowError) as error:
            self.show_problem(t(translate_message(error, "worksheet.formula.error.")))
            self.expression.setFocus()
            return None
        return name, candidate.formulas[name]
