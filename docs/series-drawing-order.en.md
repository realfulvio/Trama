# Series drawing order with preview

In Classica Qt, open **Change → Series drawing order…** (`Ctrl+Alt+Y`) to choose which series sit in front where their marks overlap. The window is available for **XY series** and **Grouped graph** sheets; the legend order is independent and never changed.

## List, samples and roles

Series are listed from back to front. Each row shows a **real sample** from the legend handle: colour, marker, line style, bar fill or hatch. Without a legend, the sample uses the artist’s actual style; if a series type cannot be reproduced, a neutral sample appears with a note.

Next to the name is its stacking role: **Background**, **Level N** or **Foreground**. For grouped graphs the role follows the layout: **Position N** for side-by-side bars and **Stack N** for stacked bars. With two Y axes the row also carries an axis badge (`Y axis`, or `Left Y axis`/`Right Y axis` when the selector offers two axes). The full name, role and axis are available as accessible text and in the row tooltip: duplicate titles and long names remain distinguishable, while a long name is elided in the middle only in the row itself.

## Selecting and moving

- **Mouse:** click to select one series. **Ctrl** adds or removes single rows; **Shift** selects a range.
- **Drag:** drag a block, even a non-contiguous one. A highlighted line shows the insertion gap; moving outside the list hides it. Releasing on the same gap, outside the list, on another area or on another axis changes nothing. Dragging auto-scrolls beyond the visible rows.
- **Keyboard:** **Alt+Up/Down** moves every selected contiguous block by one position without reversing it; **Alt+Home/End** packs all selected rows at the edge. **Move to top**, **Move back**, **Move forward** and **Move to bottom** run the same operations, labelled **Move up/Down** in the grouped window.
- **Focus and confirmation:** on opening, the list has focus and the first row is selected. With the first row selected, **Tab** still reaches the forward button; **Shift+Tab** returns to the list. **Enter** applies, **F1** opens the shortcut help, **Esc** closes without applying (during a drag it cancels it), and the window **X** closes without applying. **Cancel** is also translated by the application’s real Qt translators.
- Focus, scroll position and selection are preserved after a move or drop.

## Preview

![Series B and D move together. D is in the foreground.](media/series-drawing-order/preview-en.png)

The preview is a separate graph built from the data already drawn on the live figure, not a second list, and it never recalculates statistics. It shows the same series, colours, markers, lines and bars in the chosen order:

- **XY:** the overlap updates in the preview; with two axes each image covers only the series of its own axis, so changing the left one leaves the right one unchanged. Shared points are highlighted in the colour of the foreground series.
- **Grouped bars:** the preview rebuilds the real slots or stack with the geometry the confirmed graph will have; stacked bars follow the order.
- **Declared limits:** broken axes, error bars, point overlays, non-linear scales, custom or non-bar grouped layouts, sampled very long series and temporarily absent series are not reproduced in full. A note appears under the preview and, where possible, a simplified schematic keeps the real colours and styles; the final rendering is unaffected.

The preview refreshes after a short pause (about 130 ms): quick changes coalesce into one redraw and obsolete updates are discarded. It shows the current state immediately on opening. Logical images are 360×240 per axis and stay readable at 1024×768; in a wide window the preview sits on the right, in a narrow one it moves below the list with scrolling. When space is tight it uses a scroll area rather than squeezing the images.

## Apply, restore, cancel

**Apply** confirms one operation, undoable and repeatable through **Undo**/**Redo**; an unchanged order records no edit and triggers no recalculation. **Restore default order** resets the draft on every axis without applying: **Cancel** or **Esc** after **Restore** leave the project unchanged.

The live figure, saved style, legend and history stay untouched while previewing or dragging; confirmation happens only when the dialog closes. If the project, sheet, figure, style or recipe changed in the meantime, confirmation is discarded and nothing is applied. Legend labels and content, point links and error bars stay unchanged. A temporarily absent series keeps its saved position while visible series are moved.

Saving reuses the existing style fields (`xy_series_order` and `grouped_series_order`), so no new format is introduced: the order follows the graph into layouts, PNG, PDF and SVG and survives save and reopen. A custom XY order requires ALAB 15; a custom grouped order requires ALAB 19.

## Example

Open `docs/examples/Ordine-serie.alab` (entirely synthetic data). It contains:

- an XY graph on one axis, series A–F;
- an XY graph on two axes (A–D left, E–F right);
- side-by-side grouped bars and a stacked variant;
- error bars with dedicated styles, broken axes, names containing `$`, long names and a temporarily absent key;
- a linked layout with the XY graph and grouped bars.

Open a graph and choose **Change → Series drawing order…**. The figure and legend remain as saved until you click **Apply**.
