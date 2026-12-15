# Binary ridge logistic regression

**Analyze → Binary ridge logistic regression…** (Italian: Analizza → Regressione logistica binaria ridge…; in the list of the analysis dialog it is under *Regression and Curves*, right after ridge regression) estimates the probability of one of two outcomes from one or more numeric predictors, also when the predictors are **collinear** or the outcomes are **separated**, where ordinary logistic regression does not converge or gives infinite coefficients. A penalty λ on the sum of squared coefficients keeps the estimate finite; λ is fixed by hand or chosen by cross-validation. The model can also give the probability for the rows of a **second worksheet** of the project.

The feature is available in the Classic Qt interface. The result is recalculated when the worksheet changes and is saved in the project (`.alab`) with its recipe; tables export to CSV and the graph to PNG, SVG and PDF. Ready-made example: `docs/examples/Logistica-ridge.alab`.

## The model

The outcome chosen as *Event class* is y = 1, the other y = 0. With the predictors on the chosen scale, z = (x − mean) / scale, and the linear predictor η = β₀ + z β, the coefficients minimize

    Σ [ log(1 + e^η) − y η ] + λ/2 Σ βⱼ²

that is the sum of the log-losses of the rows plus the penalty. The **intercept β₀ is always there and is not penalized**. P(event) = 1 / (1 + e^−η).

- A **response** with exactly **two classes** (text, numbers or true/false) and **1 to 32** distinct numeric **predictors**, in the order you tick them (the order of the tables). The response cannot also be a predictor.
- **Event class**: the class whose probability is estimated; the dialog proposes the second one in worksheet order. Choosing the other class changes the sign of every coefficient and gives complementary probabilities (with a fixed λ; with cross-validation the folds change too, see below).
- **Standardize predictors** (ticked in new recipes): each predictor is centred and divided by its **population standard deviation** (divisor n) computed on the rows the model learns from, so λ weighs predictors measured on different scales alike. Without standardization the predictors are only centred and λ penalizes the coefficients in worksheet units.
- The coefficients are always also given **in worksheet units**: **coefficient = βⱼ / scale**, **intercept = β₀ − Σ mean × coefficient**, so η = intercept + Σ coefficient × predictor.

**The fit.** Trama uses Newton's method on the objective, which is strictly convex for λ > 0: each step solves the system with the Cholesky factorization of the Hessian and is accepted only if the objective goes down (halved when needed). The fit has **converged** when a full step changes every coefficient by less than 1e-10 × (1 + |largest coefficient|); the summary gives the iterations, the objective and the largest gradient component at the solution. If it does not converge within 200 iterations, Trama refuses and names λ (and the fold). The log-loss of each row is computed as log(1 + e^−η) for an event and log(1 + e^η) otherwise, finite for any finite η.

**Separation and collinearity.** With perfectly separated classes or collinear predictors the estimate stays finite thanks to λ; with two proportional predictors the penalty shares the weight in proportion (if Signal = 2 × Dose, the coefficient of Signal is twice that of Dose).

**Checks.** Before calculating, Trama refuses and names the field and the page of the dialog: a λ that is not finite, zero or negative, lists with repeated values or out of bounds, folds or seed that are not whole numbers, the response also used as a predictor, an event class that is not one of the two classes, a response with one class or more than two. From the data it refuses: a predictor that is constant in the rows used (naming the field and the column), numbers so large that their squares are no longer finite, more folds than the rarer class has rows. Standard errors, p-values and intervals are not given: the formulas of ordinary logistic regression do not hold for a penalized estimate.

## How λ is chosen

*Lambda choice* has two modes.

- **Fixed λ**: the model uses the value in *Lambda* (for example `2` or `1e-3`; a decimal comma or point is accepted).
- **Choose λ by cross-validation** (default): every value of *Lambda values* (2 to 32 distinct values greater than zero, separated by semicolons; default 0.01; 0.1; 1; 10; 100; 1000) is tried **on the same stratified folds**.

The folds are formed separately for the two classes: the rows with y = 0, in worksheet order, are permuted with Python's `random.Random(seed).shuffle`, then, with the same generator, the rows with y = 1. Rows are dealt in turn: the row in position *i* of the non-events goes to fold (*i* mod K) + 1, and the events continue the count where the non-events ended (the row in position *j* of the events goes to fold ((number of non-events + *j*) mod K) + 1). K is the number of folds, 2 to 10, default 5; default seed 20261215. Every fold so has both classes, and **the same data and seed always give the same folds**, also after saving and reopening the project. Since dealing starts from the non-events, changing the event class changes the folds.

In each fold, centres and scales come from the **training rows only** and are applied to the held-out rows. Then

    mean log-loss(λ) = Σ out-of-fold log-loss / N

over the held-out rows of **all** folds (N complete rows). The **smallest mean log-loss** wins; values within 1e-12 relative of the minimum count as equal and the **smallest λ** wins. The final model is fitted with the chosen λ on all complete rows. *Lambda comparison* also lists the out-of-fold Brier score, for information only.

**Note:** this cross-validation **chooses λ**. Its log-loss is measured after making the choice on the same data, so it is not an external validation of the final model.

In each fold the λ values are fitted from the largest to the smallest and each solution starts the next: the result is the same minimum (every fit must converge), in fewer iterations. If a predictor is constant in the training rows of a fold (it happens when it varies only in the held-out rows), its coefficient is zero in that fold; the summary names it under *Constant in a training block*, for example `Extra (fold 2)`.

## Predictions on a second worksheet

On the **Predictions** page of the dialog you can choose another worksheet of the project (*Prediction sheet*), give for each predictor the **column** that holds it (Trama proposes only a column with the same name) and a *Prediction row labels* column. Every non-empty row of that worksheet gets the linear predictor and P(event) computed with the centres, scales and coefficients of the final model. A row with an empty cell is **incomplete**, with an excluded cell **excluded**, with text or a number that is not finite it has an **invalid value**; in each case it stays in the table with its reason and no probability.

Editing **only** the prediction sheet updates the probabilities **without fitting again**. Renaming the prediction sheet keeps the link.

## The dialog

Three pages; **Enter** runs, **Esc** cancels, **F1** opens the keyboard shortcuts, **Tab** reaches every control. The dialog fits in 1024×768.

1. **Data.** *Response*, *Event class*, the list of *Predictors* (tick, and Up/Down for the order), *Row labels* (copied into the row tables, not part of the model). Below the list: the response, the predictors and the complete rows.
2. **Model.** *Standardize predictors*, *Lambda choice*, *Lambda* (fixed λ only), *Lambda values*, *Folds*, *Seed* and *Linked graph* (cross-validation only).
3. **Predictions.** *Prediction sheet*, the predictor → column table, *Prediction row labels*.

An error brings the dialog back to the right page and field without starting any calculation.

## Rows used, excluded and incomplete

The response and the chosen predictors count. A row is **excluded** if one of those cells is excluded with *Edit → Exclude*, **incomplete** if a value is missing, has an **invalid value** if a cell holds text or a number that is not finite (the value is in the reason), **used** otherwise, in this order. Rows not used stay in *Predictions* with their status and reason and do not enter the folds: excluding a row deals the folds again over the remaining rows.

## Results

| Table | Contents |
| --- | --- |
| **Summary** | response, event class and other class, predictors, standardization and scale, λ choice, λ used, values tried, folds, seed, cross-validated log-loss, predictors constant in a fold, rows used / events / non-events / incomplete / with invalid values / excluded, training log-loss and Brier score, penalized objective, fit status, iterations, largest gradient component, number of Newton fits |
| **Coefficients** | intercept and one coefficient per predictor in worksheet units, the penalized coefficient (on the scale λ acts on), centre and scale of each predictor |
| **Predictions** | one row per worksheet row: source row, label, status, fold, observed class, event (0/1), linear predictor, P(event), out-of-fold P(event) of the chosen λ, reason |
| **Lambda comparison** | for each λ tried: out-of-fold mean log-loss and Brier score, status (*Chosen* or *Candidate*) |
| **Cross-validation folds** | the fold of each row used, the event and the out-of-fold P(event) for every λ tried |
| **External predictions** | with a prediction sheet only: one row per row of that sheet, with status, linear predictor, P(event) and reason |
| **Prediction mapping** | with a prediction sheet only: the column read for each predictor |
| **Notes** | model, scale, Newton's method, fold rule, choice rule, limits |

*Lambda comparison* and *Cross-validation folds* are there only with cross-validation. On screen, on the clipboard and in files the results show **every digit**.

Categorical predictors, weights, interactions and standard errors are not offered.

## Linked graph

With *Linked graph* ticked (cross-validation only, once, when the analysis is created) Trama adds the **log-loss–λ** graph: the out-of-fold mean log-loss of each λ tried on a logarithmic X axis, the chosen λ ringed and its values in the legend with every digit. The graph reads the *Lambda comparison* sheet: changing its title or style, or exporting it, **never fits again**.

## When it recalculates

| Change | Effect |
| --- | --- |
| a cell or an exclusion in the response or a predictor | the model is fitted again **once** |
| the recipe (event class, λ, list, folds, seed, scale, predictors) | the model is fitted again **once** |
| only the prediction sheet, the column mapping or its labels | only the predictions are recomputed, **no fit** |
| Undo / Redo | the earlier results come back without repeating fits already done |
| graph (title, style, export) | no new fit |

The calculation can be **cancelled**: it stops between two Newton iterations, does not write the recipe and leaves no partial result. An error leaves the earlier results in place.

## Performance

50,000 rows × 8 standardized predictors (two nearly collinear pairs), 10 values of λ on 5 folds and a prediction sheet of 50,000 rows: about 1.15 s with an empty cache, 51 Newton fits and a 50 MiB peak on a 4-core x86-64 processor (`python tests/bench_ridge_logit.py`); without starting from the solution of the previous λ the same calculation takes about 1.41 s. Editing the prediction sheet recomputes the 50,000 probabilities in about 0.19 s without any fit (0.05 s for the predictions alone). Cancel answers in less than 90 ms.

## Comparison with other software

The three cases in `tests/data/ridge_logit/` (fixed λ, separated and collinear data, cross-validation with an external sheet) agree with the oracle of the package (`oracolo.py`, `atteso.json`) within 1e-8, with identical folds, order and statuses; `verifica.py` checks this on the tables the window shows. On the same predictor scale, the penalized coefficients agree with scikit-learn `LogisticRegression` with C = 1/λ (Newton–Cholesky solver, unpenalized intercept) within 8e-14 relative, and the probabilities within 1e-10. The largest gradient component at the solution is of the order of 1e-14. Trama does not depend on scikit-learn.
