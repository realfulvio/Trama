# Synchronized multi-worksheet file links

When a project links several worksheets to CSV, TSV, or `.xlsx` sources (including multiple sheets inside the same
workbook), **File → File links…** (`Ctrl+Alt+U`) lets you inspect, check, and update them together while keeping
single-sheet **Update from file…** (`Ctrl+Shift+U`) and **Source link…** unchanged.

## Commands

| Menu / Shortcut | What it does |
|---|---|
| **File → File links…** (`Ctrl+Alt+U`) | Available from any sheet (data, result, graph, info, layout) whenever the project has at least one linked worksheet. Lists every linked worksheet with path used, source type, Excel sheet name, key column, and session check status. |
| **Go to sheet** | Jumps directly to the selected linked worksheet. |
| **Check** | Runs a cancellable background check reading each distinct physical file once to preview ready updates, conflict counts, missing files, or renamed Excel sheets without modifying the project. |
| **Update…** | Reads each distinct selected file once (sharing one `.xlsx` byte revision across sibling Excel sheets) and opens the unified **Update linked files** preview. |

## Unified Preview and Atomic Apply

- **Per-sheet detail & conflict resolution**: double-click a row (or click **Details…**) to open the familiar worksheet
  preview in batch mode with **Keep the project** / **Use the file** decisions preserved across rows and re-checks.
- **Explicit subset withdrawal**: uncheck a worksheet in the batch preview if one file has a blocking problem (such as a
  duplicate key, uncached Excel formula, missing file, or frozen sheet) and still review and apply the remaining subset.
- **Freshness verification & Re-read**: if any source file or worksheet changes after preview, **Apply** blocks with
  *Expired* status and **Re-read** refreshes the changed files without discarding valid conflict decisions on unchanged
  files.
- **One Undo / Redo step and single dependency pass**: all updated sheets, cell values, row identities, styles,
  exclusions, formulas, and link metadata commit atomically in a single Undo/Redo step. Downstream analyses (including
  two-source Join recipes reading two updated worksheets) recalculate once each in dependency order; unrelated sheets
  and analyses stay untouched.

## Recovering Moved Files and Renamed Excel Sheets

1. **Moved project folder (`Relative to project`)**: when the saved absolute path is absent but the file exists at its
   saved relative location next to the `.alab` project, tick **Use files found next to the project** (or confirm inside
   **Details…**). Trama never silently switches to another file without explicit confirmation.
2. **Moved external file**: select the row showing *Missing file*, click **Locate…**, choose the new path on disk, and
   review the updated preview.
3. **Renamed or replaced Excel sheet**: open **Details…** on the row marked *Missing sheet*, choose the target sheet
   from **Sheet to read**, and click **Read this sheet**. Sibling sheets from the same `.xlsx` file remain consistent
   with the same workbook revision.
4. **Offline projects**: confirmed worksheet copies and results remain stored inside the `.alab` project, so projects
   always open and compute cleanly even when external source files are temporarily unavailable.

## Example & Verification

- Reopenable example project: `docs/examples/source-link-batch/Collegamenti-sincronizzati.alab` with `Origini/` CSV and `.xlsx` files.
- Tests and smoke:
  ```sh
  PYTHONPATH=tests python -m unittest tests.test_source_link_batch tests.test_qt_source_link_batch
  xvfb-run -a -s '-screen 0 1600x1000x24' python -m trama_qt.app --smoke OUT --only qt-source-links
  python tests/bench_source_link_batch.py
  ```
