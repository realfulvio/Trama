"""Process capability in the Classic Qt window: from a row of Discarded rows or Outside specification to the
worksheet.

A double click on a row of either table, or Show source rows, selects its worksheet row. The row is found by its
identity, not by its place: after the worksheet is reordered (and the analysis has recalculated) the selection still
names the same row. The other tables have no rows of their own and say so in the status bar.
"""
import pandas as pd

from analisi import process_capability as engine
from analisi.i18n import tr
from analisi.worksheet_row_identity import current_spans, rows_of

from .gage_rr import select_rows

NAVIGABLE = (engine.DISCARDED, engine.OUTSIDE)


def _current(window, run):
    """The analysis as the project holds it now (a recalculation replaces the run)."""
    return next((item for item in window.project.runs if item.uid == run.uid), run)


def show_table_row(window, run, title, position):
    """Select the worksheet row of row ``position`` of the table ``title`` by its identity."""
    run = _current(window, run)
    result = getattr(run, "result", None)
    table = (result.tables or {}).get(title) if result is not None else None
    if title not in NAVIGABLE or table is None or position is None or not 0 <= position < len(table):
        window.status(tr("pcap.select.no_source"))
        return False
    if getattr(run, "calculation_error", None) or window.project.frozen(run):
        window.status(tr("pcap.select.stale"))
        return False
    identities = table.attrs.get(engine.ROWS_ATTR)
    dataset = window.project.tables.get(run.title)
    spans = current_spans(dataset.raw) if dataset is not None else None
    if identities is None or spans is None or position >= len(identities):
        value = table["Source row"].iloc[position]
        rows = [] if pd.isna(value) else [int(value) - 1]
    else:
        rows = [row for row in rows_of(spans, (identities[position],)) if row is not None]
    return select_rows(window, run.title, rows)


def attach_result_interactions(window, page, results, run):
    """Double click on a row of Discarded rows or Outside specification (or Show source rows) selects its row."""
    titles = list(run.result.tables) if run.result is not None else []

    def current():
        position = results.tabs.currentIndex()
        view = results.tabs.currentWidget()
        index = view.currentIndex() if view is not None and hasattr(view, "currentIndex") else None
        title = titles[position] if 0 <= position < len(titles) else None
        return title, (index.row() if index is not None and index.isValid() else None)

    page.process_capability_rows_action.triggered.connect(
        lambda _checked=False: show_table_row(window, run, *current()))
    for position in range(results.tabs.count()):
        view = results.tabs.widget(position)
        if view is not None and hasattr(view, "doubleClicked") and position < len(titles):
            view.doubleClicked.connect(lambda index, title=titles[position]:
                                       show_table_row(window, run, title, index.row()))


__all__ = ["attach_result_interactions", "show_table_row"]
