"""Ordered project metadata and table-linked Info sheets."""

from collections import ChainMap
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import math
import re
from uuid import uuid4

from .info_typography import note_alignments, note_colors, note_links, note_typography
from .sheet_metadata import KINDS
from .text_markup import validate_spans


MAX_INFO_SHEETS = 500
MAX_INFO_FIELDS = 500
MAX_INFO_NAME = 160
MAX_INFO_VALUE = 8192
MAX_INFO_NOTES = 256 * 1024
MAX_NOTE_STYLES = 4096
NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE = 1, 2, 4
NOTE_STYLE_MASK = NOTE_BOLD | NOTE_ITALIC | NOTE_UNDERLINE
BASE_NOTE_COLORS = frozenset({"yellow", "orange", "blue", "steel"})
NOTE_PAPER_ACCENTS = frozenset({"red", "purple"})
NOTE_COLORS = BASE_NOTE_COLORS | {"green"} | NOTE_PAPER_ACCENTS
DEFAULT_INFO_FIELDS = ("Experiment Date", "Experiment ID", "Notebook ID", "Project", "Experimenter", "Protocol")
_INVALID_TEXT = re.compile(r"[\x00\ud800-\udfff]")


def _text(value, limit):
    return isinstance(value, str) and len(value) <= limit and not _INVALID_TEXT.search(value)


def read_note_append(path, current):
    """Read a UTF-8 note that fits after the editor's current, possibly unsaved text."""
    separator = "\n\n" if current else ""
    available = MAX_INFO_NOTES - len(current) - len(separator)
    with Path(path).open(encoding="utf-8-sig") as stream:
        text = stream.read(max(0, available) + 1)
    if not text:
        return ""
    if len(text) > available:
        raise ValueError("Info notes exceed the size limit.")
    if _INVALID_TEXT.search(text):
        raise ValueError("Info notes contain invalid text.")
    return separator + text


def _note_styles(styles, text_length):
    if not isinstance(styles, (list, tuple)) or len(styles) > MAX_NOTE_STYLES:
        raise ValueError("Invalid Info note formatting.")
    spans, previous_end = [], 0
    for span in styles:
        if (not isinstance(span, (list, tuple)) or len(span) != 3
                or any(type(value) is not int for value in span)):
            raise ValueError("Invalid Info note formatting.")
        start, end, mask = span
        if not previous_end <= start < end <= text_length or not 1 <= mask <= NOTE_STYLE_MASK:
            raise ValueError("Invalid Info note formatting.")
        if spans and start == previous_end and mask == spans[-1][2]:
            spans[-1] = spans[-1][0], end, mask
        else:
            spans.append((start, end, mask))
        previous_end = end
    return tuple(spans)


@dataclass(frozen=True)
class NoteLayout:
    """Whole-note paragraph measurements in inches. A zero tab uses the editor default."""
    left: float = 0
    right: float = 0
    first: float = 0
    tab: float = 0
    spacing: float = 1
    wrap: bool = True

    def __post_init__(self):
        if (type(self.wrap) is not bool
                or any(type(v) not in (int, float) or not -4 <= v <= 4
                       for v in (self.left, self.right, self.first, self.tab, self.spacing))
                or min(self.left, self.right, self.tab) < 0 or self.first < -self.left
                or self.left + self.right + max(0, self.first) > 5
                or 0 < self.tab < .05 or self.spacing < 1):
            raise ValueError("Invalid Info note layout.")


@dataclass(frozen=True)
class NoteAppearance:
    position: tuple[float, float] | None = None
    collapsed_position: tuple[float, float] | None = None
    size: tuple[int, int] | None = None
    color: str | None = None
    collapsed: bool = False

    def __post_init__(self):
        for field_name in ("position", "collapsed_position"):
            point = getattr(self, field_name)
            if point is None:
                continue
            if (not isinstance(point, (list, tuple)) or len(point) != 2
                    or any(type(value) not in (int, float) or not 0 <= value <= 1 for value in point)):
                raise ValueError("Invalid floating note position.")
            object.__setattr__(self, field_name, tuple(point))
        if self.size is not None:
            if (not isinstance(self.size, (list, tuple)) or len(self.size) != 2
                    or any(type(value) is not int or not 1 <= value <= 32768 for value in self.size)):
                raise ValueError("Invalid floating note size.")
            object.__setattr__(self, "size", tuple(self.size))
        if self.color is not None and (not isinstance(self.color, str) or self.color not in NOTE_COLORS):
            raise ValueError("Invalid floating note color.")
        if type(self.collapsed) is not bool:
            raise ValueError("Invalid floating note state.")


@dataclass(frozen=True)
class InfoWidths:
    panel: float = 0.4
    name: float = 0.5
    value: float = 0.5

    def __post_init__(self):
        if (any(type(x) not in (int, float) or not 0 <= x < math.inf
                for x in (self.panel, self.name, self.value)) or self.panel > 1):
            raise ValueError("Invalid Info sheet widths.")


@dataclass(frozen=True)
class InfoSelection:
    top: int
    left: int
    bottom: int
    right: int

    def __post_init__(self):
        if (any(type(n) is not int for n in (self.top, self.left, self.bottom, self.right))
                or not 0 <= self.top <= self.bottom < MAX_INFO_FIELDS
                or not 0 <= self.left <= self.right <= 1):
            raise ValueError("Invalid Info sheet selection.")


@dataclass(frozen=True)
class InfoSheet:
    title: str
    fields: tuple[tuple[str, str], ...] = ()
    notes: str = ""
    table: str | None = None
    uid: str = field(default_factory=lambda: uuid4().hex)
    note_styles: tuple[tuple[int, int, int], ...] = ()
    floating: bool = False
    use_constants: bool = True
    worksheet: str | None = None
    note_appearance: NoteAppearance | None = None
    widths: InfoWidths = field(default_factory=InfoWidths)
    selection: InfoSelection | None = None
    has_date_row: bool = False
    note_typography: tuple[tuple[int, int, str | None, float | None], ...] = ()
    note_colors: tuple[tuple[int, int, str], ...] = ()
    note_links: tuple[tuple[int, int, str], ...] = ()
    note_alignments: tuple[tuple[int, int, str], ...] = ()
    note_scripts: tuple[tuple[int, int, int], ...] = ()
    note_layout: NoteLayout = field(default_factory=NoteLayout)
    note_paragraphs: tuple[tuple[int, int, NoteLayout], ...] = ()

    def __post_init__(self):
        if not isinstance(self.note_layout, NoteLayout):
            raise ValueError("Invalid Info note layout.")
        if self.selection is not None and not isinstance(self.selection, InfoSelection):
            raise ValueError("Invalid Info sheet selection.")
        if not isinstance(self.widths, InfoWidths):
            raise ValueError("Invalid Info sheet widths.")
        if not _text(self.title, MAX_INFO_NAME) or not self.title.strip() or any(c in self.title for c in "\r\n"):
            raise ValueError("Enter a one-line Info sheet title of up to 160 characters.")
        if not isinstance(self.uid, str) or not re.fullmatch(r"[0-9a-f]{32}", self.uid):
            raise ValueError("Invalid Info sheet identifier.")
        if self.table is not None and (not isinstance(self.table, str) or not self.table):
            raise ValueError("Invalid linked data table.")
        if type(self.floating) is not bool or type(self.use_constants) is not bool or type(self.has_date_row) is not bool:
            raise ValueError("Invalid Info sheet options.")
        if self.note_appearance is not None and (not self.floating or not isinstance(self.note_appearance, NoteAppearance)):
            raise ValueError("Invalid floating note appearance.")
        if self.worksheet is not None:
            if not isinstance(self.worksheet, str):
                raise ValueError("Invalid linked worksheet.")
            kind, separator, identifier = self.worksheet.partition(":")
            if (not separator or not identifier or not self.floating or kind not in KINDS - {"data"}
                    or kind == "layout" and not identifier.isdecimal()):
                raise ValueError("Invalid linked worksheet.")
        if not _text(self.notes, MAX_INFO_NOTES):
            raise ValueError("Info notes exceed the size limit or contain invalid text.")
        object.__setattr__(self, "note_styles", _note_styles(self.note_styles, len(self.notes)))
        object.__setattr__(self, "note_typography", note_typography(self.note_typography, len(self.notes), MAX_NOTE_STYLES))
        object.__setattr__(self, "note_colors", note_colors(self.note_colors, len(self.notes), MAX_NOTE_STYLES))
        object.__setattr__(self, "note_links", note_links(self.note_links, len(self.notes), MAX_NOTE_STYLES))
        object.__setattr__(self, "note_alignments", note_alignments(self.note_alignments, self.notes, MAX_NOTE_STYLES))
        if not isinstance(self.note_paragraphs, (tuple, list)) or len(self.note_paragraphs) > MAX_NOTE_STYLES:
            raise ValueError("Invalid Info paragraph measurements.")
        count = self.notes.count("\n") + 1
        end = 0
        paragraphs = []
        for run in self.note_paragraphs:
            if not isinstance(run, (tuple, list)) or len(run) != 3:
                raise ValueError("Invalid Info paragraph range.")
            start, stop, layout = run
            if (type(start) is not int or type(stop) is not int or not end <= start < stop <= count
                    or not isinstance(layout, NoteLayout) or layout.wrap != self.note_layout.wrap):
                raise ValueError("Invalid Info paragraph layout.")
            end = stop
            if layout == self.note_layout:
                continue
            if paragraphs and paragraphs[-1][1:] == (start, layout):
                start = paragraphs.pop()[0]
            paragraphs.append((start, stop, layout))
        object.__setattr__(self, "note_paragraphs", tuple(paragraphs))
        scripts = validate_spans(self.notes, self.note_scripts, limit=MAX_NOTE_STYLES)
        object.__setattr__(self, "note_scripts", tuple(map(tuple, scripts)))
        if (not isinstance(self.fields, (list, tuple)) or len(self.fields) > MAX_INFO_FIELDS
                or any(not isinstance(pair, (list, tuple)) or len(pair) != 2
                       or not _text(pair[0], MAX_INFO_NAME) or not _text(pair[1], MAX_INFO_VALUE)
                       or any(c in pair[0] for c in "\r\n") for pair in self.fields)):
            raise ValueError("Invalid Info constants or field size.")
        object.__setattr__(self, "fields", tuple(tuple(pair) for pair in self.fields))

    @classmethod
    def new(cls, title, table=None):
        return cls(title, tuple((name, date.today().isoformat() if index == 0 else "")
                                for index, name in enumerate(DEFAULT_INFO_FIELDS)), table=table, has_date_row=True)

    def floats_on(self, sheet_key):
        if not self.floating:
            return False
        if sheet_key.startswith("data:"):
            return self.table == sheet_key[5:]
        return self.worksheet == sheet_key


def validate_info_sheets(sheets, tables):
    if len(sheets) > MAX_INFO_SHEETS or len({sheet.uid for sheet in sheets}) != len(sheets):
        raise ValueError("Invalid Info sheet count or duplicate identifier.")
    if any(sheet.table is not None and sheet.table not in tables for sheet in sheets):
        raise ValueError("An Info sheet references an unknown data table.")


def info_contexts(sheets):
    """Share global constants across worksheets and overlay their local names."""
    scopes = {None: {}}
    for sheet in sheets:
        if not sheet.use_constants:
            continue
        target = scopes.setdefault(sheet.table, {})
        for label, value in sheet.fields:
            key = label.strip().casefold()
            if key:
                target[key] = None if key in target else value
    global_values = scopes[None]
    return {table: ChainMap(values, global_values) if table is not None else global_values
            for table, values in scopes.items()}


def table_info_context(sheets, table):
    """Compute the constant mapping for a single worksheet without building contexts for other tables."""
    global_values, local_values = {}, {}
    has_local = False
    for sheet in sheets:
        if not sheet.use_constants:
            continue
        if sheet.table is None:
            target = global_values
        elif sheet.table == table:
            target = local_values
            has_local = True
        else:
            continue
        for label, value in sheet.fields:
            key = label.strip().casefold()
            if key:
                target[key] = None if key in target else value
    return ChainMap(local_values, global_values) if has_local else global_values
