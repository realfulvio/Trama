"""Formatting shared by editable and printed Info notes."""

from itertools import pairwise
from math import isfinite
from urllib.parse import urlsplit

from .worksheet_text import ALIGNMENTS, COLOR, FONT, valid_value

NOTE_ALIGNMENTS = (*ALIGNMENTS, "justify")


def note_font_size(value):
    if type(value) not in (int, float) or not isfinite(value) or not 1 <= value <= 512:
        raise ValueError("Invalid Info note font size.")
    return value


def note_typography(spans, text_length, limit):
    """Immutable half-open spans in Python characters, with optional family and point size."""
    if not isinstance(spans, (list, tuple)) or len(spans) > limit:
        raise ValueError("Invalid Info note typography.")
    output, previous = [], 0
    for span in spans:
        if not isinstance(span, (list, tuple)) or len(span) != 4:
            raise ValueError("Invalid Info note typography.")
        start, stop, family, size = span
        if (type(start) is not int or type(stop) is not int or not previous <= start < stop <= text_length
                or family is None and size is None):
            raise ValueError("Invalid Info note typography.")
        if family is not None:
            valid_value(FONT, family)
        if size is not None:
            note_font_size(size)
        if output and output[-1][1:] == (start, family, size):
            output[-1] = (output[-1][0], stop, family, size)
        else:
            output.append((start, stop, family, size))
        previous = stop
    return tuple(output)


def note_url(value):
    """A complete web address that can be copied, printed or opened on request."""
    if (not isinstance(value, str) or not 1 <= len(value) <= 2048
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or 0xd800 <= ord(c) <= 0xdfff for c in value)
            or "\\" in value):
        raise ValueError("Enter a complete HTTP or HTTPS address.")
    parts = urlsplit(value)
    if (parts.scheme not in {"http", "https"} or not parts.hostname
            or parts.username is not None or parts.password is not None):
        raise ValueError("Enter a complete HTTP or HTTPS address.")
    # Accessing port also validates it, including on bracketed addresses.
    _ = parts.port
    return value


def _attribute_spans(spans, text_length, limit, validate):
    if not isinstance(spans, (list, tuple)) or len(spans) > limit:
        raise ValueError("Invalid Info note formatting.")
    output, previous = [], 0
    for span in spans:
        if not isinstance(span, (list, tuple)) or len(span) != 3:
            raise ValueError("Invalid Info note formatting span.")
        start, stop, value = span
        if type(start) is not int or type(stop) is not int or not previous <= start < stop <= text_length:
            raise ValueError("Invalid Info note formatting span.")
        value = validate(value)
        if output and output[-1][1:] == (start, value):
            output[-1] = (output[-1][0], stop, value)
        else:
            output.append((start, stop, value))
        previous = stop
    return tuple(output)


def note_colors(spans, text_length, limit):
    return _attribute_spans(spans, text_length, limit, lambda value: valid_value(COLOR, value))


def note_links(spans, text_length, limit):
    return _attribute_spans(spans, text_length, limit, note_url)


def note_alignments(spans, text, limit):
    """Keep the overrides as runs of paragraphs, including empty paragraphs."""
    def alignment(value):
        if not isinstance(value, str) or value not in NOTE_ALIGNMENTS:
            raise ValueError("Invalid Info note paragraph alignment.")
        return value

    valid = _attribute_spans(spans, text.count("\n") + 1, limit, alignment)
    return tuple(span for span in valid if span[2] != "left")


def note_pieces(text, styles, typography, colors=(), links=(), scripts=()):
    """Yield the independent character formatting for each contiguous text piece."""
    end = len(text)
    boundaries = {0, end}
    for start, stop, *_ in (*styles, *typography, *colors, *links, *scripts):
        boundaries.update((start, stop))
    styles = iter((*styles, (end, end, 0)))
    typography = iter((*typography, (end, end, None, None)))
    colors = iter((*colors, (end, end, None)))
    links = iter((*links, (end, end, None)))
    scripts = iter((*scripts, (end, end, 0)))
    style, face, ink, link = next(styles), next(typography), next(colors), next(links)
    script = next(scripts)
    for start, stop in pairwise(sorted(boundaries)):
        if start >= style[1]:
            style = next(styles)
        if start >= face[1]:
            face = next(typography)
        if start >= ink[1]:
            ink = next(colors)
        if start >= link[1]:
            link = next(links)
        if start >= script[1]:
            script = next(scripts)
        mask = style[2] if start >= style[0] else 0
        if start >= script[0]:
            mask |= script[2]
        family, size = face[2:] if start >= face[0] else (None, None)
        color = ink[2] if start >= ink[0] else None
        url = link[2] if start >= link[0] else None
        yield text[start:stop], mask, family, size, color, url
