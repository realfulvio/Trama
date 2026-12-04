# Canonical correlation

**Analyze → Canonical correlation…** (Italian: Analizza → Correlazione canonica…; in the list of the analysis dialog it is under *Data Exploration and Summary*, right after partial correlation) measures how strongly two **sets** of numeric variables measured on the same rows are related, for example three laboratory measures (X) and two clinical scores (Y). It finds the linear combination of the X variables and the one of the Y variables with the highest correlation, then a second pair uncorrelated with the first, and so on.

The analysis is available in the Classic Qt interface. The result is recalculated when the worksheet changes and saved in the project (`.alab`) with its recipe; tables export to CSV and the graph to PNG, SVG and PDF. Ready-made example: `docs/examples/Correlazione-canonica.alab`.

## The calculation

With *p* X variables and *q* Y variables, on the *n* rows used:

1. each column is standardized with its mean and its sample standard deviation (divisor *n* − 1);
2. each standardized block is decomposed with a thin QR, and the SVD of the product of the two bases gives the **canonical correlations** r₁ ≥ r₂ ≥ … ≥ 0;
3. there are *min(p, q)* pairs; the **standardized weights** give canonical scores U and V with mean 0 and variance 1 on the rows used.

**Sign.** A pair is defined only up to its sign. Trama makes the X weight largest in absolute value positive (on a tie, the one of the column that comes first in the X list); the Y weights follow, so that the correlation of U and V is positive.

**Equal roots.** When two canonical correlations coincide (within 1e-9), the weights of those pairs identify only the plane they span: any rotation of them is equally valid. Trama says so in the notes and names the pairs.

**Wilks' lambda.** For pair *k* it is the product of 1 − r² from pair *k* to the last. Trama computes no test and no p-value.

**Refusals.** Refused before any calculation, with the right field and page of the dialog:

- a column that is constant on the rows used;
- a **rank-deficient** block (a column that is a linear combination of the others in the same block), naming the column and the others;
- no more rows used than *p* + *q* (3 X and 2 Y need at least 6);
- a column in both X and Y;
- fewer than 2 or more than 50 variables in a block.

## The dialog

Three pages; **Enter** runs, **Esc** cancels, **F1** opens the shortcuts, **Tab** goes through every list and box. The dialog fits 1024×768.

1. **Data.** *X variables* and *Y variables*: tick the numeric columns and order them with *Up* and *Down*; the order is the one of the tables. Ticking a column in one set unticks it in the other. Below: the roles chosen, the number of canonical pairs and how many complete rows there are against the minimum. Then *Row labels*, a column copied into the score table that does not enter the calculation.
2. **Options.** *Canonical pairs shown* (*All* or 1 to *min(p, q)*): limits weights, loadings, redundancy and scores, not the calculation, which always finds every root. *Canonical scores*, *Show graph* and *Graph pair*.
3. **Projection.** The sheet to project and, for each X and Y variable, the column of that sheet to read it from (columns with the same name are proposed); *Projection row labels*. A column mapped to two variables is refused at once, without starting the calculation.

An error brings the dialog back to the right page and field.

## Rows used, excluded and incomplete

Only the chosen X and Y columns count. A row is **excluded** when one of those cells is excluded with *Edit → Exclude*, **incomplete** when a value is missing, **used** otherwise. Blank worksheet rows are not listed. A filled cell that is not a number (text in an imported numeric column) stops the analysis, naming the variable, the row and the value.

## Results

| Table | Content |
| --- | --- |
| **Data summary** | X and Y variables, rows used, incomplete and excluded, canonical pairs and pairs shown |
| **Canonical correlations** | for each pair: canonical correlation, r², sequential Wilks' lambda |
| **Standardized weights** | block, variable, one value per pair: the coefficients giving U and V from the standardized columns |
| **Structure loadings** | correlation of each variable with the canonical score of its own block |
| **Cross loadings** | correlation of each X variable with V and of each Y variable with U |
| **Redundancy** | per pair: adequacy (mean squared structure loading) and redundancy (adequacy × r²) of X and of Y |
| **Canonical scores** | one row per worksheet row: source row, identity, label, status, U1…, V1…; rows not used keep their status and no scores |
| **Projected scores**, **Projection mapping** | with a projection sheet, see below |
| **Notes** | Wilks' lambda, equal roots, pairs shown, projection |

**Every digit** of the results is shown on screen and written to the files.

The linked **graph** shows V against U for the chosen pair: dots for the estimation rows and diamonds for the projected rows, with r in the title.

## Projecting another sheet

Projected scores use the means, standard deviations and weights of the fit as they are: the projected sheet **does not enter the estimation**. **Projected scores** has one row for every row of the chosen sheet, in sheet order, with status *Projected*, *Missing value*, *Excluded* or *Invalid value* and the reason (for example "Missing value in B2 (Y2)"). A row is projected only when every mapped cell holds a number. **Projection mapping** lists variable, block and column used.

The projection sheet is a dependency of the result: renaming it updates the recipe, and the link survives saving and reopening the project.

| Change | Effect |
| --- | --- |
| a cell of the **projection** sheet | only the projected scores are redone: **no new fit** |
| a cell, an exclusion or a row of the **estimation** sheet | the model is fitted again **once** |
| pairs shown, graph pair, graph style or export | no new fit |
| Undo / Redo | the earlier results come back without redoing fits already made |

## Comparison with R

On the package cases (94 rows used, 3 + 2 variables, a 4-row projection) correlations, r², Wilks' lambda, weights, loadings and scores agree with R's `stats::cancor`, brought to the same scale and sign rule, within 1.4e-15 absolute. On two synthetic sets (2,000 rows with 5 + 4 variables, 50,000 rows with 8 + 8) the correlations agree within 3e-15 and the weights within 3e-13. Trama does not depend on R.

## Performance

Linux container, Python 3.13, 50,000 rows with 8 + 8 variables and a 50,000-row projection sheet (`python tests/bench_canonical.py`):

| Step | Time | Fits |
| --- | --- | --- |
| first calculation | 0.40 s | 1 |
| one cell of the estimation sheet | 0.40 s | 1 |
| projection sheet only | 0.40 s | 0 |
| presentation only (pairs shown, graph pair) | 0.37 s | 0 |
| reopen (fit cache empty) | 0.38 s | 1 |
| CSV export of the 10 tables (34 MiB) | 1.98 s | 0 |

Peak Python/NumPy memory of the first calculation: about 62 MiB. Nearly all the time goes into building the score tables; the fit itself takes a few hundredths of a second.
