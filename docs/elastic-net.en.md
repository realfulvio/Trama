# Elastic net regression

**Analyze → Elastic net regression…** (Italian: Analizza → Regressione Elastic Net…; in the list of the analysis dialog it is under *Regression and Curves*, right after binary ridge logistic regression) estimates a numeric response from one or more numeric predictors with a penalty that combines the **lasso** (the sum of the absolute values of the coefficients, which sets some coefficients **exactly to zero**) and **ridge** (the sum of squares, which keeps correlated predictors together). λ is fixed by hand or chosen by cross-validation along a path of values. The model can also give predictions for the rows of a **second worksheet** of the project.

The feature is available in the Classic Qt interface. The result is recalculated when the worksheet changes and is saved in the project (`.alab`) with its recipe; tables export to CSV and graphs to PNG, SVG and PDF. Ready-made example: `docs/examples/Elastic-Net.alab`.

## The model

With the predictors on the chosen scale, z = (x − centre) / scale, and the response centred, the coefficients minimize

    ‖y − b₀ − Zb‖² / (2n) + λ · [α‖b‖₁ + (1 − α)‖b‖² / 2]

where n is the number of rows the model learns from (all complete rows for the final model, the training rows in each fold). The **intercept b₀ is not penalized**; the response is centred, **never scaled**. The dialog always shows this formula and the meaning of λ.

- A numeric **response** and **1 to 32** distinct numeric **predictors**, in the order you tick them (the order of the tables). The response cannot also be a predictor. No weights, no categorical predictors.
- **Alpha** α, in (0, 1], default 0.6: the share of the L1 part. **α = 1 is the lasso**; smaller values add the ridge term.
- **Standardize predictors** (ticked in new recipes): each predictor is centred and divided by its **population standard deviation** (divisor n) in the rows the model learns from, so λ weighs predictors measured on different scales alike. Without standardization the predictors are only centred (scale 1) and λ penalizes the coefficients in worksheet units.
- The coefficients are always also given **in worksheet units**: **coefficient = penalized coefficient / scale**, **intercept = response mean − Σ centre × coefficient**. The *Selection* column tells *Selected*, *Exactly zero* (set to zero by the penalty), *Constant (zero)* and, for the intercept, *Not penalized*.

**The fit.** Trama uses cyclic coordinate descent with soft thresholding on the Gram form Z'Z/n, in predictor order. When the change of a sweep, scaled by the standard deviation of the response, falls below 1e-9, Trama solves the system on the support with the signs found exactly and keeps that solution if the signs and the conditions of the other coordinates hold; otherwise it keeps sweeping down to 1e-14. **Every fit must meet the KKT conditions on every coordinate** within 1e-9 (scaled by the standard deviation of the response and by the largest √(Z'Z/n)ⱼⱼ), otherwise the analysis stops: if it does not get there within 100,000 sweeps, Trama refuses and names λ, the fold, the sweeps, the last change and the KKT violation. The summary gives the objective, the sweeps and the largest KKT violation of the chosen fit; *Coefficient path* gives them for every λ.

**Constant predictors.** A predictor that is constant in the rows used has a coefficient of **exactly zero** and stays in the table (*Constant (zero)*), with a note. If it is constant only in the training rows of one fold, it is zero only in that fold and the summary names it under *Constant in a training block*, for example `X3 (fold 2)`.

**Collinear predictors.** With α < 1 the objective is strictly convex and the solution is unique (two identical columns get the same coefficient). With the **lasso** and collinear (or duplicated) predictors the minimum of the objective and the fitted values are unique, but the split of the coefficient among the collinear columns is not: the summary says so under *Unique coefficients* (*Not guaranteed*) and a note explains it.

**Checks.** Before calculating, Trama refuses and names the field and the page of the dialog: α outside (0, 1] or not a number, a λ that is not finite, zero or negative, λ lists with repeated values or out of bounds, folds or seed that are not whole numbers, the response also used as a predictor, a fold column that is missing or used as the response or a predictor. From the data it refuses: a constant response, fewer than 2 complete rows, a fold column with values that are not whole numbers from 1 to 10, with a single fold or with a fold that has no rows, more folds than complete rows, numbers so large that the calculation is not stable. **p-values** and ordinary least squares intervals are not given: they do not hold for coefficients chosen by a penalty.

## How λ is chosen

*Lambda choice* has two modes.

- **Fixed λ**: one fit with the value in *Lambda* (for example `0.4` or `1e-3`; a decimal comma or point is accepted). There is no path, no validation and no graphs are made.
- **Choose λ by cross-validation** (default): the *Lambda values* list is used (2 to 100 distinct values greater than zero separated by semicolons; default 10; 3; 1; 0.3; 0.1; 0.03; 0.01; 0.003; 0.001), always **from the largest to the smallest**: each fit starts from the solution of the previous λ (warm start), once on all complete rows (*Coefficient path*) and once in every fold.

**The folds** (*Validation* page) are made in two ways.

- **Random with seed**: the complete rows, in worksheet order, are permuted with Python's `random.Random(seed).shuffle` and the row at position *i* of the permutation goes to fold (*i* mod K) + 1. K from 2 to 10, default 5; default seed 20261215. **The same data and seed give the same folds**, also after saving and reopening the project.
- **From a fold column**: a worksheet column with whole numbers **from 1 to K** (K from 2 to 10), with **every fold present** among the complete rows. The column is not a predictor; a row whose fold cell is empty, excluded or invalid is not used. If the column is missing Trama refuses: **it never falls back to the seed**. The fold of every row is in the *Out-of-fold predictions* table.

In each fold the centres and scales come from the **training rows only** and n is their number. For each λ:

    MSE of fold k = mean of the squared out-of-fold errors of the rows of fold k
    Mean MSE = arithmetic mean of the K fold MSE (each fold weighs the same)
    SE = sample standard deviation (divisor K − 1) of the K MSE / √K

The **Lambda rule** picks a row of the path:

- **Minimum mean MSE**: the **largest** λ among those with the smallest mean MSE (within 1e-12 relative);
- **One standard error**: the **largest** λ whose mean MSE is ≤ the smallest mean MSE + its SE.

The summary gives the λ of both rules; the model uses the one of the chosen rule. **Changing the rule never fits again**: it reads another row of the path already computed. A path fit that does not converge stops the analysis with the reason: Trama never picks the minimum among partial results.

**Note:** this cross-validation is for **choosing λ**. Its MSE is measured after the choice was made on the same data, so it is not an external validation of the final model.

## Predictions on a second worksheet

On the **Prediction** page of the dialog you can choose another worksheet of the project (*Prediction sheet*), give for each predictor the **column** that holds it (Trama proposes only a column with the same name; two predictors cannot read the same column) and a *Prediction row labels* column. Each non-empty row of the sheet gets the prediction computed with the coefficients of the final model. A row with an empty cell is **incomplete**, with an excluded cell it is **excluded**, with text or a non-finite number it has an **invalid value**; in every case it stays in the table with the reason and **without a prediction** (never a zero in place of a missing value).

Editing **only** the prediction sheet updates the predictions **without fitting again**. Renaming the prediction sheet keeps the link; a worksheet used by an analysis cannot be deleted. If the prediction sheet is no longer there (for example in an incomplete project), the predictions of the last calculation stay with status **Obsolete** and the reason, and the model stays valid.

## The dialog

Five pages; **Enter** runs, **Esc** cancels, **F1** opens the keyboard shortcuts, **Tab** goes through every field. The dialog fits in 1024×768.

1. **Data.** *Response*, the list of *Predictors* (tick, and Up/Down for the order), *Row labels* (copied into the row tables, they do not enter the model). Below the list you read the response, the predictors and the complete rows.
2. **Penalty.** The objective, *Alpha*, *Standardize predictors*, *Lambda choice*, *Lambda* (fixed λ only), *Lambda values* (cross-validation only).
3. **Validation.** *Fold assignment*, *Folds* and *Seed* (random) or *Fold column*, *Lambda rule*. With a fixed λ the page explains that there is no validation and the fields stay disabled.
4. **Prediction.** *Prediction sheet*, the predictor → column table, *Prediction row labels*.
5. **Graphs.** *Linked graphs* (cross-validation only).

An error takes the dialog back to the right page and field, without starting any calculation.

## Rows used, excluded and incomplete

The response, the predictors and, when there is one, the fold column count. A row is **excluded** if one of those cells is excluded with *Edit → Exclude*, **incomplete** if a value is missing, has an **invalid value** if a cell holds text or a non-finite number (with the value in the reason), **used** otherwise, in this order. Rows are excluded before the folds are made. The rows not used stay in *Observed, fitted and residuals* with status, reason and row identity.

## Results

| Table | Contents |
| --- | --- |
| **Summary** | response, predictors, α, standardization and scale, response centre, λ choice, λ used, rule, λ of the minimum and of one standard error, values tried, fold assignment and number, fold column, cross-validated mean MSE and SE, smallest λ with every coefficient zero, predictors constant in a fold, rows used / incomplete / with invalid values / excluded, nonzero coefficients, unique coefficients, training R² and RMSE, objective, fit status, sweeps, largest KKT violation, paths fitted, status of the external predictions |
| **Coefficients** | intercept and one coefficient per predictor in worksheet units, the penalized coefficient (on the scale λ acts on), the selection, centre and scale of each predictor |
| **Coefficient path** | for every λ, from the largest to the smallest: rule, status (*Chosen* or *Candidate*), nonzero coefficients, intercept and coefficients in worksheet units, objective, sweeps, largest KKT violation |
| **Observed, fitted and residuals** | one row per worksheet row: source row, identity, label, status, fold, observed, fitted, residual, out-of-fold prediction and residual of the chosen λ, reason |
| **Cross-validation** | for every λ: mean MSE, SE, MSE of each fold, nonzero coefficients, rule, status |
| **Out-of-fold predictions** | the fold of every row used, the observed value and the out-of-fold prediction for every λ tried |
| **External predictions** | only with a prediction sheet: one row per sheet row, with identity, label, status, prediction and reason |
| **Prediction mapping** | only with a prediction sheet: the column read for each predictor |
| **Notes** | objective, scale, algorithm and tolerances, folds, rules, limits |

*Coefficient path*, *Cross-validation* and *Out-of-fold predictions* exist only with cross-validation. On screen, in the clipboard and in files the results keep **all their digits**.

## Linked graphs

With *Linked graphs* ticked (cross-validation only, once, when the analysis is created) Trama adds two graphs:

- **Coefficient path**: one line per predictor, the coefficient in worksheet units at every λ, with zero marked;
- **Mean MSE–λ**: the mean MSE of every λ with ±1 SE bars and a dotted line at the smallest mean MSE + its SE.

Both have a **logarithmic** λ axis and two vertical lines at the λ of the two rules, with the values in the legend with all their digits; the λ used by the model is the darker solid line. The graphs read the *Coefficient path* and *Cross-validation* sheets: changing their title or style or exporting them **never fits again**, and both reopen with the project.

## When it recalculates

| Change | Effect |
| --- | --- |
| a cell or an exclusion in the response, a predictor or the fold column | the paths are fitted again **once** |
| α, standardization, λ or list, folds, seed, fold column, predictors | the paths are fitted again **once** |
| the lambda rule | another row of the path is read, **no fit** |
| only the prediction sheet, the column mapping or the labels | only the predictions are recomputed, **no fit** |
| Undo / Redo | the previous results come back without repeating fits already made |
| graphs (title, style, export) | no new fit |

The calculation can be **cancelled**: it checks every 32 sweeps, does not write the recipe and leaves no partial results or half paths in memory. An error leaves the previous results in place.

## Performance

50,000 rows × 8 standardized predictors (very different scales, two nearly collinear pairs), α 0.5, 20 λ values from 10 to 1e-4 on 5 folds and a 50,000-row prediction sheet, 3 runs on a 4-core x86-64 processor (`python tests/bench_elastic_net.py`): about 2.3 s with an empty cache (median; 1.8 to 2.8 s), 6 paths; without warm starts about 2.8 s. Changing the rule takes about 0.2 s with no fit, as does a new prediction after editing the prediction sheet. Peak traced memory is about 50 MiB: Trama works on the p × p Gram form and never builds n × n matrices. Cancelling responds in less than 60 ms.

## Comparison with other programs

The cases in `tests/data/elastic_net/` (α 0.6 with λ 0.4, lasso without standardization, intercept only with λ 100, cross-validation with a fold column and an external sheet, with both rules) match the package oracle (`oracolo.py`, `atteso.json`) within 1e-8, with identical folds, order and statuses; `verifica.py` checks this on the engine tables and on those shown by the window. With the same predictor scale, the penalized coefficients match scikit-learn `ElasticNet` (alpha = λ, l1_ratio = α) within 2e-13 relative, with the same coefficients exactly zero and an objective never higher. Trama does not depend on scikit-learn.
