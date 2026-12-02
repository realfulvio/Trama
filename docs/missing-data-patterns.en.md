# Missing data patterns

[Italiano](missing-data-patterns.md)

Before fitting a regression or multivariate model, **Analyze → Missing data patterns…** shows which columns drive observation loss and which variables are missing together on the same subjects.

1. Open a worksheet (for example `Profilo-dati-mancanti.alab`) and choose **Analyze → Missing data patterns…**.
2. On the **Variables** tab, select two or more columns in the exact order used for the bitmask (numeric, categorical, boolean, or mixed). Use **Move up** / **Move down** (or `Alt+Up` / `Alt+Down`) to reorder columns. Optionally choose a **Row identifier** column, which is purely descriptive and only shown in the source-row detail view.
3. On the **Options** tab, configure **Maximum patterns in graph** (default `25`, up to `500`) and choose whether to create the linked **pattern graph**. Press **OK** (`Enter`) to calculate; `Esc` cancels and `F1` opens shortcuts.

## Missing-value rules

- `0`, `False`, and any non-blank string (including a literal `$`, such as `Dose $`) count as observed (`0` in the mask).
- Empty (or whitespace-only) cells and excluded cells count as missing (`1` in the mask).
- All-missing rows that belong to the actual worksheet remain in the denominator `N`; spare graphical padding rows beyond the sheet end are never counted.
- When a worksheet row filter is active (**View → Filter rows…**), filtered-out rows stay out of the denominator and the analysis refreshes automatically. If zero rows remain (`N = 0`), percentages are left undefined without errors.

## Result sheets, graph, and source-row detail

The recipe (column selection, order, row ID, and options) is saved inside the `.alab` project, recalculates once after a source edit, and produces four result sheets plus the linked graph:

- **Summary**: included rows `N`, complete, partial, all-missing, and filtered-out rows, empty vs. excluded cells, distinct patterns, and patterns omitted from the graph.
- **By variable**: present `N`, missing `N` (broken down into empty and excluded), and percentages of included rows in the chosen variable order.
- **Patterns**: **every** observed pattern (never truncated in tables or CSV export), ordered by descending frequency then ascending lexicographical mask (`1 = missing`), with frequency, percent, cumulative percent, and graph inclusion flag.
- **Co-absence matrix**: symmetric pairwise co-absence count matrix; the diagonal equals each variable’s total missing count.
- **Pattern graph**: rows for patterns, columns for variables with accessible dual encoding (fill and symbol), frequency bars alongside, and an explicit note whenever patterns exceed the plotted row limit.

From either the **Patterns** sheet (**Source rows…** or double-clicking a row) or the linked graph (**Pattern details…** or clicking a pattern row), you can open the **read-only diagnostic detail view** (no imputation). It tracks stable worksheet row identities across filters and row reordering, clearly distinguishes **excluded** cells (`[Excluded]`) from **empty** cells (`— (empty)`), and explicitly reports if any source rows or the source worksheet have been removed.
