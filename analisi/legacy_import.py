"""Read source tables from supported ZIP and XML project containers."""
from collections import Counter
import csv
from datetime import date
from io import StringIO
import json
import re
import tokenize
from itertools import zip_longest
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile, is_zipfile

import numpy as np
from pandas.api.types import is_numeric_dtype

from .category_order import WORKSHEET_ORDERS
from .data import (COLUMN_FORMULA_FUNCTIONS, ELEMENTWISE_FORMULA_FUNCTIONS, MAX_CELLS, MAX_COLUMNS, MAX_ENTRY,
                   RANDOM_FORMULA_CALLS, SHEET_LOGIC, _member, _table, formula, worksheet_logic_tokens)
from .formula_windows import CONDITIONAL_CALLS, WINDOW_CALLS, WINDOW_CLAUSES, WINDOW_KEYWORDS
from .graph_legend import MAX_LEGEND_KEY_LENGTH, typed_group_token
from .i18n import tr
from .info import InfoSelection, InfoSheet, InfoWidths, MAX_INFO_FIELDS, MAX_INFO_SHEETS
from .legacy_notes import WORKSHEET_NOTES, ImportedNote, archive_note, archive_note_appearance, xml_note, xml_note_appearance
from .legacy_project_metadata import saved_table_format
from .variable_types import VARIABLE_TYPES

_LEGACY_NS = "{http://graphpad.com/prism/Prism.htm}"
_XSLT_NS = "{http://www.w3.org/1999/XSL/Transform}"
_TABLE_FORMATS = {"multivariable", "column", "xy", "survival", "contingency", "grouped", "nested", "parts_of_whole"}
_Y_SUMMARY = {
    "SD": ("Mean", "SD"), "SE": ("Mean", "SEM"), "CV": ("Mean", "CV%"),
    "SDN": ("Mean", "SD", "N"), "SEN": ("Mean", "SEM", "N"), "CVN": ("Mean", "CV%", "N"),
    "low-high": ("Center", "Plus", "Minus"), "upper-lower-limits": ("Center", "Upper", "Lower"),
}
_ZIP_SUMMARY = {key: _Y_SUMMARY[value] for key, value in {
    "y_sd": "SD", "y_se": "SE", "y_cv": "CV", "y_sd_n": "SDN", "y_se_n": "SEN", "y_cv_n": "CVN",
    "y_plus_minus": "low-high", "y_high_low": "upper-lower-limits",
}.items()}
# These calls have matching semantics in the source format and in Trama.
_FORMULA_CALLS = (ELEMENTWISE_FORMULA_FUNCTIONS.keys() | COLUMN_FORMULA_FUNCTIONS.keys()
                  | WINDOW_CALLS | CONDITIONAL_CALLS.keys() | {"IF", "AND", "OR", "NOT"})


def _store_table(tables, title, frame):
    name, number = title, 2
    while name in tables:
        name = f"{title} ({number})"
        number += 1
    tables[name] = frame
    return name


def _finish(tables, skipped, info_sheets=None, *, import_warnings=None):
    if not tables and not info_sheets:
        message = "The legacy file has no supported source data tables."
        if skipped:
            message += " Unsupported sheets: " + ", ".join(skipped)
        raise ValueError(message)
    if skipped:
        for frame in tables.values():
            frame.attrs["skipped"] = skipped
        if import_warnings is not None:
            import_warnings.extend(skipped)
    return tables


def _json_object(archive, name):
    result = json.loads(_member(archive, name))
    if not isinstance(result, dict):
        raise ValueError(f"Invalid legacy metadata in {name}.")
    return result


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("Invalid identifier in legacy metadata.")
    return value


def _formula_recipe(expression, columns, *, allow_sampling=False, upper_probit=False):
    if not isinstance(expression, str) or len(expression) > 2048:
        raise ValueError("Unsupported legacy formula.")
    expression = expression.strip().removeprefix("=").strip()
    tokens = worksheet_logic_tokens(tokenize.generate_tokens(StringIO(expression).readline))
    window_form = any(kind == tokenize.NAME and value.upper() in WINDOW_CLAUSES | CONDITIONAL_CALLS.keys()
                      for kind, value in tokens)
    allowed_calls = _FORMULA_CALLS | RANDOM_FORMULA_CALLS if allow_sampling else _FORMULA_CALLS
    result, dependencies = [], set()
    compare_text = False
    depth, probit_calls = 0, []
    for i, (kind, value) in enumerate(tokens):
        if kind == tokenize.NAME:
            called = i + 1 < len(tokens) and tokens[i + 1] == (tokenize.OP, "(")
            column_key = value.upper() if value.isascii() else value
            if value in SHEET_LOGIC:
                pass
            elif called and upper_probit and value.upper() == "PROBIT":
                value = "NORMINV"
                probit_calls.append(depth + 1)
            elif called and value.upper() in allowed_calls:
                value = value.upper()
            elif not called and window_form and (
                    value.upper() in WINDOW_KEYWORDS or (value.upper() == "BY" and i > 0
                                                         and tokens[i - 1][1].upper() == "ORDER")):
                value = value.upper()
            elif not called and column_key == "MOD" and column_key not in columns:
                value = "MOD"
            elif not called and column_key in columns:
                name = columns[column_key]
                result.extend([(tokenize.NAME, "COL"), (tokenize.OP, "("),
                               (tokenize.STRING, repr(name)), (tokenize.OP, ")")])
                dependencies.add(name)
                continue
            else:
                raise ValueError("Unsupported legacy formula reference or function.")
        elif kind == tokenize.OP:
            if value == "(":
                depth += 1
            elif value == ")":
                if probit_calls and probit_calls[-1] == depth:
                    result.extend([(tokenize.OP, ","), (tokenize.NUMBER, "5"),
                                   (tokenize.OP, ","), (tokenize.NUMBER, "1"),
                                   (tokenize.OP, ","), (tokenize.STRING, '"right"')])
                    probit_calls.pop()
                depth -= 1
            elif value in {"=", "==", "!=", ">", "<", ">=", "<="}:
                compare_text = True
        result.append((kind, value))
    recipe = tokenize.untokenize(result).strip()
    if compare_text:
        recipe = f"CASE_INSENSITIVE(({recipe}))"
    return "=" + recipe, dependencies


def _letters(index):
    """Convert a zero-based column position to A, B, ..., AA."""
    result = ""
    while index >= 0:
        index, remainder = divmod(index, 26)
        result = chr(ord("A") + remainder) + result
        index -= 1
    return result


def _restore_formulas(frame, variables, transforms):
    columns = {_letters(i): frame.columns[column] for i, column in enumerate(variables)}
    pending, failed, restored = {}, set(), {}
    for column, expression in transforms.items():
        name = frame.columns[column]
        try:
            pending[name] = _formula_recipe(expression, columns)
        except (ValueError, SyntaxError, tokenize.TokenError):
            failed.add(name)
    while pending:
        # Keep at least one stored column for the editable project table.
        if len(restored) >= len(frame.columns) - 1:
            break
        ready = [name for name, (_, deps) in pending.items() if deps.isdisjoint(pending)]
        if not ready:
            break
        for name in ready:
            if len(restored) >= len(frame.columns) - 1:
                break
            expression, deps = pending.pop(name)
            if not deps.isdisjoint(failed):
                failed.add(name)
                continue
            try:
                frame[name] = formula(frame, expression)
            except ValueError:
                failed.add(name)
            else:
                restored[name] = expression
    if restored:
        frame.attrs["legacy_formulas"] = {name: restored[name] for name in frame if name in restored}
    if failed or pending:
        frame.attrs["import_warnings"] = ["Unsupported formulas left as stored values where available: "
                                          + ", ".join(name for name in frame if name in failed or name in pending)]
    return frame


def _category_order(metadata):
    categories = metadata.get("categories")
    if not isinstance(categories, list) or not 2 <= len(categories) <= 32:
        return ()
    if any(not isinstance(item, dict) or not isinstance(item.get("name"), str) for item in categories):
        return ()
    labels = tuple(item["name"] for item in categories)
    return labels if len(set(labels)) == len(labels) and all(labels) else ()


_VARIABLE_KINDS = {"continuous": "numeric", "continues": "numeric", "numeric": "numeric",
                   "categorical": "categorical", "text": "text", "label": "text"}


def _with_variable_types(frame, declared):
    """Retain recognized source types only when the imported values match them."""
    types = {}
    for position, source in declared.items():
        name = frame.columns[position]
        kind = _VARIABLE_KINDS.get(source) if isinstance(source, str) else None
        if kind is not None and (kind == "numeric") == is_numeric_dtype(frame[name]):
            types[name] = kind
    if types:
        frame.attrs[VARIABLE_TYPES] = types


def _zip_table(archive, names, table, remaining_cells, *, result=False):
    fmt = table.get("format")
    mode = table.get("dataFormat")
    ids = table.get("dataSets", [])
    if not isinstance(ids, list):
        raise ValueError("Invalid legacy data set list.")
    labels = _ZIP_SUMMARY.get(mode)
    allowed_format = fmt in _TABLE_FORMATS or (result and fmt == "view")
    allowed_mode = labels is not None or mode in ("y_single", "y_replicates") or (result and mode == "text")
    if not ids or not allowed_format or not allowed_mode:
        return None
    repeats = len(labels) if labels else table.get("replicatesCount") if mode == "y_replicates" else 1
    if type(repeats) is not int or repeats < 1:
        raise ValueError("Invalid legacy replicate count.")
    prefixes = [(table.get("rowTitlesDataSet"), "Row title", "text"),
                (table.get("xDataSet"), "X", None)]
    prefixes = [entry for entry in prefixes if entry[0] is not None]
    roles = [_identifier(uid) for uid in [*(entry[0] for entry in prefixes), *ids]]
    if len(set(roles)) != len(roles):
        raise ValueError("A legacy table uses the same data set in multiple column roles.")
    xmode = table.get("xDataSetFormat", "y_single")
    generated = xmode == "series" and table.get("xDataSet") is not None
    if xmode not in {"y_single", "y_error"} and not generated:
        return None
    width = len(prefixes) + len(ids) * repeats + int(xmode == "y_error" and table.get("xDataSet") is not None)
    if width > MAX_COLUMNS:
        raise ValueError("Legacy data table exceeds the column limit.")
    headers, kinds, variables, transforms, slices = [], [], [], {}, {}
    sequence = None
    category_orders = {}
    for uid, default, kind in prefixes:
        metadata = _json_object(archive, f"data/sets/{_identifier(uid)}.json")
        name = metadata.get("title") or default
        start = len(headers)
        headers.append(name)
        kinds.append(kind or metadata.get("currentType", metadata.get("dataType")))
        if default == "X" and xmode == "y_error":
            headers.append(f"{name} [Error]")
            kinds.append(None)
        if default == "X" and generated:
            replicates = metadata.get("replicates")
            if not isinstance(replicates, list) or len(replicates) != 1:
                return None
            replicate = replicates[0]
            if not isinstance(replicate, dict) or replicate.get("@class") != "SeriesReplicate":
                return None
            start_value, interval = replicate.get("startValue"), replicate.get("interval")
            if type(start_value) not in (int, float) or type(interval) not in (int, float):
                return None
            if not np.isfinite([start_value, interval]).all():
                return None
            sequence = start, start_value, interval
        slices[uid] = slice(start, len(headers))
    for number, uid in enumerate(ids, 1):
        metadata = _json_object(archive, f"data/sets/{_identifier(uid)}.json")
        name = metadata.get("title") or f"Y{number}"
        kind = "text" if mode == "text" else metadata.get("currentType", metadata.get("dataType"))
        start = len(headers)
        if repeats == 1 and fmt == "multivariable":
            if kind == "categorical" and (order := _category_order(metadata)):
                category_orders[uid] = order
            variables.append(len(headers))
            source = metadata.get("valuesStorageData")
            if isinstance(source, dict) and source.get("@class") == "TransformDataSource":
                transforms[len(headers)] = source.get("transform")
        if labels:
            headers.extend(f"{name} [{label}]" for label in labels)
        else:
            headers.extend(name if repeats == 1 else f"{name} [{i + 1}]" for i in range(repeats))
        kinds.extend([kind] * repeats)
        slices[uid] = slice(start, len(headers))
    path = f"data/tables/{_identifier(table.get('uid'))}/"
    csv_name = path + "data.csv"
    content_name = path + "content.json"
    expected_rows = None
    stored_width = width - int(generated)
    if content_name in names:
        content = _json_object(archive, content_name)
        declared_width = content.get("numberOfColumns")
        expected_rows = content.get("numberOfRows")
        if (type(declared_width) is not int or declared_width != stored_width
                or type(expected_rows) is not int or expected_rows < 0):
            raise ValueError("Legacy table storage dimensions do not match its columns.")
        if expected_rows * width > remaining_cells:
            raise ValueError("Legacy data tables exceed the cell limit.")
    csv_text = _member(archive, csv_name) if csv_name in names or expected_rows != 0 else ""
    rows = []
    for row in csv.reader(StringIO(csv_text, newline=""), strict=True):
        if (len(rows) + 1) * width > remaining_cells:
            raise ValueError("Legacy data tables exceed the cell limit.")
        if len(row) > stored_width:
            raise ValueError("Legacy CSV row is wider than its table metadata.")
        if sequence:
            position, start_value, interval = sequence
            if len(row) < position:
                row.extend([""] * (position - len(row)))
            value = start_value + len(rows) * interval
            if not np.isfinite(value):
                raise ValueError("Generated legacy X values exceed the numeric range.")
            row.insert(position, value)
        rows.append(row)
    if expected_rows is not None and len(rows) != expected_rows:
        raise ValueError("Legacy CSV row count differs from its table metadata.")
    frame = _table(headers, rows, kinds)
    frame.attrs["table_format"] = fmt
    _with_variable_types(frame, {index: kinds[index] for index in variables})
    frame.attrs["legacy_columns"] = {uid: list(frame.columns[region]) for uid, region in slices.items()}
    frame.attrs["legacy_x"] = table.get("xDataSet")
    frame.attrs["legacy_y"] = ids
    frame.attrs["legacy_y_format"] = mode
    if category_orders:
        frame.attrs["legacy_category_orders"] = category_orders
        orders = {}
        for uid, labels in category_orders.items():
            columns = frame.attrs["legacy_columns"].get(uid, ())
            if len(columns) == 1:
                tokens = [typed_group_token(label) for label in labels]
                if all(len(token) <= MAX_LEGEND_KEY_LENGTH for token in tokens):
                    orders[columns[0]] = tokens
        if orders:
            frame.attrs[WORKSHEET_ORDERS] = orders
    return _restore_formulas(frame, variables, transforms) if transforms else frame


def _zip_info_text(value):
    if isinstance(value, dict):
        value = value.get("string")
    if not isinstance(value, str):
        raise ValueError("Invalid legacy Info text.")
    return value


def _zip_sheet_notes(archive, sheet_path, ids, *, limit=MAX_INFO_SHEETS):
    if not isinstance(ids, list) or len(ids) > MAX_INFO_SHEETS:
        return ()
    notes, seen = [], set()
    for entry in ids:
        if len(notes) >= limit:
            break
        try:
            uid = _identifier(entry)
            if uid in seen:
                continue
            seen.add(uid)
            note = _json_object(archive, f"{sheet_path}/floating_notes/{uid}.json")
            if note.get("@class") != "FloatingNote" or note.get("uid") != uid:
                continue
            if note.get("isCompatibilityNote") is True or (note.get("isAuto") is True and note.get("isReadOnly") is True):
                continue
            formatted = archive_note(note.get("text"))
            if formatted.text.strip():
                notes.append(formatted._replace(appearance=archive_note_appearance(note)))
        except (KeyError, ValueError):
            continue
    return tuple(notes)


def _info_selection(raw):
    try:
        start, end = raw["startCell"], raw["endCell"]
        rows = (start["row"], end["row"])
        cols = (start["column"], end["column"])
        # A header selection can start at -1; only its data cells go on the clipboard.
        if any(type(n) is not int or n < -1 for n in (*rows, *cols)):
            return None
        return InfoSelection(max(0, min(rows)), max(0, min(cols)), max(rows), max(cols))
    except (TypeError, KeyError, ValueError):
        return None


def _zip_info(archive, ids, target, skipped, *, data_names, focused=None):
    if not isinstance(ids, list) or len(ids) > MAX_INFO_SHEETS:
        raise ValueError("Invalid legacy Info sheet list or too many sheets.")
    seen = set()
    selected = None
    for entry in ids:
        title = "Info sheet"
        try:
            uid = _identifier(entry)
            if uid in seen:
                raise ValueError("Duplicate legacy Info sheet identifier.")
            seen.add(uid)
            sheet = _json_object(archive, f"info/{uid}/sheet.json")
            if sheet.get("@class") != "InfoSheet" or sheet.get("uid") != uid:
                raise ValueError("Invalid legacy Info sheet identity.")
            title = _zip_info_text(sheet.get("title") or "Info sheet")
            fields = sheet.get("constants", [])
            if not isinstance(fields, list) or len(fields) > MAX_INFO_FIELDS:
                raise ValueError("Invalid legacy Info constant list.")
            pairs = [(_zip_info_text(row["name"]), _zip_info_text(row["value"])) for row in fields]
            stored_date = sheet.get("experimentDate")
            try:
                experiment_date = date.fromisoformat(stored_date) if isinstance(stored_date, str) else None
            except ValueError:
                experiment_date = None
            has_date = experiment_date is not None and experiment_date.isoformat() == stored_date
            if has_date:
                if pairs:
                    pairs[0] = (pairs[0][0], stored_date)
                else:
                    pairs.append(("", stored_date))
            try:
                note = archive_note(sheet.get("notesText", ""))
            except ValueError:
                skipped.append(tr("import.skipped_info_note", name=title))
                note = ImportedNote("")
            view = sheet.get("uiState")
            widths = InfoWidths()
            if isinstance(view, dict):
                try:
                    widths = InfoWidths(view.get("constantPanelProportion", widths.panel),
                                        view.get("columnNamesWidth", widths.name),
                                        view.get("columnValuesWidth", widths.value))
                except ValueError:
                    pass  # A malformed view can still contain usable constants and notes.
            # A local constant must never leak to unrelated tables if its source was skipped.
            owner = sheet.get("linkedDataSheetID")
            table = data_names.get(owner) if isinstance(owner, str) else None
            resolved = "linkedDataSheetID" not in sheet or table is not None
            imported = InfoSheet(title, tuple(pairs), note.text, table=table, use_constants=resolved,
                                 note_styles=note.styles, note_scripts=note.scripts,
                                 note_layout=note.layout, note_paragraphs=note.paragraphs,
                                 note_typography=note.typography, note_colors=note.colors,
                                 note_links=note.links, note_alignments=note.alignments, widths=widths,
                                 selection=_info_selection(sheet.get("selectedCellsRange")),
                                 has_date_row=has_date)
            if not resolved:
                skipped.append(tr("import.skipped_info_link", name=title))
            target.append(imported)
            if uid == focused:
                selected = imported.uid
        except (KeyError, TypeError, ValueError):
            skipped.append(title)
    return selected


def _saved_opening_sheet(document, sheets):
    settings = document.get("uiSettings")
    if not isinstance(settings, dict) or settings.get("viewMode") != "sheet":
        return None
    category = settings.get("currentSheetType")
    current = settings.get("currentSheets")
    if not isinstance(category, str) or not isinstance(current, dict):
        return None
    kind = {"Data": "data", "Graph": "graph", "Info": "info", "Layout": "layout", "Analysis": "analysis"}.get(category)
    try:
        uid = _identifier(current.get(kind))
    except ValueError:
        return None
    entries = sheets.get({"graph": "graphs", "layout": "layouts", "analysis": "analyses"}.get(kind, kind), [])
    if isinstance(entries, list) and entries.count(uid) == 1:
        return kind, uid
    return None


def _legacy_zip(path, restore=False, info_sheets=None, initial_sheet=None, *, import_warnings=None):
    tables, skipped, cells = {}, [], 0
    destination = None
    try:
        with ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > 25_000 or sum(member.file_size for member in members) > 4 * MAX_ENTRY:
                raise ValueError("Legacy project exceeds the decompressed size or entry limit.")
            names = {member.filename for member in members}
            if len(names) != len(members):
                raise ValueError("Legacy project contains duplicate archive entries.")
            document = _json_object(archive, "document.json")
            sheets = document.get("sheets")
            ids = sheets.get("data", []) if isinstance(sheets, dict) else None
            if not isinstance(ids, list) or len(ids) > 256:
                raise ValueError("Invalid legacy data sheet list or too many sheets.")
            focused = _saved_opening_sheet(document, sheets) if restore and initial_sheet is not None else None
            seen = set()
            sources = {}
            data_names = {}
            for uid in ids:
                uid = _identifier(uid)
                if uid in seen:
                    raise ValueError("Legacy document contains a duplicate data sheet identifier.")
                seen.add(uid)
                sheet = _json_object(archive, f"data/sheets/{uid}/sheet.json")
                title = sheet.get("title") or uid
                table = sheet.get("table")
                if not isinstance(title, str) or not isinstance(table, dict):
                    raise ValueError("Invalid legacy data sheet metadata.")
                try:
                    frame = _zip_table(archive, names, table, MAX_CELLS - cells)
                except (KeyError, TypeError, ValueError, csv.Error) as error:
                    raise ValueError(f"{title}: {error}") from error
                if frame is None:
                    skipped.append(title)
                    continue
                if restore and (notes := _zip_sheet_notes(archive, f"data/sheets/{uid}", sheet.get("floatingNotes", []))):
                    frame.attrs[WORKSHEET_NOTES] = notes
                cells += frame.size
                name = _store_table(tables, title, frame)
                sources[uid] = frame
                if sheet.get("uid") == uid:
                    data_names[uid] = name
                    if focused == ("data", uid):
                        destination = "data", name
            if restore and tables:
                from .legacy_restore import restore_sheets

                try:
                    restored_view = restore_sheets(archive, names, sheets, sources, tables, cells, focused=focused,
                                                   skipped_notes=skipped)
                    if restored_view is not None:
                        destination = restored_view
                except (TypeError, ValueError):
                    next(iter(tables.values())).attrs.setdefault("import_warnings", []).append(
                        "Some saved sheet metadata could not be read.")
            if info_sheets is not None:
                info_focus = focused[1] if focused is not None and focused[0] == "info" else None
                info_id = _zip_info(archive, sheets.get("info", []), info_sheets, skipped,
                                    data_names=data_names, focused=info_focus)
                if info_id is not None:
                    destination = "info", info_id
    except (BadZipFile, RuntimeError, KeyError, UnicodeError, csv.Error) as error:
        raise ValueError(f"Invalid or unreadable legacy archive: {error}") from error
    if destination is not None:
        initial_sheet.append(destination)
    return _finish(tables, skipped, info_sheets, import_warnings=import_warnings)


def _xml_text(element):
    return "".join(element.itertext()) if element is not None else ""


def _xml_tables(root, ns):
    elements = root.findall(ns + "Table")
    if len(elements) > 256:
        raise ValueError("Project contains too many data sheets.")
    order = {}
    for ref in root.findall(f"{ns}TableSequence/{ns}Ref"):
        order.setdefault(ref.get("ID"), len(order))
    return sorted(elements, key=lambda table: order.get(table.get("ID"), len(order)))


def _xml_column(table, column, ns, role, fallback):
    subs = column.findall(ns + "Subcolumn")
    if not subs or (role == "RowTitlesColumn" and not any(sub.findall(ns + "d") for sub in subs)):
        return []
    title = _xml_text(column.find(ns + "Title")) or fallback
    yformat, xformat = table.get("YFormat"), table.get("XFormat")
    labels = _Y_SUMMARY.get(yformat) if role == "YColumn" else None
    if role == "XColumn" and xformat == "error":
        labels = ("Value", "Error")
    if labels is not None and len(subs) != len(labels):
        raise ValueError(f"{title}: summary subcolumns do not match the declared format.")
    mv_type = column.get("MVType", "").rpartition("|")[2].lower()
    text = (role in {"RowTitlesColumn", "XAdvancedColumn"} or mv_type in {"label", "categorical", "text"}
            or (role == "YColumn" and yformat == "text") or (role == "XColumn" and xformat == "text"))
    result = []
    for i, sub in enumerate(subs):
        if role == "XAdvancedColumn":
            name = f"{title} [{xformat.title()}]" if len(subs) == 1 else f"{title} [{xformat.title()} {i + 1}]"
        elif labels:
            name = f"{title} [{labels[i]}]"
        else:
            name = title if len(subs) == 1 else f"{title} [{i + 1}]"
        values, excluded = [], []
        for index, cell in enumerate(sub.findall(ns + "d")):
            values.append(_xml_text(cell))
            if cell.get("Excluded", "").lower() in {"1", "true", "yes"}:
                excluded.append(index)
        kind = "text" if text else _VARIABLE_KINDS.get(mv_type)
        result.append((name, kind, values, excluded))
    return result


def _xml_info(root, ns, target, skipped):
    elements = root.findall(ns + "Info")
    if len(elements) > MAX_INFO_SHEETS:
        raise ValueError("Project contains too many Info sheets.")
    order = {}
    for ref in root.findall(f"{ns}InfoSequence/{ns}Ref"):
        order.setdefault(ref.get("ID"), len(order))
    for element in sorted(elements, key=lambda sheet: order.get(sheet.get("ID"), len(order))):
        title = _xml_text(element.find(ns + "Title")) or element.get("ID") or "Info sheet"
        fields = element.findall(ns + "Constant")
        try:
            if len(fields) > MAX_INFO_FIELDS:
                raise ValueError("Legacy Info sheet contains too many constants.")
            pairs = tuple((_xml_text(row.find(ns + "Name")), _xml_text(row.find(ns + "Value"))) for row in fields)
            try:
                note = xml_note(element.find(ns + "Notes"))
            except ValueError:
                skipped.append(tr("import.skipped_info_note", name=title))
                note = ImportedNote("")
            target.append(InfoSheet(title, pairs, note.text, note_styles=note.styles,
                                    note_typography=note.typography, note_colors=note.colors, note_links=note.links))
        except ValueError:
            skipped.append(title)


def _xml_worksheet_notes(table, ns):
    notes = []
    for element in table.iterfind(ns + "FloatingNote"):
        if len(notes) == MAX_INFO_SHEETS:
            break
        try:
            note = xml_note(element)
        except ValueError:
            continue
        if note.text.strip():
            notes.append(note._replace(appearance=xml_note_appearance(element)))
    return tuple(notes)


def _legacy_xml(path, info_sheets=None, *, restore=False, import_warnings=None):
    data = path.read_bytes()
    if b"<!DOCTYPE" in data.replace(b"\0", b"").upper():
        raise ValueError("Legacy XML files containing a DOCTYPE are unsupported.")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise ValueError("Invalid legacy XML.") from error
    if root.tag == _XSLT_NS + "stylesheet":
        # Installer tutorial XML may be wrapped for browser display. Read
        # the literal data document and leave the stylesheet inert.
        root = root.find(_LEGACY_NS + "GraphPadPrismFile")
    if root is None or root.tag not in {"GraphPadPrismFile", _LEGACY_NS + "GraphPadPrismFile"}:
        raise ValueError("Unrecognized legacy XML document.")
    ns = root.tag[:-len("GraphPadPrismFile")]
    tables, skipped, total_cells = {}, [], 0
    xml_sources, column_sources = {}, {}
    xml_tables = _xml_tables(root, ns)
    table_ids = Counter(table.get("ID") for table in xml_tables) if restore else {}
    for table in xml_tables:
        title = _xml_text(table.find(ns + "Title")) or table.get("ID") or "Data"
        if table.get("TableType") == "Result":
            continue
        columns, x_spans, y_spans = [], [], []
        declared = {}
        table_format = saved_table_format(table.get("ExtTableType") or table.get("TableType", "column"))
        xformat = table.get("XFormat")
        for column in table:
            role = column.tag.removeprefix(ns)
            if role == "RowTitlesColumn":
                fallback = "Row title"
            elif role == "XColumn" or (role == "XAdvancedColumn" and xformat in {"date", "startenddate", "time"}):
                fallback = "X"
            elif role == "YColumn":
                fallback = f"Y{len(columns) + 1}"
            else:
                continue
            start = len(columns)
            columns.extend(_xml_column(table, column, ns, role, fallback))
            if table_format == "multivariable" and role == "YColumn" and len(columns) == start + 1:
                mode, _, kind = column.get("MVType", "").partition("|")
                if mode.casefold() == "manual":
                    declared[start] = kind.lower()
            if role == "XColumn" and len(columns) > start:
                x_spans.append((start, len(columns)))
            if role == "YColumn" and len(columns) > start:
                y_spans.append((start, len(columns), _xml_text(column.find(ns + "Title")) or fallback))
        if not columns:
            skipped.append(title)
            continue
        names, kinds, values, excluded = zip(*columns, strict=True)
        total_cells += max(map(len, values)) * len(columns)
        if len(columns) > MAX_COLUMNS or total_cells > MAX_CELLS:
            raise ValueError("Legacy XML tables exceed the size limit.")
        frame = _table(names, [list(row) for row in zip_longest(*values)], kinds, decimal_mark=",")
        frame.attrs["excluded"] = sorted((row, col) for col, rows in enumerate(excluded) for row in rows)
        frame.attrs["table_format"] = table_format
        _with_variable_types(frame, declared)
        if restore and (notes := _xml_worksheet_notes(table, ns)):
            frame.attrs[WORKSHEET_NOTES] = notes
        if table_format.casefold() == "nested":
            frame.attrs["worksheet_roles"] = {"x": [], "y": [frame.columns[a:b].tolist() for a, b, _ in y_spans]}
        _store_table(tables, title, frame)
        if (restore and table_format.casefold() == "oneway" and xformat == "none"
                and len(y_spans) == len(frame.columns) and all(stop - start == 1 for start, stop, _ in y_spans)
                and table_ids[table.get("ID")] == 1
                and (match := re.fullmatch(r"Table(0|[1-9][0-9]{0,4})", table.get("ID", "")))):
            column_sources[int(match[1])] = frame
        if (restore and table_format.casefold() == "xy" and xformat == "numbers" and table.get("YFormat") == "replicates"
                and len(x_spans) == 1 and table_ids[table.get("ID")] == 1
                and (match := re.fullmatch(r"Table(0|[1-9][0-9]{0,4})", table.get("ID", "")))):
            start, stop = x_spans[0]
            if stop - start == 1:
                groups = [(label, frame.columns[a:b].tolist()) for a, b, label in y_spans]
                xml_sources[int(match[1])] = frame, frame.columns[start], groups
    if xml_sources:
        from .legacy_xml_xy import attach_xml_error_graphs

        attach_xml_error_graphs(root, ns, xml_sources)
    elif restore and not xml_tables:
        from .legacy_xml_generated import recover_generated_graphs
        from .legacy_xml_xy import template_data

        payload = template_data(root, ns)
        if payload is not None:
            for title, frame in recover_generated_graphs(payload):
                _store_table(tables, title, frame)
    if column_sources:
        from .legacy_xml_qc import attach_qc_graphs
        from .legacy_xml_xy import template_data

        payload = template_data(root, ns)
        if payload is not None:
            attach_qc_graphs(payload, column_sources)
    if info_sheets is not None:
        _xml_info(root, ns, info_sheets, skipped)
    return _finish(tables, skipped, info_sheets, import_warnings=import_warnings)


def load_legacy(path, *, restore=False, info_sheets=None, initial_sheet=None, import_warnings=None):
    with path.open("rb") as stream:
        header = stream.read(256)
    if header.startswith(b"PK") or is_zipfile(path):
        return _legacy_zip(path, restore=restore, info_sheets=info_sheets,
                           initial_sheet=initial_sheet, import_warnings=import_warnings)
    if path.stat().st_size > MAX_ENTRY:
        raise ValueError("Legacy input file exceeds 32 MiB.")
    if header.startswith(b"PCFFGRA4"):
        from .legacy_binary import load_legacy_binary

        return load_legacy_binary(path, restore=restore, info_sheets=info_sheets, import_warnings=import_warnings)
    xml_header = header.removeprefix(b"\xef\xbb\xbf").lstrip().startswith((b"<", b"\xff\xfe", b"\xfe\xff"))
    if header.startswith(b"PCFF") or (path.suffix.lower() in {".pzf", ".pzt"} and not xml_header):
        raise ValueError("This legacy binary project is unsupported. Save a copy as .prism or .pzfx in the source application.")
    return _legacy_xml(path, info_sheets=info_sheets, restore=restore, import_warnings=import_warnings)
