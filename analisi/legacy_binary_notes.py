"""Editable notes from verified legacy graph records."""
from struct import unpack_from

from .info import NoteAppearance
from .legacy_binary_info import _style_runs
from .legacy_notes import checked_text, normalize_note_lines

GRAPH_NOTE_FIELDS = {
    ((1, 18, 150), tag) for tag in (0x97, 0xE9, 0x8098)
} | {
    ((1, 18, 150, 152), tag) for tag in (0x2C, 0x2D)
}
_COLORS = {1: "yellow", 3: "blue", 6: "orange", 7: "steel"}
_COLLAPSED = 0x01
_AUTOMATIC_READ_ONLY = 0x1A
_PRESENTATION_FLAGS = 0x43


def graph_note(fields, encoding):
    settings, header, raw = (fields.get(tag) for tag in (0x97, 0x8098, 0x2C))
    if (settings is None or len(settings) != 153 or header is None or len(header) != 18
            or bytes(header[:2]) != b"\xff\xff" or not raw):
        return None
    x, y, width, height, collapsed_x, collapsed_y, color, flags = unpack_from("<8i", settings, 12)
    if flags < 0 or (flags & _AUTOMATIC_READ_ONLY) == _AUTOMATIC_READ_ONLY:
        # A saved read-only automatic notice has both notice bits set.
        return None
    count, _, size = unpack_from("<3H", header, 2)
    if len(raw) != size:
        return None
    try:
        value = checked_text(bytes(raw).decode(encoding))
    except ValueError:
        return None
    if not value.strip() or any(not char.isprintable() and char not in "\r\n\t\u00a0\u00ad" for char in value):
        return None
    styles = fields.get(0x2D)
    text, spans = normalize_note_lines(value, _style_runs(styles, count, len(value)) if styles else ())
    # Unknown flags can safely retain the editable text without opening a window automatically.
    if flags & ~_PRESENTATION_FLAGS:
        return text, spans, None

    screen, position, collapsed_position, size = fields.get(0xE9), None, None, None
    if screen is not None and len(screen) == 16:
        version, screen_width, screen_height, dpi = unpack_from("<4I", screen)
        if version == 2 and 1 <= screen_width <= 32768 and 1 <= screen_height <= 32768:
            if x >= 0 and y >= 0:
                position = min(1, x / screen_width), min(1, y / screen_height)
            if collapsed_x >= 0 and collapsed_y >= 0:
                collapsed_position = min(1, collapsed_x / screen_width), min(1, collapsed_y / screen_height)
        if version == 2 and 48 <= dpi <= 768 and 1 <= width <= 32768 and 1 <= height <= 32768:
            size = tuple(max(1, min(32768, round(axis * 96 / dpi))) for axis in (width, height))
    appearance = NoteAppearance(position, collapsed_position, size, _COLORS.get(color), bool(flags & _COLLAPSED))
    return text, spans, appearance
