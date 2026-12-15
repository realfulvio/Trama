# Paired dot plot (`Punti collegati per coppie`)

The **Paired dot plot** command, available from **Insert → Paired dot plot…** (next to Individual response waterfall), **New graph** (`Ctrl+G`), **Analyze → Graphing**, Quick Command Search, and Gallery, draws a horizontal before/after plot with two connected markers per valid observation.

Each row preserves its own worksheet identity even when multiple subjects share the same label (for example `001` on separate rows). The source worksheet is never reordered or modified.

## Data page

- **Label** (optional): text column used for row labels, preserving leading zeros (`001`, `06`) and Unicode characters (`Δ`, `Ω`). When omitted or blank on a row, the 1-based source row number is used.
- **First** and **Second**: two distinct numeric measurement columns. **Swap** swaps both columns and their legend labels together.
- **First label** / **Second label**: propose the selected column titles by default and build a single legend for the two measurements.
- **Live pair count**: before applying, the dialog displays valid and skipped counts broken down by reason (`Excluded`, `Missing`, `Non-finite`). If no valid pair remains or the selection is invalid, the problem is reported before applying and no empty graph is created.

## Appearance page and visual design

- **Sort order**:
  - **Worksheet order**
  - **Difference ascending**
  - **Difference descending**
  - **Absolute difference descending**
  - Ties are always broken stably by current worksheet order.
- **Show delta**: optionally displays the exact $\text{Second} - \text{First}$ difference on the right of each row.
- **Zero guide**: optionally draws a vertical dashed reference line at zero.
- **Live preview**: updates interactively without creating a result or changing the project.
- **Style and identical values**: two colors and two shapes distinguishable even in grayscale (dark filled circle and warm diamond with crisp dark outline), connecting segments drawn underneath markers, and zero artificial jitter. On identical values ($\Delta = 0$), an outer hollow ring and concentric inner marker remain simultaneously visible at the exact same coordinate.
- **Long labels**: truncated with `…` only on the axis tick to preserve plot width, while full labels remain readable via hover tooltips, the selection banner, and the linked result table.

## Linked table, source-row navigation, and > 50 pairs

- **Result tables**:
  - **`Pairs`**: `Source row`, `Label`, `First`, `Second`, `Delta`, and `Position` (1 at the top) at full `float64` precision.
  - **`Skipped`**: lists omitted pairs in source-row order with their specific reason (`Excluded`, `Missing`, `Non-finite`). Missing or excluded values in either measurement omit the entire pair. View-only row filters remain separate from exclusions.
  - **`Settings`**: records columns, sort order, counts, and displayed window range.
- **Jump to source row**: click selects a pair and displays its full details; double-click on a point (or table row) or **Go to source row** jumps to the exact physical worksheet row via persistent row identity (surviving worksheet reordering, renaming, and duplicate labels). When the origin is no longer resolvable, the jump command is disabled.
- **Windowing above 50 pairs**: proposes a row window (`Start` and `Rows`, defaulting to 1–50) always shown in the graph subtitle and in exports (`PNG`, `SVG`, `PDF`). The full table is preserved and **First / Prev / Next / Last** reach the last row without recalculating data. The horizontal numeric scale stays identical across all windows. Rendering uses Matplotlib collections (`LineCollection` and `PathCollection`), so drawn artist count depends strictly on the window rather than total dataset size.
- **History, styling, and layouts**: **Apply** creates a single Undo/Redo step; **Cancel** leaves no changes; **Change parameters** reopens saved settings; Graph Inspector style changes do not recalculate data; linked layouts follow updates.

## Example and verification

- Reopenable sample project: `docs/examples/Punti-collegati-coppie.alab`
- Unit and Qt tests:
  ```sh
  python -m unittest tests.test_dumbbell_plot tests.test_qt_dumbbell_plot tests.test_catalog
  ```
- 50,000-row benchmark:
  ```sh
  python tests/bench_dumbbell_plot.py
  ```
- Isolated Qt smoke:
  ```sh
  python -m trama_qt --smoke /tmp/trama-dumbbell-smoke --only qt-dumbbell-plot
  ```
