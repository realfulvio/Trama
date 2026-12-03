"""Recover editable text and character formatting from imported notes."""
from bisect import bisect_left, bisect_right
import re
from typing import NamedTuple

from .info import (MAX_INFO_NOTES, MAX_NOTE_STYLES, NOTE_BOLD, NOTE_COLORS, NOTE_ITALIC, NOTE_UNDERLINE,
                   NoteAppearance, _text)
from .info_typography import NOTE_ALIGNMENTS, note_alignments, note_colors, note_font_size, note_links, note_typography, note_url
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
        stop = last + 1
        mask = NOTE_BOLD if attributes.get("fontWeight") == "bold" else 0
        if attributes.get("italic") is True:
            mask |= NOTE_ITALIC
        if attributes.get("underline") is True:
            mask |= NOTE_UNDERLINE
        if mask:
            spans.append((first, stop, mask))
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
    return ImportedNote(text, styles, typography=note_typography(typography, len(text), MAX_NOTE_STYLES),
                        colors=note_colors(colors, len(text), MAX_NOTE_STYLES),
                        links=note_links(links, len(text), MAX_NOTE_STYLES),
                        alignments=paragraph_alignments(text, alignments))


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


def xml_note(element):
    if element is None:
        return "", ()
    pieces, spans, end = [], [], 0
    stack = [(element, 0)]
    while stack:
        node, mask = stack.pop()
        if isinstance(node, str):
            start, end = end, end + len(node)
            pieces.append(node)
            if mask:
                if spans and spans[-1][1:] == (start, mask):
                    spans[-1] = spans[-1][0], end, mask
                else:
                    spans.append((start, end, mask))
            continue
        next_mask = mask | _INLINE.get(node.tag.rsplit("}", 1)[-1], 0)
        for child in reversed(node):
            if child.tail:
                stack.append((child.tail, next_mask))
            stack.append((child, next_mask))
        if node.text:
            stack.append((node.text, next_mask))
    text = checked_text("".join(pieces))
    return text, tuple(spans) if len(spans) <= MAX_NOTE_STYLES else ()
