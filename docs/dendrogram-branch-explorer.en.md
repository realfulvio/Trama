# Exploring a Dendrogram Branch

**Explore branch…** lets you inspect every leaf belonging to any merge node in native main and linked dendrograms in Classic Qt, even when the selected branch crosses the current cut or when no cut is defined.

Existing single-leaf navigation (clicking or double-clicking a leaf or its tick label) remains fully available and unchanged.

## How to open it

- **Single click** on a U-shaped merge segment: selects the merge node and temporarily highlights its entire subtree on the canvas.
- **Double click** on a merge segment: selects the node and opens the **Explore branch…** panel directly.
- **Page command «Explore branch»**, menu **View → Explore branch…** (`Ctrl+Alt+B`), or **right-click context menu** on a dendrogram branch.
- **Disambiguating nearby nodes**: when a click lands close to multiple segments (such as a T-junction or closely spaced branches), Trama lists the candidates ordered by pointer distance (in pixels), merge height, and leaf count.

## Panel layout and navigation

The panel is a temporary, read-only view showing:

- **Header summary**: direction (`Rows` or `Columns`), leaf count, full-precision merge distance, and a note when the branch crosses the active cut.
- **Caption search**: *Find caption…* (`Ctrl+F` inside the panel) filters the leaf table live while preserving the current selection whenever that leaf remains visible.
- **Leaf list**: ordered in the chart's visible reading order (left-to-right for vertical trees, top-to-bottom for horizontal trees, including after optimal leaf ordering, zero-length branches, or inverted scales/axes). Duplicate captions remain individually selectable and distinguishable by visible position (`#`) and live worksheet source.
- **Show source** (or `Enter` / double-clicking a row in the table): jumps to the source worksheet and selects the row or column by identity, even after rows or columns have been reordered.
- **Copy list**: copies the displayed rows and full-precision merge distance to the clipboard.
- **Close** or `Esc`: closes the panel and clears the temporary canvas highlight.

## Source states, saving, and export

- **Filtered, deleted, frozen, or absent source**: the panel explains the current condition in an informational banner (`#infoBanner`) and disables **Show source** until the condition is resolved (including when a row or column is deleted while the panel is open).
- **Non-destructive view**: opening, searching, or closing the panel never alters worksheet values, cluster cuts, recipes, or the project's dirty flag, and never refits the tree.
- **Exports and layouts**: the temporary selection highlight is screen-only and never appears in exports (SVG, PDF, PNG, TIFF), linked layouts, saved branch styles, or `.alab` projects. Reopening a `.alab` project reconstructs the branch topology from the rendered chart.
- **Branch formatting and saved-metadata-only graphs**: existing access to *Format Graph → Hierarchical format…* (including per-cluster branch styles) and the behavior of non-native saved-metadata-only graphs remain unchanged.

## Example project and screenshots

- Reopenable project: [Esplora-rami-dendrogramma.alab](examples/Esplora-rami-dendrogramma.alab)
- Explore branch panel (IT light `1024×768`): [it_light_1024x768.png](media/dendrogram-branch-explorer/it_light_1024x768.png)
- EN dark theme (`1024×768`): [en_dark_1024x768.png](media/dendrogram-branch-explorer/en_dark_1024x768.png)
- Nearby-node disambiguation: [it_light_nearby_candidates_1024x768.png](media/dendrogram-branch-explorer/it_light_nearby_candidates_1024x768.png)
- Filtered-source banner and narrow view (`740×620`): [it_light_filtered_banner_1024x768.png](media/dendrogram-branch-explorer/it_light_filtered_banner_1024x768.png) · [it_light_narrow_740x620.png](media/dendrogram-branch-explorer/it_light_narrow_740x620.png)

*Guida in italiano: [dendrogram-branch-explorer.md](dendrogram-branch-explorer.md).*
