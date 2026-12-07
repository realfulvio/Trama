# Plot Insets in XY Graphs

A **plot inset** shows a zoomed region of an XY graph inside an inset frame overlaid on the plot area, without duplicating data, analyses, or figures on disk and without changing the primary axes limits.

Insets are presentation-only metadata stored in `style["plot_insets"]` and can be edited via the dedicated dialog, Graph Inspector, **Format Graph**, and interactive canvas mode.

## Where to find it

- **Format Graph → Plot insets…** (`Ctrl+Alt+Shift+I`).
- **Graph Inspector → Axes → Plot insets…** (live preview with Apply/Cancel in the Inspector).
- **Format Graph dialog → Axes → Plot insets…**.
- **Edit insets** toggle on supported XY graph pages to rubber-band a zoom region on the graph, drag inset boxes, and resize corners (active only in inset edit mode; normal pan, zoom, shapes, and linked tables keep working undisturbed).

## Scope and constraints

- Supported on **single-panel native XY graphs** (*XY series* and *XY error bars*) with one numeric primary axis per direction, points, lines, step plots, bars, and error bars on **linear** or **logarithmic** scales (strictly positive inset limits required on log axes).
- Up to **4 insets** per graph, with persistent SVG-safe identifiers and stable order.
- Finite strictly increasing X/Y limits; `[left, top, width, height]` box normalized to `[0, 1]` with top-left origin and minimum size `0.05`.
- Out-of-scope combinations (**axis breaks**, **additional independent axis**, **multiple panels**, or non-XY graphs) are detected with clear messages; switching to an incompatible graph type warns the user before confirmation and preserves existing parameters in a suspended, reversible state.

## Rendering, legends, and exports

- Optional source highlight rectangle and two connectors that dynamically adapt to the visible portion if the primary graph pans or zooms, while inset limits remain fixed.
- Inherits resolved series visibility, line/marker styles, error bars, scale, and strict clipping inside the inset frame.
- Secondary legend inside the inset is off by default (`legend_visible: false`) and independent of the primary graph legend.
- Data edits and series renames propagate cleanly to insets; moving/styling an inset never triggers analysis recalculation.
- **Apply** records a single Undo/Redo step; **Cancel** restores the live preview.
- Vector export in **SVG** (`id="trama-inset:<id>"`) and **PDF**, raster **PNG**, print/preview, and multi-panel **Layouts** (including panel crops). Named figure style presets exclude plot insets, which stay attached to each graph.
- Example project: [Riquadri-ingrandimento.alab](examples/Riquadri-ingrandimento.alab).

*Guida in italiano: [plot-insets.md](plot-insets.md).*
