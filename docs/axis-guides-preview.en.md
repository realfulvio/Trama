# Interactive preview of reference lines and shaded ranges

Starting with 0.164, the two existing dialogs **Additional ticks and grids…** and **Shaded ranges…**
(Format graph → References) include an interactive graph preview. This is not another editor in the main
window: formatting is still confirmed in Format graph with **Apply**.

![Preview with a reference line and a shaded range](media/axis-guides-preview/preview.png)

## Layout and accessibility

- The preview takes the largest available area; the list, **Add… / Edit… / Duplicate / Remove**, the numeric
  fields and **Apply / Cancel** stay visible.
- On a wide window the preview sits beside the list; when space is short it is stacked below. At 1024×768
  and at 150% scaling the controls remain reachable and readable.
- Light and dark themes style frames and controls; the graph keeps its own colours.
- `Tab`/`Shift+Tab` follow: list → value field → preview → list actions → Apply → Cancel. `F1` opens the
  shortcut list while the dialog is open.
- The preview has an accessible name and description; a status line shows the hint or the value being
  changed, and an informative banner reports preview limits (not errors).

## Interaction

- **Selection**: from the list or by clicking a line/range in the preview. With overlapping items the current
  selection wins; use the list to change target. Clicking empty space leaves the selection unchanged.
- **Lines**: a Y guide moves vertically and an X guide horizontally; there is no jump on the first move.
- **Ranges**: two handles move one bound each (the other bound stays fixed and `lower < upper` always holds);
  dragging the body keeps the width in the transformed scale: constant difference on linear axes, constant
  ratio on logarithmic axes.
- **Snapping**: moves use logical pixels (device pixel ratio aware). A click without movement leaves the
  stored values and displayed digits untouched.
- **Keyboard**: with the preview focused, arrow keys move the selected item (or active handle) by one logical
  pixel; `Shift` + arrow moves ten. `Esc` cancels the gesture without closing the dialog.
- **Interruption**: leaving the preview, losing focus or losing the target cancels the gesture and restores
  the starting values.
- **Values**: a bubble and the status line show the current value during the gesture. Numeric fields accept
  both comma and dot and keep full precision (no quantisation from list to fields: `1.0000000000000002` or
  `5e-324` stay exact). Invalid input shows a local error, leaves the record unchanged and blocks **Apply**
  until fixed.

## Axes, scales and edge cases

- **Linear, inverted and logarithmic axes**: placement and dragging use the graph's real transformation,
  including inverted direction. On a logarithmic axis the range body preserves the ratio of its bounds.
- **Secondary right axis**: shown in the preview; guides and ranges always refer to the primary axis, as an
  informative banner notes.
- **Broken axes**: the preview is a schematic without breaks; positions follow the full data axis and
  dragging stays available on that scale. The banner declares the limit.
- **Categorical axes**: a categorical X axis does not support guides or ranges; the numeric Y axis stays
  usable and the preview shows bars/points and categories. The existing message explains which axis is
  available.
- **Probability scales or non-native views**: the preview shows a placeholder or whatever can be reproduced;
  the numeric editor and existing messages remain available.
- **Declared preview limits**: this is a schematic preview, not a second published figure. Long series are
  sampled once (the banner reports how many); elements that cannot be reproduced (annotations with special
  transforms, non-rectangular patches, images) are omitted and declared in the banner. Guides, ranges and
  labels are painted over the captured image with the same colours, line styles, alpha, hatch and visibility;
  z-order relative to data is approximate. The published graph is never modified by the preview. Axis ticks
  and labels are captured when the dialog opens: resizing the preview does not recompute tick density.

## Isolation and transactions

- When the dialog opens, drawn data and transformation are captured once; dragging updates only the draft
  and repaints light overlays, without rerunning analysis or redrawing the full graph. Series, axes, title,
  legend and published figure stay unchanged.
- **Cancel** or the **X** of the child dialog restore the last format draft.
- **Cancel** or the **X** of Format graph leave project and history untouched even after several internal
  confirmations.
- **Apply** in the outer format dialog produces **one** history operation with **Undo** and **Redo**; no
  statistical results are recalculated. Guide/range IDs, all other style attributes and exported PNG/SVG/PDF
  artists stay the same.

## Example

Open `docs/examples/Anteprima-guide-e-fasce.alab`, select the **Andamento** graph and open Format graph →
References → **Additional ticks and grids…** or **Shaded ranges…**. The example contains a Y guide “Soglia”
and an X range; drag them, edit the numeric fields, cancel with Esc and confirm with Apply.

## Verification

- Dedicated tests: `tests/test_axis_guides_preview.py` (transforms, capture, gestures, rendering, DPR,
  broken/secondary/categorical axes) and `tests/test_qt_axis_guides_preview.py` (dialogs, fields, focus, F1,
  transactions, 100 opens, example).
- Run the official suite and the new modules with `avvia-verifiche.py` from the project root.
- Measured on 50,000 rows × 8 series (see `RAPPORTO.md`): dialog opening about 0.29 s (cold first opening
  0.29 s, median of three runs), resize redraw about 0.07 s, movement about 1.3 ms per step with no work
  proportional to rows; 100 open/close cycles about 6.7 s with no residual dialogs, previews, figures or
  timers.

See the full guide/band schema in [axis-guides.md](axis-guides.md).
