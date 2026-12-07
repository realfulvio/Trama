"""Read-only worksheet formula dependency graph, cycle diagnosis, draft preview, and TSV export."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from unicodedata import combining, normalize
import weakref

from .data import formula_column_references
from .grid_headings import column_label
from .i18n import active_language

_TSV_LABELS = {
    "en": {
        "header": ("Direction", "Level", "Column", "Path"),
        "uses": "Uses",
        "used_by": "Used by",
        "direct": "Direct",
        "indirect": "Indirect ({distance})",
    },
    "it": {
        "header": ("Direzione", "Livello", "Colonna", "Percorso"),
        "uses": "Usa",
        "used_by": "Usata da",
        "direct": "Diretta",
        "indirect": "Indiretta ({distance})",
    },
}


def _fold(text: str) -> str:
    return "".join(char for char in normalize("NFKD", text.casefold()) if not combining(char))


def _matches_query(name: str, needle: str, folded_needle: str) -> bool:
    if not needle:
        return True
    return needle in name.casefold() or folded_needle in _fold(name)


def _escape_tsv(text: str) -> str:
    return text.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")


def format_dependency_path(path: tuple[str, ...]) -> str:
    """Format a dependency path without losing tabs/newlines or confusing arrows."""
    parts = []
    for node in path:
        cleaned = _escape_tsv(node)
        if "→" in cleaned:
            cleaned = '"' + cleaned.replace('"', '\\"') + '"'
        parts.append(cleaned)
    return " → ".join(parts)


@dataclass(frozen=True)
class DependencyEntry:
    direction: str  # "uses" | "used_by"
    column: str
    distance: int
    kind: str  # "formula" | "source" | "missing"
    column_index: int | None
    letter: str
    path: tuple[str, ...]


@dataclass(frozen=True)
class CycleDiagnosis:
    path: tuple[str, ...]
    members: tuple[str, ...]


@dataclass(frozen=True)
class UnresolvedDiagnosis:
    source_formula: str
    missing_column: str
    distance: int
    path: tuple[str, ...]


@dataclass(frozen=True)
class ColumnDependencies:
    column: str
    kind: str  # "formula" | "source" | "missing"
    column_index: int | None
    letter: str
    formula: str | None
    uses: tuple[DependencyEntry, ...]
    used_by: tuple[DependencyEntry, ...]
    unresolved: tuple[UnresolvedDiagnosis, ...]
    cycles: tuple[CycleDiagnosis, ...]
    sheet_cycles: tuple[CycleDiagnosis, ...]
    syntax_errors: tuple[tuple[str, str], ...]
    has_formulas: bool

    @property
    def direct_uses(self) -> tuple[DependencyEntry, ...]:
        return tuple(entry for entry in self.uses if entry.distance == 1)

    @property
    def indirect_uses(self) -> tuple[DependencyEntry, ...]:
        return tuple(entry for entry in self.uses if entry.distance >= 2)

    @property
    def direct_used_by(self) -> tuple[DependencyEntry, ...]:
        return tuple(entry for entry in self.used_by if entry.distance == 1)

    @property
    def indirect_used_by(self) -> tuple[DependencyEntry, ...]:
        return tuple(entry for entry in self.used_by if entry.distance >= 2)

    def independent_columns(self, columns: tuple[str, ...] | list[str]) -> tuple[str, ...]:
        related = {self.column}
        related.update(entry.column for entry in self.uses)
        related.update(entry.column for entry in self.used_by)
        return tuple(name for name in columns if name not in related)


@dataclass(frozen=True)
class DraftPreview:
    target: str
    expression: str
    is_new_column: bool
    syntax_error: str | None
    uses: tuple[DependencyEntry, ...]
    missing: tuple[str, ...]
    indirect_missing: tuple[UnresolvedDiagnosis, ...]
    cycles: tuple[CycleDiagnosis, ...]


def _iterative_sccs(nodes: tuple[str, ...], adj: dict[str, tuple[str, ...]]) -> list[tuple[str, ...]]:
    """Tarjan strongly connected components without Python recursion."""
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    tarjan_stack: list[str] = []
    components: list[tuple[str, ...]] = []

    for start in nodes:
        if start in indices:
            continue
        call_stack: list[tuple[str, int]] = [(start, 0)]
        indices[start] = lowlink[start] = index_counter
        index_counter += 1
        tarjan_stack.append(start)
        on_stack.add(start)

        while call_stack:
            node, edge_pos = call_stack[-1]
            neighbors = adj.get(node, ())
            if edge_pos < len(neighbors):
                call_stack[-1] = (node, edge_pos + 1)
                nxt = neighbors[edge_pos]
                if nxt not in adj:
                    continue
                if nxt not in indices:
                    indices[nxt] = lowlink[nxt] = index_counter
                    index_counter += 1
                    tarjan_stack.append(nxt)
                    on_stack.add(nxt)
                    call_stack.append((nxt, 0))
                elif nxt in on_stack:
                    if indices[nxt] < lowlink[node]:
                        lowlink[node] = indices[nxt]
            else:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[node] < lowlink[parent]:
                        lowlink[parent] = lowlink[node]
                if lowlink[node] == indices[node]:
                    scc: list[str] = []
                    while True:
                        member = tarjan_stack.pop()
                        on_stack.remove(member)
                        scc.append(member)
                        if member == node:
                            break
                    if len(scc) > 1 or node in adj.get(node, ()):
                        components.append(tuple(scc))
    return components


def _shortest_cycle_in_scc(
    anchor: str,
    scc_set: set[str],
    adj: dict[str, tuple[str, ...]],
    sort_key,
) -> tuple[str, ...]:
    """Find the deterministic shortest directed cycle starting and ending at ``anchor``."""
    direct = sorted((n for n in adj.get(anchor, ()) if n in scc_set), key=sort_key)
    if anchor in direct:
        return (anchor, anchor)
    visited = set()
    frontier: list[str] = []
    paths: dict[str, tuple[str, ...]] = {}
    for nxt in direct:
        visited.add(nxt)
        paths[nxt] = (anchor, nxt)
        frontier.append(nxt)
    while frontier:
        next_frontier: list[str] = []
        for node in frontier:
            for nxt in sorted((m for m in adj.get(node, ()) if m in scc_set), key=sort_key):
                if nxt == anchor:
                    return paths[node] + (anchor,)
                if nxt not in visited:
                    visited.add(nxt)
                    paths[nxt] = paths[node] + (nxt,)
                    next_frontier.append(nxt)
        next_frontier.sort(key=sort_key)
        frontier = next_frontier
    return (anchor, anchor)


class SheetDependencyGraph:
    """Immutable formula dependency topology for one worksheet, built without reading cells."""

    def __init__(
        self,
        columns: tuple[str, ...],
        formulas: dict[str, str],
        uses_adj: dict[str, tuple[str, ...]],
        used_by_adj: dict[str, tuple[str, ...]],
        unresolved_direct: dict[str, tuple[str, ...]],
        syntax_errors: tuple[tuple[str, str], ...],
    ):
        self.columns = columns
        self.col_index = {name: idx for idx, name in enumerate(columns)}
        self.formulas = formulas
        self.uses_adj = uses_adj
        self.used_by_adj = used_by_adj
        self.unresolved_direct = unresolved_direct
        self.syntax_errors = syntax_errors
        self.has_formulas = bool(formulas)
        self._sccs_cache: tuple[tuple[str, ...], ...] | None = None

    def _sort_key(self, name: str):
        idx = self.col_index.get(name)
        return (0, idx, "") if idx is not None else (1, 0, name)

    def _node_kind(self, name: str) -> str:
        if name in self.formulas:
            return "formula"
        if name in self.col_index:
            return "source"
        return "missing"

    def _make_entry(self, direction: str, name: str, distance: int, path: tuple[str, ...]) -> DependencyEntry:
        idx = self.col_index.get(name)
        return DependencyEntry(
            direction=direction,
            column=name,
            distance=distance,
            kind=self._node_kind(name),
            column_index=idx,
            letter=column_label(idx) if idx is not None else "",
            path=path,
        )

    @classmethod
    def from_dataset(cls, dataset) -> SheetDependencyGraph:
        """Parse only schema and formulas of ``dataset``; reads zero cell values."""
        columns = tuple(dataset.columns)
        col_index = {name: idx for idx, name in enumerate(columns)}
        formulas = dict(dataset.formulas)
        uses_adj: dict[str, tuple[str, ...]] = {}
        used_by_lists: dict[str, list[str]] = {name: [] for name in columns}
        unresolved_direct: dict[str, tuple[str, ...]] = {}
        syntax_errors: list[tuple[str, str]] = []

        def sort_key(name: str):
            idx = col_index.get(name)
            return (0, idx, "") if idx is not None else (1, 0, name)

        ordered_formulas = [name for name in columns if name in formulas]
        for name in formulas:
            if name not in col_index:
                ordered_formulas.append(name)

        for name in ordered_formulas:
            expr = formulas[name]
            try:
                refs = formula_column_references(expr, worksheet_columns=columns)
            except ValueError as error:
                syntax_errors.append((name, str(error)))
                refs = set()
            ordered_refs = tuple(sorted(refs, key=sort_key))
            uses_adj[name] = ordered_refs
            missing = tuple(ref for ref in ordered_refs if ref not in col_index)
            if missing:
                unresolved_direct[name] = missing
            for ref in ordered_refs:
                used_by_lists.setdefault(ref, []).append(name)

        used_by_adj = {
            name: tuple(sorted(dict.fromkeys(targets), key=sort_key))
            for name, targets in used_by_lists.items()
            if targets
        }
        return cls(
            columns=columns,
            formulas=formulas,
            uses_adj=uses_adj,
            used_by_adj=used_by_adj,
            unresolved_direct=unresolved_direct,
            syntax_errors=tuple(syntax_errors),
        )

    def _circular_sccs(self) -> tuple[tuple[str, ...], ...]:
        if self._sccs_cache is None:
            formula_nodes = tuple(sorted(self.formulas, key=self._sort_key))
            sccs = _iterative_sccs(formula_nodes, self.uses_adj)
            sorted_sccs = [tuple(sorted(scc, key=self._sort_key)) for scc in sccs]
            sorted_sccs.sort(key=lambda members: tuple(self._sort_key(m) for m in members))
            self._sccs_cache = tuple(sorted_sccs)
        return self._sccs_cache

    def _bfs(
        self,
        start: str,
        direction: str,
        adj: dict[str, tuple[str, ...]],
    ) -> tuple[DependencyEntry, ...]:
        visited = {start}
        frontier = [start]
        paths: dict[str, tuple[str, ...]] = {start: (start,)}
        entries: list[DependencyEntry] = []
        distance = 0
        while frontier:
            distance += 1
            next_frontier: list[str] = []
            for node in frontier:
                for nxt in adj.get(node, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        paths[nxt] = paths[node] + (nxt,)
                        next_frontier.append(nxt)
            if not next_frontier:
                break
            next_frontier.sort(key=self._sort_key)
            for nxt in next_frontier:
                entries.append(self._make_entry(direction, nxt, distance, paths[nxt]))
            frontier = next_frontier
        return tuple(entries)

    def inspect_column(self, column: str) -> ColumnDependencies:
        """Compute direct/indirect bidirectional dependencies and diagnostics for one column."""
        uses = self._bfs(column, "uses", self.uses_adj)
        used_by = self._bfs(column, "used_by", self.used_by_adj)

        unresolved: list[UnresolvedDiagnosis] = []
        for entry in uses:
            if entry.kind == "missing" and len(entry.path) >= 2:
                unresolved.append(
                    UnresolvedDiagnosis(
                        source_formula=entry.path[-2],
                        missing_column=entry.column,
                        distance=entry.distance,
                        path=entry.path,
                    )
                )

        relevant_nodes = {column} | {entry.column for entry in uses} | {entry.column for entry in used_by}
        cycles: list[CycleDiagnosis] = []
        sheet_cycles: list[CycleDiagnosis] = []
        for members in self._circular_sccs():
            scc_set = set(members)
            anchor = column if column in scc_set else members[0]
            cycle_path = _shortest_cycle_in_scc(anchor, scc_set, self.uses_adj, self._sort_key)
            diagnosis = CycleDiagnosis(path=cycle_path, members=members)
            sheet_cycles.append(diagnosis)
            if not scc_set.isdisjoint(relevant_nodes):
                cycles.append(diagnosis)

        idx = self.col_index.get(column)
        return ColumnDependencies(
            column=column,
            kind=self._node_kind(column),
            column_index=idx,
            letter=column_label(idx) if idx is not None else "",
            formula=self.formulas.get(column),
            uses=uses,
            used_by=used_by,
            unresolved=tuple(unresolved),
            cycles=tuple(cycles),
            sheet_cycles=tuple(sheet_cycles),
            syntax_errors=self.syntax_errors,
            has_formulas=self.has_formulas,
        )

    def inspect_draft(
        self,
        target: str,
        expression: str,
        *,
        worksheet_columns: tuple[str, ...] | None = None,
    ) -> DraftPreview:
        """Analyze an unconfirmed formula draft without mutating any project or dataset state."""
        is_new = target not in self.col_index
        effective_columns = worksheet_columns if worksheet_columns is not None else self.columns
        if target and target not in effective_columns:
            effective_columns = (*effective_columns, target)
        eff_index = {name: idx for idx, name in enumerate(effective_columns)}

        def draft_sort_key(name: str):
            idx = eff_index.get(name)
            return (0, idx, "") if idx is not None else (1, 0, name)

        source = expression.strip()
        if not source:
            return DraftPreview(
                target=target,
                expression=expression,
                is_new_column=is_new,
                syntax_error=None,
                uses=(),
                missing=(),
                indirect_missing=(),
                cycles=(),
            )
        try:
            refs = formula_column_references(source, worksheet_columns=effective_columns)
        except ValueError as error:
            return DraftPreview(
                target=target,
                expression=expression,
                is_new_column=is_new,
                syntax_error=str(error),
                uses=(),
                missing=(),
                indirect_missing=(),
                cycles=(),
            )

        draft_direct = tuple(sorted(refs, key=draft_sort_key))
        missing_direct = tuple(name for name in draft_direct if name not in self.col_index and name != target)

        draft_adj = dict(self.uses_adj)
        draft_adj[target] = draft_direct

        def draft_kind(name: str) -> str:
            if name == target:
                return "formula"
            return self._node_kind(name)

        def make_draft_entry(name: str, distance: int, path: tuple[str, ...]) -> DependencyEntry:
            idx = self.col_index.get(name)
            return DependencyEntry(
                direction="uses",
                column=name,
                distance=distance,
                kind=draft_kind(name),
                column_index=idx,
                letter=column_label(idx) if idx is not None else "",
                path=path,
            )

        visited = {target}
        frontier = [target]
        paths: dict[str, tuple[str, ...]] = {target: (target,)}
        entries: list[DependencyEntry] = []
        distance = 0
        while frontier:
            distance += 1
            next_frontier = []
            for node in frontier:
                for nxt in draft_adj.get(node, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        paths[nxt] = paths[node] + (nxt,)
                        next_frontier.append(nxt)
            if not next_frontier:
                break
            next_frontier.sort(key=draft_sort_key)
            for nxt in next_frontier:
                entries.append(make_draft_entry(nxt, distance, paths[nxt]))
            frontier = next_frontier

        indirect_missing = tuple(
            UnresolvedDiagnosis(
                source_formula=entry.path[-2],
                missing_column=entry.column,
                distance=entry.distance,
                path=entry.path,
            )
            for entry in entries
            if entry.kind == "missing" and entry.distance >= 2
        )

        # Iterative cycle detection over reachable nodes in draft_adj.
        reachable_formula_nodes = tuple(
            sorted((n for n in visited if n == target or n in self.formulas), key=draft_sort_key)
        )
        sccs = _iterative_sccs(reachable_formula_nodes, draft_adj)
        cycles: list[CycleDiagnosis] = []
        for scc in sccs:
            members = tuple(sorted(scc, key=draft_sort_key))
            scc_set = set(members)
            anchor = target if target in scc_set else members[0]
            cycle_path = _shortest_cycle_in_scc(anchor, scc_set, draft_adj, draft_sort_key)
            cycles.append(CycleDiagnosis(path=cycle_path, members=members))
        cycles.sort(key=lambda c: (target not in c.members, len(c.path), tuple(draft_sort_key(m) for m in c.members)))

        return DraftPreview(
            target=target,
            expression=expression,
            is_new_column=is_new,
            syntax_error=None,
            uses=tuple(entries),
            missing=missing_direct,
            indirect_missing=indirect_missing,
            cycles=tuple(cycles),
        )


def filter_dependencies(
    inspection: ColumnDependencies,
    query: str,
) -> tuple[tuple[DependencyEntry, ...], tuple[DependencyEntry, ...]]:
    """Filter entries by original column name in both directions without altering structure."""
    needle = query.strip().casefold()
    if not needle:
        return inspection.uses, inspection.used_by
    folded = _fold(needle)
    uses = tuple(entry for entry in inspection.uses if _matches_query(entry.column, needle, folded))
    used_by = tuple(entry for entry in inspection.used_by if _matches_query(entry.column, needle, folded))
    return uses, used_by


def format_dependencies_tsv(
    inspection: ColumnDependencies,
    *,
    query: str = "",
    language: str | None = None,
) -> str:
    """Format bidirectional dependencies as 4-column TSV without evaluating any formula."""
    lang = (language or active_language() or "en").lower()
    labels = _TSV_LABELS["it" if lang.startswith("it") else "en"]
    uses, used_by = filter_dependencies(inspection, query)
    lines = ["\t".join(labels["header"])]
    for direction_label, entries in ((labels["uses"], uses), (labels["used_by"], used_by)):
        for entry in entries:
            level = labels["direct"] if entry.distance == 1 else labels["indirect"].format(distance=entry.distance)
            lines.append("\t".join((
                direction_label,
                level,
                _escape_tsv(entry.column),
                format_dependency_path(entry.path),
            )))
    return "\n".join(lines)


class SheetDependencyIndex:
    """Weakref-backed per-sheet cache that reuses topology when only cell values change."""

    def __init__(self):
        self._entries: dict[int, tuple[weakref.ref, tuple, SheetDependencyGraph]] = {}

    def get(self, dataset) -> SheetDependencyGraph:
        key = id(dataset)
        signature = (tuple(dataset.columns), tuple(dataset.formulas.items()))
        cached = self._entries.get(key)
        if cached is not None:
            ref, cached_sig, graph = cached
            if ref() is dataset and cached_sig == signature:
                return graph
        graph = SheetDependencyGraph.from_dataset(dataset)

        def _cleanup(_ref, entry_key=key):
            self._entries.pop(entry_key, None)

        self._entries[key] = (weakref.ref(dataset, _cleanup), signature, graph)
        return graph

    def inspect(self, dataset, column: str) -> ColumnDependencies:
        return self.get(dataset).inspect_column(column)

    def clear(self):
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)
