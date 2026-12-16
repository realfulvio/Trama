"""X coordinates of a native XY worksheet. Never infer a date from a serial number."""
from datetime import datetime
import math
import re

import pandas as pd

from .grid_headings import NATIVE_XY_FORMATS
from .i18n import tr
from .numeric_series import arithmetic_values

AXIS = "xy_axis"
SECONDS = {"milliseconds": 0.001, "seconds": 1, "minutes": 60, "hours": 3600, "days": 86400,
           "weeks": 604800, "years": 365.25 * 86400}
_DURATION = re.compile(r"([+-]?)([0-9]+):([0-5][0-9])(?::([0-5][0-9](?:[.,][0-9]+)?))?")
_CALENDAR = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})(.*)")


def unit(spec):
    if spec["unit"] == "auto":
        return "days" if spec["mode"] == "dates" else "minutes"
    return spec["unit"]


def _date(value):
    text = str(value).strip()
    if match := _CALENDAR.fullmatch(text):
        day, month, year, time = match.groups()
        text = f"{year}-{month.zfill(2)}-{day.zfill(2)}{time}"
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:[.,][0-9]{1,6})?)?)?", text):
        raise ValueError
    return datetime.fromisoformat(text)


def _seconds(value):
    match = _DURATION.fullmatch(str(value).strip())
    if not match:
        raise ValueError
    sign, hours, minutes, seconds = match.groups()
    result = int(hours) * 3600 + int(minutes) * 60 + float((seconds or "0").replace(",", "."))
    if not math.isfinite(result):
        raise ValueError
    return -result if sign == "-" else result


def coordinates(values, spec):
    """Project the original text before exclusions, preserving missing cells and the real first row."""
    calendar = spec["mode"] == "dates"
    origin = _date(spec["origin"]) if calendar and spec.get("origin") else None
    scale = SECONDS[unit(spec)]
    numbers = []
    for row, value in enumerate(values, 1):
        if pd.isna(value) or not str(value).strip():
            numbers.append(pd.NA)
            continue
        try:
            if calendar:
                current = _date(value)
                if row == 1 and origin is None:
                    origin = current
                seconds = (current - origin).total_seconds() if origin is not None else None
            else:
                seconds = _seconds(value)
        except (ValueError, OverflowError) as error:
            raise ValueError(tr("xy.invalid_date" if calendar else "xy.invalid_elapsed", row=row)) from error
        if seconds is None:
            raise ValueError(tr("xy.first_date"))
        converted = seconds / scale
        if not math.isfinite(converted):
            raise ValueError(tr("xy.invalid_elapsed", row=row))
        numbers.append(converted)
    return pd.Series(numbers, index=values.index, dtype="Float64")


def series_values(spec, size):
    return arithmetic_values(spec["start"], spec["step"], max(size, 1))[:size]


def validated_axis(frame, kind, spec):
    """Only store options for an explicit X. Old projects have no such record."""
    error = tr("project.invalid_structure")
    roles = frame.attrs.get("worksheet_roles", {})
    if (kind.casefold() not in NATIVE_XY_FORMATS or not roles.get("x") or not isinstance(spec, dict)
            or any(not isinstance(item, str) or len(item) > 128 for item in spec.values())):
        raise ValueError(error)
    name = roles["x"][0]
    mode = spec.get("mode")
    if mode == "series" and set(spec) == {"mode", "start", "step"}:
        expected = series_values(spec, len(frame))
        if not pd.api.types.is_numeric_dtype(frame[name]) or frame[name].isna().any() or not (frame[name] == expected).all():
            raise ValueError(error)
    elif (mode in ("dates", "elapsed") and spec.get("unit") in ("auto", *SECONDS)
          and set(spec) == ({"mode", "unit", "origin"} if mode == "dates" else {"mode", "unit"})):
        if spec.get("origin"):
            try:
                if _date(spec["origin"]).date().isoformat() != spec["origin"]:
                    raise ValueError
            except ValueError as exc:
                raise ValueError(error) from exc
        coordinates(frame[name], spec)
    else:
        raise ValueError(error)
    return dict(spec)
