# Formula dependencies inspector

[Italiano](formula-dependencies.md) · [Feature overview](features.md) · [Example project](examples/Dipendenze-formule.alab)

Open **Insert → Formula dependencies…** (`Ctrl+Shift+D`), the column header context menu, or the **Formula dependencies…** button inside the formula editor to inspect bidirectional relationships between source and calculated columns.

## Exploration and navigation

- **Current column and formula.** The panel displays the active column letter, role badge (**Formula**, **Source**, or **Missing**), and a selectable view of the stored formula.
- **Uses and Used by.** **Uses** lists every column the current column depends on (direct at distance 1 and indirect at distance ≥ 2 with a deterministic shortest path). **Used by** lists every calculated column impacted by the current column, directly or transitively.
- **Search and legend.** The search field filters both sections by original column name without modifying distances or shortest paths. The legend pairs theme palette tokens with accessible icons and labels.
- **Fast navigation.** Double-click an entry or press **Enter** to select and scroll to that column in the worksheet (even on wide tables) and update the panel. **Back to starting column** restores the original column context. Press **Esc** to close or **F1** to open Keyboard Shortcuts.

## Copy list, diagnostics, and draft preview

- **Copy list.** Places a 4-column TSV table (`Direction`, `Level`, `Column`, `Path`) on the clipboard without evaluating cells or formulas; tabs, newlines, and separators in column names remain readable while preserving the 4-field structure.
- **Structural diagnostics.** Unresolved column references and circular dependencies are highlighted with clear paths and guidance on which calculated column to edit.
- **Editor draft preview.** When the formula editor is open, the visually separated **Unconfirmed draft** section previews dependencies, missing references, and cycles before applying, without modifying the project, Undo history, or `.alab` file.

## Example project

The [example project](examples/Dipendenze-formule.alab) defines five formulas over `ID`, `Dose mg`, `Sito`, and `Controllo`. Inspecting **Indice** shows direct (`Aggiustata`, `Centrata`) and indirect (`Dose mg`, `Log`) inputs; inspecting **Dose mg** shows its downstream impact in **Used by** (`Aggiustata`, then `Log`, `Indice`, `Centrata`).
