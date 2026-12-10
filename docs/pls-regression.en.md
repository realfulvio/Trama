# Partial least squares regression (PLS)

**Analyze → Partial least squares regression (PLS)…** (Italian: Analisi → Regressione ai minimi quadrati parziali (PLS)…; in the list of the analysis dialog it is under *Regression and Curves*, after quantile regression) predicts a numeric response from many **correlated or nearly collinear** numeric predictors, where multiple regression becomes unstable. The model sums the predictors up in a few **components** built to explain the response, then turns everything back into coefficients in the units of the worksheet.

The feature is available in the Classic Qt interface. The result is recalculated when the worksheet changes, saved in the project (`.alab`) with its recipe; tables export to CSV and graphs to PNG, SVG and PDF. Ready-made example: `docs/examples/Regressione-PLS.alab`.

## The model

Trama fits a **PLS1** model (one response) with the **NIPALS** algorithm and deflation of both X and y. For component *a*, on the residual data X_a and y_a:

    w = X_a'y_a / ‖X_a'y_a‖,   t = X_a w,   p = X_a't / t't,   q = y_a't / t't
    X_(a+1) = X_a − t p',      y_(a+1) = y_a − t q

With *k* components the coefficients on the prepared data are b = W (P'W)⁻¹ q; Trama converts them to the units of the worksheet, with **fitted value = intercept + Σ coefficient × predictor**.

- A numeric **response** and **2 to 200 numeric predictors**, in the order you tick them (the order of the tables).
- **Scaling**: X and y are **always centred** on the rows the model learns from. *Standardize* (the default) also divides each column by its sample standard deviation (n − 1), so a predictor on a large scale does not dominate; *Centre only* keeps the units.
- **Sign** of the components: the X weight of largest absolute value is positive (the first predictor on a tie). Weights, loadings and scores of a component change sign together; coefficients and predictions do not depend on it.
- With as many components as predictors (and full-rank predictors) PLS equals ordinary least squares.

**Checks.** Trama refuses, naming the field and the column: a constant response, a constant predictor, non-numeric cells (with row and value), more components than the **numerical rank** of the predictors (naming the predictor that is a linear combination of the others, from a pivoted QR), a **degenerate component** (the residual response is orthogonal to the residual predictors: it adds nothing), non-finite numbers. Components are never dropped silently.

## How many components

*Component choice* has two modes.

- **Fixed number**: the model uses exactly that number (from 1 to the rank).
- **Cross-validation** (the default): every number from 1 to the *Largest number tried* is evaluated **on the same folds**. In each fold the centres, the scales and the components are recomputed from the training rows only and the held-out rows are predicted. Then

      PRESS = Σ (y − out-of-fold ŷ)²,   RMSECV = √(PRESS / N),   Q² = 1 − PRESS / PRESS0

  where PRESS0 predicts each held-out row with the mean response of the training rows of its fold. The **smallest RMSECV** is chosen; values within a relative 1e-10 of it count as equal and the smallest number of components wins. The final model is fitted on **all** used rows with the chosen *k*.

  **Note:** RMSECV and Q² are there to **choose k**; they are not an external validation of the model.

The folds:

- **Random with seed** (5 folds and seed 20261210 by default): the used rows are permuted with the seed and position *i* of the permutation goes to fold (*i* mod K) + 1. The same data and seed give the same folds.
- **Fold column**: each distinct value of a worksheet column is a fold (numbers in numeric order, then text). A row without a fold is *incomplete* and stays out of the model. The fold column cannot be the response or a predictor.

Before fitting, Trama checks that the largest number does not exceed the rank and that each fold leaves enough training rows (at least k + 1). A fold whose training rows hold a constant predictor or response is refused, naming the predictor and the fold. A number of components that gives a degenerate component in some fold is *Not estimable*, has its reason in the table and takes no part in the choice.

The calculation extracts the components up to the largest number **once per fold** and gets the models 1 to K as prefixes of the same NIPALS run.

## The dialog

Three pages; **Enter** runs, **Esc** cancels, **F1** opens the keyboard shortcuts, **Tab** goes through every box. The dialog fits in 1024×768.

1. **Data.** *Response*, the list of *Predictors* (tick, and Up/Down for the order; choosing a column as response unticks it), *Row labels* (copied into the row tables, not part of the model).
2. **Model.** *Scaling*, *Component choice*, *Components* (with cross-validation it becomes *Largest number tried*), *Fold assignment*, *Folds* and *Seed* or *Fold column*, *Loadings shown*, *Scores*, *Linked graphs*.
3. **Prediction.** The *Prediction sheet* and, for each predictor, the column of that sheet to read it from (columns with the same name are proposed), *Prediction row labels*.

An error takes the dialog back to the right page and field; the recipe is checked before any calculation starts.

## Used, excluded and incomplete rows

The response, the chosen predictors and, with a fold column, that column count. A row is **excluded** if one of those cells is excluded with *Edit → Exclude*, **incomplete** if a value is missing, **used** otherwise. Rows that are not used stay in the row tables with their status and reason.

## Results

| Table | Contents |
| --- | --- |
| **Data summary** | response, predictors, scaling, choice, components of the final model, folds, rows used / incomplete / excluded, training R², RMSECV and Q² of the chosen *k* |
| **Cross-validation** | for each number of components: PRESS, RMSECV, Q², status (*Chosen*, *Candidate*, *Not estimable*) and reason |
| **Coefficients** | intercept and one coefficient per predictor in worksheet units, plus the standardized coefficient (coefficient × SD of the predictor / SD of the response) |
| **Explained variance** | per component, share and cumulative share of the variance of X and of y |
| **X weights**, **X loadings** or **X rotations** | as chosen in *Loadings shown*: W, P or W* = W (P'W)⁻¹ (the scores are T = X W*); the last row is the Y loading q |
| **Centres and scales** | the mean and the scale used for each column |
| **Fitted values** | one row per worksheet row: row, label, status, fold, observed, fitted, residual, out-of-fold prediction and residual of the chosen *k*, reason |
| **Cross-validated predictions** | the out-of-fold prediction of every number of components tried |
| **Scores** | the scores T1… of the final model (when *Scores* is ticked) |
| **Predictions**, **Prediction mapping** | with a prediction sheet, see below |
| **Notes** | sign, scaling, folds, formulas, choice rule |

On screen, on the clipboard and in files the results keep **every digit**.

## Linked graphs

With *Linked graphs* ticked (once, when the analysis is created) Trama adds:

- **Observed vs predicted**: fitted values of the final model and, with cross-validation, the out-of-fold predictions of the chosen *k*, with the identity line.
- **RMSECV** (cross-validation only): RMSECV by number of components, the chosen *k* circled and its value in the legend.

The graphs read the result sheets: changing their title or style or exporting them **never fits again**.

## Applying the model to another sheet

**Predictions** has one row per row of the chosen sheet, in sheet order, with a status: *Predicted*, *Missing value* (naming the missing columns), *Invalid value* or *Excluded*, and the reason. **Prediction mapping** records which column stood for which predictor. Predictions use the centres, scales and coefficients of the fit: nothing is estimated again.

| Change | Effect |
| --- | --- |
| a cell of the **prediction sheet** | only the predictions are redone: **no new fit** |
| *Loadings shown*, *Scores*, the prediction columns | no new fit |
| a cell, an exclusion or a row of the **estimation** sheet | the model is fitted again **once** |
| Undo / Redo | earlier results come back without redoing fits already done |
| graphs (title, style, export) | no new fit |

The calculation can be **cancelled** between folds and between components: the last complete result stays, never a partial one.

## Performance

50,000 rows × 8 predictors, cross-validation of 1 to 6 components on 5 folds and 50,000 rows to predict: about 0.26 s and a 54 MiB peak on a 4-core x86-64 processor (`python tests/bench_pls.py`). Cancel answers in under 20 ms.

## Comparison with other software

On the delivered case (`tests/data/pls_regression/`) coefficients, fitted values, out-of-fold predictions, PRESS, RMSECV, the chosen *k* and the predictions agree with the R package **pls** 2.8 (`plsr`, method `oscorespls`, same segments) within 1e-10 relative, for both scalings; weights, loadings, rotations and scores agree with scikit-learn `PLSRegression` (same signs) within 1e-12. The R script is `tests/data/pls_regression/oracolo.R`; Trama depends on neither R nor scikit-learn.
