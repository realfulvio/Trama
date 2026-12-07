# Set intersections (UpSet view)

The **Set intersections** plot displays **exact** membership combinations across **3 to 12 binary sets** chosen and ordered by the user. Vertical bars show exact intersection cardinalities, the matrix below marks active sets with shape/contrast cues distinguishable even without color, and side horizontal bars show marginal set sizes.

## Opening the plot

* **Analyze → Graphs** (`Ctrl+G`) → *Graphing* → **Set intersections** (after *Alluvial plot*)
* **Insert → Set intersections…**
* **Command search** (`Ctrl+K`), typing *Set intersections*

A reopenable synthetic example is included at [`Intersezioni-tra-insiemi.alab`](examples/Intersezioni-tra-insiemi.alab).

## Data controls and keyboard navigation

* **Sets (3–12 binary columns)**: pick and order 3 to 12 distinct columns using **Move up** / **Move down** / **Reverse** or `Alt+Up` / `Alt+Down` from the keyboard; `Tab` advances focus, `Enter` accepts the dialog, and `F1` opens help. The first selected set occupies the **least significant bit** (bit 0) of `Mask`.
* **Row label (optional)**: optional column used to identify rows in tooltips, validation errors, and **Skipped rows**.
* **Binary semantics and precedence**: only numeric `0`/`1` and real booleans (including nullable types) are accepted; text strings (such as `True`/`False`) or non-binary numbers fail with row and column details. Precedence is strict: any explicitly **excluded** selected cell skips the whole row (`Excluded cell`); without exclusions, an invalid present value raises a field error; any missing cell skips the whole row (`Missing value`) without coercing blanks to zero. Active view filters affect only worksheet navigation and leave recipe counts unchanged.

## Display, tables, and source-row linking

* **Combinations in graph (10, 20, or 40)** and **Show empty combination (000…)**: limit or filter only the figure (clearly showing how many combinations remain in the table), while **Intersections** always holds every observed mask and shares always use all complete included rows as the denominator. Switching display options reuses already aggregated counts.
* **Result tables**: **Intersections** (sorted by descending count, then ascending numeric `Mask`), **Sets** (marginal totals), **Skipped rows** (row identity and reason), and **Settings**.
* **Selection and worksheet navigation**: click a bar/matrix column, use `Left`/`Right` arrow keys on the graph or the **Intersection** selector (`Esc` clears), or select a row in **Intersections**. Click **Show rows in worksheet** to select only the visible contributing rows (preserved across row reordering). Selection resets if a combination disappears and stays tied to set identity when columns are reordered. Transient highlights are excluded from `.alab` saves, layouts, and PNG/SVG/PDF exports.
