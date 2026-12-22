# Interactive ternary plot (`Grafico ternario`)

The **Ternary plot…** command, available from **Insert → Specialty graphs → Ternary plot…**, the **Graphing** section (**New graph**, `Ctrl+G`, **Analyze → Graphing**), and **Command Search**, plots three-part compositions on an isometric equilateral triangle with interactive source-row navigation.

The source worksheet is never modified or reordered. Every observation retains its persistent worksheet row identity even with duplicate IDs, coincident points, or row reordering.

## Data page

- **Left vertex (A)** (`Left (A)`), **Right vertex (B)** (`Right (B)`), and **Top vertex (C)** (`Top (C)`): three distinct numeric columns.
- **Swap A ↔ B** and **Rotate A → B → C**: swap or cyclically rotate vertex assignments (`A, B, C → B, C, A`) while preserving column identities.
- **Group (optional)** (`Group`): distinguishes groups with both distinct color and marker symbol and adds a legend.
- **ID labels (optional)** (`ID`): column used to identify observations in the selector, linked tables, and optional point labels.
- **Live summary and preview**: before applying, the dialog displays valid and skipped row counts broken down by cause (`excluded`, `missing`, `non-finite`, `negative`, `zero sum`) together with a wide live preview. When no valid row remains, the problem is reported directly on the field and no dummy figure is created.

## Normalization, skipped rows, and geometry

- **Skipped rows**: any row with an excluded cell (`excluded`), blank/missing value (`missing`, never coerced to zero), non-finite value (`non_finite`), negative part (`negative`), or zero sum (`zero`) does not produce a point and is recorded in the **Skipped** table with its source row, ID, and reason. Zero in one or two parts is valid.
- **Overflow/underflow-safe normalization**: every valid triple $(a_0, b_0, c_0)$ is rescaled by $m = \max(a_0, b_0, c_0)$ before dividing by the sum, preventing overflow/underflow on extreme magnitudes (`1e200`, `1e-200`, `1e308`) and guaranteeing identical coordinates for proportional triples.
- **Equilateral triangle coordinates**: for $a + b + c = 1$:
  $$x = b + \frac{c}{2}, \qquad y = \frac{\sqrt{3}}{2} c$$
  with equal aspect ratio (`aspect = equal`), constant-share grid lines parallel to the opposite edge, outward ticks aligned with each constant-share family, and generous margins so vertex and edge markers are never clipped.

## Appearance page and caching

- **Axis scale** (`Scale`): **Percent (0–100%)** (default) or **Fraction (0–1)**.
- **Grid step** (`Grid step (%)`): `10%`, `20%` (default), or `25%`.
- **Show ID labels on points** (`Show ID labels`): displays ID labels near points (with an automatic readability cap on very large tables).
- **Cache reuse**: style-only updates (scale, grid step, ID labels, Graph Inspector colors or group visibility) redraw without re-running normalization. Changes to included values, exclusions, selected columns, or vertex rotation invalidate the cache and recompute.

## Linked tables, overlapping points, and large datasets

- **Result tables**:
  - **`Coordinates`**: `Source row`, `ID`, raw values `A`, `B`, `C`, normalized shares `Share A`, `Share B`, `Share C`, `x`, `y`, and `Group` at full `float64` precision.
  - **`Skipped`**: `Source row`, `ID`, raw values, canonical `Code` (`excluded`, `missing`, `non_finite`, `negative`, `zero`), and localized `Reason`.
  - **`Settings`**: summary of selected columns, display choices, and row counts.
- **Interactive selector and coincident points**:
  - Clicking the triangle (or using keyboard controls **Previous** / **Next**, Left/Right arrows, `Esc`) queries the spatial index (`cKDTree`) and lists **every** coincident or overlapping observation under the marker while keeping `Row` and `ID` distinct.
  - Pick a candidate row and click **Go to worksheet** (or double-click / `Enter`) to select the exact physical worksheet row, following the real row even after worksheet reordering.
  - If an active view-only filter hides the chosen row, Trama displays a clear warning without selecting another row; view-only filters never alter the analysis.
  - After data edits or recalculation, stale selections never remain attached to a different row.
- **Scalability, vector export, and `.alab` persistence**:
  - Even on 50,000 rows, rendering uses a single Matplotlib collection per group (never one artist or widget per row), a virtual candidate table model, and a lightweight screen-only highlight overlay omitted from exports.
  - `SVG` and `PDF` exports keep text and grid lines fully vector (no rasterization) and preserve the equilateral triangle across window resizes and compact layouts.
  - Recipe choices and graph styling survive `.alab` save/reopen, parameter editing, and Undo/Redo.

## Example and verification

- Reopenable sample project: `docs/examples/Grafico-ternario.alab`
- Unit and Qt tests:
  ```sh
  python -m unittest tests.test_ternary_plot tests.test_qt_ternary_plot tests.test_catalog
  ```
- Oracle extractor (engine and real Classic Qt window):
  ```sh
  python -m tests.extract_ternary_oracle engine /path/to/dati motore.json
  python -m tests.extract_ternary_oracle window /path/to/dati finestra.json
  ```
