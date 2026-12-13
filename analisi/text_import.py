"""Preview and filter UTF-8 delimited data before worksheet type inference."""
import csv
import operator
import re
from array import array
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from io import StringIO

from .data import MAX_CELLS, MAX_COLUMNS, MAX_ENTRY, _table, decimal_comma, delimited_reader


TEXT_SUFFIXES = frozenset({".csv", ".tsv", ".txt"})
DELIMITERS = {"Automatic": None, "Comma": ",", "Semicolon": ";", "Tab": "\t"}
DECIMAL_MARKS = {"Automatic": None, "Dot": ".", "Comma": ","}


class ImportCancelled(Exception):
    """Reading or filtering stopped because the person pressed Cancel."""


def read_text_bytes(path):
    """The bytes of a text file (read only, never written) and their UTF-8 text."""
    with path.open("rb") as handle:
        content = handle.read(MAX_ENTRY + 1)
    if len(content) > MAX_ENTRY:
        raise ValueError("Input file exceeds 32 MiB.")
    return content, decode_text(content)


def decode_text(content):
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("Save the text file with UTF-8 encoding before importing it.") from error


def read_text_file(path):
    return read_text_bytes(path)[1]


COMPARISONS = {"lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge,
               "num_eq": operator.eq, "num_ne": operator.ne}
CONDITION_KINDS = ("start", "end", "omit")
TESTS = ("eq", "ne", "contains", "empty", "filled", *COMPARISONS)


def _column_position(key, header, width):
    if isinstance(key, str):
        if header.count(key) != 1:
            raise ValueError("The filter column is missing or ambiguous. Check the row conditions.")
        return header.index(key)
    if not 0 <= key < width:
        raise ValueError("The filter column is missing or ambiguous. Check the row conditions.")
    return key


@dataclass(frozen=True)
class RowCondition:
    kind: str
    column: str | int  # Unique header or zero-based file position.
    operator: str
    value: str = ""

    def __post_init__(self):
        named = isinstance(self.column, str) and 0 < len(self.column.strip()) <= 1000
        numbered = type(self.column) is int and 0 <= self.column < MAX_CELLS
        if (self.kind not in CONDITION_KINDS or self.operator not in TESTS or not (named or numbered)
                or not isinstance(self.value, str) or len(self.value) > 200):
            raise ValueError("Invalid row condition.")
        if self.operator not in ("empty", "filled") and not self.value.strip():
            raise ValueError("Enter a value for the row condition.")

    def predicate(self, header, width, options, comma):
        column = _column_position(self.column, header, width)
        compare = COMPARISONS.get(self.operator)
        expected = self.value.strip()
        missing = options.missing_code.strip()

        def number(text):
            try:
                result = Decimal(decimal_comma(text) if comma else text)
            except InvalidOperation:
                return None
            return result if result.is_finite() else None

        if compare:
            expected = number(expected)
            if expected is None:
                raise ValueError("Enter a finite number for the row condition.")

        def matches(row):
            value = row[column] if column < len(row) else ""
            value = filtered_field(value, options, missing)[0].strip()
            if compare:
                actual = number(value)
                return actual is not None and compare(actual, expected)
            if self.operator == "empty":
                return not value
            if self.operator == "filled":
                return bool(value)
            if self.operator == "contains":
                return expected in value
            return value == expected if self.operator == "eq" else value != expected

        return matches


@dataclass(frozen=True)
class Placement:
    """Rearrange the filtered rectangle before inferring types. Linked inputs are in original read order."""
    mode: str = "keep"
    count: int = 1
    block_rows: int = 0
    skip_empty: bool = False
    inputs: tuple[str | int, ...] = ()

    def __post_init__(self):
        limit = MAX_COLUMNS if self.mode == "rows" else MAX_CELLS if self.mode == "columns" else 1
        if (self.mode not in ("keep", "transpose", "rows", "columns")
                or type(self.count) is not int or not 1 <= self.count <= limit
                or type(self.block_rows) is not int or not 0 <= self.block_rows <= MAX_CELLS
                or self.block_rows and self.mode != "rows" or type(self.skip_empty) is not bool
                or not isinstance(self.inputs, tuple) or len(self.inputs) > MAX_COLUMNS
                or any(not (type(key) is int and 0 <= key < MAX_CELLS or
                            isinstance(key, str) and 0 < len(key.strip()) <= 1000) for key in self.inputs)
                or len(set(self.inputs)) != len(self.inputs)):
            raise ValueError("Invalid row or column arrangement.")

    def resolve(self, header, width, cancel):
        """Resolve the saved inputs in one pass, including duplicate or moved headers."""
        problem = "A linked input column is missing or ambiguous. Review the saved column order."
        positions = {key: key if isinstance(key, int) else None for key in self.inputs}
        for index, value in enumerate(header):
            if cancel is not None and not index % 4096 and cancel():
                raise ImportCancelled
            name = value.strip()
            if name in positions:
                if positions[name] is not None:
                    raise ValueError(problem)
                positions[name] = index
        columns = tuple(positions.values())
        if any(col is None or col >= width for col in columns) or len(set(columns)) != len(columns):
            raise ValueError(problem)
        return columns


@dataclass(frozen=True)
class ImportOptions:
    header: bool = True
    first_row: int = 1
    last_row: int | None = None
    skip_rows: int = 0
    first_column: int = 1
    last_column: int | None = None
    skip_columns: int = 0
    decimal: str = "Automatic"
    missing_code: str = ""
    mark_excluded: bool = False
    leading_star: bool = False  # Existing links only recognise a trailing star.
    row_conditions: tuple[RowCondition, ...] = ()
    unstack: tuple[str | int, str | int] | None = None  # Data and group columns in the original records.
    placement: Placement | None = None

    def __post_init__(self):
        if self.placement is not None:
            if not isinstance(self.placement, Placement):
                raise ValueError("Invalid row or column arrangement.")
            if self.unstack is not None:
                if any(not isinstance(key, str) or not re.fullmatch(r"-?[0-9]{1,100}", key)
                       for key in self.placement.inputs):
                    raise ValueError("Invalid row or column arrangement.")
            elif not self.header and any(isinstance(key, str) for key in self.placement.inputs):
                raise ValueError("Invalid row or column arrangement.")
        if self.unstack is not None:
            if not isinstance(self.unstack, tuple) or len(self.unstack) != 2:
                raise ValueError("Choose distinct data and group columns.")
            for key in self.unstack:
                if not ((type(key) is int and 0 <= key < MAX_CELLS) or
                        (self.header and isinstance(key, str) and 0 < len(key.strip()) <= 1000)):
                    raise ValueError("The filter column is missing or ambiguous. Check the row conditions.")
            if self.unstack[0] == self.unstack[1]:
                raise ValueError("Choose distinct data and group columns.")


@dataclass(frozen=True)
class Selection:
    rows: range | array
    columns: range | tuple[int, ...]
    groups: tuple[array, ...] = ()
    first_group: int = 0
    data_column: int = 0

    @property
    def virtual(self):
        return bool(self.groups)

    def headers(self, records, options):
        if self.groups:
            return [str(self.first_group + i) for i in self.columns]
        return records[0] if options.header else ()

    def field(self, records, row, column):
        """One original field, or a gap in the rectangle of indexed groups."""
        if self.groups:
            indices = self.groups[column]
            if row >= len(indices):
                return ""
            row, column = indices[row], self.data_column
        record = records[row]
        return record[column] if column < len(record) else ""


@dataclass(frozen=True)
class PlacedSelection:
    """Map an output cell to its source on demand, including the final, partly filled block."""
    source: Selection
    placement: Placement
    rows: range
    columns: range
    virtual = True

    def headers(self, records, options):
        return [f"Column {col + 1}" for col in self.columns]

    def field(self, records, row, column):
        mode, count = self.placement.mode, self.placement.count
        if mode == "transpose":
            i, j = column, row
        else:
            if mode == "columns":
                index = column * count + row
            else:
                block, within = divmod(column, count)
                index = (block * len(self.rows) + row) * count + within
            i, j = divmod(index, len(self.source.columns))
            if i >= len(self.source.rows):
                return ""
        return self.source.field(records, self.source.rows[i], self.source.columns[j])


def _placed(selection, placement):
    height, width = len(selection.rows), len(selection.columns)
    if not height:
        raise ValueError("The row conditions leave no data to import.")
    size = height * width
    if placement.mode == "transpose":
        height, width = width, height
    elif placement.mode == "columns":
        height = min(placement.count, size)
        width = (size + height - 1) // height
    else:
        count = placement.count
        height = (size + count - 1) // count
        if placement.block_rows:
            height = min(height, placement.block_rows)
        # A partial final block extends only as far as its last occupied column.
        blocks, remainder = divmod(size, height * count)
        width = blocks * count + min(remainder, count)
    if width > MAX_COLUMNS:
        raise ValueError(f"Choose no more than {MAX_COLUMNS} columns.")
    if width * height > MAX_CELLS:
        raise ValueError("The arranged data exceed the worksheet size limit.")
    return PlacedSelection(selection, placement, range(height), range(width))


def filtered_field(value, options, missing):
    """Apply file markers before column type inference, including in the preview."""
    marked = False
    if options.mark_excluded:
        if value.rstrip().endswith("*"):
            value = value.rstrip()[:-1].rstrip()
            marked = True
        if options.leading_star and value.lstrip().startswith("*"):
            value = value.lstrip()[1:].lstrip()
            marked = True
    if missing and value.strip() == missing:
        return "", False
    return value, marked and bool(value.strip())


def _positions(total, first, last, skip, axis):
    if skip < 0:
        raise ValueError(f"The number of {axis}s to skip must be zero or more.")
    if not total and first == 1 and last is None:
        return range(0)
    stop = total if last is None else last
    if not 1 <= first <= stop <= total:
        raise ValueError(f"Choose a {axis} range between 1 and {total}.")
    return range(first - 1, stop, skip + 1)


@dataclass
class TextImport:
    records: list[list[str]]
    width: int
    delimiter: str

    @classmethod
    def parse(cls, content, suffix, delimiter="Automatic", *, cancel=None):
        """``cancel``: an optional callable, asked every few thousand records, that stops the reading."""
        if delimiter not in DELIMITERS:
            raise ValueError("Choose a delimiter from the list.")
        reader = delimited_reader(StringIO(content, newline=""), suffix, DELIMITERS[delimiter], strict=True)
        records, width = [], 0
        try:
            for row in reader:
                width = max(width, len(row))
                if max(1, width) * (len(records) + 1) > MAX_CELLS:
                    raise ValueError("The text file exceeds the worksheet size limit.")
                if cancel is not None and not len(records) % 4096 and cancel():
                    raise ImportCancelled
                records.append(row)
        except csv.Error as error:
            raise ValueError("Could not read the delimited file. Check the quoted fields.") from error
        if not width:
            raise ValueError("The file contains no delimited data.")
        return cls(records, width, reader.dialect.delimiter)

    def plan(self, options, *, cancel=None):
        selected = self._rows(options, cancel)
        placement = options.placement
        if options.unstack is not None:
            selection = self._unstack(options, selected, cancel)
            if placement and placement.inputs and tuple(selection.headers(self.records, options)) != placement.inputs:
                raise ValueError("The group numbers changed. Choose Change source… to review the layout.")
        else:
            if placement and placement.inputs:
                columns = placement.resolve(self.records[0] if options.header else (), self.width, cancel)
            else:
                columns = _positions(self.width, options.first_column, options.last_column,
                                     options.skip_columns, "column")
            if len(columns) > MAX_COLUMNS:
                raise ValueError(f"Choose no more than {MAX_COLUMNS} columns.")
            selection = Selection(selected, columns)
        if placement is None:
            return selection
        if placement.skip_empty:
            missing = options.missing_code.strip()
            keep = array("I")
            for i, row in enumerate(selection.rows):
                if cancel is not None and not i % 4096 and cancel():
                    raise ImportCancelled
                if any(filtered_field(selection.field(self.records, row, col), options, missing)[0].strip()
                       for col in selection.columns):
                    keep.append(row)
            if not keep:
                raise ValueError("The row conditions leave no data to import.")
            selection = replace(selection, rows=keep)
        return selection if placement.mode == "keep" else _placed(selection, placement)

    def _rows(self, options, cancel):
        header = int(options.header)
        rows = _positions(len(self.records) - header, options.first_row, options.last_row, options.skip_rows, "row")
        positions = range(rows.start + header, rows.stop + header, rows.step)
        if not options.row_conditions:
            return positions
        names = [name.strip() for name in self.records[0]] if header else []
        comma = self.decimal_mark(options) == ","
        checks = {rule.kind: rule.predicate(names, self.width, options, comma)
                  for rule in options.row_conditions}
        start, end, omit = (checks.get(key) for key in CONDITION_KINDS)
        selected = array("I")
        # Boundaries include their matching records. Apply the stride only to surviving rows.
        eligible = 0
        for i in range(positions.start, positions.stop):
            if cancel is not None and not (i - positions.start) % 4096 and cancel():
                raise ImportCancelled
            row = self.records[i]
            if start:
                if not start(row):
                    continue
                start = None
            if not omit or not omit(row):
                if not eligible % positions.step:
                    selected.append(i)
                eligible += 1
            if end and end(row):
                end = None
                break
        if start or end:
            raise ValueError("No row matches the start condition." if start else "No row matches the end condition.")
        if not selected:
            raise ValueError("The row conditions leave no data to import.")
        return selected

    def _unstack(self, options, rows, cancel):
        """Keep only offsets during preview. Bound even very sparse group numbers before allocating gaps."""
        names = [name.strip() for name in self.records[0]] if options.header else []
        data, group = (_column_position(key, names, self.width) for key in options.unstack)
        if data == group:
            raise ValueError("Choose distinct data and group columns.")
        if not rows:
            raise ValueError("The row conditions leave no data to import.")
        missing = options.missing_code.strip()
        offsets = {}
        low = high = height = 0
        for i, index in enumerate(rows):
            if cancel is not None and not i % 4096 and cancel():
                raise ImportCancelled
            row = self.records[index]
            raw = row[group].strip() if group < len(row) else ""
            if raw == missing or not re.fullmatch(r"[+-]?[0-9]{1,100}", raw):
                raise ValueError(f"Expected an integer group number in data row {index + 1 - int(options.header)}.")
            key = int(raw)
            if key not in offsets:
                low = min(low, key) if offsets else key
                high = max(high, key) if offsets else key
                width = high - low + 1
                if width > MAX_COLUMNS:
                    raise ValueError(f"Choose no more than {MAX_COLUMNS} columns.")
                offsets[key] = array("I")
            bucket = offsets[key]
            bucket.append(index)
            height = max(height, len(bucket))
            if width * height > MAX_CELLS:
                raise ValueError("The grouped data exceed the worksheet size limit.")
        groups = tuple(offsets.get(k, array("I")) for k in range(low, high + 1))
        return Selection(range(height), range(width), groups, low, data)

    def decimal_mark(self, options):
        if options.decimal not in DECIMAL_MARKS:
            raise ValueError("Choose a decimal separator from the list.")
        return DECIMAL_MARKS[options.decimal] or ("," if self.delimiter == ";" else ".")

    def fields(self, options, selection, *, limit=None, columns=None, cancel=None):
        """Return string values and exclusion coordinates in destination order."""
        rows, columns = selection.rows, selection.columns if columns is None else columns
        if limit is not None:
            rows, columns = rows[:limit[0]], columns[:limit[1]]
        missing = options.missing_code.strip()
        values, excluded = [], []
        for row_index, row in enumerate(rows):
            if cancel is not None and not row_index % 4096 and cancel():
                raise ImportCancelled
            if not selection.virtual and isinstance(columns, range) and not (options.mark_excluded or missing):
                record = self.records[row][columns.start:columns.stop:columns.step]
                if len(record) < len(columns):
                    record.extend([""] * (len(columns) - len(record)))
                values.append(record)
                continue
            record = []
            for column_index, column in enumerate(columns):
                value = selection.field(self.records, row, column)
                if options.mark_excluded or missing:
                    value, marked = filtered_field(value, options, missing)
                    if marked:
                        excluded.append((row_index, column_index))
                record.append(value)
            values.append(record)
        return values, excluded

    def table(self, options, *, limit=None, columns=None, cancel=None, selection=None):
        """The filtered frame. ``columns`` (0-based file positions) replaces the column range of ``options``:
        a linked worksheet finds its columns by header. ``cancel`` as in ``parse``."""
        if selection is None:
            selection = self.plan(options, cancel=cancel)
        columns = selection.columns if columns is None else columns
        if limit is not None:
            columns = columns[:limit[1]]
        header = selection.headers(self.records, options)
        names = [header[col] if col < len(header) and header[col].strip() else f"Column {col + 1}"
                 for col in columns]
        decimal_mark = self.decimal_mark(options)
        values, excluded = self.fields(options, selection, columns=columns, limit=limit, cancel=cancel)
        frame = _table(names, values, decimal_mark=decimal_mark)
        if excluded:
            frame.attrs["excluded"] = excluded
        return frame
