# Huber robust regression

**Analyze → Huber robust regression…** (Italian: *Analizza → Regressione robusta di Huber…*; in the list of analyses it is under *Regression and Curves*) estimates a numeric response from one or more numeric predictors while reducing the influence of rows far from the model. Every row used gets a **weight** you can read in a table and in the linked graph. The model can also predict the rows of a **second worksheet** of the project.

It is available in the Classic Qt interface. The recipe is saved in the project (`.alab`) and the result follows changes to the worksheet; tables export to CSV, the graph to PNG, SVG and PDF. Ready-made example: `docs/examples/Regressione-Huber.alab`.

## When to use it

In least squares every row weighs the same and deviations count squared: one anomalous response value can move every coefficient. In the example, row R08 is 52.7 where its neighbours suggest about 17:

| | Least squares | Huber, k = 1.345 |
| --- | ---: | ---: |
| Intercept | 3.66 | 2.57 |
| x | 1.63 | 1.95 |
| z | 1.36 | −0.66 |

The coefficient of z even changes sign. With R08 excluded the robust fit hardly moves (2.54; 1.95; −0.68), while least squares goes to 2.15; 1.71; 0.42.

## The model

One numeric **response**, **1 to 32** distinct numeric **predictors** and the intercept, always included. This is Huber's M estimate:

1. start from ordinary least squares;
2. the **scale** is the median of |residual| / 0.6745;
3. the **weight** is 1 when |residual| ≤ k · scale, otherwise k · scale / |residual|;
4. solve the weighted least squares and go back to step 2 until the residuals change by less than 1e-10 in relative terms.

**k** is the *Huber constant k*, a finite number greater than zero (decimal point or comma). The proposed 1.345 keeps about 95% of the efficiency of least squares when the errors really are normal. A smaller k lowers the weight of more rows; with a very large k every weight becomes 1 and the result is ordinary least squares.

The procedure is that of `rlm` in the R package MASS with its defaults (`psi.huber`, MAD scale, stop on the residuals). Trama adds one check: it stops only when the scale has settled too. The scale reported is that of the last iteration, as in MASS, and the weights in the table are computed again from the final residuals.

## Reading the weights

- **Weight 1**: the row counts as in least squares.
- **Weight below 1**: the residual exceeds k · scale. A weight of 0.1 means the row enters the fit with a tenth of the strength.
- **A low weight does not delete the row.** It still takes part in the fit and stays in the table. To remove it use *Exclude / include cell* (**Ctrl+E**) on its response, after checking the value: a low weight flags a deviation, it does not prove a measurement error.
- **The weight does not protect against every high-leverage point.** The weights look at the residuals only. A row with an extreme *predictor* value can pull the line towards itself, leave a small residual and keep weight 1. Check the predictors too, for example with a scatter plot.

## What is not reported

No p values, standard errors or intervals: those of ordinary least squares are not valid when the weights are estimated from the same residuals. The table shows the least-squares coefficients for comparison only.

## The dialog

**Enter** runs, **Esc** cancels, **F1** opens the shortcuts, **Tab** and **Shift+Tab** go through every field.

1. **Data.** *Response*, the list of *Predictors* (tick; *Up* and *Down* for the order), *Row labels*. Below the list you read how many rows are usable and how many are discarded, by reason. A text column is offered as a predictor when most of its cells read as numbers.
2. **Model.** *Huber constant k*.
3. **Prediction.** *Prediction sheet*, the predictor → column table, *Match by name*, *Prediction row labels*. The order of the columns in the sheet does not matter; two predictors cannot read the same column.
4. **Graph.** *Linked weight graph*.

An error takes you to the right page and field.

## Rows used and discarded

The response and the chosen predictors count. A row is **Excluded** when one of those cells is excluded, **Incomplete** when one is missing, has an **Invalid value** when a cell holds text or a non-finite number, and is **Used** otherwise, in this order. Text never becomes zero. Discarded rows stay in the diagnostics with the reason, for example *Missing value in z*. The row filter changes the view only: hidden rows are used, as in the other analyses.

## Results

| Table | Contents |
| --- | --- |
| **Summary** | response and predictors, rows used and discarded by reason, rank, k, scale, iterations, fit status, last change of the residuals, rows with weight below 1, smallest weight, state of the predictions |
| **Coefficients** | intercept and predictors in worksheet units, with the least-squares coefficients beside them |
| **Row diagnostics** | one row per worksheet row: source row, identity, label, status, observed, fitted, residual, weight, reason |
| **External predictions** | one row per observation of the second sheet: the prediction or the reason there is none |
| **Prediction mapping** | the column read for each predictor |
| **Notes** | method, reading of the weights, limits |

On screen, in the clipboard and in files the numbers keep **all their digits**.

The **linked graph** shows the weight of every row used against its fitted value. Orange diamonds are the rows with weight below 1; the eight lowest weights are named. The graph reads the diagnostics: its title, style and export never fit again.

## When the model is fitted again

| Change | Effect |
| --- | --- |
| a cell used, or an exclusion in the response or a predictor | one new fit |
| k, the response or the predictors | one new fit |
| only the prediction sheet, the column map or the labels | new predictions, **no fit** |
| graph, style, language | **no fit** |
| Undo / Redo, reopening in the same session | result already computed, **no fit** |

The project saves the recipe, not the tables: after restarting Trama the first opening computes once. Renaming the prediction sheet keeps the link; if you rename one of its *columns*, the dialog shows it as missing and asks you to choose again. A sheet read by an analysis cannot be deleted. When the sheet is missing (an incomplete project) the fit stays valid and the predictions are marked **Obsolete**.

## When Trama refuses

- **k** is not a finite number greater than zero.
- **Too few rows**: there must be more rows than coefficients, intercept included. The message gives how many are needed, how many there are and the first row discarded.
- **Insufficient rank**: a predictor is constant or a linear combination of the others. The message names it.
- **Zero scale without an exact fit**: at least half of the residuals are zero and others are not, so the weights are not defined. It happens with little data or a response that is almost entirely aligned.
- **No convergence** in 300 iterations: no partial result.
- **Values too large or too small** for coefficients that can be represented.

When the model passes through *every* row the fit is valid: the status is *Exact fit (zero scale)* and every weight is 1.

A row of the second sheet that cannot be predicted never stops the others. The calculation can be cancelled at any time and leaves nothing half done.

## Performance and checks

50,000 rows × 8 predictors with 50,000 predictions: about 0.3 s for the fit and the predictions, 0.15 s for the predictions alone, 25 MiB of peak memory (Linux, 4 cores, `python tests/bench_huber_regression.py`). The solution uses a QR decomposition in blocks: no explicit inverse and no rows × rows matrix.

The cases in `tests/data/huber_regression/` were computed with MASS (`oracolo.R`, `oracolo-extra.R`); Trama reproduces them within 1e-7. R is used only for the checks, never by Trama.
