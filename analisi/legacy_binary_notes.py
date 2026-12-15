"""Editable notes from verified legacy worksheet and graph records."""
from struct import unpack_from

from .info import MAX_INFO_SHEETS, MAX_NOTE_STYLES, NoteAppearance
from .legacy_binary_info import binary_note_text
from .legacy_notes import checked_text

_COLORS = {1: "yellow", 3: "blue", 6: "orange", 7: "steel"}
_COLLAPSED = 0x01
_AUTOMATIC_READ_ONLY = 0x1A
_PRESENTATION_FLAGS = 0x43


class BinarySheetNotes:
    """Collect notes scoped to an indexed sheet while its records are read."""

    def __init__(self, owner, fonts):
        self._owner = (1, owner)
        self._note_path = (*self._owner, 0x96)
        self._body_path = (*self._note_path, 0x98)
        self._remaining = MAX_INFO_SHEETS
        self._fonts = fonts
        self.reset()

    def reset(self):
        self.notes = {}
        self._pending = None

    def record(self, tag, parents, payload, encoding):
        if parents == self._owner:
            if tag == 0x8096 and len(payload) == 2 and self._remaining:
                uid, = unpack_from("<H", payload)
                self._pending = (uid, {}, []) if uid not in self.notes else None
            elif tag == 0x4096 and self._pending is not None:
                uid, fields, paragraphs = self._pending
                self._pending = None
                note = _floating_note(fields, paragraphs, encoding, self._fonts, older_sheet=self._owner == (1, 8))
                if note is not None:
                    self.notes[uid] = note
                    self._remaining -= 1
        elif self._pending is not None and parents == self._body_path and tag == 0x2E:
            paragraphs = self._pending[2]
            if len(paragraphs) <= MAX_NOTE_STYLES:
                paragraphs.append(payload)
        elif self._pending is not None and (
            (parents == self._note_path and tag in (0x97, 0xE9, 0x8098))
            or (parents == self._body_path and tag in (0x2C, 0x2D))
        ):
            fields = self._pending[1]
            fields[tag] = None if tag in fields else payload


def _floating_note(fields, paragraphs, encoding, fonts, *, older_sheet):
    settings, header, raw = (fields.get(tag) for tag in (0x97, 0x8098, 0x2C))
    older = older_sheet and settings is not None and len(settings) == 145
    if (settings is None or (not older and len(settings) != 153) or header is None or len(header) != 18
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
    note = binary_note_text(value, fields.get(0x2D), count, encoding, fonts, paragraphs)
    # Unknown flags can safely retain the editable text without opening a window automatically.
    if flags & ~_PRESENTATION_FLAGS:
        return note

    screen, position, collapsed_position, size = fields.get(0xE9), None, None, None
    if older:
        if screen is None or len(screen) != 12 or unpack_from("<I", screen)[0] != 1:
            return note
        # The older format has no saved DPI. It exports the dimensions at 96 DPI.
        _, screen_width, screen_height = unpack_from("<3I", screen)
        dpi = 96
    elif screen is not None and len(screen) == 16:
        version, screen_width, screen_height, dpi = unpack_from("<4I", screen)
        if version != 2:
            screen_width, screen_height, dpi = 0, 0, 0
    else:
        screen_width, screen_height, dpi = 0, 0, 0
    if 1 <= screen_width <= 32768 and 1 <= screen_height <= 32768:
        if x >= 0 and y >= 0:
            position = min(1, x / screen_width), min(1, y / screen_height)
        if collapsed_x >= 0 and collapsed_y >= 0:
            collapsed_position = min(1, collapsed_x / screen_width), min(1, collapsed_y / screen_height)
    if 48 <= dpi <= 768 and 1 <= width <= 32768 and 1 <= height <= 32768:
        size = tuple(max(1, min(32768, round(axis * 96 / dpi))) for axis in (width, height))
    appearance = NoteAppearance(position, collapsed_position, size, _COLORS.get(color), bool(flags & _COLLAPSED))
    return note._replace(appearance=appearance)
