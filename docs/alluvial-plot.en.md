# Alluvial plot

The **Alluvial plot** shows how observations flow across **2 or 3 distinct categorical columns** arranged left to right in stage order. Both ribbon widths and node heights remain strictly proportional to each path’s weighted count (or percentage of the included total).

## Opening the plot

* **Analyze → Graphs** (`Ctrl+G`) → *Graphing* → **Alluvial plot** (next to *Mosaic plot*)
* **Insert → Alluvial plot…**
* **Command search** (`Ctrl+K`), typing *Alluvial plot*

A reopenable synthetic example is included at [`Grafico-alluviale.alab`](examples/Grafico-alluviale.alab).

## Data controls and keyboard navigation

* **Stages (2–3 columns)**: pick 2 or 3 distinct columns in sequence. Use **Move up** / **Move down** or `Alt+Up` / `Alt+Down` from the keyboard; `Tab` advances cleanly and `Enter` accepts the dialog (`F1` opens help).
* **Level orders**: defaults to first-appearance order across complete rows for each stage. Reordering levels moves blocks top-to-bottom vertically, and confirmed orders are saved in `.alab` recipes. When data edits introduce **new levels**, the analysis reopens on the affected stage so the order can be confirmed before recalculation; absent levels remain preserved in the recipe without blocking the chart.
* **Count (optional)**: leave empty so each valid row counts as 1, or select a column of strictly **positive whole integers** (`>= 1` within exact integer precision `2^53`). Missing, excluded, boolean, zero, negative, fractional, or non-finite counts keep the dialog open on the Count field.
* **Literal categories and skipped rows**: values like `B $` or `0` are treated literally without math/numeric coercion, and identical labels in different stages stay independent. A missing or excluded cell in any selected stage skips the entire observation into **Skipped rows** with its reason and first missing stage. View row filters only filter worksheet display and never alter analysis calculations.

## Display, interaction, and worksheet source selection

* **Y axis**: switch between **Counts** and **Percentages** while reusing already aggregated counts and preserving first-stage category color associations (including custom **Graph inspector** styling).
* **Show node labels**: toggle non-overlapping labels showing level name, total count, and percentage.
* **Inspect paths and select source rows**: hover nodes or ribbons for tooltips and accessible descriptions, and click a ribbon (or use the **Path** selector / select a row in the **Paths** table) to highlight a path without polluting SVG/PDF/PNG exports (`Esc` clears). Click **Show rows in worksheet** to select ONLY the contributing visible rows in the live source sheet (preserved after row reordering); if stale or the source worksheet is missing, a clear message is shown instead of altering worksheet selection.
* **Vector output & layouts**: uses one aggregated vector patch per flow segment/node (never one artist per source row) and supports **Linked layouts**.

## Readability limits

* Maximum **24 distinct levels per stage** and **256 distinct paths**, validated prior to artist creation.
