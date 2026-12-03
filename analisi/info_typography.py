"""Character typography shared by editable and printed Info notes."""

from itertools import pairwise
from math import isfinite

from .worksheet_text import FONT, valid_value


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


def note_pieces(text, styles, typography):
    """Yield the pieces covered by independent emphasis and typography ranges."""
    end = len(text)
    boundaries = {0, end}
    for start, stop, *_ in (*styles, *typography):
        boundaries.update((start, stop))
    styles = iter((*styles, (end, end, 0)))
    typography = iter((*typography, (end, end, None, None)))
    style, face = next(styles), next(typography)
    for start, stop in pairwise(sorted(boundaries)):
        if start >= style[1]:
            style = next(styles)
        if start >= face[1]:
            face = next(typography)
        mask = style[2] if start >= style[0] else 0
        family, size = face[2:] if start >= face[0] else (None, None)
        yield text[start:stop], mask, family, size
