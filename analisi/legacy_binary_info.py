"""Read verified Info records from legacy PCFFGRA4 projects."""

from itertools import pairwise
from struct import Struct, unpack_from

from .i18n import tr
from .info import (InfoSheet, MAX_INFO_FIELDS, MAX_INFO_NAME, MAX_INFO_SHEETS, MAX_INFO_VALUE,
                   MAX_NOTE_STYLES, NOTE_STYLE_MASK)
from .info_typography import note_colors, note_typography
from .legacy_binary import _records
from .legacy_notes import ImportedNote, normalize_note_lines, paragraph_alignments

_STYLE_ENTRY = Struct("<HI")
_PARAGRAPH_PROPERTY = Struct("<HH")
_ALIGNMENT = {0: "left", 2: "right", 6: "center", 32: "justify"}


def _text(payload, limit, encoding):
    if not 1 <= len(payload) <= limit + 1:
        raise ValueError("Invalid legacy Info text size.")
    raw = bytes(payload)
    if not raw.endswith(b"\0") or b"\0" in raw[:-1]:
        raise ValueError("Invalid legacy Info text.")
    return raw[:-1].decode(encoding).replace("\r\n", "\n").replace("\r", "\n")


def _formatting_changes(payload, count, text_size):
    if not 1 <= count <= min(MAX_NOTE_STYLES, text_size) or len(payload) < 2:
        return ()
    if unpack_from("<H", payload)[0] != count:
        return ()
    runs, offset = [], 2
    for index in range(count):
        if offset + _STYLE_ENTRY.size > len(payload):
            return ()
        fields, start = _STYLE_ENTRY.unpack_from(payload, offset)
        offset += _STYLE_ENTRY.size
        end = offset + fields * _STYLE_ENTRY.size
        if end > len(payload) or start >= text_size or (index == 0 and start != 0):
            return ()
        if runs and start <= runs[-1][0]:
            return ()
        properties = list(_STYLE_ENTRY.iter_unpack(payload[offset:end]))
        if sum(kind == 2 for kind, _ in properties) > 1:
            return ()
        runs.append((start, dict(properties)))
        offset = end
    if offset != len(payload):
        return ()
    return (*runs, (text_size, {}))


def _emphasis_runs(changes):
    mask = 0
    spans = []
    for (start, props), (stop, _) in pairwise(changes):
        mask = props.get(2, mask) & NOTE_STYLE_MASK
        if mask:
            spans.append((start, stop, mask))
    return tuple(spans)


def _typography_runs(changes, fonts, encoding, length):
    family = size = None
    spans = []
    for (start, props), (stop, _) in pairwise(changes):
        # Attribute 0 is the font identifier. The point size has an old integer
        # field and a precise value in thousandths of a point in newer records.
        if 0 in props or start == 0 and {1, 9}.intersection(props):
            raw = fonts.get(props.get(0, 0))
            try:
                family = raw.decode(encoding) if raw else None
                if family is not None:
                    note_typography(((0, 1, family, None),), 1, 1)
            except ValueError:
                family = None
        if 9 in props or 1 in props:
            points = props[9] / 1000 if 9 in props else props[1]
            size = points if 1 <= points <= 512 and abs(props.get(1, points) - points) < 1 else None
        if family is not None or size is not None:
            spans.append((start, stop, family, size))
    return note_typography(spans, length, MAX_NOTE_STYLES)


def _color_runs(changes):
    color = None
    for (start, props), (stop, _) in pairwise(changes):
        if 8 in props:
            r, g, b, alpha = props[8].to_bytes(4, "little")
            color = f"#{r:02x}{g:02x}{b:02x}" if alpha == 255 else None
        if color is not None:
            yield start, stop, color


def _paragraph_runs(changes, records):
    styles = {}
    for payload in records:
        if len(payload) < _PARAGRAPH_PROPERTY.size:
            return
        index, count = _PARAGRAPH_PROPERTY.unpack_from(payload)
        if index in styles or len(payload) != (count + 1) * _PARAGRAPH_PROPERTY.size:
            return
        properties = dict(_PARAGRAPH_PROPERTY.iter_unpack(payload[_PARAGRAPH_PROPERTY.size:]))
        if len(properties) != count:
            return
        styles[index] = _ALIGNMENT.get(properties.get(100, 0), "left")
    # Style attribute 5 selects a paragraph style until another run replaces it.
    index = 0
    for (start, props), (stop, _) in pairwise(changes):
        index = props.get(5, index)
        if index in styles:
            yield start, stop, styles[index]


def binary_note_text(value, payload, count, encoding, fonts, paragraphs=()):
    changes = _formatting_changes(payload, count, len(value)) if payload else ()
    text, styles = normalize_note_lines(value, _emphasis_runs(changes))
    _, typography = normalize_note_lines(value, _typography_runs(changes, fonts, encoding, len(value)))
    _, colors = normalize_note_lines(value, tuple(_color_runs(changes)))
    _, alignments = normalize_note_lines(value, tuple(_paragraph_runs(changes, paragraphs)))
    return ImportedNote(text, styles, typography=typography, colors=note_colors(colors, len(text), MAX_NOTE_STYLES),
                        alignments=paragraph_alignments(text, alignments))


def _notes(records, formats, paragraphs, encoding, fonts):
    if not records:
        return ImportedNote("")
    if (len(records) > 2 or records[0][0] != 0x802B or len(records[0][1]) != 18
            or bytes(records[0][1][:2]) != b"\xff\xff"):
        raise ValueError("Invalid legacy Info notes header.")
    # The unnumbered Info text object stores a byte count at offset 6.
    # The 0x2C child is text without a NUL terminator. The style count is
    # stored in the same header and checked against the separate 0x2D child.
    count, _, size = unpack_from("<3H", records[0][1], 2)
    if len(records) == 1 and not size:
        return ImportedNote("")
    if len(records) != 2 or records[1][0] != 0x2C or len(records[1][1]) != size:
        raise ValueError("Invalid legacy Info notes length.")
    value = bytes(records[1][1]).decode(encoding)
    if any(not char.isprintable() and char not in "\r\n\t\u00a0\u00ad" for char in value):
        raise ValueError("Unsupported characters in legacy Info notes.")
    if len(paragraphs) > MAX_NOTE_STYLES:
        paragraphs = ()
    return binary_note_text(value, formats[0] if len(formats) == 1 else None, count, encoding, fonts, paragraphs)


def _sheet(records, title, encoding, note):
    headers = [payload for tag, payload in records if tag == 0x6D]
    if len(headers) != 1 or len(headers[0]) != 20:
        raise ValueError("Invalid legacy Info header.")
    count, = unpack_from("<I", headers[0], 4)
    fields = [(tag, payload) for tag, payload in records if tag in (0x6E, 0x6F)]
    if count > MAX_INFO_FIELDS or [tag for tag, _ in fields] != [0x6E, 0x6F] * count:
        raise ValueError("Invalid legacy Info field pairs.")
    rows = tuple((_text(name, MAX_INFO_NAME, encoding), _text(value, MAX_INFO_VALUE, encoding))
                 for (_, name), (_, value) in zip(fields[::2], fields[1::2], strict=True))
    # The first header integer references an internal constants table. It is
    # not the optional link to a user worksheet.
    return InfoSheet(title, rows, note.text, note_styles=note.styles, note_typography=note.typography,
                     note_colors=note.colors, note_alignments=note.alignments)


def read_binary_info(data, target, skipped, fonts):
    order, groups, note_records, note_formats, note_paragraphs, current = (), {}, {}, {}, {}, None
    for tag, parents, payload in _records(data):
        if parents == (1,) and tag == 0x8002:
            # The final 500-slot index orders the Info section.
            count, = unpack_from("<I", payload, 56)
            if count > MAX_INFO_SHEETS:
                skipped.append("Imported Info section")
                return
            order = unpack_from(f"<{count}i", payload, 8060)
            if len(set(order)) != count or any(not 0 <= uid <= 65535 for uid in order):
                skipped.append("Imported Info section")
                return
            codepage = unpack_from("<I", payload, 10064)[0] if len(payload) == 10068 else 1252
            encoding = f"cp{codepage}" if codepage in (1251, 1252) else "ascii"
            groups = dict.fromkeys(order)
            note_records = {uid: [] for uid in order}
            note_formats = {uid: [] for uid in order}
            note_paragraphs = {uid: [] for uid in order}
        elif parents == (1,) and tag == 0x8038:
            current = None
            if len(payload) == 2:
                uid, = unpack_from("<H", payload)
                if uid in groups:
                    current = [] if groups[uid] is None else False
                    groups[uid] = current
        elif parents == (1, 56) and isinstance(current, list) and tag in (9, 0x6D, 0x6E, 0x6F):
            if len(current) >= 2 + 2 * MAX_INFO_FIELDS:
                groups[uid] = current = False
            else:
                current.append((tag, payload))
        elif isinstance(current, list) and (
                (parents == (1, 56) and tag == 0x802B) or (parents == (1, 56, 43) and tag == 0x2C)):
            notes = note_records[uid]
            if len(notes) < 3:
                notes.append((tag, payload))
        elif isinstance(current, list) and parents == (1, 56, 43) and tag == 0x2D:
            formats = note_formats[uid]
            if len(formats) < 2:
                formats.append(payload)
        elif isinstance(current, list) and parents == (1, 56, 43) and tag == 0x2E:
            paragraphs = note_paragraphs[uid]
            if len(paragraphs) <= MAX_NOTE_STYLES:
                paragraphs.append(payload)
    for uid in order:
        title = f"Info sheet {uid + 1}"
        try:
            records = groups[uid]
            if not records:
                raise ValueError("Missing legacy Info sheet.")
            names = [payload for tag, payload in records if tag == 9]
            if len(names) != 1:
                raise ValueError("Invalid legacy Info sheet title.")
            title = _text(names[0], MAX_INFO_NAME, encoding) or title
            try:
                note = _notes(note_records[uid], note_formats[uid], note_paragraphs[uid], encoding, fonts)
            except ValueError:
                skipped.append(tr("import.skipped_info_note", name=title))
                note = ImportedNote("")
            target.append(_sheet(records, title, encoding, note))
        except ValueError:
            skipped.append(title)
