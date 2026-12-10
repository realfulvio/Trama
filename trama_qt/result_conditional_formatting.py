"""Dedicated controller, dialog, delegate and IT/EN translations for result conditional formatting."""

from dataclasses import replace

import numpy as np
import pandas as pd
from PySide6.QtCore import QEvent, QModelIndex, QObject, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from analisi import result_display
from analisi.i18n import active_language, tr
from analisi.result_conditional_formatting import (
    BETWEEN,
    CONDITIONS,
    CONTAINS_TEXT,
    FORMULA_ERROR,
    GREATER_EQUAL,
    GREATER_THAN,
    INDEX_COLUMN,
    IS_EMPTY,
    LESS_EQUAL,
    LESS_THAN,
    NUMERIC_CONDITIONS,
    NUM_EQUAL,
    SINGLE_NUMERIC_CONDITIONS,
    TEXT_CONDITIONS,
    TEXT_EQUALS,
    ResultConditionalRule,
    compile_table_rules,
    format_threshold,
    match_compiled,
    parse_threshold,
    rule_status,
    validate_rule,
)
from analisi.worksheet_appearance import text_on_background
from analisi.worksheet_number_format import Renderer, display_decimal_mark

from . import linear_result_labels, theme
from .conditional_formatting import PRESET_COLORS, _preview_row_indices
from .models import display as _cell_display
from .result_tabs import result_cells, result_labels
from .strings import qt

_MAX_PREVIEW_COLS = 16

PRESET_TEXT_COLORS = (
    ("#1A2931", "rcf.text_preset.ink"),
    ("#B3261E", "rcf.text_preset.crimson"),
    ("#075F5B", "rcf.text_preset.teal"),
    ("#7A2E12", "rcf.text_preset.umber"),
    ("#2863A9", "rcf.text_preset.blue"),
    ("#6D28D9", "rcf.text_preset.violet"),
    ("#E3EBEE", "rcf.text_preset.light"),
)

STRINGS = {
    "rcf.title": ("Result conditional formatting", "Formattazione condizionale dei risultati"),
    "rcf.subtitle": (
        "Highlight p-values, intervals, estimates, and status text in result tables without altering stored values.",
        "Evidenzia valori p, intervalli, stime e stati nelle tabelle dei risultati senza modificare i valori salvati.",
    ),
    "rcf.scope_result": ("Result", "Risultato"),
    "rcf.scope_preview_table": ("Preview table", "Tabella di anteprima"),
    "rcf.scope_table_item": ("{caption} [{key}]", "{caption} [{key}]"),
    "rcf.scope_missing_table": ("{key} (missing)", "{key} (assente)"),
    "rcf.rules_heading": ("Rules (top rule wins for the whole cell)", "Regole (la prima in ordine vince per la cella intera)"),
    "rcf.col.name": ("Rule", "Regola"),
    "rcf.col.scope": ("Scope", "Ambito"),
    "rcf.col.condition": ("Condition", "Condizione"),
    "rcf.col.format": ("Format", "Formato"),
    "rcf.col.status": ("Status", "Stato"),
    "rcf.empty_rules": (
        "No result rules defined yet. Click Add… to format cells by rule.",
        "Nessuna regola definita per questo risultato. Fai clic su Aggiungi… per iniziare.",
    ),
    "rcf.scope_summary": ("{table}: {cols}", "{table}: {cols}"),
    "rcf.format.sample": ("Abc 0.05", "Abc 0,05"),
    "rcf.format.bold_tag": ("Bold", "Grassetto"),
    "rcf.format.none": ("Default", "Predefinito"),
    "rcf.status.active": ("Active", "Attiva"),
    "rcf.status.disabled": ("Disabled", "Disattivata"),
    "rcf.status.suspended_table": ("Suspended · Missing table", "Sospesa · Tabella assente"),
    "rcf.status.suspended_col": ("Suspended · Missing col.", "Sospesa · Colonna assente"),
    "rcf.status.disabled_missing_table": ("Disabled · Missing table", "Disattivata · Tabella assente"),
    "rcf.status.disabled_missing_col": ("Disabled · Missing col.", "Disattivata · Colonna assente"),
    "rcf.tooltip.missing_table": (
        "Table «{table}» is currently absent from this result. The rule stays suspended and reapplies if it returns.",
        "La tabella «{table}» è assente dal risultato attuale. La regola resta sospesa e si riapplica se ricompare.",
    ),
    "rcf.tooltip.missing_cols": (
        "Column keys currently absent from «{table}»: {cols}. The rule stays suspended until they reappear.",
        "Chiavi di colonna assenti da «{table}»: {cols}. La regola resta sospesa finché non ricompaiono.",
    ),
    "rcf.btn.add": ("Add…", "Aggiungi…"),
    "rcf.btn.edit": ("Edit…", "Modifica…"),
    "rcf.btn.duplicate": ("Duplicate", "Duplica"),
    "rcf.btn.delete": ("Delete", "Elimina"),
    "rcf.btn.up": ("Move up", "Su"),
    "rcf.btn.down": ("Move down", "Giù"),
    "rcf.btn.enable": ("Enable", "Attiva"),
    "rcf.btn.disable": ("Disable", "Disattiva"),
    "rcf.btn.ok": ("OK", "OK"),
    "rcf.btn.cancel": ("Cancel", "Annulla"),
    "rcf.btn.help": ("Guide (F1)", "Guida (F1)"),
    "rcf.preview_heading": ("Live result preview (project unchanged until OK)", "Anteprima dal vivo del risultato (non modifica il progetto finché non confermi)"),
    "rcf.preview_note": ("Showing {shown} of {total} rows for table «{table}».", "Mostrate {shown} di {total} righe per la tabella «{table}»."),
    "rcf.preview_missing": ("Table «{table}» is absent from the current calculation.", "La tabella «{table}» è assente dal calcolo corrente."),
    "rcf.preview_empty": ("The selected result table has no rows or columns.", "La tabella di risultato selezionata è vuota."),
    "rcf.help_text": (
        "• Priority runs top-to-bottom: the first active matching rule sets text color, background, and bold for the whole cell.\n"
        "• Numeric conditions inspect native numeric values without converting text strings; NaN and ±inf are ignored.\n"
        "• Text conditions (equals / contains) match text strings only and preserve the distinction from numeric values.\n"
        "• Empty rule: matches missing cells (None, NaN, pd.NA, NaT) and empty or whitespace-only strings; 0 and ±inf are not empty.\n"
        "• Rules target canonical analysis, table, and column keys; if a table or column disappears on recalculation, the rule stays suspended and reapplies when it returns.",
        "• Priorità dall’alto verso il basso: la prima regola attiva corrispondente applica colore testo, sfondo e grassetto all’intera cella.\n"
        "• Le condizioni numeriche leggono i valori numerici nativi senza coercizione da stringhe; NaN e ±inf vengono esclusi.\n"
        "• Le condizioni testuali (uguale / contiene) confrontano solo stringhe di testo e mantengono la distinzione dai valori numerici.\n"
        "• Regola Vuoto: riconosce le celle mancanti (None, NaN, pd.NA, NaT) e le stringhe vuote o composte da soli spazi; 0 e ±inf non sono vuoti.\n"
        "• Le regole usano chiavi canoniche di analisi, tabella e colonna; se tabella o colonna spariscono nel ricalcolo, la regola resta sospesa e si riapplica al ritorno.",
    ),
    "rcf.editor.title_add": ("Add result rule", "Aggiungi regola sui risultati"),
    "rcf.editor.title_edit": ("Edit result rule", "Modifica regola sui risultati"),
    "rcf.editor.name": ("Rule name", "Nome regola"),
    "rcf.editor.default_name": ("Rule {index}", "Regola {index}"),
    "rcf.editor.name_placeholder": ("e.g. Significant p-value", "es. Valore p significativo"),
    "rcf.editor.table": ("Result table", "Tabella risultato"),
    "rcf.editor.columns": ("Target columns", "Colonne di destinazione"),
    "rcf.editor.columns_hint": (
        "Column keys are saved canonically across translations and recalculations.",
        "Le chiavi colonna restano canoniche tra lingue e ricalcoli.",
    ),
    "rcf.editor.condition": ("Condition", "Condizione"),
    "rcf.editor.threshold": ("Threshold", "Soglia"),
    "rcf.editor.low": ("Minimum (inclusive)", "Minimo (incluso)"),
    "rcf.editor.high": ("Maximum (inclusive)", "Massimo (incluso)"),
    "rcf.editor.text": ("Text value", "Testo"),
    "rcf.editor.text_hint": (
        "Matches native text strings only (case-insensitive); numbers stay excluded.",
        "Confronta solo stringhe di testo (senza distinzione tra maiuscole e minuscole); esclude i numeri.",
    ),
    "rcf.editor.empty_hint": (
        "Matches missing values (None/NaN/NA) and empty or whitespace-only text.",
        "Riconosce celle mancanti (None/NaN/NA) e stringhe vuote o di soli spazi.",
    ),
    "rcf.editor.format": ("Cell style", "Stile cella"),
    "rcf.editor.use_bg": ("Background color", "Colore sfondo"),
    "rcf.editor.use_fg": ("Text color", "Colore testo"),
    "rcf.editor.bold": ("Bold", "Grassetto"),
    "rcf.editor.choose_color": ("Pick…", "Scegli…"),
    "rcf.editor.preview": ("Sample preview", "Anteprima stile"),
    "rcf.editor.preview_text": ("0.0499 / Warning", "0,0499 / Avviso"),
    "rcf.editor.enabled": ("Rule enabled", "Regola attiva"),
    "rcf.cond.lt": ("Less than (<)", "Minore di (<)"),
    "rcf.cond.le": ("Less than or equal to (≤)", "Minore o uguale a (≤)"),
    "rcf.cond.gt": ("Greater than (>)", "Maggiore di (>)"),
    "rcf.cond.ge": ("Greater than or equal to (≥)", "Maggiore o uguale a (≥)"),
    "rcf.cond.between": ("Between (inclusive)", "Tra (estremi inclusi)"),
    "rcf.cond.num_eq": ("Numeric equal to (=)", "Uguale a (numero =)"),
    "rcf.cond.text_eq": ("Text equals", "Testo uguale a"),
    "rcf.cond.contains": ("Text contains", "Contiene testo"),
    "rcf.cond.empty": ("Is empty", "È vuota"),
    "rcf.sum.lt": ("< {a}", "< {a}"),
    "rcf.sum.le": ("≤ {a}", "≤ {a}"),
    "rcf.sum.gt": ("> {a}", "> {a}"),
    "rcf.sum.ge": ("≥ {a}", "≥ {a}"),
    "rcf.sum.between": ("{a} ≤ x ≤ {b}", "{a} ≤ x ≤ {b}"),
    "rcf.sum.num_eq": ("= {a}", "= {a}"),
    "rcf.sum.text_eq": ("= «{text}»", "= «{text}»"),
    "rcf.sum.contains": ("Contains «{text}»", "Contiene «{text}»"),
    "rcf.sum.empty": ("Empty", "Vuota"),
    "rcf.err.no_name": ("Enter a rule name.", "Inserisci un nome per la regola."),
    "rcf.err.no_columns": ("Select at least one column.", "Seleziona almeno una colonna."),
    "rcf.err.bad_number": ("Enter a valid finite number (dot or comma decimals accepted).", "Inserisci un numero finito valido (virgola o punto decimale ammessi)."),
    "rcf.err.bad_bounds": ("The minimum must be less than or equal to the maximum.", "Il minimo deve essere minore o uguale al massimo."),
    "rcf.err.empty_text": ("Enter the text to match.", "Inserisci il testo da confrontare."),
    "rcf.err.no_format": ("Choose at least one style attribute (background, text color, or bold).", "Scegli almeno uno stile (sfondo, colore testo o grassetto)."),
    "rcf.err.bad_bg": ("Enter a valid hex background color such as #FFF0C2.", "Inserisci un colore esadecimale valido per lo sfondo (es. #FFF0C2)."),
    "rcf.err.bad_fg": ("Enter a valid hex text color such as #B3261E.", "Inserisci un colore esadecimale valido per il testo (es. #B3261E)."),
    "rcf.err.locked_or_missing": (
        "This result can no longer be edited or was replaced during recalculation.",
        "Questo risultato è bloccato o è stato sostituito durante un ricalcolo.",
    ),
    "rcf.text_preset.ink": ("Dark Ink", "Inchiostro scuro"),
    "rcf.text_preset.crimson": ("Crimson", "Rosso intenso"),
    "rcf.text_preset.teal": ("Deep Teal", "Verde acqua scuro"),
    "rcf.text_preset.umber": ("Warm Umber", "Marrone caldo"),
    "rcf.text_preset.blue": ("Slate Blue", "Blu ardesia"),
    "rcf.text_preset.violet": ("Deep Violet", "Viola intenso"),
    "rcf.text_preset.light": ("Light Ink", "Testo chiaro"),
    "rcf.index_col": ("Row / Index", "Riga / Indice"),
    "rcf.status_updated": ("Result conditional formatting updated.", "Formattazione condizionale dei risultati aggiornata."),
}


def tr_rcf(message_key, /, **kwargs):
    """Translate a dedicated result conditional formatting key using the active language."""
    lang = "it" if active_language() == "it" else "en"
    pair = STRINGS.get(message_key)
    template = pair[1 if lang == "it" else 0] if pair is not None else message_key
    return template.format(**kwargs) if kwargs else template


def result_condition_summary(rule, decimal_mark="."):
    cond = rule.condition
    if cond == LESS_THAN:
        return tr_rcf("rcf.sum.lt", a=format_threshold(rule.values[0], decimal_mark))
    if cond == LESS_EQUAL:
        return tr_rcf("rcf.sum.le", a=format_threshold(rule.values[0], decimal_mark))
    if cond == GREATER_THAN:
        return tr_rcf("rcf.sum.gt", a=format_threshold(rule.values[0], decimal_mark))
    if cond == GREATER_EQUAL:
        return tr_rcf("rcf.sum.ge", a=format_threshold(rule.values[0], decimal_mark))
    if cond == BETWEEN:
        return tr_rcf(
            "rcf.sum.between",
            a=format_threshold(rule.values[0], decimal_mark),
            b=format_threshold(rule.values[1], decimal_mark),
        )
    if cond == NUM_EQUAL:
        return tr_rcf("rcf.sum.num_eq", a=format_threshold(rule.values[0], decimal_mark))
    if cond == TEXT_EQUALS:
        return tr_rcf("rcf.sum.text_eq", text=rule.values[0])
    if cond == CONTAINS_TEXT:
        return tr_rcf("rcf.sum.contains", text=rule.values[0])
    return tr_rcf("rcf.sum.empty")


def _table_descriptor(run, table_key, raw_frame):
    """Return ``(caption, [(col_key, display_label), ...], index_title)`` for one result table."""
    shown_frame = result_cells(run.method, table_key, raw_frame)
    caption, header_labels = result_labels(run.method, table_key, raw_frame)
    index_name = (
        shown_frame.index.name
        if not isinstance(shown_frame.index, pd.MultiIndex)
        else " / ".join(str(part or "") for part in shown_frame.index.names)
    )
    index_title = str(index_name or "Row")
    fallback = qt("qt.result_row") if not index_name else index_title
    index_label = header_labels.get(index_title, fallback)
    cols = [(INDEX_COLUMN, index_label)]
    cols.extend((str(col), header_labels.get(str(col), str(col))) for col in shown_frame.columns)
    return caption, cols, shown_frame, header_labels, index_title, not index_name


def _result_tables_catalog(run):
    """Return ordered metadata for every table in ``run.result.tables``."""
    catalog = {}
    if run is None or run.result is None:
        return catalog
    for table_key, raw_frame in run.result.tables.items():
        caption, cols, shown_frame, header_labels, index_title, default_index = _table_descriptor(
            run, table_key, raw_frame
        )
        catalog[table_key] = {
            "table_key": table_key,
            "caption": caption,
            "columns": cols,
            "column_keys": tuple(key for key, _ in cols),
            "column_labels": dict(cols),
            "raw_frame": raw_frame,
            "shown_frame": shown_frame,
            "header_labels": header_labels,
            "index_title": index_title,
            "default_index_title": default_index,
        }
    return catalog


class ResultCellDelegate(QStyledItemDelegate):
    """Preserve crisp selection and focus indicators over light and dark conditional cell styles."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        if not (selected or focused):
            return
        painter.save()
        color = theme.color("accent" if focused else "accent_dark")
        pen = QPen(color, 2 if focused else 1)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inset = 1 if focused else 0
        painter.drawRect(option.rect.adjusted(inset, inset, -1, -1))
        painter.restore()


def _column_preview_indices(total_keys, rules, selected_cols):
    if len(total_keys) <= _MAX_PREVIEW_COLS:
        return list(range(len(total_keys)))
    wanted = set(selected_cols)
    for rule in rules:
        wanted.update(rule.columns)
    chosen = [0]
    seen = {0}
    for idx, key in enumerate(total_keys):
        if idx not in seen and key in wanted:
            chosen.append(idx)
            seen.add(idx)
            if len(chosen) >= _MAX_PREVIEW_COLS:
                return sorted(chosen)
    for idx in range(len(total_keys)):
        if idx not in seen:
            chosen.append(idx)
            seen.add(idx)
            if len(chosen) >= _MAX_PREVIEW_COLS:
                break
    return sorted(chosen)


class _SafeNavTableWidget(QTableWidget):
    """Table widget whose Tab/Shift+Tab leave the table cleanly and Enter passes to parent buttons."""

    def __init__(self, rows=0, columns=0, parent=None):
        super().__init__(rows, columns, parent)
        self.setTabKeyNavigation(False)
        self.setItemDelegate(ResultCellDelegate(self))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class ResultRuleEditor(QDialog):
    """Modal editor to create or modify one conditional rule on a result table."""

    def __init__(
        self,
        tables_catalog,
        *,
        default_table_key,
        preselected_columns=(),
        rule=None,
        default_name="",
        decimal_mark=".",
        analysis_id="",
        parent=None,
    ):
        super().__init__(parent)
        self._catalog = tables_catalog
        self._rule = rule
        self._default_table_key = default_table_key
        self._preselected_columns = tuple(preselected_columns)
        self._default_name = default_name or tr_rcf("rcf.editor.default_name", index=1)
        self._decimal_mark = decimal_mark
        self._analysis_id = rule.analysis_id if rule is not None and rule.analysis_id else analysis_id
        self._result_rule = None

        self.setWindowTitle(tr_rcf("rcf.editor.title_edit" if rule is not None else "rcf.editor.title_add"))
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        self.banner = QLabel()
        self.banner.setObjectName("errorBanner")
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.TextFormat.PlainText)
        self.banner.hide()
        root.addWidget(self.banner)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        container = QWidget()
        form = QFormLayout(container)
        form.setContentsMargins(0, 0, 4, 0)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)

        # Rule name
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr_rcf("rcf.editor.name_placeholder"))
        self.name_edit.setAccessibleName(tr_rcf("rcf.editor.name"))
        name_lbl = QLabel(tr_rcf("rcf.editor.name"))
        name_lbl.setBuddy(self.name_edit)
        form.addRow(name_lbl, self.name_edit)

        # Scope: table + columns
        self.table_combo = QComboBox()
        self.table_combo.setAccessibleName(tr_rcf("rcf.editor.table"))
        for key, info in self._catalog.items():
            self.table_combo.addItem(
                tr_rcf("rcf.scope_table_item", caption=info["caption"], key=key),
                key,
            )
        if rule is not None and rule.table_key not in self._catalog:
            self.table_combo.addItem(tr_rcf("rcf.scope_missing_table", key=rule.table_key), rule.table_key)
        table_lbl = QLabel(tr_rcf("rcf.editor.table"))
        table_lbl.setBuddy(self.table_combo)
        form.addRow(table_lbl, self.table_combo)

        col_box = QWidget()
        col_layout = QVBoxLayout(col_box)
        col_layout.setContentsMargins(0, 0, 0, 0)
        col_layout.setSpacing(4)
        self.columns_list = QListWidget()
        self.columns_list.setAccessibleName(tr_rcf("rcf.editor.columns"))
        self.columns_list.setMinimumHeight(104)
        self.columns_list.setMaximumHeight(140)
        col_hint = QLabel(tr_rcf("rcf.editor.columns_hint"))
        col_hint.setObjectName("muted")
        col_hint.setWordWrap(True)
        col_layout.addWidget(self.columns_list)
        col_layout.addWidget(col_hint)
        cols_lbl = QLabel(tr_rcf("rcf.editor.columns"))
        cols_lbl.setBuddy(self.columns_list)
        form.addRow(cols_lbl, col_box)

        # Condition selector
        self.condition_combo = QComboBox()
        self.condition_combo.setAccessibleName(tr_rcf("rcf.editor.condition"))
        for code, key in (
            (LESS_THAN, "rcf.cond.lt"),
            (LESS_EQUAL, "rcf.cond.le"),
            (GREATER_THAN, "rcf.cond.gt"),
            (GREATER_EQUAL, "rcf.cond.ge"),
            (BETWEEN, "rcf.cond.between"),
            (NUM_EQUAL, "rcf.cond.num_eq"),
            (TEXT_EQUALS, "rcf.cond.text_eq"),
            (CONTAINS_TEXT, "rcf.cond.contains"),
            (IS_EMPTY, "rcf.cond.empty"),
        ):
            self.condition_combo.addItem(tr_rcf(key), code)
        cond_lbl = QLabel(tr_rcf("rcf.editor.condition"))
        cond_lbl.setBuddy(self.condition_combo)
        form.addRow(cond_lbl, self.condition_combo)

        # Stacked parameters
        self.param_stack = QStackedWidget()
        # Page 0: single numeric threshold
        p_single = QWidget()
        l_single = QFormLayout(p_single)
        l_single.setContentsMargins(0, 0, 0, 0)
        l_single.setSpacing(6)
        self.threshold_edit = QLineEdit()
        self.threshold_edit.setPlaceholderText(format_threshold(0.05, self._decimal_mark))
        self.threshold_edit.setAccessibleName(tr_rcf("rcf.editor.threshold"))
        thresh_lbl = QLabel(tr_rcf("rcf.editor.threshold"))
        thresh_lbl.setBuddy(self.threshold_edit)
        l_single.addRow(thresh_lbl, self.threshold_edit)
        self.param_stack.addWidget(p_single)

        # Page 1: between low / high
        p_between = QWidget()
        l_between = QFormLayout(p_between)
        l_between.setContentsMargins(0, 0, 0, 0)
        l_between.setSpacing(6)
        self.low_edit = QLineEdit()
        self.low_edit.setAccessibleName(tr_rcf("rcf.editor.low"))
        self.high_edit = QLineEdit()
        self.high_edit.setAccessibleName(tr_rcf("rcf.editor.high"))
        low_lbl = QLabel(tr_rcf("rcf.editor.low"))
        low_lbl.setBuddy(self.low_edit)
        high_lbl = QLabel(tr_rcf("rcf.editor.high"))
        high_lbl.setBuddy(self.high_edit)
        l_between.addRow(low_lbl, self.low_edit)
        l_between.addRow(high_lbl, self.high_edit)
        self.param_stack.addWidget(p_between)

        # Page 2: text input
        p_text = QWidget()
        l_text = QFormLayout(p_text)
        l_text.setContentsMargins(0, 0, 0, 0)
        l_text.setSpacing(4)
        self.text_edit = QLineEdit()
        self.text_edit.setAccessibleName(tr_rcf("rcf.editor.text"))
        txt_lbl = QLabel(tr_rcf("rcf.editor.text"))
        txt_lbl.setBuddy(self.text_edit)
        txt_hint = QLabel(tr_rcf("rcf.editor.text_hint"))
        txt_hint.setObjectName("muted")
        txt_hint.setWordWrap(True)
        l_text.addRow(txt_lbl, self.text_edit)
        l_text.addRow("", txt_hint)
        self.param_stack.addWidget(p_text)

        # Page 3: empty explanation
        p_empty = QWidget()
        l_empty = QVBoxLayout(p_empty)
        l_empty.setContentsMargins(0, 2, 0, 2)
        empty_note = QLabel(tr_rcf("rcf.editor.empty_hint"))
        empty_note.setObjectName("muted")
        empty_note.setWordWrap(True)
        l_empty.addWidget(empty_note)
        self.param_stack.addWidget(p_empty)

        form.addRow("", self.param_stack)

        # Formatting controls: background + text color + bold
        fmt_box = QWidget()
        fmt_layout = QVBoxLayout(fmt_box)
        fmt_layout.setContentsMargins(0, 0, 0, 0)
        fmt_layout.setSpacing(6)

        # Background row
        self.bg_check = QCheckBox(tr_rcf("rcf.editor.use_bg"))
        self.bg_edit = QLineEdit()
        self.bg_edit.setMaximumWidth(96)
        self.bg_edit.setAccessibleName(tr_rcf("rcf.editor.use_bg"))
        self.bg_pick_btn = QPushButton(tr_rcf("rcf.editor.choose_color"))
        self.bg_pick_btn.setAutoDefault(False)
        bg_row = QHBoxLayout()
        bg_row.setContentsMargins(0, 0, 0, 0)
        bg_row.setSpacing(6)
        bg_row.addWidget(self.bg_check)
        bg_row.addWidget(self.bg_edit)
        bg_row.addWidget(self.bg_pick_btn)
        self.bg_swatches = []
        for hex_code, i18n_key in PRESET_COLORS:
            btn = QPushButton()
            btn.setFixedSize(22, 22)
            btn.setAutoDefault(False)
            btn.setToolTip(f"{tr(i18n_key)} ({hex_code.upper()})")
            btn.setAccessibleName(f"{tr_rcf('rcf.editor.use_bg')} {hex_code.upper()}")
            btn.setStyleSheet(
                f"QPushButton {{ background: {hex_code}; border: 1px solid {theme.color('border').name()}; border-radius: 0px; padding: 0px; }} "
                f"QPushButton:focus {{ border: 2px solid {theme.color('accent').name()}; }}"
            )
            btn.clicked.connect(lambda _=False, c=hex_code: self._set_bg_color(c))
            bg_row.addWidget(btn)
            self.bg_swatches.append(btn)
        bg_row.addStretch(1)
        fmt_layout.addLayout(bg_row)

        # Text color row
        self.fg_check = QCheckBox(tr_rcf("rcf.editor.use_fg"))
        self.fg_edit = QLineEdit()
        self.fg_edit.setMaximumWidth(96)
        self.fg_edit.setAccessibleName(tr_rcf("rcf.editor.use_fg"))
        self.fg_pick_btn = QPushButton(tr_rcf("rcf.editor.choose_color"))
        self.fg_pick_btn.setAutoDefault(False)
        fg_row = QHBoxLayout()
        fg_row.setContentsMargins(0, 0, 0, 0)
        fg_row.setSpacing(6)
        fg_row.addWidget(self.fg_check)
        fg_row.addWidget(self.fg_edit)
        fg_row.addWidget(self.fg_pick_btn)
        self.fg_swatches = []
        for hex_code, i18n_key in PRESET_TEXT_COLORS:
            btn = QPushButton()
            btn.setFixedSize(22, 22)
            btn.setAutoDefault(False)
            btn.setToolTip(f"{tr_rcf(i18n_key)} ({hex_code.upper()})")
            btn.setAccessibleName(f"{tr_rcf('rcf.editor.use_fg')} {hex_code.upper()}")
            btn.setStyleSheet(
                f"QPushButton {{ background: {hex_code}; border: 1px solid {theme.color('border').name()}; border-radius: 0px; padding: 0px; }} "
                f"QPushButton:focus {{ border: 2px solid {theme.color('accent').name()}; }}"
            )
            btn.clicked.connect(lambda _=False, c=hex_code: self._set_fg_color(c))
            fg_row.addWidget(btn)
            self.fg_swatches.append(btn)
        fg_row.addStretch(1)
        fmt_layout.addLayout(fg_row)

        # Bold + Sample preview + Enabled
        opts_row = QHBoxLayout()
        opts_row.setContentsMargins(0, 2, 0, 0)
        opts_row.setSpacing(12)
        self.bold_check = QCheckBox(tr_rcf("rcf.editor.bold"))
        self.enabled_check = QCheckBox(tr_rcf("rcf.editor.enabled"))
        self.sample_label = QLabel(tr_rcf("rcf.editor.preview_text"))
        self.sample_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sample_label.setMinimumWidth(140)
        self.sample_label.setMinimumHeight(24)
        opts_row.addWidget(self.bold_check)
        opts_row.addWidget(self.enabled_check)
        opts_row.addStretch(1)
        opts_row.addWidget(QLabel(tr_rcf("rcf.editor.preview")))
        opts_row.addWidget(self.sample_label)
        fmt_layout.addLayout(opts_row)

        form.addRow(QLabel(tr_rcf("rcf.editor.format")), fmt_box)

        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 4, 0, 0)
        buttons.addStretch(1)
        self.cancel_btn = QPushButton(tr_rcf("rcf.btn.cancel"))
        self.cancel_btn.setAutoDefault(False)
        self.ok_btn = QPushButton(tr_rcf("rcf.btn.ok"))
        self.ok_btn.setObjectName("primary")
        self.ok_btn.setDefault(True)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.ok_btn)
        root.addLayout(buttons)

        self.table_combo.currentIndexChanged.connect(self._populate_columns)
        self.condition_combo.currentIndexChanged.connect(self._update_condition_page)
        self.bg_check.toggled.connect(self._sync_style_controls)
        self.fg_check.toggled.connect(self._sync_style_controls)
        self.bold_check.toggled.connect(self._update_sample)
        self.bg_edit.textChanged.connect(self._update_sample)
        self.fg_edit.textChanged.connect(self._update_sample)
        self.bg_pick_btn.clicked.connect(lambda: self._pick_color(background=True))
        self.fg_pick_btn.clicked.connect(lambda: self._pick_color(background=False))
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn.clicked.connect(self._accept)

        self._populate()
        theme.fit_dialog(self, 640, 560)

    def _populate(self):
        if self._rule is None:
            self.name_edit.setText(self._default_name)
            idx = self.table_combo.findData(self._default_table_key)
            if idx >= 0:
                self.table_combo.setCurrentIndex(idx)
            self._populate_columns()
            self.condition_combo.setCurrentIndex(0)
            self.bg_check.setChecked(True)
            self.bg_edit.setText("#FFF0C2")
            self.fg_check.setChecked(False)
            self.fg_edit.setText("#1A2931")
            self.bold_check.setChecked(False)
            self.enabled_check.setChecked(True)
        else:
            r = self._rule
            self.name_edit.setText(r.name)
            idx = self.table_combo.findData(r.table_key)
            if idx >= 0:
                self.table_combo.setCurrentIndex(idx)
            self._populate_columns(checked_keys=r.columns)
            cidx = self.condition_combo.findData(r.condition)
            if cidx >= 0:
                self.condition_combo.setCurrentIndex(cidx)
            if r.condition in SINGLE_NUMERIC_CONDITIONS and r.values:
                self.threshold_edit.setText(format_threshold(r.values[0], self._decimal_mark))
            elif r.condition == BETWEEN and len(r.values) == 2:
                self.low_edit.setText(format_threshold(r.values[0], self._decimal_mark))
                self.high_edit.setText(format_threshold(r.values[1], self._decimal_mark))
            elif r.condition in TEXT_CONDITIONS and r.values:
                self.text_edit.setText(r.values[0])
            self.bg_check.setChecked(r.background is not None)
            self.bg_edit.setText((r.background or "#FFF0C2").upper())
            self.fg_check.setChecked(r.text_color is not None)
            self.fg_edit.setText((r.text_color or "#1A2931").upper())
            self.bold_check.setChecked(bool(r.bold))
            self.enabled_check.setChecked(bool(r.enabled))
        self._update_condition_page()
        self._sync_style_controls()
        self._update_sample()

    def _populate_columns(self, _index=0, *, checked_keys=None):
        table_key = self.table_combo.currentData()
        info = self._catalog.get(table_key)
        live_cols = list(info["columns"]) if info is not None else []
        live_keys = {key for key, _ in live_cols}
        if checked_keys is not None:
            wanted = set(checked_keys)
        elif self._rule is not None and self._rule.table_key == table_key:
            wanted = set(self._rule.columns)
        elif table_key == self._default_table_key:
            wanted = set(self._preselected_columns)
        else:
            wanted = set()
        if not wanted and live_cols:
            first_data = next((key for key, _ in live_cols if key != INDEX_COLUMN), live_cols[0][0])
            wanted = {first_data}

        self.columns_list.clear()
        for key, label in live_cols:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, (key, False))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if key in wanted else Qt.CheckState.Unchecked)
            self.columns_list.addItem(item)
        missing_source = (
            self._rule.columns
            if self._rule is not None and self._rule.table_key == table_key
            else ()
        )
        for key in missing_source:
            if key not in live_keys:
                item = QListWidgetItem(f"{key} (assente)" if active_language() == "it" else f"{key} (missing)")
                item.setData(Qt.ItemDataRole.UserRole, (key, True))
                item.setForeground(QBrush(theme.color("error")))
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if key in wanted else Qt.CheckState.Unchecked)
                self.columns_list.addItem(item)

    def _update_condition_page(self):
        cond = self.condition_combo.currentData()
        if cond in SINGLE_NUMERIC_CONDITIONS:
            self.param_stack.setCurrentIndex(0)
        elif cond == BETWEEN:
            self.param_stack.setCurrentIndex(1)
        elif cond in TEXT_CONDITIONS:
            self.param_stack.setCurrentIndex(2)
        else:
            self.param_stack.setCurrentIndex(3)

    def _set_bg_color(self, hex_code):
        self.bg_check.setChecked(True)
        self.bg_edit.setText(hex_code.upper())

    def _set_fg_color(self, hex_code):
        self.fg_check.setChecked(True)
        self.fg_edit.setText(hex_code.upper())

    def _sync_style_controls(self):
        bg_on = self.bg_check.isChecked()
        fg_on = self.fg_check.isChecked()
        self.bg_edit.setEnabled(bg_on)
        self.bg_pick_btn.setEnabled(bg_on)
        self.fg_edit.setEnabled(fg_on)
        self.fg_pick_btn.setEnabled(fg_on)
        self._update_sample()

    def _pick_color(self, *, background):
        edit = self.bg_edit if background else self.fg_edit
        current = QColor(edit.text().strip())
        if not current.isValid():
            current = QColor("#FFF0C2" if background else "#B3261E")
        chosen = QColorDialog.getColor(current, self, self.windowTitle())
        if chosen.isValid():
            edit.setText(chosen.name().upper())

    def _update_sample(self):
        bg = self.bg_edit.text().strip() if self.bg_check.isChecked() else ""
        fg = self.fg_edit.text().strip() if self.fg_check.isChecked() else ""
        valid_bg = QColor(bg).isValid() and len(bg) == 7
        valid_fg = QColor(fg).isValid() and len(fg) == 7
        bg_css = bg if valid_bg else theme.color("panel").name()
        fg_css = (
            fg
            if valid_fg
            else (text_on_background(bg) if valid_bg else theme.color("text").name())
        )
        weight = "700" if self.bold_check.isChecked() else "400"
        border = theme.color("border").name()
        self.sample_label.setStyleSheet(
            f"QLabel {{ background: {bg_css}; color: {fg_css}; font-weight: {weight}; "
            f"border: 1px solid {border}; padding: 2px 8px; }}"
        )

    def _fail(self, message, widget=None):
        self.banner.setText(message)
        self.banner.show()
        if widget is not None:
            widget.setFocus()

    def _accept(self):
        self.banner.hide()
        name = self.name_edit.text().strip()
        if not name:
            self._fail(tr_rcf("rcf.err.no_name"), self.name_edit)
            return
        selected_cols = []
        for row in range(self.columns_list.count()):
            item = self.columns_list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                col_key, _missing = item.data(Qt.ItemDataRole.UserRole)
                selected_cols.append(col_key)
        if not selected_cols:
            self._fail(tr_rcf("rcf.err.no_columns"), self.columns_list)
            return

        cond = self.condition_combo.currentData()
        if cond in SINGLE_NUMERIC_CONDITIONS:
            try:
                values = (parse_threshold(self.threshold_edit.text()),)
            except ValueError:
                self._fail(tr_rcf("rcf.err.bad_number"), self.threshold_edit)
                return
        elif cond == BETWEEN:
            try:
                low = parse_threshold(self.low_edit.text())
            except ValueError:
                self._fail(tr_rcf("rcf.err.bad_number"), self.low_edit)
                return
            try:
                high = parse_threshold(self.high_edit.text())
            except ValueError:
                self._fail(tr_rcf("rcf.err.bad_number"), self.high_edit)
                return
            if low > high:
                self._fail(tr_rcf("rcf.err.bad_bounds"), self.low_edit)
                return
            values = (low, high)
        elif cond in TEXT_CONDITIONS:
            text = self.text_edit.text()
            if not text.strip():
                self._fail(tr_rcf("rcf.err.empty_text"), self.text_edit)
                return
            values = (text,)
        else:
            values = ()

        background = None
        if self.bg_check.isChecked():
            raw_bg = self.bg_edit.text().strip()
            if not QColor(raw_bg).isValid() or len(raw_bg) != 7 or not raw_bg.startswith("#"):
                self._fail(tr_rcf("rcf.err.bad_bg"), self.bg_edit)
                return
            background = raw_bg.lower()

        text_color = None
        if self.fg_check.isChecked():
            raw_fg = self.fg_edit.text().strip()
            if not QColor(raw_fg).isValid() or len(raw_fg) != 7 or not raw_fg.startswith("#"):
                self._fail(tr_rcf("rcf.err.bad_fg"), self.fg_edit)
                return
            text_color = raw_fg.lower()

        bold = self.bold_check.isChecked()
        if background is None and text_color is None and not bold:
            self._fail(tr_rcf("rcf.err.no_format"), self.bold_check)
            return

        self._result_rule = validate_rule(
            {
                "rule_id": self._rule.rule_id if self._rule is not None else "",
                "analysis_id": self._analysis_id,
                "name": name,
                "table_key": self.table_combo.currentData(),
                "columns": tuple(selected_cols),
                "condition": cond,
                "values": values,
                "background": background,
                "text_color": text_color,
                "bold": bold,
                "enabled": self.enabled_check.isChecked(),
            },
            default_analysis_id=self._analysis_id,
        )
        self.accept()

    def rule(self):
        return self._result_rule


class ResultConditionalFormattingDialog(QDialog):
    """Modal manager showing scope, priority-ordered rules, condition editor, and live preview."""

    def __init__(
        self,
        project,
        run,
        *,
        current_table_key,
        selected_columns=(),
        active_row=0,
        parent=None,
    ):
        super().__init__(parent)
        self.project = project
        self.run = run
        self._current_table_key = current_table_key
        self._selected_columns = tuple(selected_columns)
        self._active_row = active_row
        self._decimal_mark = display_decimal_mark()
        self._applied_rules = None

        dataset = project.tables[run.title]
        self._draft = list(dataset.result_conditional_formats.get(run.slot, ()))
        self._catalog = _result_tables_catalog(run)

        self.setWindowTitle(tr_rcf("rcf.title"))
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_lbl = QLabel(tr_rcf("rcf.title"))
        title_lbl.setObjectName("dialogHeading")
        sub_lbl = QLabel(tr_rcf("rcf.subtitle"))
        sub_lbl.setObjectName("muted")
        sub_lbl.setWordWrap(True)
        title_box.addWidget(title_lbl)
        title_box.addWidget(sub_lbl)
        header_row.addLayout(title_box, 1)

        self.help_btn = QPushButton(tr_rcf("rcf.btn.help"))
        self.help_btn.setAutoDefault(False)
        self.help_btn.setCheckable(True)
        header_row.addWidget(self.help_btn, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header_row)

        # Scope banner: analysis identity + preview table switcher
        scope_bar = QHBoxLayout()
        scope_bar.setSpacing(10)
        analysis_caption = f"{run.name} · {run.title} (#{run.uid[:8]})"
        self.scope_label = QLabel(f"{tr_rcf('rcf.scope_result')}: {analysis_caption}")
        self.scope_label.setTextFormat(Qt.TextFormat.PlainText)
        scope_bar.addWidget(self.scope_label, 1)

        preview_lbl = QLabel(tr_rcf("rcf.scope_preview_table"))
        self.preview_table_combo = QComboBox()
        self.preview_table_combo.setAccessibleName(tr_rcf("rcf.scope_preview_table"))
        preview_lbl.setBuddy(self.preview_table_combo)
        scope_bar.addWidget(preview_lbl)
        scope_bar.addWidget(self.preview_table_combo)
        root.addLayout(scope_bar)

        self.help_banner = QLabel(tr_rcf("rcf.help_text"))
        self.help_banner.setObjectName("infoBanner")
        self.help_banner.setWordWrap(True)
        self.help_banner.setTextFormat(Qt.TextFormat.PlainText)
        self.help_banner.hide()
        root.addWidget(self.help_banner)

        self.banner = QLabel()
        self.banner.setObjectName("errorBanner")
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.TextFormat.PlainText)
        self.banner.hide()
        root.addWidget(self.banner)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        # Upper pane: Priority-ordered rules table + buttons
        top_pane = QWidget()
        top_layout = QVBoxLayout(top_pane)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(6)

        rules_lbl = QLabel(tr_rcf("rcf.rules_heading"))
        rules_lbl.setObjectName("sectionHeading")
        top_layout.addWidget(rules_lbl)

        self.empty_label = QLabel(tr_rcf("rcf.empty_rules"))
        self.empty_label.setObjectName("muted")
        self.empty_label.setWordWrap(True)
        top_layout.addWidget(self.empty_label)

        body_row = QHBoxLayout()
        body_row.setSpacing(8)
        self.rules_table = _SafeNavTableWidget(0, 5)
        self.rules_table.setAccessibleName(tr_rcf("rcf.rules_heading"))
        self.rules_table.setHorizontalHeaderLabels([
            tr_rcf("rcf.col.name"),
            tr_rcf("rcf.col.scope"),
            tr_rcf("rcf.col.condition"),
            tr_rcf("rcf.col.format"),
            tr_rcf("rcf.col.status"),
        ])
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rules_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.rules_table.verticalHeader().setDefaultSectionSize(24)
        self.rules_table.verticalHeader().setVisible(True)
        header = self.rules_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.rules_table.setColumnWidth(0, 145)
        self.rules_table.setMinimumHeight(140)
        body_row.addWidget(self.rules_table, 1)

        side_btns = QVBoxLayout()
        side_btns.setSpacing(6)

        def make_btn(key, slot):
            btn = QPushButton(tr_rcf(key))
            btn.setAutoDefault(False)
            btn.clicked.connect(slot)
            side_btns.addWidget(btn)
            return btn

        self.add_btn = make_btn("rcf.btn.add", self._add_rule)
        self.edit_btn = make_btn("rcf.btn.edit", self._edit_selected)
        self.dup_btn = make_btn("rcf.btn.duplicate", self._duplicate_selected)
        self.toggle_btn = make_btn("rcf.btn.disable", self._toggle_selected)
        self.up_btn = make_btn("rcf.btn.up", lambda: self._move_selected(-1))
        self.down_btn = make_btn("rcf.btn.down", lambda: self._move_selected(1))
        self.remove_btn = make_btn("rcf.btn.delete", self._remove_selected)
        side_btns.addStretch(1)
        body_row.addLayout(side_btns)
        top_layout.addLayout(body_row, 1)
        splitter.addWidget(top_pane)

        # Lower pane: Live preview
        bottom_pane = QWidget()
        bottom_layout = QVBoxLayout(bottom_pane)
        bottom_layout.setContentsMargins(0, 4, 0, 0)
        bottom_layout.setSpacing(4)

        preview_head = QLabel(tr_rcf("rcf.preview_heading"))
        preview_head.setObjectName("sectionHeading")
        self.preview_note = QLabel()
        self.preview_note.setObjectName("muted")
        self.preview_note.setWordWrap(True)
        self.preview_table = _SafeNavTableWidget(0, 0)
        self.preview_table.setAccessibleName(tr_rcf("rcf.preview_heading"))
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.preview_table.verticalHeader().setDefaultSectionSize(24)
        self.preview_table.setMinimumHeight(176)
        bottom_layout.addWidget(preview_head)
        bottom_layout.addWidget(self.preview_note)
        bottom_layout.addWidget(self.preview_table, 1)
        splitter.addWidget(bottom_pane)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 4, 0, 0)
        footer.addStretch(1)
        self.cancel_btn = QPushButton(tr_rcf("rcf.btn.cancel"))
        self.cancel_btn.setAutoDefault(False)
        self.apply_btn = QPushButton(tr_rcf("rcf.btn.ok"))
        self.apply_btn.setObjectName("primary")
        self.apply_btn.setDefault(True)
        footer.addWidget(self.cancel_btn)
        footer.addWidget(self.apply_btn)
        root.addLayout(footer)

        self.help_btn.toggled.connect(self.help_banner.setVisible)
        self.help_shortcut = QShortcut(QKeySequence(Qt.Key.Key_F1), self)
        self.help_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.help_shortcut.activated.connect(self.help_btn.toggle)
        self.preview_table_combo.currentIndexChanged.connect(lambda _idx: self._refresh_preview())
        self.rules_table.itemSelectionChanged.connect(self._update_buttons)
        self.rules_table.cellDoubleClicked.connect(lambda _r, _c: self._edit_selected())
        self.cancel_btn.clicked.connect(self.reject)
        self.apply_btn.clicked.connect(self._apply)

        self._populate_table_selector()
        self._refresh_all(select_row=0 if self._draft else None)
        theme.fit_dialog(self, 860, 660)

    def _populate_table_selector(self):
        current = self.preview_table_combo.currentData() or self._current_table_key
        with_missing = []
        for rule in self._draft:
            if rule.table_key not in self._catalog and rule.table_key not in with_missing:
                with_missing.append(rule.table_key)
        self.preview_table_combo.blockSignals(True)
        self.preview_table_combo.clear()
        for key, info in self._catalog.items():
            self.preview_table_combo.addItem(
                tr_rcf("rcf.scope_table_item", caption=info["caption"], key=key),
                key,
            )
        for key in with_missing:
            self.preview_table_combo.addItem(tr_rcf("rcf.scope_missing_table", key=key), key)
        idx = self.preview_table_combo.findData(current)
        if idx >= 0:
            self.preview_table_combo.setCurrentIndex(idx)
        self.preview_table_combo.blockSignals(False)

    def _selected_row(self):
        rows = self.rules_table.selectionModel().selectedRows() if self.rules_table.selectionModel() else []
        if not rows:
            row = self.rules_table.currentRow()
            return row if 0 <= row < len(self._draft) else -1
        return rows[0].row()

    def _refresh_all(self, *, select_row=None):
        self._populate_table_selector()
        self._populate_rules_table(select_row=select_row)
        self._update_buttons()
        self._refresh_preview()

    def _populate_rules_table(self, *, select_row=None):
        current = self._selected_row() if select_row is None else select_row
        self.empty_label.setVisible(not self._draft)
        self.rules_table.setRowCount(len(self._draft))
        table_cols_map = {key: info["column_keys"] for key, info in self._catalog.items()}

        for row, rule in enumerate(self._draft):
            state, missing = rule_status(rule, table_cols_map)
            info = self._catalog.get(rule.table_key)
            table_label = info["caption"] if info is not None else tr_rcf("rcf.scope_missing_table", key=rule.table_key)
            col_labels_map = info["column_labels"] if info is not None else {}
            col_names = []
            for key in rule.columns:
                if key in col_labels_map:
                    col_names.append(col_labels_map[key])
                else:
                    col_names.append(f"{key} (!)")

            name_item = QTableWidgetItem(rule.name)
            scope_item = QTableWidgetItem(tr_rcf("rcf.scope_summary", table=table_label, cols=", ".join(col_names)))
            cond_item = QTableWidgetItem(result_condition_summary(rule, self._decimal_mark))

            fmt_parts = []
            if rule.bold:
                fmt_parts.append(tr_rcf("rcf.format.bold_tag"))
            if rule.background:
                fmt_parts.append(rule.background.upper())
            if rule.text_color:
                fmt_parts.append(f"fg {rule.text_color.upper()}")
            fmt_text = " · ".join(fmt_parts) if fmt_parts else tr_rcf("rcf.format.none")
            fmt_item = QTableWidgetItem(fmt_text)
            if rule.background:
                fmt_item.setBackground(QBrush(QColor(rule.background)))
            if rule.text_color:
                fmt_item.setForeground(QBrush(QColor(rule.text_color)))
            elif rule.background:
                fmt_item.setForeground(QBrush(QColor(text_on_background(rule.background))))
            if rule.bold:
                font = fmt_item.font()
                font.setBold(True)
                fmt_item.setFont(font)

            status_key = {
                "active": "rcf.status.active",
                "disabled": "rcf.status.disabled",
                "missing_table": "rcf.status.suspended_table",
                "missing_columns": "rcf.status.suspended_col",
                "disabled_missing_table": "rcf.status.disabled_missing_table",
                "disabled_missing_columns": "rcf.status.disabled_missing_col",
            }[state]
            status_item = QTableWidgetItem(tr_rcf(status_key))
            if state in ("missing_table", "disabled_missing_table"):
                tip = tr_rcf("rcf.tooltip.missing_table", table=rule.table_key)
                scope_item.setForeground(QBrush(theme.color("error")))
                status_item.setForeground(QBrush(theme.color("error")))
                scope_item.setToolTip(tip)
                status_item.setToolTip(tip)
            elif state in ("missing_columns", "disabled_missing_columns"):
                tip = tr_rcf("rcf.tooltip.missing_cols", table=rule.table_key, cols=", ".join(missing))
                scope_item.setForeground(QBrush(theme.color("error")))
                status_item.setForeground(QBrush(theme.color("error")))
                scope_item.setToolTip(tip)
                status_item.setToolTip(tip)
            elif not rule.enabled:
                status_item.setForeground(QBrush(theme.color("text2")))

            for col_idx, item in enumerate((name_item, scope_item, cond_item, fmt_item, status_item)):
                self.rules_table.setItem(row, col_idx, item)

        if 0 <= current < len(self._draft):
            self.rules_table.selectRow(current)
            self.rules_table.setCurrentCell(current, 0)
        elif self._draft:
            self.rules_table.selectRow(0)
            self.rules_table.setCurrentCell(0, 0)

    def _update_buttons(self):
        row = self._selected_row()
        has_sel = 0 <= row < len(self._draft)
        self.edit_btn.setEnabled(has_sel)
        self.dup_btn.setEnabled(has_sel)
        self.toggle_btn.setEnabled(has_sel)
        self.remove_btn.setEnabled(has_sel)
        self.up_btn.setEnabled(has_sel and row > 0)
        self.down_btn.setEnabled(has_sel and row < len(self._draft) - 1)
        if has_sel:
            self.toggle_btn.setText(tr_rcf("rcf.btn.disable" if self._draft[row].enabled else "rcf.btn.enable"))
        else:
            self.toggle_btn.setText(tr_rcf("rcf.btn.disable"))

    def _refresh_preview(self):
        table_key = self.preview_table_combo.currentData() or self._current_table_key
        info = self._catalog.get(table_key)
        if info is None:
            self.preview_table.setRowCount(0)
            self.preview_table.setColumnCount(0)
            self.preview_note.setText(tr_rcf("rcf.preview_missing", table=table_key))
            return

        shown_frame = info["shown_frame"]
        total_rows = len(shown_frame)
        total_data_cols = len(shown_frame.columns)
        if total_rows == 0 or total_data_cols == 0:
            self.preview_table.setRowCount(0)
            self.preview_table.setColumnCount(0)
            self.preview_note.setText(tr_rcf("rcf.preview_empty"))
            return

        dataset = self.project.tables[self.run.title]
        column_keys = info["column_keys"]
        compiled = compile_table_rules(self._draft, self.run.uid, table_key, column_keys)
        formats = Renderer(dataset.result_number_formats.get(self.run.slot, {}).get(table_key, {}))
        display_fn = result_display.renderer(self.run.method, self.run.options, table=table_key)
        manual_bgs = dataset.result_backgrounds.get(self.run.slot, {}).get(table_key, {})
        manual_texts = dataset.result_text_styles.get(self.run.slot, {}).get(table_key)
        metric_labels = (
            (shown_frame["Metric"] if "Metric" in shown_frame else shown_frame.index).to_numpy(copy=False)
            if display_fn is not None and "Value" in shown_frame
            else None
        )

        row_indices = _preview_row_indices(total_rows, self._active_row if table_key == self._current_table_key else 0)
        selected_cols = self._selected_columns if table_key == self._current_table_key else ()
        col_indices = _column_preview_indices(column_keys, self._draft, selected_cols)

        self.preview_note.setText(
            tr_rcf("rcf.preview_note", shown=len(row_indices), total=total_rows, table=info["caption"])
        )
        self.preview_table.setRowCount(len(row_indices))
        self.preview_table.setColumnCount(len(col_indices))
        self.preview_table.setHorizontalHeaderLabels([info["columns"][c][1] for c in col_indices])
        self.preview_table.setVerticalHeaderLabels([str(r + 1) for r in row_indices])

        for p_row, r in enumerate(row_indices):
            for p_col, c in enumerate(col_indices):
                value = shown_frame.index[r] if c == 0 else shown_frame.iat[r, c - 1]
                if c == 0 and isinstance(value, tuple):
                    text = " · ".join(_cell_display(part) for part in value)
                elif c > 0 and formats and (formatted := formats.text(c, value)) is not None:
                    text = formatted
                elif c > 0 and display_fn is not None:
                    col_name = shown_frame.columns[c - 1]
                    metric = metric_labels[r] if metric_labels is not None and col_name == "Value" else None
                    formatted = display_fn(col_name, value, metric)
                    text = formatted if formatted is not None else _cell_display(value)
                else:
                    text = _cell_display(value)

                item = QTableWidgetItem(text)
                rule_style = match_compiled(compiled[c], value) if compiled else None
                manual_bg = manual_bgs.get((r, c))
                bg = manual_bg or (rule_style.background if rule_style is not None else None)
                mstyle = manual_texts.style_at(c, r) if manual_texts else {}

                if bg:
                    item.setBackground(QBrush(QColor(bg)))
                if "color" in mstyle:
                    item.setForeground(QBrush(QColor(mstyle["color"])))
                elif rule_style is not None and rule_style.text_color:
                    item.setForeground(QBrush(QColor(rule_style.text_color)))
                elif bg:
                    item.setForeground(QBrush(QColor(text_on_background(bg))))
                elif c == 0:
                    item.setForeground(QBrush(theme.color("text2")))

                if mstyle.get("bold") or (rule_style is not None and rule_style.bold and "bold" not in mstyle):
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)

                if c > 0 and isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                else:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.preview_table.setItem(p_row, p_col, item)

        self.preview_table.resizeColumnsToContents()
        for col_idx in range(self.preview_table.columnCount()):
            if self.preview_table.columnWidth(col_idx) > 260:
                self.preview_table.setColumnWidth(col_idx, 260)

    def _add_rule(self):
        self.banner.hide()
        target_table = self.preview_table_combo.currentData() or self._current_table_key
        if target_table not in self._catalog and self._catalog:
            target_table = next(iter(self._catalog))
        editor = ResultRuleEditor(
            self._catalog,
            default_table_key=target_table,
            preselected_columns=self._selected_columns if target_table == self._current_table_key else (),
            default_name=tr_rcf("rcf.editor.default_name", index=len(self._draft) + 1),
            decimal_mark=self._decimal_mark,
            analysis_id=self.run.uid,
            parent=self,
        )
        try:
            if editor.exec() == QDialog.DialogCode.Accepted and editor.rule() is not None:
                self._draft.append(editor.rule())
                self._refresh_all(select_row=len(self._draft) - 1)
        finally:
            editor.deleteLater()

    def _edit_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        editor = ResultRuleEditor(
            self._catalog,
            default_table_key=self._draft[row].table_key,
            rule=self._draft[row],
            decimal_mark=self._decimal_mark,
            analysis_id=self.run.uid,
            parent=self,
        )
        try:
            if editor.exec() == QDialog.DialogCode.Accepted and editor.rule() is not None:
                self._draft[row] = editor.rule()
                self._refresh_all(select_row=row)
        finally:
            editor.deleteLater()

    def _duplicate_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        src = self._draft[row]
        copy_rule = validate_rule(
            replace(src, rule_id="", name=f"{src.name} ({len(self._draft) + 1})"),
            default_analysis_id=self.run.uid,
        )
        self._draft.insert(row + 1, copy_rule)
        self._refresh_all(select_row=row + 1)

    def _toggle_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        self._draft[row] = replace(self._draft[row], enabled=not self._draft[row].enabled)
        self._refresh_all(select_row=row)

    def _move_selected(self, delta):
        row = self._selected_row()
        target = row + delta
        if not (0 <= row < len(self._draft) and 0 <= target < len(self._draft)):
            return
        self.banner.hide()
        self._draft[row], self._draft[target] = self._draft[target], self._draft[row]
        self._refresh_all(select_row=target)

    def _remove_selected(self):
        row = self._selected_row()
        if not 0 <= row < len(self._draft):
            return
        self.banner.hide()
        del self._draft[row]
        self._refresh_all(select_row=min(row, len(self._draft) - 1))

    def _apply(self):
        dataset = self.project.tables.get(self.run.title)
        live_run = next((item for item in self.project.runs if item.uid == self.run.uid), None)
        if dataset is None or live_run is None or self.project.frozen(live_run):
            self.banner.setText(tr_rcf("rcf.err.locked_or_missing"))
            self.banner.show()
            return
        self._applied_rules = tuple(self._draft)
        self.accept()

    def rules(self):
        return self._applied_rules


class ResultConditionalFormattingController(QObject):
    """Coordinates Change → Conditional formatting… for open result tables."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def can_open(self):
        w = self.window
        if w.busy() or w.gallery is not None or not w.selected or w.selected[0] != "result":
            return False
        if w.result_tabs is None:
            return False
        index = w.selected[1]
        if not 0 <= index < len(w.project.runs):
            return False
        run = w.project.runs[index]
        if w.project.frozen(run) or run.result is None or not run.result.tables:
            return False
        return True

    def current_target(self):
        if not self.can_open():
            return None
        w = self.window
        run = w.project.runs[w.selected[1]]
        tables = tuple(run.result.tables)
        pos = max(0, min(w.result_tabs.currentIndex(), len(tables) - 1))
        return run, tables[pos], w.result_tabs.widget(pos)

    def edit_current(self):
        target = self.current_target()
        if target is None:
            return
        from .sheet import selection_box

        w = self.window
        run, table_key, view = target
        box = selection_box(view)
        selected_cols = ()
        active_row = 0
        if box is not None:
            top, left, _bottom, right = box
            active_row = top
            model = view.model()
            keys = model.column_keys
            selected_cols = tuple(keys[col] for col in range(left, right + 1) if 0 <= col < len(keys))

        dialog = ResultConditionalFormattingDialog(
            w.project,
            run,
            current_table_key=table_key,
            selected_columns=selected_cols,
            active_row=active_row,
            parent=w,
        )
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.rules() is None:
                return
            changed = w.project.set_result_conditional_formats(
                run.title,
                run.slot,
                dialog.rules(),
                analysis_id=run.uid,
            )
        finally:
            dialog.deleteLater()

        if changed:
            self.refresh_run_views(run)
            w.status(tr_rcf("rcf.status_updated"))
        w.update_title()
        w.update_actions()

    def refresh_run_views(self, run):
        w = self.window
        if w.result_tabs is None or run.result is None:
            return
        dataset = w.project.tables[run.title]
        rules = dataset.result_conditional_formats.get(run.slot, ())
        for idx, table_key in enumerate(run.result.tables):
            view = w.result_tabs.widget(idx)
            if view is not None and hasattr(view, "set_conditional_rules"):
                view.set_conditional_rules(rules, analysis_id=run.uid, table_key=table_key)
