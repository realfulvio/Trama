"""Search across the contents of a project: data worksheets, available results and Info sheets.

The engine reuses ``analisi.cell_search.SearchOptions`` so literal Unicode matching, case sensitivity,
whole-cell matching and displayed/stored numeric text stay identical to Find in Cells. Scanning runs in
bounded row chunks without materialising a full-sheet string matrix, keeps stable sheet/row/column
identities and revision stamps, deduplicates Info sheets and floating notes by ``uid``, enforces a
display cap (``MATCH_LIMIT = 5000``) while counting all matches when a scan finishes, and never writes
temporary files or persistent indexes.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Any

import numpy as np
import pandas as pd

from .cell_search import SearchOptions, cell_name, may_match_number
from .worksheet_column_identity import current_ids
from .worksheet_number_format import edit_text
from .worksheet_row_identity import current_spans, row_of, row_tokens

MATCH_LIMIT = 5000

KIND_DATA = "data"
KIND_RESULT = "result"
KIND_INFO = "info"

INFO_FIELD = "field"
INFO_NOTE = "note"


@dataclass(frozen=True)
class ProjectSearchScope:
    """Independent section toggles for a project content search."""
    data: bool = True
    results: bool = True
    info: bool = True

    @property
    def empty(self) -> bool:
        return not (self.data or self.results or self.info)


@dataclass(frozen=True)
class ProjectMatch:
    """One match in a project, carrying stable identities and revision for safe navigation."""
    kind: str                       # KIND_DATA | KIND_RESULT | KIND_INFO
    sheet_uid: str                  # dataset.uid | run.uid | info_sheet.uid
    sheet_title: str
    row_index: int                  # 0-based row (or 0-based line in a note)
    col_index: int                  # 0-based column (or 0-based char offset within line)
    position: int                   # 0 for cells/constants; char start offset in Info note
    end_position: int               # 0 for cells/constants; char end offset in Info note
    preview: str                    # Displayed cell text or single-line note excerpt
    plain_text: str                 # Full-precision stored value for copy
    revision: int
    # Data-specific metadata
    col_name: str = ""
    row_token: str | None = None
    col_token: str | None = None
    excluded: bool = False
    filtered: bool = False
    # Result-specific metadata
    result_id: int | None = None
    table_key: str = ""
    table_caption: str = ""
    tab_index: int = -1
    col_header: str = ""
    stale_result: bool = False
    # Info-specific metadata
    info_kind: str = ""             # INFO_FIELD | INFO_NOTE
    field_name: str = ""
    floating: bool = False
    host_title: str = ""
    info_obj_id: tuple[int, int] | None = None

    @property
    def data_address(self) -> str:
        return cell_name(self.row_index, self.col_index)


@dataclass(frozen=True)
class DataSheetTarget:
    """Read-only description of one worksheet to scan."""
    uid: str
    title: str
    frame: pd.DataFrame
    raw: pd.DataFrame
    formulas: Mapping[str, str]
    formats: Any                    # analisi.worksheet_number_format.Renderer | None
    excluded: frozenset[tuple[int, int]]
    filter_mask: np.ndarray | None  # True = visible, False = hidden by view filter
    revision: int
    formula_errors: Mapping[int, str] = ()  # type: ignore[assignment]


@dataclass(frozen=True)
class ResultTableTarget:
    """Read-only description of one already-computed result table tab to scan."""
    run_uid: str
    sheet_title: str
    result_id: int
    table_key: str
    table_caption: str
    tab_index: int
    rows: int
    columns: int
    column_headers: tuple[str, ...]
    cell_texts: Callable[[int, int, int], list[tuple[str, str, str] | None] | None]
    revision: int
    stale: bool = False


@dataclass(frozen=True)
class InfoSheetTarget:
    """Read-only description of one Info sheet or floating note to scan."""
    uid: str
    title: str
    fields: tuple[tuple[str, str], ...]
    notes: str
    floating: bool
    host_title: str
    info_obj_id: tuple[int, int]
    revision: int


def _default_display(value: Any) -> str:
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (float, np.floating)):
        return str(value).removesuffix(".0")
    return str(value)


def note_excerpt(text: str, start: int, end: int, *, radius: int = 60) -> tuple[str, str, int, int]:
    """Return ``(preview, full_line, line_index_0, col_index_0)`` for ``text[start:end]``."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    line_index = text.count("\n", 0, line_start)
    col_index = start - line_start
    full_line = text[line_start:line_end].replace("\r", "")
    # Single-line excerpt around the match if the line is very long or the match spans lines.
    if "\n" in text[start:end]:
        snippet = text[start:end].replace("\r", "").replace("\n", " ↵ ")
        if len(snippet) > 2 * radius:
            snippet = snippet[:2 * radius].rstrip() + "…"
        return snippet, text[start:end], line_index, col_index
    rel_start = start - line_start
    rel_end = end - line_start
    if len(full_line) <= 2 * radius + (rel_end - rel_start):
        return full_line, full_line, line_index, col_index
    left = max(0, rel_start - radius)
    right = min(len(full_line), rel_end + radius)
    prefix = "…" if left > 0 else ""
    suffix = "…" if right < len(full_line) else ""
    return f"{prefix}{full_line[left:right]}{suffix}", full_line, line_index, col_index


def resolve_data_position(dataset: Any, match: ProjectMatch) -> tuple[int, int] | None:
    """Resolve ``(row_index, col_index)`` via stable row/column identities, or ``None``."""
    if match.kind != KIND_DATA or dataset is None or getattr(dataset, "uid", None) != match.sheet_uid:
        return None
    if not match.row_token or not match.col_token:
        return None
    spans = current_spans(dataset.raw)
    if spans is None:
        return None
    row_1based = row_of(spans, match.row_token)
    if row_1based is None:
        return None
    row = row_1based - 1
    col_ids = current_ids(dataset.raw, dataset.formulas)
    col_name = next((name for name, token in col_ids.items() if token == match.col_token), None)
    if col_name is None:
        return None
    columns = dataset.columns
    if col_name not in columns:
        return None
    return row, columns.index(col_name)


class ProjectScan:
    """Chunked, streaming scanner across data worksheets, available result tables and Info sheets.

    Each call to ``step()`` scans at most one chunk of rows of the current table (or one Info sheet),
    updating ``matches`` (capped at ``limit``) and ``total_matches`` (exact count across the whole scan)
    in strict ``(sheet, row, column, position)`` order.
    """

    def __init__(
        self,
        targets: Sequence[DataSheetTarget | ResultTableTarget | InfoSheetTarget],
        options: SearchOptions,
        *,
        limit: int = MATCH_LIMIT,
        chunk: int = 1024,
        display: Callable[[Any], str] | None = None,
        pending_results: int = 0,
    ):
        self.pattern = options.pattern()  # Validates non-empty query before any work.
        self.match = self.pattern.fullmatch if options.whole_cell else self.pattern.search
        self.options = options
        self.limit = max(1, int(limit))
        self.chunk = max(1, int(chunk))
        self.display = display or _default_display
        self.pending_results = max(0, int(pending_results))
        self.numeric_query = may_match_number(options.query)

        # Deduplicate Info sheets and floating notes strictly by their stable ``uid``.
        deduped: list[DataSheetTarget | ResultTableTarget | InfoSheetTarget] = []
        seen_info: set[str] = set()
        for target in targets:
            if isinstance(target, InfoSheetTarget):
                if target.uid in seen_info:
                    continue
                seen_info.add(target.uid)
            deduped.append(target)
        self.targets = tuple(deduped)

        self._work_per_target = tuple(self._target_units(t) for t in self.targets)
        self._total_work = sum(self._work_per_target)
        self._done_work = 0
        self._target_index = 0
        self._row_cursor = 0
        self._prepared_target_index = -1
        self._prepared_data: dict[str, Any] | None = None

        self.matches: list[ProjectMatch] = []
        self.last_batch: list[ProjectMatch] = []
        self.total_matches: int = 0
        self.cancelled: bool = False
        self.done: bool = not self.targets

    @staticmethod
    def _target_units(target: DataSheetTarget | ResultTableTarget | InfoSheetTarget) -> int:
        if isinstance(target, DataSheetTarget):
            return max(1, len(target.frame))
        if isinstance(target, ResultTableTarget):
            return max(1, target.rows)
        return max(1, len(target.fields) + (1 if target.notes else 0))

    @property
    def progress(self) -> float:
        if self.done or self._total_work <= 0:
            return 1.0
        return min(1.0, self._done_work / self._total_work)

    @property
    def truncated(self) -> bool:
        return self.total_matches > len(self.matches)

    def cancel(self) -> None:
        self.cancelled = True

    def _prepare_data_target(self, target: DataSheetTarget) -> dict[str, Any]:
        frame = target.frame
        ncols = len(frame.columns)
        col_ids = current_ids(target.raw, target.formulas)
        col_names = tuple(str(name) for name in frame.columns)
        col_tokens = tuple(col_ids.get(name) for name in frame.columns)
        formats = target.formats
        errors = set(target.formula_errors) if target.formula_errors else set()
        col_meta = []
        for col in range(ncols):
            if col in errors:
                col_meta.append((True, False, False))
                continue
            series = frame.iloc[:, col]
            is_num = pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype)
            formatted = formats is not None and formats.formats.get(col) is not None
            skip = is_num and not self.numeric_query and not formatted
            col_meta.append((skip, is_num, formatted))
        return {
            "col_names": col_names,
            "col_tokens": col_tokens,
            "col_meta": col_meta,
            "nrows": len(frame),
            "ncols": ncols,
        }

    def step(self) -> bool:
        """Scan one chunk and return True when the whole scan is finished."""
        self.last_batch = []
        if self.done or self.cancelled:
            return True
        target = self.targets[self._target_index]
        if isinstance(target, DataSheetTarget):
            finished = self._step_data(target)
        elif isinstance(target, ResultTableTarget):
            finished = self._step_result(target)
        else:
            finished = self._step_info(target)
        if finished:
            self._target_index += 1
            self._row_cursor = 0
            self._prepared_target_index = -1
            self._prepared_data = None
            self.done = self._target_index >= len(self.targets)
        return self.done

    def _step_data(self, target: DataSheetTarget) -> bool:
        if self._prepared_target_index != self._target_index:
            self._prepared_data = self._prepare_data_target(target)
            self._prepared_target_index = self._target_index
        meta = self._prepared_data
        assert meta is not None
        nrows = meta["nrows"]
        ncols = meta["ncols"]
        if nrows == 0 or ncols == 0:
            self._done_work += self._work_per_target[self._target_index]
            return True

        start = self._row_cursor
        stop = min(nrows, start + self.chunk)
        frame = target.frame
        formats = target.formats
        display_fn = self.display
        match_fn = self.match
        col_meta = meta["col_meta"]
        still_collecting = len(self.matches) < self.limit

        if still_collecting:
            found: list[tuple[int, int, str, str]] = []
            for col in range(ncols):
                skip, _is_num, formatted = col_meta[col]
                if skip:
                    continue
                values = frame.iloc[start:stop, col].to_numpy(dtype=object, na_value=None)
                for offset, value in enumerate(values):
                    if value is None or value is pd.NA:
                        continue
                    if isinstance(value, str):
                        if value and match_fn(value):
                            found.append((start + offset, col, value, value))
                        continue
                    if isinstance(value, (float, np.floating)) and math.isnan(value):
                        continue
                    stored = edit_text(value)
                    if not stored:
                        continue
                    screen = formats.text(col, value) if formatted else None
                    visible = screen if screen is not None else display_fn(value)
                    if match_fn(stored) or (visible and visible != stored and match_fn(visible)):
                        found.append((start + offset, col, visible, stored))
            if found:
                found.sort(key=lambda item: (item[0], item[1]))
                self.total_matches += len(found)
                remaining = self.limit - len(self.matches)
                kept = found[:remaining]
                tokens = row_tokens(target.raw, [item[0] for item in kept])
                col_names = meta["col_names"]
                col_tokens = meta["col_tokens"]
                excluded = target.excluded
                fmask = target.filter_mask
                fmask_len = len(fmask) if fmask is not None else 0
                batch = []
                for (row, col, preview, plain), rtok in zip(kept, tokens):
                    is_filtered = fmask is not None and row < fmask_len and not bool(fmask[row])
                    batch.append(ProjectMatch(
                        kind=KIND_DATA,
                        sheet_uid=target.uid,
                        sheet_title=target.title,
                        row_index=row,
                        col_index=col,
                        position=0,
                        end_position=0,
                        preview=preview,
                        plain_text=plain,
                        revision=target.revision,
                        col_name=col_names[col],
                        row_token=rtok,
                        col_token=col_tokens[col],
                        excluded=(row, col) in excluded,
                        filtered=is_filtered,
                    ))
                self.matches.extend(batch)
                self.last_batch = batch
        else:
            # Past MATCH_LIMIT: count accurately without allocating ProjectMatch or row tokens.
            count = 0
            for col in range(ncols):
                skip, _is_num, formatted = col_meta[col]
                if skip:
                    continue
                values = frame.iloc[start:stop, col].to_numpy(dtype=object, na_value=None)
                for value in values:
                    if value is None or value is pd.NA:
                        continue
                    if isinstance(value, str):
                        if value and match_fn(value):
                            count += 1
                        continue
                    if isinstance(value, (float, np.floating)) and math.isnan(value):
                        continue
                    stored = edit_text(value)
                    if not stored:
                        continue
                    if match_fn(stored):
                        count += 1
                        continue
                    screen = formats.text(col, value) if formatted else None
                    visible = screen if screen is not None else display_fn(value)
                    if visible and visible != stored and match_fn(visible):
                        count += 1
            self.total_matches += count

        self._row_cursor = stop
        self._done_work += stop - start
        return stop >= nrows

    def _step_result(self, target: ResultTableTarget) -> bool:
        nrows = target.rows
        ncols = target.columns
        if nrows == 0 or ncols == 0:
            self._done_work += self._work_per_target[self._target_index]
            return True

        start = self._row_cursor
        stop = min(nrows, start + self.chunk)
        match_fn = self.match
        still_collecting = len(self.matches) < self.limit

        if still_collecting:
            found: list[tuple[int, int, str, str]] = []
            for col in range(ncols):
                texts = target.cell_texts(col, start, stop)
                if not texts:
                    continue
                for offset, candidates in enumerate(texts):
                    if not candidates:
                        continue
                    stored, shown, copied = candidates
                    if (stored and match_fn(stored)) or (shown and match_fn(shown)) or (copied and match_fn(copied)):
                        found.append((start + offset, col, shown, copied or stored))
            if found:
                found.sort(key=lambda item: (item[0], item[1]))
                self.total_matches += len(found)
                remaining = self.limit - len(self.matches)
                batch = []
                for row, col, preview, plain in found[:remaining]:
                    header = target.column_headers[col] if col < len(target.column_headers) else ""
                    batch.append(ProjectMatch(
                        kind=KIND_RESULT,
                        sheet_uid=target.run_uid,
                        sheet_title=target.sheet_title,
                        row_index=row,
                        col_index=col,
                        position=0,
                        end_position=0,
                        preview=preview,
                        plain_text=plain,
                        revision=target.revision,
                        result_id=target.result_id,
                        table_key=target.table_key,
                        table_caption=target.table_caption,
                        tab_index=target.tab_index,
                        col_header=header,
                        stale_result=target.stale,
                    ))
                self.matches.extend(batch)
                self.last_batch = batch
        else:
            count = 0
            for col in range(ncols):
                texts = target.cell_texts(col, start, stop)
                if not texts:
                    continue
                for candidates in texts:
                    if not candidates:
                        continue
                    stored, shown, copied = candidates
                    if (stored and match_fn(stored)) or (shown and match_fn(shown)) or (copied and match_fn(copied)):
                        count += 1
            self.total_matches += count

        self._row_cursor = stop
        self._done_work += stop - start
        return stop >= nrows

    def _step_info(self, target: InfoSheetTarget) -> bool:
        match_fn = self.match
        batch: list[ProjectMatch] = []

        # 1. Constants (row order, then name col 0, then value col 1).
        for row, (name, value) in enumerate(target.fields):
            for col, text in ((0, name), (1, value)):
                if text and match_fn(text):
                    self.total_matches += 1
                    if len(self.matches) + len(batch) < self.limit:
                        batch.append(ProjectMatch(
                            kind=KIND_INFO,
                            sheet_uid=target.uid,
                            sheet_title=target.title,
                            row_index=row,
                            col_index=col,
                            position=0,
                            end_position=0,
                            preview=text,
                            plain_text=text,
                            revision=target.revision,
                            info_kind=INFO_FIELD,
                            field_name=name,
                            floating=target.floating,
                            host_title=target.host_title,
                            info_obj_id=target.info_obj_id,
                        ))

        # 2. Notes (ordered by character offset).
        notes = target.notes
        if notes:
            if self.options.whole_cell:
                spans = [(0, len(notes))] if self.pattern.fullmatch(notes) else []
            else:
                spans = [(m.start(), m.end()) for m in self.pattern.finditer(notes)]
            for start, end in spans:
                self.total_matches += 1
                if len(self.matches) + len(batch) < self.limit:
                    preview, full_line, line_idx, col_idx = note_excerpt(notes, start, end)
                    plain = notes if self.options.whole_cell else full_line
                    batch.append(ProjectMatch(
                        kind=KIND_INFO,
                        sheet_uid=target.uid,
                        sheet_title=target.title,
                        row_index=line_idx,
                        col_index=col_idx,
                        position=start,
                        end_position=end,
                        preview=preview,
                        plain_text=plain,
                        revision=target.revision,
                        info_kind=INFO_NOTE,
                        floating=target.floating,
                        host_title=target.host_title,
                        info_obj_id=target.info_obj_id,
                    ))

        if batch:
            self.matches.extend(batch)
            self.last_batch = batch
        self._done_work += self._work_per_target[self._target_index]
        return True

    def run(self) -> list[ProjectMatch]:
        while not self.done and not self.cancelled:
            self.step()
        return self.matches


__all__ = [
    "MATCH_LIMIT",
    "KIND_DATA",
    "KIND_RESULT",
    "KIND_INFO",
    "INFO_FIELD",
    "INFO_NOTE",
    "ProjectSearchScope",
    "ProjectMatch",
    "DataSheetTarget",
    "ResultTableTarget",
    "InfoSheetTarget",
    "ProjectScan",
    "note_excerpt",
    "resolve_data_position",
]
