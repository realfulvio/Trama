# Ridgeline plot (`Densità sovrapposte`)

The **Ridgeline plot** command, available under **Analyze → Graphing** (next to Raincloud), **Insert → Ridgeline plot…**, and **New graph** (`Ctrl+G`), compares multiple Gaussian kernel density distributions on a shared X grid, stacked vertically with baseline 0 growing upward.

The source worksheet is never mutated or re-sorted.

## Data arrangement and category ordering

- **Long**: selects one numeric column (**Response**) and one categorical column (**Group**). Proposes first-appearance order from the worksheet and allows reordering via **Up**, **Down**, **Reverse** (and **Reset**, or `Alt+Up`/`Alt+Down`). The order is saved in the recipe; if worksheet groups change, the dialog informs the user and validates the list.
- **Wide**: selects multiple numeric columns in the same worksheet (**Variables**), proposed in selected column order and reorderable via **Up**, **Down**, and **Reverse**.
- **Missing values, exclusions, and small groups**: excluded or missing cells and rows without a group label in Long mode are discarded and counted. Groups with fewer than 2 valid observations are flagged in the summary sheet and omitted from the plot; if no group is drawable, the dialog explains why.

## Common bandwidth, shared grid, and rendering

- **Common Gaussian bandwidth**: **Automatic** uses $\text{SD}_{\text{pooled}} \times N^{-1/5}$ (sample SD and $N$ across valid values in drawable groups); when zero, it asks for a finite positive **Manual** bandwidth (allowing constant groups to be plotted).
- **Shared 257-point grid**: inclusive from $\min - 4h$ to $\max + 4h$. For each group $i$ (baseline $0, 1, \dots, G-1$ growing upward), the curve is $i + \text{height} \times \text{density} / \text{global peak}$, where the global peak is computed across all 257 points of every curve in the recipe (including curves hidden by style).
- **Height and median**: height ranges from `0.5` to `2.0` (default `1.4`); translucent fills keep overlapping curves and baselines readable. **Show median** draws a median reference line on each curve.
- **Interaction and styles**: hovering or clicking a curve shows a tooltip with literal group name, $N$, and median. Custom colors and visibility follow each series's stable key in the Graph Inspector; style, title, order, and height edits reuse cached KDE densities when groups, values, and bandwidth are unchanged.

## Output sheets and verification

- **`Ridgeline summary`**: `Group`, `N`, `Median`, `Bandwidth`, `Discarded`, `Plotted`, `Note`.
- **`Ridgeline coordinates`**: `Group`, `Index` (`0..256`), `X`, `Density` (unscaled), `Baseline`, `Y`.
- **`Settings`**: active parameters, discard counts, shared grid bounds, and global peak.
- Reopenable synthetic project (editable graph + layout): `docs/examples/Densita-sovrapposte.alab`
- Unit and Qt tests:
  ```sh
  QT_QPA_PLATFORM=offscreen python -m unittest tests/test_ridgeline_plot.py tests/test_qt_ridgeline_plot.py tests/test_catalog.py
  ```
- Benchmark (50,000 rows across 8 groups):
  ```sh
  python tests/bench_ridgeline_plot.py
  ```
- Isolated Qt smoke test:
  ```sh
  QT_QPA_PLATFORM=offscreen python -m trama_qt --smoke /tmp/trama-ridgeline-smoke --only qt-ridgeline-plot
  ```
