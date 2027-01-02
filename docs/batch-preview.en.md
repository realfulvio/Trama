# Preview in Export multiple figures

**File → Export multiple figures…** shows a preview of the current row's graph or layout beside the batch
list and options. It is not a new editor: names, folder, All/None, format, width, DPI, SVG text, transparent
background, conflicts and the final summary are unchanged.

## Using it

- The **current row** (mouse or arrow keys) drives the preview; **checkboxes** drive only the batch. Moving
  the current row never checks or unchecks it; `Space` only toggles the current row's check. A ready row that
  is not selected can be previewed, and the preview works before a folder is chosen.
- The panel shows the figure name, the drawn title, type (Graph/Layout), format, final millimetres and, for
  PNG only, final pixels. SVG and PDF show millimetres only and a note states that the preview is raster
  while the export stays vector.
- **Fit** keeps the proportions and shows the whole figure without cropping axes, legend or titles. **Zoom**
  opens the enlarged preview; Esc, the X or **Reduce** returns to the same row and focus without changing
  checks or selection.
- With **Transparent background**, a discreet checkerboard marks transparency in the widget only (not in the
  exported file); it stays light in the dark theme because exported graphs carry dark ink.
- Changing the folder does not redraw the preview; checkboxes do not either. Only the row, its content, its
  measurements and relevant options update it.

## Errors and limits

- An uncalculated figure, an imported one or an incomplete layout stays non-exportable (disabled row, reason
  in the list and tooltip); clicking such a row shows the translated reason in the panel and clears the
  previous image without changing the current row. An invalid request (for example a non-numeric or
  out-of-range width) shows its reason and clears the previous image.
- If only the preview drawing fails, the panel says so; batch validation, summary and **Export** do not
  change. Files are always produced by the real renderer, never by the preview.
- Preview resolution depends on the panel area and device pixel ratio, not on the final DPI: a 600 DPI PNG
  does not allocate the final image. The real composition is used with figure state saved and restored and a
  private temporary folder removed even on error. Nothing is written to the destination folder before
  **Export**.
- Drawing runs on the single GUI thread, grouped by a short timer with a request id: rapid changes draw only
  the last row and superseded responses are discarded. The per-dialog cache is byte-limited and invalidated
  by content, dimensions and options.
- Project figures may change size with the window; the preview and its numbers therefore follow the live
  figure and the real export. Showing a modal dialog can reflow the active graph sheet: this is pre-existing
  Trama behaviour, not the preview.

## Example and verification

Open `docs/examples/Anteprima-lotto.alab`, calculate the three graphs and open **Export multiple figures…**.
The example contains Salita, Discesa, Curva $ C and the Confronto layout (about 127 mm, 120 DPI transparent
PNG).

Tests: `tests/test_qt_batch_preview.py` (preview, cache, errors, zoom, export, 100 reopens) plus the existing
Export multiple figures modules. From the repository root:

```sh
python -m unittest discover -s tests -p 'test_qt_batch_*.py'
python -m unittest discover -s tests -p 'test_qt_batch_preview.py'
```
