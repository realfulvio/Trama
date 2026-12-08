"""Transfer reported uncertainties when transforming an XY summary series."""
import numpy as np
import pandas as pd
from scipy.special import stdtrit

from .category_graphs import _SUMMARY_FIELD, _summary_groups
from .data import _worksheet_roles
from .field_error import FieldError

UNCERTAINTY = "Y uncertainty"
CONFIDENCE = "XY interval confidence level (%)"
EXACT = "Keep exact uncertainty"
LIMITS = "Transform interval limits"
POLICIES = (EXACT, LIMITS)
_CENTERS = {"Mean", "Center"}
_DISTANCES = {"Minus", "Plus"}
_BOUNDS = {"Lower", "Upper"}
_DEVIATIONS = {"SD", "SEM", "CV"}


def summary_groups(frame):
    """Find uncertainty companions by worksheet group and subcolumn role."""
    parsed, groups = _summary_groups(frame, _worksheet_roles(frame))
    result = {}
    for group in groups:
        fields = {parsed[name][2].removesuffix("%"): name for name in group}
        centers = fields.keys() & _CENTERS
        if len(centers) == 1 and len(fields) == len(group) and len(group) > 1:
            center = next(iter(centers))
            result[fields.pop(center)] = fields
    return result


def selectable_y(frame):
    companions = {name for fields in summary_groups(frame).values() for name in fields.values()}
    return [name for name in frame if name not in companions]


def estimates_confidence_limits(fields):
    roles = fields.keys()
    return bool(roles & _DEVIATIONS) and not (_BOUNDS <= roles or _DISTANCES <= roles)


def _values(frame, name):
    if name is None:
        return np.full(len(frame), np.nan)
    return pd.to_numeric(frame[name], errors="coerce").to_numpy(dtype=float, na_value=np.nan)


def _finite(values):
    return np.where(np.isfinite(values), values, np.nan)


def _nonnegative(values):
    return np.where(np.isfinite(values) & (values >= 0), values, np.nan)


def _source_limits(values, center, confidence):
    if _BOUNDS <= values.keys():
        return values["Lower"], values["Upper"]
    if _DISTANCES <= values.keys():
        return center - _nonnegative(values["Minus"]), center + _nonnegative(values["Plus"])
    size = values.get("N", np.nan)
    n = np.asarray(size, dtype=float)
    valid_n = np.isfinite(n) & (n >= 2) & (n == np.trunc(n)) & (n <= 2**53)
    n = np.where(valid_n, n, np.nan)
    if "SEM" in values:
        sem = _nonnegative(values["SEM"])
    elif "SD" in values:
        sem = _nonnegative(values["SD"]) / np.sqrt(n)
    elif "CV" in values:
        sem = (_nonnegative(values["CV"]) / 100) * (np.abs(center) / np.sqrt(n))
    else:
        return np.nan, np.nan
    half_width = sem * -stdtrit(n - 1, (100 - confidence) / 200)
    return center - half_width, center + half_width


def transformed_uncertainty(frame, fields, center, converted, slope, confidence, *,
                            to_limits, transform=None, interval_domain=None):
    """Return updated statistics and count source rows whose uncertainty became unavailable."""
    values = {role: _values(frame, name) for role, name in fields.items()}
    uncertain = values.keys() - {"N"}
    if not uncertain:
        return {}, 0
    before = np.logical_or.reduce([frame[fields[role]].notna().to_numpy() for role in uncertain])
    center, result = center.to_numpy(), converted.to_numpy()
    updates = {}
    with np.errstate(all="ignore"):
        if to_limits and transform is not None:
            low, high = (np.broadcast_to(array, center.shape) for array in _source_limits(values, center, confidence))
            admissible = (np.isfinite(low) & np.isfinite(high) & (low <= center) & (center <= high)
                          & np.isfinite(result))
            if interval_domain is not None:
                admissible &= interval_domain(low, high)
            lower = transform(pd.Series(np.where(admissible, low, np.nan), index=frame.index)).to_numpy()
            upper = transform(pd.Series(np.where(admissible, high, np.nan), index=frame.index)).to_numpy()
            low, high = np.minimum(lower, upper), np.maximum(lower, upper)
            # Allow roundoff when the transformed center is exactly an endpoint.
            admissible &= ((np.nextafter(low, -np.inf) <= result) & (result <= np.nextafter(high, np.inf)))
            updates = {"Lower": np.where(admissible, low, np.nan), "Upper": np.where(admissible, high, np.nan)}
        elif slope is not None and not to_limits:
            magnitude = np.abs(slope)
            for role in uncertain & _DEVIATIONS:
                updates[role] = _nonnegative(values[role]) * magnitude
            if "CV" in updates:
                updates["CV"] *= np.abs(center) / np.abs(result)
            if _DISTANCES <= uncertain:
                minus, plus = _nonnegative(values["Minus"]), _nonnegative(values["Plus"])
                updates["Minus"] = magnitude * np.where(slope < 0, plus, minus)
                updates["Plus"] = magnitude * np.where(slope < 0, minus, plus)
            if _BOUNDS <= uncertain and transform is not None:
                low, high = values["Lower"], values["Upper"]
                ordered = (low <= center) & (center <= high)
                lhs, rhs = (transform(pd.Series(value, index=frame.index)).to_numpy() for value in (low, high))
                updates["Lower"] = np.where(ordered, np.minimum(lhs, rhs), np.nan)
                updates["Upper"] = np.where(ordered, np.maximum(lhs, rhs), np.nan)
        if to_limits:
            for role in _BOUNDS:
                updates.setdefault(role, np.full(len(frame), np.nan))
        else:
            for role in uncertain:
                updates.setdefault(role, np.full(len(frame), np.nan))
        updates = {role: _finite(np.where(np.isfinite(result), value, np.nan)) for role, value in updates.items()}
    complete = np.logical_and.reduce([np.isfinite(value) for value in updates.values()])
    return updates, int(np.count_nonzero(before & ~complete))


def install_uncertainty(frame, center, fields, values, replacements):
    original = [name for name in frame if name in fields.values() and name != fields.get("N")]
    if set(values) != _BOUNDS or set(fields) - {"N"} == _BOUNDS:
        for role, value in values.items():
            frame[fields[role]] = value
        return
    match = _SUMMARY_FIELD.fullmatch(center)
    stem, suffix = match[1], match[3] or ""
    names = [f"{stem} [{role}]{suffix}" for role in ("Lower", "Upper")]
    if any(name in frame and name not in original for name in names):
        raise FieldError(UNCERTAINTY, "The generated interval columns would overwrite existing columns.")
    for name, role in zip(names, ("Lower", "Upper"), strict=True):
        frame[name] = values[role]
    replacements[original[0]] = names
    replacements.update({name: [] for name in original[1:]})
