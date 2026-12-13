"""Optional worksheet presentation state stored in a project."""
import re

KINDS = {"data", "info", "result", "graph", "layout", "saved-layout"}
RUN_KINDS = {"result", "graph", "saved-layout"}
HIGHLIGHTS = ("yellow", "red", "blue", "green", "purple", "orange", "gray", "amber")
EXTRA_HIGHLIGHTS = ("yellow", "red", "orange", "gray")
INVALID_TITLE = re.compile(r"[\r\n\x00\ud800-\udfff]")


def validate_sheet_title(name):
    if not isinstance(name, str) or not name.strip() or len(name) > 160 or INVALID_TITLE.search(name):
        raise ValueError("Enter a one-line sheet name of up to 160 characters.")
    return name.strip()


def validate_sheet_metadata(raw):
    if not isinstance(raw, dict) or set(raw) - {"sheets", "frozen_runs"}:
        raise ValueError("Invalid worksheet state.")
    sheets = raw.get("sheets", {})
    frozen = raw.get("frozen_runs", {})
    if not isinstance(sheets, dict) or not isinstance(frozen, dict) or len(sheets) > 200_000 or len(frozen) > 65_536:
        raise ValueError("Invalid worksheet state.")
    for key, record in sheets.items():
        kind, separator, identifier = key.partition(":")
        if not separator or kind not in KINDS or not identifier or not isinstance(record, dict):
            raise ValueError("Invalid worksheet state.")
        if set(record) - {"name", "highlight", "position", "hidden", "locked", "info"}:
            raise ValueError("Invalid worksheet state.")
        if "name" in record:
            validate_sheet_title(record["name"])
        if "info" in record:
            info = record["info"]
            if (kind != "data" or record.get("locked") is not True or not isinstance(info, dict)
                    or any(value is not None and not isinstance(value, str) for value in info.values())):
                raise ValueError("Invalid frozen worksheet constants.")
        if ("highlight" in record and record["highlight"] not in HIGHLIGHTS
                or "position" in record and (type(record["position"]) is not int or record["position"] < 0)
                or any(flag in record and type(record[flag]) is not bool for flag in ("hidden", "locked"))):
            raise ValueError("Invalid worksheet state.")
    if any(not isinstance(record, dict) for record in frozen.values()):
        raise ValueError("Invalid frozen analysis state.")
    return raw


def store_sheet_metadata(document, raw):
    """Keep the original palette in the strict section understood by older readers."""
    state = validate_sheet_metadata(raw)
    sheets = state.get("sheets", {})
    extra = {key: record["highlight"] for key, record in sheets.items()
             if record.get("highlight") in EXTRA_HIGHLIGHTS}
    if extra:
        sheets = sheets.copy()
        for key in extra:
            sheets[key] = sheets[key].copy()
            del sheets[key]["highlight"]
        state = {**state, "sheets": sheets}
        document["sheet_highlight_overrides"] = extra
    document["sheet_metadata"] = state


def read_sheet_metadata(document):
    state = validate_sheet_metadata(document.get("sheet_metadata", {}))
    extra = document.get("sheet_highlight_overrides", {})
    if not isinstance(extra, dict):
        raise ValueError("Invalid worksheet state.")
    if not extra:
        return state
    sheets = state.get("sheets", {}).copy()
    for key, color in extra.items():
        if key not in sheets or "highlight" in sheets[key] or color not in EXTRA_HIGHLIGHTS:
            raise ValueError("Invalid worksheet state.")
        sheets[key] = {**sheets[key], "highlight": color}
    return {**state, "sheets": sheets}
