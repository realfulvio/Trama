# Row-Title Point Labels in Grouped Graphs

Grouped graph series can display the literal text from each observation’s source **Row title** cell directly next to its bar or plotted point.

In **Format Graph → Appearance → Global → Select data sets…**, choose **Even** to edit the second and fourth data sets in a graph with four data sets. The counter shows how many data sets will receive the edits. You can enable row titles for the selection or change a single error bar attribute. To resume editing one data set, pick it from the selector.

## How to enable

1. Open **Format Graph** on a grouped graph.
2. In **Appearance**, select the target dataset from the selector (or step with `<` / `>`).
3. Under **Additional options**, check **Label each point with its row title** (off by default for every series).
4. Optionally configure:
   - **Label color**: leave empty for **Auto** (follows the active light/dark theme text color) or enter/pick any valid Matplotlib color.
   - **Maximum labels**: cap drawn labels per series (default `250`, maximum `1000`). Truncation beyond the cap is reported in the dialog preview note and graph warning.
5. Inspect live changes with **Preview**, or commit with **Apply / OK** (full Undo/Redo and `.alab` persistence supported).

## Supported layouts, axes, and geometry

- **Interleaved**, **Superimposed**, **Stacked**, and **100% stacked** bars: positive and negative stacks accumulate separately, and each label anchors just outside the true plotted end of its segment in **Vertical** or **Horizontal** orientation.
- **Per-series placement**: both **Stack on previous** and **Stack until the value axis changes** anchor to each series segment’s actual end.
- **Center and interval** and **Line and symbols** (global or per-series): anchor cleanly near each category’s plotted symbol/vertex regardless of error-bar whisker length or direction.
- **Right Y axis & log scales**: each series reads its own target axis transform and scale, including log-scale downward bars below baseline.
- **Manual axis limits & hidden series**: explicit axis bounds are preserved, labels outside the visible plot box clip at draw time, and hiding a series hides its labels.

## Text fidelity and source-row identity

- Labels render as **literal text** (`$`, Unicode symbols, and accented characters such as `R$2`, `Dose $5`, `Caffè α` never trigger math parsing).
- Anchors map back to the **physical source row**, so row moves, sorts, exclusions, title edits, duplicate row names, replicates, and missing values stay synchronized on recalculation without changing numeric **Graph data** tables.

## When row-title labels are unavailable

- Grouped graph styles without one-to-one category correspondence (**Individual points** and **Floating range**).
- Tables without a **Row title** column or where all included row titles are blank.
- In the **Graph Inspector → Labels** panel, grouped series display an informational banner pointing to **Format Graph → Appearance → Additional options**.

## Example project & benchmark

- Reopenable `.alab` example: `docs/examples/Etichette-righe-grafici-raggruppati.alab`
- 10,000-category benchmark script: `tests/bench_grouped_row_labels.py`
