# Ridge regression

**Analyze → Ridge regression…** (Italian: Analizza → Regressione ridge…; in the list of the analysis dialog it is under *Regression and Curves*, after PLS regression) predicts a numeric response from one or more numeric predictors, also when they are **collinear** and multiple regression gives unstable coefficients or cannot be fitted at all. A penalty λ on the sum of the squared coefficients keeps them small; λ is set by hand or chosen by cross-validation.

The feature is available in the Classic Qt interface. The result is recalculated when the worksheet changes, saved in the project (`.alab`) with its recipe; tables export to CSV and the graph to PNG, SVG and PDF. Ready-made example: `docs/examples/Regressione-ridge.alab`.

## The model

With the predictors on the chosen scale, z = (x − mean) / scale, the coefficients minimize

    Σ (y − intercept − z b)² + λ Σ bⱼ²

The **intercept is always there and is not penalized**. Trama computes the solution from a singular value decomposition of the centred predictors, z = U diag(s) V':

    b = V diag(s / (s² + λ)) U' (y − ȳ)

which stays stable even with perfectly collinear predictors (a zero singular value adds nothing). Everything is then converted to the units of the worksheet: **coefficient = b / scale**, **intercept = ȳ − Σ mean × coefficient**, and **fitted value = intercept + Σ coefficient × predictor**.

- A numeric **response** and **1 to 64** distinct numeric **predictors**, in the order you tick them (the order of the tables). The response cannot also be a predictor.
- **Standardize predictors** (ticked in new recipes): each predictor is centred and divided by its **population standard deviation** (divisor n) over the rows the model learns from, so that λ weighs predictors measured on different scales in the same way. Without it the predictors are only centred and λ penalizes the coefficients in the units of the worksheet.
- **Effective degrees of freedom** = Σ s² / (s² + λ): from 0 (very large λ) to the number of non-collinear predictors (λ → 0).
- With λ → 0 and full-rank predictors, ridge regression is ordinary least squares.

**Checks.** Before any calculation Trama refuses, naming the field and the page of the dialog: a λ that is not finite, zero or negative, lists with repeated values or outside the limits, folds or seed that are not whole numbers, the response used as a predictor too. From the data it refuses fewer than 2 complete rows, a predictor that is constant in the rows used (by name), and numbers so large that their squares are no longer finite. Collinear predictors that vary are allowed.

## Choosing λ

*Lambda choice* has two modes.

- **Fixed lambda**: the model uses the value in *Lambda* (for example `2.5` or `1e-3`).
- **Choose lambda by cross-validation** (default): every value of *Lambda values* is tried (2 to 32 distinct values greater than zero, separated by semicolons; default 0.01; 0.1; 1; 10; 100; 1000) **on the same folds**.

The folds are built like this: the complete rows, in worksheet order, are permuted with Python's `random.Random(seed).shuffle` and position *i* of the permutation goes to fold (*i* mod K) + 1, where K is the number of folds (2 to 10, default 5; default seed 20261213). **The same data and the same seed give the same folds**, also after saving and reopening the project.

In each fold the centres and scales come from the **training rows only** and are applied to the held-out rows. Then

    MSE = Σ (y − out-of-fold ŷ)² / N,   RMSE = √MSE

summing the out-of-fold errors of **all** N complete rows. The **smallest RMSE** wins; values within a relative 1e-12 of the smallest count as equal and the **smallest λ** among them is chosen. The final model is fitted with the chosen λ on all complete rows.

**Note:** this cross-validation is there to **choose λ**. Its RMSE is measured after the choice was made on the same data, so it is not an external validation of the final model.

Every training block needs at least 2 rows, otherwise Trama asks for fewer folds. When a predictor is constant in the training rows of a fold (it varies only in the held-out rows) and the predictors are standardized, its contribution in that fold is zero; the summary names it under *Constant in a training block*, for example `X3 (fold 2)`.

The calculation runs **one decomposition per fold** plus one for the final model, whatever the number of λ values: with 5 folds that is 6 decompositions, reported in the summary.

## The dialog

Two pages; **Enter** runs, **Esc** cancels, **F1** opens the keyboard shortcuts, **Tab** visits every field. The dialog fits in 1024×768.

1. **Data.** *Response*, the list of *Predictors* (tick them, and Up/Down for the order), *Row labels* (copied into the row tables, not used by the model). Below the list you can read the response, the predictors and the number of complete rows.
2. **Model.** *Standardize predictors*, *Lambda choice*, *Lambda* (fixed λ only), *Lambda values*, *Folds*, *Seed* and *Linked graph* (cross-validation only).

An error takes the dialog back to the right page and field without starting a calculation.

## Rows used, excluded and incomplete

The response and the chosen predictors count. A row is **excluded** when one of those cells is excluded with *Edit → Exclude*, has an **invalid value** when a cell holds text or a non-finite number (the value is in the reason), is **incomplete** when a value is missing, and **used** otherwise. Rows that are not used stay in *Predictions and residuals* with their status and reason, and are not put in any fold.

## Results

| Table | Content |
| --- | --- |
| **Summary** | response, predictors, standardization and scale, response centre, λ choice, λ used, values tried, folds, seed, cross-validated RMSE, predictors constant in a fold, rows used / incomplete / with invalid values / excluded, training R² and RMSE, effective degrees of freedom, decompositions |
| **Coefficients** | intercept and one coefficient per predictor in worksheet units, the penalized coefficient (on the scale λ acts on), centre and scale of each predictor |
| **Predictions and residuals** | one row per worksheet row: source row, label, status, fold, observed, fitted, residual, out-of-fold prediction and residual for the chosen λ, reason |
| **Lambda comparison** | for each λ tried: MSE, RMSE, effective degrees of freedom and status (*Chosen* or *Candidate*) |
| **Cross-validation folds** | the fold of each complete row and its out-of-fold prediction for every λ tried |
| **Notes** | formula, scale, decomposition, fold rule, choice rule, limits |

*Lambda comparison* and *Cross-validation folds* are there only with cross-validation. The screen, the clipboard and the files carry **every digit** of the results.

There are no p values or coefficient intervals: the ordinary least squares formulas do not hold for a penalized estimate. Categorical predictors, weights and grouped cross-validation are not offered.

## Linked graph

With *Linked graph* ticked (cross-validation only, once, when the analysis is created) Trama adds the **RMSE–λ** graph: the RMSE of every λ tried on a logarithmic X axis, with the chosen λ circled and its value in the legend with every digit. The graph reads the *Lambda comparison* sheet: changing its title or style, or exporting it, **never fits again**.

## When it recalculates

| Change | Effect |
| --- | --- |
| a cell or an exclusion in the response or a predictor | the model is fitted again **once** |
| the recipe (λ, list, folds, seed, scale, predictors) | the model is fitted again **once** |
| Undo / Redo | the earlier results come back without repeating fits already done |
| graph (title, style, export) | no new fit |

The calculation can be **cancelled**: it stops between folds, writes no recipe and leaves no partial results.

## Performance

50,000 rows × 8 standardized predictors, 12 values of λ on 5 folds: about 0.24 s, a 27 MiB peak and 6 decompositions on a 4-core x86-64 processor (`python tests/bench_ridge.py`). With one decomposition per λ and per fold (60) the same step takes about 0.79 s. Cancelling answers in less than 70 ms.

## Comparison with other software

On the cases of `tests/data/ridge_regression/` the coefficients (fixed λ and final model) and the RMSE of every λ tried agree with R 4.3.3. With standardized predictors the reference is `MASS::lm.ridge` 7.3-60, which scales by the population standard deviation like Trama: largest relative difference 2.2e-14 (the test accepts 1e-11). Without standardization the reference is the normal equations (X'X + λI)⁻¹X'y: 4e-15 on the collinear data of the package and 6.8e-12 on a nearly collinear case, where the digits are lost by the normal equations (the test accepts 1e-9). The λ chosen by cross-validation on the same folds is the same. In every fold the standardized coefficients agree with scikit-learn `Ridge` within 1e-11. The R script is `tests/data/ridge_regression/oracolo.R`; Trama depends on neither R nor scikit-learn.
