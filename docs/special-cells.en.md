# Go to special cells

Open a data sheet and choose **Edit → Go to special cells…** (or press **F5**). The panel locates **Empty**, **Excluded**, **Numbers**, and **Text** cells in the active data sheet without changing data, exclusions, filters, Undo history, or the clipboard.

## Try an example

1. Open [Go to special cells](examples/Vai-a-celle-speciali.alab). On the **Celle** sheet (12 rows × 5 columns), open the panel with **Edit → Go to special cells…** or **F5**.
2. With **Entire sheet** scope:
   - **Empty** finds 7 cells (`B2`, `D2`, `C3`, `C6`, `D8`, `B9`, `C12`).
   - **Excluded** finds the 3 excluded coordinates (`B3`, `D5`, `C11`).
   - **Numbers** finds 31 finite numeric values, including `0`, `-0`, `1.0000000000000002` in `D11`, and excluded numeric values (`D5`, `C11`).
   - **Text** finds 22 non-empty strings, including `001` in `B3`, `NA` in `B4`, the single space in `B5`, `0` in `B6`, and `1e4` in `B10`.
3. Select `B2:D10` and reopen the panel: the **Initial selection (`B2:D10`)** scope is captured and preserved while jumping between matches.
4. Apply the row filter **Visibile = 1**, select `B2:D10`, and reopen the panel:
   - With **Visible rows only** checked, **Empty** lists 5 cells (`B2`, `D2`, `C3`, `C6`, `D8`).
   - With **Visible rows only** unchecked, cells on filtered-out rows (such as `B9`) remain listed as **Filtered** and are skipped during navigation without removing the filter.
5. Use **Next** (`Enter` / `F3`), **Previous** (`Shift+Enter` / `Shift+F3`), **Go**, or double-click a row in the list to jump to the cell in the worksheet. The panel displays a per-column count summary, current position, and a full-precision detail bar with no irreversible truncation.
6. **Close** closes the panel while keeping the reached cell selected. **Esc** cancels an active scan or, when idle, closes the panel and restores the initial selection and scroll position if the worksheet is unchanged.

## Classification rules and refresh

- The scan inspects only real cells in `DataSet.raw`, ignoring spare expansion rows/columns, headers, and calculated formula columns.
- **Empty** includes `None`, missing values (`NA`, `NaN`, `NaT`), and the empty string `""`.
- **Numbers** includes finite numeric values (including `0` and `-0`) and excludes booleans and infinities.
- **Text** includes every non-empty string without converting or trimming whitespace. Dates and booleans are not coerced into numbers or text.
- **Excluded** searches excluded coordinates orthogonally to value type: an excluded value still appears in its natural type category as well.
- Matches are listed in row-major A1 order, with a single entry per physical cell even when frozen panes are active.
- Any change to data, exclusions, formulas, filters, row order, or sheet identity marks shown results as outdated and blocks jumps until you choose **Refresh**.
