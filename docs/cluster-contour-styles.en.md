# Per-cluster contour styles

[Versione italiana](cluster-contour-styles.md) · [Confidence ellipses](confidence-ellipses.md)

In linked **K-means assignment plots** (`K-means assignment plot`) and linked **hierarchical clustered data plots** (`Hierarchy graph` with **Clustered data plot**), you can customize a single cluster's data ellipse, mean confidence region, or convex hull while leaving all other clusters on the global graph style.

## Opening the editor

1. From a linked cluster assignment plot, choose **Ellipses and hulls…** in the sheet command bar or **Change → Ellipses and hulls…** (`Ctrl+Alt+E`).
2. On the **Ellipse** tab, choose an overlay (**Data ellipse**, **Confidence region of mean**, or **Convex hull**) and keep **Ellipse grouping** on **Match point groups**.
3. On the **Fill and border** tab, set **Fill**, **Border**, or both to **By group**.
4. Click **Edit group styles…**.

**Edit group styles…** is shown only when per-group contours are active and at least one of **Fill** or **Border** is set to **By group**. With **All XY data**, the global contour style applies; with **None** or **Single color**, global behavior applies to that control.

## Fields and validation

The editor shows a group selector containing only the cluster numbers actually present in the active view, together with the fields for each control set to **By group**:

- **Fill**: color (with **Choose color…** picker) and opacity (`0`–`100%`).
- **Border**: color (with **Choose color…** picker), opacity (`0`–`100%`), width (`0.1`–`72` pt), and line pattern.

Inheritance and validation rules:

- Empty fields inherit the global graph style.
- Setting opacity to `0` hides only that component (fill only or border only) for the selected cluster.
- Fields are validated before switching groups, switching hierarchy directions, or accepting with **OK**. On error, an error banner is displayed, focus moves to the invalid field, and the warning clears automatically as soon as that field is edited.
- Clearing the last remaining override removes `Ellipse group styles` from the recipe and restores the global style.

## Explicit scoping and separation from dendrogram styles

- **K-means**: each partition `k` has its own scope (`k=2`, `k=3`, …). Cluster `2` of `k=3` stays independent from cluster `2` of `k=2`.
- **Hierarchical clustering**: **Rows** (`row`) and **Columns** (`column`) have two independent style series. When viewing a single direction, the editor opens directly on that direction; when viewing **All fitted axes** with both directions active, the editor adds a **Hierarchy axis** selector to switch between **Rows** and **Columns**.
- **Preservation across inactive scopes**: if a partition `k` or direction becomes inactive (or when switching temporarily to **All XY data**, **None**, or **Dendrogram**), saved overrides are retained in the recipe and automatically take effect again when that scope becomes active.
- **Separate from dendrogram styles**: per-cluster contour styles live in the graph recipe (`Ellipse group styles`) and remain strictly separate from dendrogram branch and leaf styles (`hierarchical`).

## Performance, Undo/Redo, persistence, and vector export

- **Zero refits**: changing contour appearance reuses the existing K-means or hierarchical clustering fit (0 refits) and leaves plotted points, coordinates, and result tables (`Confidence overlays` and `Plot values`) identical.
- **Undo and Redo**: confirming **Ellipses and hulls…** applies the draft as a single undoable step (`Ctrl+Z` / `Ctrl+Y`). Clicking **Cancel** leaves the recipe unchanged and restores the view.
- **`.alab` persistence and budget**: overrides are stored in `.alab` projects under the existing `Ellipse group styles` recipe option using explicit scope keys (`"k=<k>"` for K-means, `"row"` and `"column"` for hierarchical clustering) and typed group tokens (`"int:<n>"`), enforcing the existing 512-record normalized budget. No breaking `.alab` schema extension is needed.
- **Vector export**: **SVG** and **PDF** exports preserve per-cluster vector fill colors, opacities, stroke colors, stroke widths, and dash patterns.

## Example project and screenshots

- Reopenable project: [Contorni-per-cluster.alab](examples/Contorni-per-cluster.alab)
- K-means plot (`k=3`, customized cluster 2): [100_it_light_1024x768_kmeans_graph.png](media/cluster-contour-styles/100_it_light_1024x768_kmeans_graph.png)
- K-means per-group style editor: [100_it_light_1024x768_kmeans_group_dialog.png](media/cluster-contour-styles/100_it_light_1024x768_kmeans_group_dialog.png)
- Hierarchical plot with independent directions: [100_it_light_1024x768_hierarchy_graph.png](media/cluster-contour-styles/100_it_light_1024x768_hierarchy_graph.png)
- Hierarchical style editor with direction selector: [100_it_light_1024x768_hierarchy_group_dialog.png](media/cluster-contour-styles/100_it_light_1024x768_hierarchy_group_dialog.png)
- Inline validation and EN dark theme: [100_it_light_1024x768_validation_error.png](media/cluster-contour-styles/100_it_light_1024x768_validation_error.png) · [100_en_dark_1024x768_kmeans_group_dialog.png](media/cluster-contour-styles/100_en_dark_1024x768_kmeans_group_dialog.png)
