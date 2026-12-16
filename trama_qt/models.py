"""Virtual table models: a worksheet (editable) and a result table (read-only)."""
import numpy as np
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont

from analisi.conditional_formatting import compile_column_rules, match_compiled
from analisi.result_conditional_formatting import (
    INDEX_COLUMN,
    compile_table_rules,
    match_compiled as match_result_compiled,
)
from analisi.data import (EDITABLE_LEGACY_FIXED_VALUES, EDITABLE_LEGACY_XY, MAX_CELLS, MAX_COLUMNS, formula, formula_calculation_order,
                          formula_column_references)
from analisi.grid_headings import column_label, heading_bands
from analisi.i18n import tr
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_appearance import text_on_background
from analisi.worksheet_number_format import Renderer, edit_text
from analisi.worksheet_text import ALIGN, BOLD, COLOR, FONT, ITALIC, SIZE, UNDERLINE, TextStyles

from . import theme
from .strings import qt

SPARE_ROWS = 50


def display(value):
    """Unformatted cell text, with enough digits to read back the stored number."""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (float, np.floating)):
        return str(value).removesuffix(".0")
    return str(value)


def last_filled(values, origin, step):
    """Find the last occupied cell before a gap, using ordinary values rather than formatted text."""
    if not 0 <= origin < len(values):
        return origin
    walk = values[origin::step]
    missing = pd.isna(walk)
    if walk.dtype.kind in "OSU":
        missing |= np.fromiter((isinstance(value, str) and value == "" for value in walk),
                               dtype=bool, count=len(walk))
    count = int(missing.argmax()) if missing.any() else len(walk)
    return origin + max(0, count - 1) * step


def _numeric(series):
    return pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype)


def _mostly_numeric(series):
    """A result column that mixes labels and numbers (statistic / Value) is aligned like a number column."""
    if _numeric(series):
        return True
    values = series.dropna()
    if not len(values):
        return False
    numbers = sum(isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_))
                  for v in values)
    return numbers / len(values) >= 0.6


_ALIGNMENTS = {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
               "right": Qt.AlignmentFlag.AlignRight}


class TextStyleRoles:
    """Font, colour and alignment roles of the cells whose text has a style, shared by both table models.

    A style only changes how a cell is drawn: the number it shows, edits and copies is untouched. A font
    returned here sets just the attributes the style names, so the rest comes from the table font (and its
    zoom) through ``QFont.resolve``. ``text_scale`` carries the table zoom for an explicit size."""

    text_styles = TextStyles()
    text_scale = 1.0

    def _style(self, key, row):
        return self.text_styles.style_at(key, row) if self.text_styles else {}

    def cell_style(self, column, row):
        """The text style attributes of a cell (empty when everything is inherited): what a print or an export reads."""
        raise NotImplementedError

    def styled_font(self, style, excluded=False):
        """The font role of a cell: the style's attributes, plus the marks of an excluded value."""
        if not style and not excluded:
            return None
        cache = self.__dict__.setdefault("_font_cache", {})
        key = (tuple(style.items()), excluded, self.text_scale)
        font = cache.get(key)
        if font is None:
            font = cache[key] = QFont()
            if FONT in style:
                font.setFamily(style[FONT])
            if SIZE in style:
                font.setPointSizeF(style[SIZE] * self.text_scale)
            if style.get(BOLD):
                font.setBold(True)
            if style.get(ITALIC) or excluded:
                font.setItalic(True)
            if style.get(UNDERLINE):
                font.setUnderline(True)
            if excluded:
                font.setStrikeOut(True)
        return font

    def styled_alignment(self, style, numeric):
        horizontal = _ALIGNMENTS.get(style.get(ALIGN)) or (
            Qt.AlignmentFlag.AlignRight if numeric else Qt.AlignmentFlag.AlignLeft)
        return int(horizontal | Qt.AlignmentFlag.AlignVCenter)

    def styled_color(self, style):
        return QBrush(QColor(style[COLOR])) if COLOR in style else None

    def refresh_text(self, text_styles=None, scale=None):
        """Read the text styles again (or the zoom): the roles of every cell change, the cells themselves not."""
        if text_styles is not None:
            self.text_styles = text_styles
        if scale is not None:
            self.text_scale = scale
        if self.rowCount() and self.columnCount():
            roles = [Qt.ItemDataRole.FontRole, Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.TextAlignmentRole]
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1), roles)


def _column_accessor(series, column):
    array = series.array
    dtype = series.dtype
    if (hasattr(array, "_ndarray")
            and str(dtype) != "category"
            and not pd.api.types.is_datetime64_any_dtype(dtype)
            and not pd.api.types.is_timedelta64_dtype(dtype)):
        return ("ndarray", array._ndarray)
    if hasattr(array, "_data") and hasattr(array, "_mask"):
        return ("masked", array._data, array._mask)
    return ("iat", column)


class WorksheetModel(TextStyleRoles, QAbstractTableModel):
    """A data table as the window shows it, with calculated columns in worksheet order."""

    def __init__(self, dataset, edit, *, read_only=False, parent=None):
        super().__init__(parent)
        self.dataset = dataset
        self.edit = edit
        self.read_only = read_only
        self.pending = []  # Typed cells waiting for the editor to close (see ``setData``).
        self.formula_errors = {}
        self._compiled_rules = ()
        self._column_accessors = ()
        self._bg_cache_key = None
        self._bg_cache_value = None
        self.reload()

    def reload(self):
        """Read the table again. Same shape: cells change in place, so selection and the current cell stay."""
        before = (self.rowCount(), self.columnCount()) if hasattr(self, "frame") else None
        if not self.dataset.formulas and self.dataset.column_order is None:
            frame = self.dataset.raw
            formula_errors = {}
        else:
            try:
                frame = self.dataset.frame()
                if self.dataset.raw.attrs.get("xy_axis", {}).get("mode") in ("dates", "elapsed"):
                    x = self.dataset.raw.attrs["worksheet_roles"]["x"][0]
                    frame[x] = self.dataset.raw[x]
                formula_errors = {}
            except Exception:  # Broken calculated columns stay visible as errors instead of blank cells.
                frame, formula_errors = self._safe_frame()
        reset = before is None
        if reset or before != self._shape(frame):
            self.beginResetModel()
            reset = True
        self.frame = frame
        self.source_columns = len(self.dataset.raw.columns)
        self.calculated = {column for column, name in enumerate(frame.columns) if name in self.dataset.formulas}
        names = [f"ƒx   {name}" if column in self.calculated else str(name)
                 for column, name in enumerate(frame.columns)]
        self.bands, self.roles = heading_bands(frame, names, self.source_columns, self.dataset.table_format,
                                               calculated=self.calculated)
        self.title_columns = [column for column, (start, _, band, _) in enumerate(self.bands)
                              if column == start and band.startswith("Group ")]
        if not self.title_columns:
            self.title_columns = [column for column, (_, _, band, _) in enumerate(self.bands)
                                  if column not in self.calculated and band not in {"Row titles", "X"}]
        self.replicate_columns = [column for column in range(len(self.bands)) if self.is_replicate(column)]
        identities = current_ids(self.dataset.raw, self.dataset.formulas)
        self.column_tokens = [identities[name] for name in frame.columns]
        self._caption_source = None
        self.numeric = [_numeric(frame.iloc[:, index]) for index in range(len(frame.columns))]
        locks = set(self.dataset.locked_columns)
        self.locked = {column for column, source in enumerate(self.dataset.source_indices) if source in locks}
        self.excluded = self.dataset.worksheet_excluded
        self.formats = Renderer(self.dataset.displayed_number_formats)
        self.text_styles = self.dataset.text_styles
        self.formula_errors = formula_errors
        self._column_accessors = tuple(_column_accessor(frame.iloc[:, index], index) for index in range(len(frame.columns)))
        self._compiled_rules = compile_column_rules(self.dataset.conditional_formats, self.column_tokens)
        self._bg_cache_key = None
        self._bg_cache_value = None
        if reset:
            self.endResetModel()
        elif self.rowCount() and self.columnCount():
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1))
            self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.columnCount() - 1)

    def cell_style(self, column, row):
        return self._style(self.frame.columns[column], row) if 0 <= column < len(self.frame.columns) else {}

    def _safe_frame(self):
        dataset = self.dataset
        computed = dataset.raw.copy()
        masked_columns = {column for _, column in dataset.excluded} if dataset.formulas else set()
        for column in masked_columns:
            if 0 <= column < len(computed.columns):
                original = computed.iloc[:, column]
                if pd.api.types.is_integer_dtype(original):
                    computed.isetitem(column, original.convert_dtypes())
        if masked_columns:
            for row, column in dataset.excluded:
                if 0 <= row < len(computed) and 0 <= column < len(computed.columns):
                    computed.iat[row, column] = pd.NA
        try:
            order = formula_calculation_order(tuple(dataset.formulas.items()))
            cycle_error = None
        except Exception as exc:
            order = tuple(dataset.formulas)
            cycle_error = str(exc) or qt("qt.formula_cell_error")
        failed = {}
        for name in order:
            expr = dataset.formulas[name]
            refs = formula_column_references(expr, worksheet_columns=dataset.columns)
            dep_error = next((failed[ref] for ref in refs if ref in failed), None)
            if dep_error is not None:
                failed[name] = dep_error
                computed[name] = np.nan
                continue
            try:
                computed[name] = formula(computed, expr, info=dataset.info)
            except Exception as exc:
                failed[name] = str(exc) or cycle_error or name
                computed[name] = np.nan
        columns_data = {}
        for name in dataset.columns:
            if name in dataset.raw.columns:
                columns_data[name] = dataset.raw[name]
            elif name in computed.columns:
                columns_data[name] = computed[name]
            else:
                columns_data[name] = pd.Series(np.nan, index=dataset.raw.index)
        frame = pd.DataFrame(columns_data, index=dataset.raw.index)
        errors = {index: failed[name] for index, name in enumerate(frame.columns) if name in failed}
        return frame, errors

    def _cell_value(self, row, column):
        accessor = self._column_accessors[column]
        kind = accessor[0]
        if kind == "ndarray":
            return accessor[1][row]
        if kind == "masked":
            return pd.NA if accessor[2][row] else accessor[1][row]
        return self.frame.iat[row, column]

    def effective_background(self, row, column):
        if not self.in_frame(row, column):
            return None
        if manual := self.dataset.cell_backgrounds.get((row, self.frame.columns[column])):
            return manual
        if (row, column) in self.excluded or column in self.formula_errors:
            return None
        if column >= len(self._compiled_rules):
            return None
        rules = self._compiled_rules[column]
        if not rules:
            return None
        cache_key = (row, column)
        if self._bg_cache_key == cache_key:
            return self._bg_cache_value
        result = match_compiled(rules, self._cell_value(row, column))
        self._bg_cache_key = cache_key
        self._bg_cache_value = result
        return result

    def refresh_backgrounds(self):
        self._compiled_rules = compile_column_rules(self.dataset.conditional_formats, self.column_tokens)
        self._bg_cache_key = None
        self._bg_cache_value = None
        if self.rowCount() and self.columnCount():
            roles = [Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.ForegroundRole]
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1), roles)

    def refresh_formats(self):
        """Read the number formats again; selection, current cell and scrolling stay where they are."""
        self.formats = Renderer(self.dataset.displayed_number_formats)
        if self.rowCount() and self.columnCount():
            roles = [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole]
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1), roles)

    def _shape(self, frame):
        rows = len(frame) + (SPARE_ROWS if self.grows_rows() else 0)
        columns = len(frame.columns) + (1 if self.grows_columns() else 0)
        return rows, columns

    def grows_rows(self):
        fixed = self.dataset.table_format == EDITABLE_LEGACY_XY or self.dataset.table_format in EDITABLE_LEGACY_FIXED_VALUES
        return not self.read_only and not fixed

    def grows_columns(self):
        if self.dataset.table_format == "multivariable":
            width = len(self.dataset.raw.columns) + len(self.dataset.formulas) + 1
            return not self.read_only and width <= MAX_COLUMNS and width * len(self.dataset.raw) <= MAX_CELLS
        return self.grows_rows() and not self.dataset.formulas

    def rowCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self.frame) + (SPARE_ROWS if self.grows_rows() else 0)

    def columnCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self.frame.columns) + (1 if self.grows_columns() else 0)

    def in_frame(self, row, column):
        return row < len(self.frame) and column < len(self.frame.columns)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, column = index.row(), index.column()
        inside = self.in_frame(row, column)
        if role == Qt.ItemDataRole.ToolTipRole:
            return self.formula_errors[column] if inside and column in self.formula_errors else None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            if not inside:
                return ""
            if column in self.formula_errors:
                return qt("qt.formula_cell_error") if role == Qt.ItemDataRole.DisplayRole else ""
            value = self._cell_value(row, column)
            if self.formats and (text := self.formats.text(column, value)) is not None:
                # The cell shows the format; its editor starts from the stored, unrounded number.
                return text if role == Qt.ItemDataRole.DisplayRole else edit_text(value)
            return display(value)
        if role not in (Qt.ItemDataRole.TextAlignmentRole, Qt.ItemDataRole.ForegroundRole,
                        Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.FontRole):
            return None
        style = self._style(self.frame.columns[column], row) if inside else {}
        if role == Qt.ItemDataRole.TextAlignmentRole:
            numeric = column < len(self.numeric) and self.numeric[column]
            return self.styled_alignment(style, numeric)
        excluded = (row, column) in self.excluded
        if role == Qt.ItemDataRole.FontRole:
            return self.styled_font(style, excluded)
        background = self.effective_background(row, column)
        if role == Qt.ItemDataRole.ForegroundRole:
            if brush := self.styled_color(style):
                return brush
            if background:
                return QBrush(QColor(text_on_background(background)))
            if excluded or (inside and column in self.formula_errors):
                return QBrush(theme.color("error"))
            if column in self.calculated or column >= len(self.frame.columns):
                return QBrush(theme.color("accent_dark"))
            return None
        if background:
            return QBrush(QColor(background))
        if column in self.calculated:
            return QBrush(theme.color("panel2"))
        if not inside:
            return QBrush(theme.color("panel"))
        return None

    def band_label(self, column):
        band = self.bands[column][2]
        if band.startswith("Group "):
            return tr("shape.objects.group_number", number=band.removeprefix("Group "))
        return tr("setup.row_titles") if band == "Row titles" else band

    def group_title(self, column):
        columns = self.dataset.worksheet_titles.columns
        if columns is not self._caption_source:
            self._caption_source = columns
            self._captions = {}
            if columns:
                for c, token in enumerate(self.column_tokens):
                    if token in columns:
                        self._captions.setdefault(self.bands[c][0], columns[token])
        first, _, band, default = self.bands[column]
        if band == "Row titles" and default.casefold() in {"row title", "row titles"}:
            return qt("qt.row_title") if default.casefold() == "row title" else tr("setup.row_titles")
        if first in self._captions:
            return self._captions[first]
        if (column < 4 and len(self.frame.columns) >= 6
                and tuple(self.frame.columns[:6]) == ("Worksheet", "Source row", "Series", "Axis", "X", "Y")):
            keys = ("qt.xy_region_col_worksheet", "qt.xy_region_col_row",
                    "qt.xy_region_col_series", "qt.xy_region_col_axis")
            return qt(keys[column])
        return default

    def is_replicate(self, column):
        if not self.roles:
            return False
        first, stop, band, _ = self.bands[column]
        return stop - first > 1 and band.startswith("Group ") and self.roles[column].removeprefix("Y").isdigit()

    def subcolumn_key(self, column):
        first, _, band, _ = self.bands[column]
        return f"{band.removeprefix('Group ')}:Y{column - first + 1}"

    def subcolumn_label(self, column):
        if self.is_replicate(column):
            settings = self.dataset.worksheet_titles
            if settings.show_subtitles:
                first = self.bands[column][0]
                title = (settings.common.get(str(column - first + 1)) if settings.shared else
                         settings.individual.get(self.column_tokens[column]))
                if title:
                    return title
        return self.default_subcolumn_label(column)

    def default_subcolumn_label(self, column):
        role = self.roles[column] if self.roles else ""
        first, end, band, _ = self.bands[column]
        if band == "X" and role == "Error":
            return qt("qt.x_error_heading")
        if self.dataset.table_format == "XY with precomputed error" and band.startswith("Group "):
            from .xy_structure import field_label
            return field_label(role)
        if band == "X" and (axis := self.dataset.raw.attrs.get("xy_axis")):
            if axis["mode"] == "series":
                return qt("qt.xy_series_heading")
            from analisi.xy_axis import unit
            return qt("qt.xy_" + axis["mode"]) + " · " + qt("qt.xy_" + unit(axis))
        if end - first > 1 and band.startswith("Group ") and role.startswith("Y") and role[1:].isdigit():
            return f"{band.removeprefix('Group ')}:{role}"
        return role

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.ToolTipRole:
            role = Qt.ItemDataRole.DisplayRole
        if role != Qt.ItemDataRole.DisplayRole:
            if role == Qt.ItemDataRole.TextAlignmentRole and orientation == Qt.Orientation.Horizontal:
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return None
        if orientation == Qt.Orientation.Vertical:
            return str(section + 1)
        if section < len(self.bands):
            title = self.group_title(section)
            band = self.band_label(section)
            role = self.subcolumn_label(section)
            return "\n".join(filter(None, (band, title, role)))
        return column_label(section)

    def flags(self, index):
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if self.read_only or not index.isValid():
            return base
        column = index.column()
        if column in self.calculated:
            return base  # Calculated column.
        if column in self.locked:
            return base
        if column >= len(self.frame.columns) and not self.grows_columns():
            return base
        if index.row() >= len(self.frame) and not self.grows_rows():
            return base
        return base | Qt.ItemFlag.ItemIsEditable

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role != Qt.ItemDataRole.EditRole or not (self.flags(index) & Qt.ItemFlag.ItemIsEditable):
            return False
        if str(value) == self.data(index, Qt.ItemDataRole.EditRole):
            return False
        # Applied after the editor closes: the edit can grow or reload the table.
        self.pending.append((index.row(), index.column(), str(value)))
        QTimer.singleShot(0, self.flush_edits)
        return True

    def flush_edits(self):
        """Apply the typed cells now (the window calls this before it leaves the project tab)."""
        pending, self.pending = self.pending, []
        for row, column, text in pending:
            self.edit(row, column, text)


class FrameModel(TextStyleRoles, QAbstractTableModel):
    """A read-only result table; the row labels become the first column, as in the classic grid."""

    def __init__(self, frame, formatters=None, parent=None, *, backgrounds=None, number_formats=None,
                 text_styles=None, header_labels=None, result_display=None, cell_labels=None,
                 conditional_rules=(), analysis_id="", table_key=""):
        super().__init__(parent)
        self.text_styles = text_styles or TextStyles()
        self.frame = frame
        index_name = (frame.index.name if not isinstance(frame.index, pd.MultiIndex)
                      else " / ".join(str(name or "") for name in frame.index.names))
        self.index_title = str(index_name or "Row")
        self.default_index_title = not index_name
        self.formatters = formatters or {}
        self.backgrounds = backgrounds or {}
        self.cell_labels = cell_labels or {}
        self.header_labels = header_labels or {}
        self.result_display = result_display
        self.metric_labels = ((frame["Metric"] if "Metric" in frame else frame.index).to_numpy(copy=False)
                              if result_display is not None and "Value" in frame else None)
        self.formats = Renderer(number_formats)
        self.numeric = [_mostly_numeric(frame.iloc[:, index]) for index in range(len(frame.columns))]
        self.column_keys = (INDEX_COLUMN, *(str(col) for col in frame.columns))
        self._column_accessors = tuple(_column_accessor(frame.iloc[:, index], index) for index in range(len(frame.columns)))
        self._analysis_id = analysis_id
        self._table_key = table_key
        self._compiled_rules = compile_table_rules(conditional_rules, analysis_id, table_key, self.column_keys)
        self._rule_cache_key = None
        self._rule_cache_value = None

    def _raw_cell_value(self, row, column):
        if column == 0:
            return self.frame.index[row]
        kind, source = self._column_accessors[column - 1]
        if kind == "ndarray":
            return source[row]
        return source.iloc[row]

    def _rule_style(self, row, column):
        compiled = self._compiled_rules
        if not compiled:
            return None
        bucket = compiled[column]
        if not bucket:
            return None
        key = (row, column)
        if self._rule_cache_key == key:
            return self._rule_cache_value
        matched = match_result_compiled(bucket, self._raw_cell_value(row, column))
        self._rule_cache_key = key
        self._rule_cache_value = matched
        return matched

    def set_conditional_rules(self, rules, *, analysis_id="", table_key=""):
        aid = analysis_id or self._analysis_id
        tkey = table_key or self._table_key
        compiled = compile_table_rules(rules, aid, tkey, self.column_keys)
        if compiled == self._compiled_rules and aid == self._analysis_id and tkey == self._table_key:
            return
        self._analysis_id = aid
        self._table_key = tkey
        self._compiled_rules = compiled
        self._rule_cache_key = None
        self._rule_cache_value = None
        if self.rowCount() and self.columnCount():
            roles = [Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.FontRole]
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1), roles)

    def cell_style(self, column, row):
        style = self._style(column, row)
        if not self._compiled_rules or not (0 <= column < len(self._compiled_rules) and 0 <= row < len(self.frame)):
            return style
        rule_style = self._rule_style(row, column)
        if rule_style is None:
            return style
        merged = dict(style)
        if rule_style.bold and BOLD not in merged:
            merged[BOLD] = True
        if rule_style.text_color and COLOR not in merged:
            merged[COLOR] = rule_style.text_color
        return merged

    def effective_background(self, row, column):
        """Return the document fill, without the view's alternating row colors."""
        return self._result_fill(row, column, self._rule_style(row, column))

    def _result_fill(self, row, column, rule):
        return self.backgrounds.get((row, column)) or (rule.background if rule is not None else None)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.frame)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.frame.columns) + 1

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, column = index.row(), index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return self.display_text(row, column)
        style = self._style(column, row)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            numeric = column > 0 and self.numeric[column - 1]
            return self.styled_alignment(style, numeric)
        if role not in (
            Qt.ItemDataRole.FontRole,
            Qt.ItemDataRole.BackgroundRole,
            Qt.ItemDataRole.ForegroundRole,
        ):
            return None
        rule_style = self._rule_style(row, column)
        if role == Qt.ItemDataRole.FontRole:
            effective = style if (rule_style is None or not rule_style.bold or BOLD in style) else {**style, BOLD: True}
            return self.styled_font(effective)
        background = self._result_fill(row, column, rule_style)
        if background and role == Qt.ItemDataRole.BackgroundRole:
            return QBrush(QColor(background))
        if role == Qt.ItemDataRole.ForegroundRole and (brush := self.styled_color(style)):
            return brush
        if role == Qt.ItemDataRole.ForegroundRole and rule_style is not None and rule_style.text_color:
            return QBrush(QColor(rule_style.text_color))
        if background and role == Qt.ItemDataRole.ForegroundRole:
            return QBrush(QColor(text_on_background(background)))
        if role == Qt.ItemDataRole.BackgroundRole and row % 2:
            return QBrush(theme.color("panel2"))
        if role == Qt.ItemDataRole.ForegroundRole and column == 0:
            return QBrush(theme.color("text2"))
        return None

    def display_text(self, row, column):
        """The text on screen (Find in Cells reads it without creating a Qt index per cell)."""
        if (column and self.formats and self.frame.columns[column - 1] not in self.formatters
                and (text := self.formats.text(column, self.frame.iat[row, column - 1])) is not None):
            return text  # A column formatted by its analysis (ROC thresholds) keeps that renderer.
        if column and self.result_display is not None:
            name = self.frame.columns[column - 1]
            if name not in self.formatters:
                metric = self.metric_labels[row] if self.metric_labels is not None and name == "Value" else None
                formatted = self.result_display(name, self.frame.iat[row, column - 1], metric)
                if formatted is not None:
                    return formatted
        return self._cell_text(row, column, copying=False)

    def plain_text(self, row, column):
        """Keep stored numeric precision on the clipboard, including analysis-formatted columns."""
        return self._cell_text(row, column, copying=True)

    def _cell_text(self, row, column, *, copying):
        if column:
            name = self.frame.columns[column - 1]
            value = self.frame.iat[row, column - 1]
        else:
            name = self.index_title
            value = self.frame.index[row]
            if isinstance(value, tuple):
                return " · ".join(display(part) for part in value)
        if self.cell_labels and not copying:
            label = self.cell_labels.get(name if column else None)
            if label is not None:
                return label(display(value))
        formatter = self.formatters.get(name)
        if formatter is None or (copying and isinstance(value, (float, np.floating, int, np.integer))):
            return display(value)
        return formatter(value)

    def set_number_formats(self, number_formats):
        self.formats = Renderer(number_formats)
        if self.rowCount():
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1),
                                  [Qt.ItemDataRole.DisplayRole])

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.TextAlignmentRole and orientation == Qt.Orientation.Horizontal:
            right = section > 0 and self.numeric[section - 1]
            return int((Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
        if role != Qt.ItemDataRole.DisplayRole or orientation == Qt.Orientation.Vertical:
            return None
        title = self.plain_header(section)
        fallback = qt("qt.result_row") if section == 0 and self.default_index_title else title
        return self.header_labels.get(title, fallback)

    def plain_header(self, section):
        return self.index_title if section == 0 else str(self.frame.columns[section - 1])
