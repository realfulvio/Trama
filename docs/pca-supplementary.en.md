# PCA: supplementary observations

**Supplementary observations** are rows of another worksheet placed in the space of a **Principal component
analysis** that is already estimated. They get scores on the retained components and can be drawn on the scores
graph, but they **never change the estimate**: eigenvalues, eigenvectors, loadings, scores of the estimation rows,
retention criteria, sample regions and reports come from the analysis worksheet only.

## How to use it (Classica)

1. Open the worksheet with the estimation data and choose **Analyze → Analyze data… → Principal component analysis**.
2. On the **Variables** page, check the PCA variables as usual.
3. On the **Supplementary** page:
   - turn on **Supplementary observations**;
   - choose the **Supplementary sheet** (another data worksheet of the project);
   - in the map, give each PCA **variable** a **column** of the supplementary sheet. Columns with the same name are
     proposed; anything else is chosen explicitly. The column order of the sheet does not matter. The **Check**
     column shows *Not assigned*, *Column not found* or *Assigned twice* at once, and OK refuses with the focus on the
     first row to fix;
   - optional: the **Supplementary label column** (for example `ID`) and **Show supplementary observations** on the
     graph.
4. **Run analysis**.

Tab moves between controls, also inside the map; Enter confirms the dialog; Esc closes it without changes; F1 opens the
keyboard shortcuts.

## What you get

- **Supplementary scores**: one row for each non-empty row of the supplementary sheet, with **Source row** (position
  in the sheet, from 1), **Row identity** (the stable identity of the row, which does not change when rows are moved),
  the optional **Label**, the scores of the retained components and the **Status**. Two rows with the same label stay
  two rows.
- A row with a missing, excluded or non-numeric value in a mapped column stays in the table without scores, and the
  status names the variable and the column (for example *Missing value in "Massa" (column "Weight")*). Other columns
  of the sheet, text included, are allowed and ignored.
- **Supplementary mapping**: the column each variable reads.
- On the **scores** graph (and on the **biplot**, with the scaling of the rows) supplementary observations are hollow
  diamonds with their own legend entry. They never join color groups, ellipses or hulls.

When the selection keeps fewer components, the table only loses the extra columns; the other values do not change.
With one retained component the report still works.

## The calculation

For each complete row: `score = ((x − mean) / divisor) · V`, with the mean of the estimation rows, the divisor equal
to the sample standard deviation (n − 1) when **Standardize** is on and 1 otherwise, and `V` the eigenvectors with the
sign of the estimation scores (largest absolute coefficient positive, or the saved directions of an imported
project). A row equal to the mean lands on the origin; a row equal to an estimation row gets its scores. This is R's
`predict` for `prcomp` with the same sign convention.

## Recalculation, Undo and projects

- Editing **only the supplementary sheet** recalculates the projection with the existing estimate (no new PCA).
- Editing the **estimation sheet** estimates the PCA again **once**.
- Undo/Redo of a data edit brings the projection back in one step.
- The recipe (sheet, map, labels, graph) is saved in the `.alab` and reopens unchanged. Renaming the supplementary
  sheet updates the recipe. When a mapped column disappears, or the sheet is missing, the dialog shows it as
  *(missing)* and asks for a new map before calculating.
- A PCA saved without this option gains no new key and gives the same results as before.

## Limits

Up to 1,000,000 rows in the supplementary sheet. Supplementary observations have no contributions or correlations in
the reports and do not enter principal component regression.

## How to verify

- `Rscript tests/data/pca_supplementary/oracolo.R` rechecks `atteso.csv` (with and without standardization).
- `python -m unittest tests.test_pca_supplementary` compares Trama with R at 1e-8 absolute and relative.
- `docs/examples/PCA-osservazioni-supplementari.alab` reopens with both sheets, the map and the graph.
- `python tests/bench_pca_supplementary.py` measures 50,000 new rows.
