# Continuous Y-interval bands in XY graphs

[Versione italiana](xy-error-bands.md) · [Example project](examples/Fasce-intervalli-XY.alab)

In native XY graphs with vertical intervals (**XY error bars**), each series can display its uncertainty either as **Bars** (default) or as a continuous **Band** spanning the lower and upper limits.

## Where to configure

- **Format Graph → Series → Intervals**: choose **Bars** or **Band** per series, set **Band color** via hex input or color swatch (blank inherits the active series color), and adjust **Opacity** (`0.01` to `1`, default `0.22`).
- **Inspector → Data → Intervals**: provides the same controls with live canvas preview, **Apply**, **Cancel**, and **Reset section**.

## Rendering and domain rules

- **Geometry and layering**: the band fills between lower and upper bounds behind the series line, keeping a single legend entry and a single `PolyCollection` artist per series.
- **Contiguous segments**: each segment requires at least 2 contiguous points with valid limits. Missing values, excluded rows, or missing limits break the segment; an isolated point draws no band.
- **Strictly increasing X**: bands follow strictly increasing X in worksheet order. Duplicate or non-increasing X values block confirmation on the involved series; if introduced later by a data edit, the band is suspended with a notice until valid ordering is restored.
- **Logarithmic axes**: out-of-domain limits (`<= 0` on a log axis) split the band cleanly without clamping to zero.
- **Horizontal X errors and limits**: horizontal X error bars keep rendering and data limits (including X errors) are preserved.
- **Out-of-scope configurations**: bar or step series, secondary Y axes, axis breaks, zoom insets, non-numeric or probability axes, and imported previews suspend the band with a clear explanation while keeping the series style recoverable.

## Persistence, exports, and worksheet link

- Band mode, color, and opacity are persisted in `.alab` files only when non-default, preserving full backward compatibility with 0.152 projects and retaining series keys across rename and reorder.
- Edits support **Undo** and **Redo** (`Ctrl+Z` / `Ctrl+Y`).
- **SVG**, **PDF**, **PNG**, and **linked layouts** render identical geometry; bands stay strictly vector in SVG and PDF.
- **Explore points** and the docked source worksheet keep linking clicked observations back to their worksheet rows.

![Graph and Inspector with continuous bands (English, light theme, 1600×1000)](media/xy-error-bands/en-light-1600x1000-inspector.png)
