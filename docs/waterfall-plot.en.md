# Individual response waterfall (`Risposta per soggetto (waterfall)`)

The **Individual response waterfall** command (available under **Analyze → Graphing**, **Insert** and **New graph** / `Ctrl+G`, command search, and Gallery) draws one independent bar starting from zero (`0`) for each valid observation. Unlike cumulative bridge waterfalls, every bar encodes one subject's own value or response change, extending below (or to the left of) zero for negative responses.

The source worksheet is never mutated or re-sorted.

## Value modes and row handling

- **Value mode**:
  - **Precalculated value**: reads a single numeric column (**Value**).
  - **Difference**: computes $\text{Final} - \text{Initial}$ from two distinct columns (**Initial** and **Final**). Zero and negative initial values are allowed.
  - **Percent change**: computes $100 \times (\text{Final} - \text{Initial}) / \text{Initial}$. Requires $\text{Initial} > 0$.
- **Optional columns**:
  - **ID**: literal subject caption on the category axis and in reports (`parse_math=False`). Duplicate IDs remain separate observations tracked by their 1-based physical `Source row`. When omitted or blank for a row, `Source row` is displayed.
  - **Group** and **Color by group**: when a `Group` column is selected and `Color by group` is enabled (up to 48 distinct groups), bars receive stable colors following worksheet category ordering or first appearance, with one legend entry per group.
- **Skipped rows (`Skipped`)**: unusable rows are omitted from the graph and listed in the `Skipped` sheet with an explicit reason:
  - `Excluded`: cell/row marked as excluded in the worksheet.
  - `Missing`: empty or missing value in required input columns.
  - `Non-finite`: non-finite value (`±inf`) or non-finite computed output.
  - `Non-positive initial`: $\text{Initial} \le 0$ when using `Percent change`.

## Sorting, tie-breaking, thresholds, and orientation

- **Sort order**:
  - `Descending` (default): largest to smallest value.
  - `Ascending`: smallest to largest value.
  - `Physical order`: original worksheet row sequence.
  - **Tie-breaking**: in both `Descending` and `Ascending` modes, tied values preserve ascending physical worksheet row order (`Source row`).
- **Optional thresholds**:
  - **Lower threshold** and **Upper threshold** accept finite numbers (blank disables the threshold). When both are set, $\text{Lower threshold} < \text{Upper threshold}$ is enforced by dialog validation.
  - Threshold classification is inclusive at the boundaries: $\text{value} \le \text{lower} \to \text{Below}$, $\text{value} \ge \text{upper} \to \text{Above}$, strictly in between $\to \text{Intermediate}$.
  - Active thresholds are drawn as dashed reference lines with corresponding legend and Graph Inspector entries.
- **Orientation**: `Vertical` (subjects on X, values on Y) and `Horizontal` (subjects top-to-bottom on Y, values on X), consistently preserving sort order, sign, rank, and threshold reference lines.

## Result sheets, readability, and performance

- **`Responses`**: `Source row`, `ID`, `Group`, `Input`, `Value`, `Rank`, `Class`. All numeric values retain full `float64` precision; extreme-scale axis power-of-ten scaling never alters stored table values or clipboard copies.
- **`Skipped`**: `Source row`, `ID`, `Group`, `Reason`.
- **`Settings`**: effective recipe options, per-reason skip counts, and threshold class counts.
- **Tick thinning and Graph Inspector**: dense or narrow plots automatically decimate visible subject tick labels via a dynamic axis locator while keeping all subjects exact in the `PolyCollection` bars and report sheets. Graph Inspector edits to bar/line colors, legend, titles, and fonts update the figure without recalculating the analysis.

## Example and verification

- Reopenable example project: `docs/examples/Cascata-risposta-individuale.alab`
- Unit and Qt tests:
  ```bash
  python -m unittest tests.test_waterfall_plot tests.test_qt_waterfall_plot tests.test_catalog
  ```
- Benchmark (50,000 subjects × 5 groups with ties):
  ```bash
  python tests/bench_waterfall_plot.py
  ```
- Isolated Qt smoke test:
  ```bash
  python -m trama_qt --smoke /tmp/trama-waterfall-smoke --only qt-waterfall-plot
  ```
