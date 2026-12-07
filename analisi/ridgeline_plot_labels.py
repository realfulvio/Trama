"""Localized captions, headers, and cell values for Ridgeline plot result sheets."""
from .i18n import active_language, tr, ui

_SHEET_KEYS = {
    "Ridgeline summary": "ridgeline.sheet.summary",
    "Ridgeline coordinates": "ridgeline.sheet.coordinates",
    "Settings": "ridgeline.sheet.settings",
}

_HEADER_KEYS = {
    "Group": "ridgeline.col.group",
    "N": "ridgeline.col.n",
    "Median": "ridgeline.col.median",
    "Bandwidth": "ridgeline.col.bandwidth",
    "Discarded": "ridgeline.col.discarded",
    "Plotted": "ridgeline.col.plotted",
    "Note": "ridgeline.col.note",
    "Index": "ridgeline.col.index",
    "X": "ridgeline.col.x",
    "Density": "ridgeline.col.density",
    "Baseline": "ridgeline.col.baseline",
    "Y": "ridgeline.col.y",
}

_SETTINGS_KEYS = {
    "Input": "ridgeline.setting.input",
    "Response": "ridgeline.setting.response",
    "Group": "ridgeline.setting.group",
    "Variables": "ridgeline.setting.variables",
    "Group order": "ridgeline.setting.group_order",
    "Bandwidth mode": "ridgeline.setting.bandwidth_mode",
    "Bandwidth": "ridgeline.setting.bandwidth",
    "Height": "ridgeline.setting.height",
    "Show median": "ridgeline.setting.show_median",
    "Drawable groups": "ridgeline.setting.drawable_groups",
    "Omitted groups (< 2 observations)": "ridgeline.setting.omitted_groups",
    "Observations used": "ridgeline.setting.observations_used",
    "Rows or cells discarded": "ridgeline.setting.discarded_total",
    "Discarded (missing or non-finite value)": "ridgeline.setting.discarded_response",
    "Discarded (excluded cell)": "ridgeline.setting.discarded_excluded",
    "Discarded (missing group label)": "ridgeline.setting.discarded_group",
    "Grid points": "ridgeline.setting.grid_points",
    "Grid minimum": "ridgeline.setting.grid_min",
    "Grid maximum": "ridgeline.setting.grid_max",
    "Global peak density": "ridgeline.setting.global_peak",
    "Kernel": "ridgeline.setting.kernel",
}


def labels(title, frame=None):
    """Return ``(tab_caption, header_map)`` in the active language."""
    if active_language() == "en":
        return str(title), {}
    skey = _SHEET_KEYS.get(title)
    caption = tr(skey) if skey else str(title)
    headers = {}
    if title == "Settings":
        headers["Value"] = ui("Value")
        return caption, headers
    for name in (frame.columns if frame is not None else ()):
        hkey = _HEADER_KEYS.get(name)
        if hkey:
            headers[name] = tr(hkey)
    return caption, headers


def cells(title, frame):
    """Translate displayed categorical cells without altering stored numeric values."""
    if active_language() == "en":
        return frame
    if title == "Ridgeline summary":
        updates = {}
        if "Plotted" in frame:
            yes_txt = tr("ridgeline.bool.yes")
            no_txt = tr("ridgeline.bool.no")
            updates["Plotted"] = frame["Plotted"].map(lambda v: yes_txt if bool(v) else no_txt)
        if "Note" in frame:
            note_map = {
                "Fewer than 2 observations (omitted from plot).": tr("ridgeline.note.omitted"),
                "Constant values (plotted with manual bandwidth).": tr("ridgeline.note.constant"),
            }
            updates["Note"] = frame["Note"].map(lambda v: note_map.get(v, v))
        return frame.assign(**updates) if updates else frame
    if title == "Settings" and "Value" in frame:
        choice_map = {
            "Long": tr("ridgeline.choice.long"),
            "Wide": tr("ridgeline.choice.wide"),
            "Automatic": tr("ridgeline.choice.automatic"),
            "Manual": tr("ridgeline.choice.manual"),
            "Gaussian (standard normal, common bandwidth)": tr("ridgeline.setting.kernel_value"),
            "Yes": tr("ridgeline.bool.yes"),
            "No": tr("ridgeline.bool.no"),
        }

        def _val(v):
            if isinstance(v, bool):
                return tr("ridgeline.bool.yes") if v else tr("ridgeline.bool.no")
            if isinstance(v, str):
                return choice_map.get(v, v)
            return v

        shown = frame.assign(Value=frame["Value"].map(_val))
        return shown.rename(index=lambda idx: tr(_SETTINGS_KEYS[idx]) if idx in _SETTINGS_KEYS else idx)
    return frame
