"""Recover editable text and character formatting from imported notes."""
from bisect import bisect_left, bisect_right
import re
from typing import NamedTuple

from .info import (MAX_INFO_NOTES, MAX_NOTE_STYLES, NOTE_BOLD, NOTE_COLORS, NOTE_ITALIC, NOTE_UNDERLINE,
                   NoteAppearance, NoteLayout, _text)
from .info_typography import NOTE_ALIGNMENTS, note_alignments, note_colors, note_font_size, note_links, note_typography, note_url
from .text_markup import SUBSCRIPT, SUPERSCRIPT
from .worksheet_text import COLOR, FONT, valid_value

WORKSHEET_NOTES = "legacy_worksheet_notes"
VIEW_NOTES = "legacy_view_notes"
_RANGE = re.compile(r"(0|[1-9][0-9]{0,5})(?:~(0|[1-9][0-9]{0,5}))?")
_INLINE = {"B": NOTE_BOLD, "I": NOTE_ITALIC, "U": NOTE_UNDERLINE}
_POINT = re.compile(r"(\d{1,5});(\d{1,5})", re.ASCII)


class ImportedNote(NamedTuple):
    text: str
    styles: tuple[tuple[int, int, int], ...] = ()
    appearance: NoteAppearance | None = None
    typography: tuple[tuple[int, int, str | None, float | None], ...] = ()
    colors: tuple[tuple[int, int, str], ...] = ()
    links: tuple[tuple[int, int, str], ...] = ()
    alignments: tuple[tuple[int, int, str], ...] = ()
    layout: NoteLayout = NoteLayout()
    paragraphs: tuple[tuple[int, int, NoteLayout], ...] = ()
    scripts: tuple[tuple[int, int, int], ...] = ()


def checked_text(value):
    if not _text(value, MAX_INFO_NOTES):
        raise ValueError("Invalid imported note text.")
    return value


def normalize_note_lines(source, spans=()):
    """Translate imported line breaks and adjust the corresponding style endpoints."""
    text = source.replace("\r\n", "\n").replace("\r", "\n")
    if len(text) == len(source) or not spans:
        return text, tuple(spans)
    removed_breaks = [match.start() for match in re.finditer(r"\r\n", source)]
    normalized = []
    for first, last, *values in spans:
        start = first - bisect_left(removed_breaks, first)
        stop = last - bisect_left(removed_breaks, last)
        if start < stop:
            normalized.append((start, stop, *values))
    return text, tuple(normalized)


def paragraph_alignments(text, spans):
    """Translate archived character ranges to editable paragraph ranges."""
    if not spans:
        return ()
    starts = [0, *(match.end() for match in re.finditer("\n", text))]
    paragraphs = {}
    for start, stop, alignment in spans:
        first = bisect_right(starts, start) - 1
        last = bisect_left(starts, stop)
        for index in range(first, last):
            if paragraphs.setdefault(index, alignment) != alignment:
                paragraphs[index] = "left"
    runs = []
    for index, alignment in paragraphs.items():
        if alignment == "left":
            continue
        if runs and runs[-1][1:] == (index, alignment):
            runs[-1] = (runs[-1][0], index + 1, alignment)
        else:
            runs.append((index, index + 1, alignment))
    return note_alignments(runs, text, MAX_NOTE_STYLES)


def _archive_layout(source, runs):
    """Keep shared measurements as a fallback for readers without paragraph overrides."""
    common = None
    layouts = []
    for start, stop, attrs in runs:
        left, right, first = (attrs.get(key, 0) for key in ("indentLeft", "indentRight", "indentFirstLine"))
        if any(type(x) is not int or not 0 <= x <= 500 for x in (left, right, first)):
            return NoteLayout(), ()
        # Archived indents are absolute hundredths of an inch. The editor uses
        # a first-line offset relative to the paragraph's left indent.
        values = dict(left=left / 100, right=right / 100, first=(first - left) / 100,
                      tab=attrs.get("tabSpacing", 0), spacing=attrs.get("linesSpacing", 1))
        try:
            layout = NoteLayout(**values)
        except ValueError:
            return NoteLayout(), ()
        if layouts and layouts[-1][2] == layout:
            layouts[-1] = (layouts[-1][0], stop, layout)
        else:
            layouts.append((start, stop, layout))
        if common is None:
            common = values
        else:
            common = {key: v for key, v in common.items() if v == values[key]}
    if common and "left" not in common:
        common.pop("first", None)
    base = NoteLayout(**(common or {}))
    if len(layouts) <= 1:
        return base, ()
    text, spans = normalize_note_lines(source, layouts)
    starts = [0, *(match.end() for match in re.finditer("\n", text))]
    overrides = []
    for start, stop, layout in spans:
        # A change in the middle of a paragraph cannot be represented as a block style.
        first = bisect_left(starts, start)
        after = len(starts) if stop == len(text) else bisect_right(starts, stop) - 1
        if first < after and layout != base:
            overrides.append((first, after, layout))
    return base, tuple(overrides)


def archive_note(value):
    if isinstance(value, str):
        value = {"string": value}
    if not isinstance(value, dict):
        raise ValueError("Invalid imported formatted note.")
    source = checked_text(value.get("string"))
    plain = ImportedNote(normalize_note_lines(source)[0])
    formatting = value.get("formatting")
    if not isinstance(formatting, list) or len(formatting) > MAX_NOTE_STYLES:
        return plain
    # Runs are indexed by Unicode characters, with an inclusive end or one index
    # for a single character. Bare carriage returns are paragraph breaks.
    spans, faces, colors, links, alignments, stop = [], [], [], [], [], 0
    measures = []
    scripts = []
    for run in formatting:
        if not isinstance(run, dict):
            return plain
        span, attributes = run.get("range"), run.get("attributes")
        match = _RANGE.fullmatch(span) if isinstance(span, str) else None
        if match is None or not isinstance(attributes, dict):
            return plain
        start, end = match.groups()
        first, last = int(start), int(end or start)
        if not stop <= first <= last < len(source):
            return plain
        if first != stop:
            measures = None
        stop = last + 1
        if measures is not None:
            measures.append((first, stop, attributes))
        mask = NOTE_BOLD if attributes.get("fontWeight") == "bold" else 0
        if attributes.get("italic") is True:
            mask |= NOTE_ITALIC
        if attributes.get("underline") is True:
            mask |= NOTE_UNDERLINE
        if mask:
            spans.append((first, stop, mask))
        baseline = attributes.get("baseline")
        if baseline in ("subscript", "superscript") and len(scripts) <= MAX_NOTE_STYLES:
            script = SUBSCRIPT if baseline == "subscript" else SUPERSCRIPT
            # A script may span paragraphs in the archive, but never includes
            # a line separator in the editable note.
            for part in re.finditer(r"[^\r\n]+", source[first:stop]):
                scripts.append((first + part.start(), first + part.end(), script))
                if len(scripts) > MAX_NOTE_STYLES:
                    break
        try:
            family = valid_value(FONT, attributes.get("fontFamily"))
        except ValueError:
            family = None
        try:
            size = note_font_size(attributes.get("fontSize"))
        except ValueError:
            size = None
        if family is not None or size is not None:
            faces.append((first, stop, family, size))
        rgba = attributes.get("textColor")
        if isinstance(rgba, str) and len(rgba) == 9 and rgba[-2:].lower() == "ff":
            try:
                colors.append((first, stop, valid_value(COLOR, rgba[:7])))
            except ValueError:
                pass
        if "urlLink" in attributes:
            try:
                links.append((first, stop, note_url(attributes["urlLink"])))
            except ValueError:
                pass
        alignment = attributes.get("horizontalAlignment")
        if alignment == "stretch":
            alignment = "justify"
        if alignment in NOTE_ALIGNMENTS:
            alignments.append((first, stop, alignment))
    text, styles = normalize_note_lines(source, spans)
    _, colors = normalize_note_lines(source, colors)
    _, links = normalize_note_lines(source, links)
    _, typography = normalize_note_lines(source, faces)
    _, alignments = normalize_note_lines(source, alignments)
    _, scripts = normalize_note_lines(source, scripts if len(scripts) <= MAX_NOTE_STYLES else ())
    layout, paragraphs = _archive_layout(source, measures) if measures and stop == len(source) else (NoteLayout(), ())
    return ImportedNote(text, styles, typography=note_typography(typography, len(text), MAX_NOTE_STYLES),
                        colors=note_colors(colors, len(text), MAX_NOTE_STYLES),
                        links=note_links(links, len(text), MAX_NOTE_STYLES),
                        alignments=paragraph_alignments(text, alignments), layout=layout, paragraphs=paragraphs,
                        scripts=scripts)


def archive_note_appearance(record):
    """Keep the saved window state independently of the note's text and emphasis."""
    collapsed = record.get("isCollapsed")
    if record.get("isAuto") is not False or type(collapsed) is not bool:
        return None

    def dimensions(value):
        if isinstance(value, dict):
            pair = value.get("width"), value.get("height")
            if all(type(axis) in (int, float) and 1 <= axis <= 32768 for axis in pair):
                return pair
        return None

    screen = dimensions(record.get("screenWidth"))

    def position(key):
        encoded = record.get(key)
        match = _POINT.fullmatch(encoded) if isinstance(encoded, str) else None
        if match is None or screen is None:
            return None
        return tuple(min(1, int(axis) / extent) for axis, extent in zip(match.groups(), screen))

    size = dimensions(record.get("size"))
    dpi = record.get("screenDPI")
    if size and type(dpi) in (int, float) and 48 <= dpi <= 768:
        size = tuple(max(1, min(32768, round(axis * 96 / dpi))) for axis in size)
    else:
        size = None
    color = record.get("color")
    return NoteAppearance(position("position"), position("positionCollapsed"), size,
                          color if isinstance(color, str) and color in NOTE_COLORS else None, collapsed)


def xml_note_appearance(element):
    """Read manual note geometry in source pixels and convert it to the current desktop."""
    if element.get("Auto") != "0":
        return None

    def number(name, minimum, maximum):
        raw = element.get(name, "")
        if re.fullmatch(r"[0-9]{1,6}", raw):
            value = int(raw)
            if minimum <= value <= maximum:
                return value
        return None

    x, y = number("Left", 0, 999999), number("Top", 0, 999999)
    screen_width, screen_height = number("ScrWidth", 1, 32768), number("ScrHeight", 1, 32768)
    width, height = number("Width", 1, 32768), number("Height", 1, 32768)
    dpi = number("ScrDPI", 48, 768)
    position = size = None
    if None not in (x, y, screen_width, screen_height):
        position = (min(1, x / screen_width), min(1, y / screen_height))
    if None not in (width, height, dpi):
        size = tuple(max(1, min(32768, round(axis * 96 / dpi))) for axis in (width, height))
    color = element.get("Color", "").lower()
    color = color if color in NOTE_COLORS else None
    if position is None and size is None and color is None:
        return None
    return NoteAppearance(position=position, size=size, color=color)


class _XmlTextFormat(NamedTuple):
    mask: int = 0
    family: str | None = None
    size: float | None = None
    color: str | None = None
    url: str | None = None

    def inside(self, node, tag):
        if tag in _INLINE:
            return self._replace(mask=self.mask | _INLINE[tag])
        if tag == "WebLink":
            try:
                return self._replace(url=note_url(node.get("URL")))
            except ValueError:
                return self._replace(url=None)
        if tag == "Font":
            values = {}
            for key, prop, validator in (("Face", "family", lambda v: valid_value(FONT, v)),
                                         ("Size", "size", lambda v: note_font_size(float(v))),
                                         ("Color", "color", lambda v: valid_value(COLOR, v))):
                if key in node.attrib:
                    try:
                        values[prop] = validator(node.attrib[key])
                    except ValueError:
                        pass  # Keep the enclosing font attribute.
            return self._replace(**values)
        return self


def _xml_run(spans, start, end, *values):
    if spans and spans[-1][1:] == (start, *values):
        spans[-1] = (spans[-1][0], end, *values)
    elif len(spans) <= MAX_NOTE_STYLES:
        spans.append((start, end, *values))


def xml_note(element):
    if element is None:
        return ImportedNote("")
    pieces, styles, typography, colors, links = [], [], [], [], []
    end = 0
    stack = [(element, _XmlTextFormat())]
    while stack:
        node, fmt = stack.pop()
        if isinstance(node, str):
            start, end = end, end + len(node)
            if end > MAX_INFO_NOTES:
                raise ValueError("Invalid imported note text.")
            pieces.append(node)
            if fmt.mask:
                _xml_run(styles, start, end, fmt.mask)
            if fmt.family is not None or fmt.size is not None:
                _xml_run(typography, start, end, fmt.family, fmt.size)
            if fmt.color:
                _xml_run(colors, start, end, fmt.color)
            if fmt.url:
                _xml_run(links, start, end, fmt.url)
            continue
        tag = node.tag.rsplit("}", 1)[-1]
        child_format = fmt.inside(node, tag)
        for child in reversed(node):
            if child.tail:
                stack.append((child.tail, child_format))
            stack.append((child, child_format))
        if node.text:
            stack.append((node.text, child_format))
        if tag == "BR":
            stack.append(("\n", fmt))
    source = checked_text("".join(pieces))
    text, spans = normalize_note_lines(source, styles if len(styles) <= MAX_NOTE_STYLES else ())

    def normalized(runs):
        return normalize_note_lines(source, runs)[1] if len(runs) <= MAX_NOTE_STYLES else ()

    return ImportedNote(text, spans, typography=normalized(typography),
                        colors=normalized(colors), links=normalized(links))
