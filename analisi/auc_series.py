"""Identify AUC series without treating worksheet uncertainty columns as responses."""
from collections import Counter
from dataclasses import dataclass

from . import auc_uncertainty as auc, xy_summary
from .category_graphs import _SUMMARY_FIELD
from .data import _worksheet_roles
from .field_error import FieldError
from .grid_headings import xy_source_roles
from .worksheet_series import series_labels

SERIES = "Series"
NOTE = "Each series is integrated separately. A blank mean breaks that curve."


@dataclass(frozen=True)
class Series:
    label: str
    columns: tuple[str, ...]
    options: dict

    @property
    def has_uncertainty(self):
        return self.options[auc.INPUT] != auc.SINGLE


def worksheet_roles(frame):
    return _worksheet_roles(frame) or xy_source_roles(frame, frame.attrs.get("table_format") or "")


def _summary_options(center, fields):
    options = {auc.INPUT: auc.SINGLE, "Y": center}
    if "SEM" in fields:
        options.update({auc.INPUT: auc.MEAN_SEM, auc.SEM: fields["SEM"]})
        if "N" in fields:
            options[auc.SIZE] = fields["N"]
    elif {"SD", "N"} <= fields.keys():
        options.update({auc.INPUT: auc.MEAN_SD, auc.SD: fields["SD"], auc.SIZE: fields["N"]})
    return options


def offered_series(frame):
    """Return choices keyed by their worksheet heading, separately from the display names."""
    roles = worksheet_roles(frame)
    summaries = xy_summary.summary_groups(frame)
    fields = {name: match for name in frame if isinstance(name, str) and (match := _SUMMARY_FIELD.fullmatch(name))}
    companion_columns = {name for name, match in fields.items() if match[2] not in ("Mean", "Center")}
    groups = roles["y"] if roles else ()
    used = {name for group in groups for name in group}
    if roles:
        used.update(roles["x"])
    numeric = frame.select_dtypes(include="number").columns
    groups = [*groups, *([name] for name in numeric if name not in used
                         and str(name).casefold() not in ("row title", "row titles"))]
    choices = {}
    for group, label in zip(groups, series_labels(groups), strict=True):
        centers = [name for name in group if name in fields and name not in companion_columns]
        if centers:
            for center in centers:
                match = fields[center]
                name = match[1] + (match[3] or "")
                companions = summaries.get(center, {})
                choices[center] = Series(name, (center, *companions.values()), _summary_options(center, companions))
        else:
            columns = tuple(name for name in group if name not in companion_columns)
            if not columns:
                continue
            options = ({auc.INPUT: auc.REPLICATES, auc.REPLICATE_COLUMNS: list(columns)} if len(columns) > 1
                       else {auc.INPUT: auc.SINGLE, "Y": columns[0]})
            choices[columns[0]] = Series(label, columns, options)
    # Appending the actual headings keeps coincident display names distinguishable.
    counts = Counter(item.label for item in choices.values())
    return {key: Series(f"{item.label} · {key}", item.columns, item.options) if counts[item.label] > 1 else item
            for key, item in choices.items()}


def check_options(frame, options):
    keys = options.get(auc.SERIES_COLUMNS)
    choices = offered_series(frame)
    if (not isinstance(keys, (list, tuple)) or not keys or any(not isinstance(key, str) or key not in choices
                                                            for key in keys)):
        raise FieldError(auc.SERIES_COLUMNS, "Choose at least one existing XY series.")
    selected = [choices[key] for key in keys]
    if len(set(keys)) != len(keys) or any(options.get("X") in series.columns for series in selected):
        raise FieldError(auc.SERIES_COLUMNS, "Choose distinct XY series that do not contain the X column.")
    active = options if any(series.has_uncertainty for series in selected) else {**options, auc.CONFIDENCE: 95.}
    _, baseline, confidence = auc.check_options(frame, active)
    return selected, baseline, confidence
