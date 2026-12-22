# Binary elastic net logistic regression

**Analyze → Regression → Binary elastic net logistic regression…** (Italian: Analisi → Regressione → Regressione logistica binaria Elastic Net…; in the list of the analysis dialog it sits under *Regression and Curves*, right after the elastic net regression) estimates the probability of one outcome out of two from 1 to 32 numeric predictors, with a penalty that combines the lasso part (sum of absolute values, which sets coefficients exactly to zero) and the ridge part (sum of squares, which keeps the estimate finite with collinear predictors or separated outcomes). λ is either fixed by hand or chosen by cross-validation, on stratified folds dealt with a seed or read from a column of the worksheet. The model can also give the probability for the rows of a **second worksheet** of the project.

The function is available in the Classic Qt interface. The result is recalculated when the worksheet changes, it is saved in the project (`.alab`) with its recipe, the tables export to CSV and the graph to PNG, SVG and PDF. Ready-made example: `docs/examples/Logistica-Elastic-Net.alab`.

## The model

The class chosen as *Event class* is y = 1, the other y = 0. Each predictor is standardized, z = (x − mean) / scale, with the **population standard deviation** (divisor n) of the rows the model learns from. With η = b₀ + z b the coefficients minimize

    Σ [ log(1 + e^η) − y η ] + λ [ α Σ|bⱼ| + (1 − α) Σ bⱼ² / 2 ]

that is, the **sum** of the log-losses of the rows plus the penalty. The **intercept b₀ is always there and is not penalized**. P(event) = 1 / (1 + e^−η). Log-loss and probability are computed in forms that stay exact for very large or very small η.

- **Response** with exactly **two classes** (text, numbers or true/false) and **1 to 32** distinct numeric **predictors**, in the order you tick them (the order of the tables). The response cannot also be a predictor.
- **Event class**: the class whose probability is estimated; the dialog proposes the second in the order of the worksheet. Choosing the other class changes the sign of every coefficient and gives complementary probabilities.
- **Alpha** (α, default 0.5) is the share of the lasso part, **from 0 to less than 1**. With α = 0 only the ridge penalty is left and the result is that of the *Binary ridge logistic regression* with standardized predictors and the same λ. **α = 1 (pure lasso) is not offered**: with duplicated or collinear predictors its solution is not unique and two correct programs can give different coefficients. The dialog refuses it on the Alpha field and suggests a value below 1, for example 0.95.
- **Unit of λ.** λ multiplies the penalty added to the **sum** of the log-losses, not to their mean, as in Trama's binary ridge logistic regression. A program that uses the mean log-loss (glmnet, for example) has λ = Trama's λ / n, with n the training rows. The dialog says so next to the λ fields.
- The coefficients are reported **standardized** (b, the scale λ acts on) and **in the units of the worksheet**: coefficient = bⱼ / scale, intercept = b₀ − Σ centre × coefficient, so that η = intercept + Σ coefficient × predictor. The *Selection* column says which coefficients are zero.

**The fit.** Trama uses a proximal Newton method. At each iteration the log-loss is replaced by its quadratic model; the model with the penalty is minimized by **cyclic coordinate descent with soft thresholding**, followed by the exact solution on the support with the signs found. The step is accepted by a line search that halves it when needed. A fit is accepted only when

- the **largest residual of the Karush–Kuhn–Tucker conditions** of the sum objective, divided by n, is at most **1e-9**: the gradient vanishes for the intercept and for every nonzero coefficient, and for every zero coefficient the gradient of the smooth part lies within ±λα;
- the last full step changes no coefficient by more than 1e-10 × (1 + the largest coefficient).

At most 100 Newton iterations and 10,000 coordinate sweeps per iteration; when a fit does not reach the criterion the analysis stops naming λ and the fold, with no partial result. The **Convergence** table gives, for every fit, iterations, sweeps, KKT residual / n, objective and nonzero coefficients. The summary also gives the **λ with every coefficient zero** (max |zᵀ(y − ȳ)| / α over the rows used), useful to choose the λ list.

**Separation and collinearity.** With perfectly separated classes or collinear predictors the estimate stays finite because the ridge part (α < 1) is always present; with two identical predictors the weight is split in equal parts.

**Checks.** Before calculating, Trama refuses naming the field and the page of the dialog (the field stays marked until you correct it): α outside [0, 1) or equal to 1, λ not finite, zero or negative, λ lists with fewer than 2 or more than 100 values or with repeated values, folds or seed that are not whole numbers, the response also used as a predictor, an event class that is not one of the two classes, a response with one class or more than two. From the data it refuses: a predictor constant in the rows used, or constant in the training rows of a fold (naming the column and the fold), numbers so large that their squares are no longer finite, a fold whose training rows do not hold both classes. Standard errors, p-values and intervals are not reported: the formulas of ordinary logistic regression do not hold for a penalized estimate.

## How λ is chosen

*Lambda choice* (**Penalty** page) has two modes.

- **Fixed λ**: the model uses the value written in *Lambda* (for example `2` or `1e-3`; decimal comma and point are both accepted).
- **Choose λ by cross-validation** (default): every value of the *Lambda values* list (2 to 100 distinct values greater than zero, separated by semicolons; default 0.01; 0.1; 1; 10; 100; 1000) is tried **on the same folds**.

The folds (**Validation** page) are formed in one of two ways.

- **Stratified, with a seed** (default): the complete rows of the other class, then those of the event class, each in the order of the worksheet, are shuffled with a single Python `random.Random(seed)` and dealt in turn to the folds; the second list starts where the first ends. It is the rule of the binary ridge logistic regression. K from 2 to 10, default 5; default seed 20261216. Each class needs at least K complete rows. Same data and same seed give the same folds, also after saving and reopening the project.
- **From a fold column**: a column of whole numbers from 1 to K (K from 2 to 10, every number present at least once) says which fold each row goes to. The column is reserved to the validation: it cannot be the response or a predictor. A row with an empty cell there is incomplete.

In every fold **centres and scales come from the training rows only** and are applied to the held-out rows; nothing from the held-out rows enters the fit of the fold. Every complete row is predicted **once per λ**, by the fold that holds it out, and

    mean log-loss(λ) = Σ out-of-fold log-loss / N

summing the held-out rows of **all** folds (N complete rows), also when the folds have different sizes. The **smallest mean log-loss** is chosen; when two values differ by at most 1e-12 the **larger λ** (the simpler model) is chosen. The final model is fitted with the chosen λ on every complete row. *Lambda comparison* also lists the out-of-fold Brier score, for information only.

In every fold, and on the complete rows, the λ values are fitted **from the largest to the smallest**; each fit starts from the solution of the previous λ **on the same rows** (never from another fold). The result is the same minimum, certified by the KKT check, in fewer iterations.

**Note:** this cross-validation **chooses λ**. Its log-loss is measured after the choice on the same data, so it is not an external validation of the final model.

## Predictions on a second worksheet

On the **Predictions** page of the dialog you can choose another worksheet of the project (*Prediction sheet*), give for each predictor the **column** that holds it (Trama only proposes a column with the same name) and a column of *Prediction row labels*. Every non-empty row of that sheet gets a linear predictor and P(event) computed with the centres, scales and coefficients of the final model. A row with an empty cell is **incomplete**, with an excluded cell **excluded**, with text or a non-finite number it has an **invalid value**; in every case it stays in the table with its reason and no probability.

Editing **only** the prediction sheet updates the probabilities **without fitting again**; changing the style of the graph or the labels does not fit again either. The model is fitted again when the rows used, the event class, α, λ or the list, the folds or the fold column change. Renaming the prediction sheet keeps the link. When the sheet is gone, Trama does not replace it with another sheet that has the same name: the external predictions keep the status **Obsolete** and a note names the missing sheet, while the fit does not change.

## The dialog

Five pages; **Enter** runs, **Esc** cancels, **F1** opens the shortcuts, **Tab** reaches every field. The dialog fits in 1024×768.

1. **Data.** *Response*, *Event class*, the list of *Predictors* (tick, and Up/Down for the order), *Row labels* (copied into the tables by row, not part of the model). Below the list: the response, the predictors and the complete rows.
2. **Penalty.** The objective, *Alpha*, *Lambda choice*, *Lambda* (fixed λ only), *Lambda values* (cross-validation only) and the unit of λ.
3. **Validation.** *Fold assignment*, *Folds* and *Seed* (stratified) or *Fold column*.
4. **Predictions.** *Prediction sheet*, the predictor → column table, *Prediction row labels*.
5. **Graph.** *Linked graph*: adds once the graph of the out-of-fold log-loss against λ (logarithmic axis) with the chosen λ circled. Cross-validation only.

An error brings the dialog back to the right page and field, with the message at the top and a mark under the field, without starting any calculation.

## Rows used, excluded and incomplete

The response, the chosen predictors and, when used, the fold column count. A row is **excluded** when one of those cells is excluded with *Edit → Exclude*, **incomplete** when a value is missing, has an **invalid value** when a cell holds text or a non-finite number (the value is in the reason), **used** otherwise, in this order. Rows not used stay in *Predictions* with status and reason and do not enter the folds.

## Results

| Table | Content |
| --- | --- |
| **Summary** | response, event class and other class, predictors, α, scale, λ choice, λ used, values tried, fold assignment and number of folds, seed or column, cross-validated log-loss, λ with every coefficient zero, rows used / events / non-events / incomplete / with invalid values / excluded, nonzero coefficients, training log-loss and Brier score, penalized objective, status, iterations, sweeps, KKT residual / n, number of fits |
| **Coefficients** | intercept and one coefficient per predictor in the units of the worksheet, the standardized coefficient, the selection (*Selected*, *Exactly zero*, *Not penalized*), centre and scale of each predictor |
| **Coefficient path** | for every λ of the recipe, fitted on every complete row: status, nonzero coefficients, intercept and coefficients in worksheet units, objective, KKT residual / n |
| **Lambda comparison** | for every λ tried: out-of-fold mean log-loss and Brier score, nonzero coefficients of the model on every row, status (*Chosen* or *Candidate*) |
| **Folds** | for every fold: held-out rows, events, non-events, training rows, mean log-loss at the chosen λ |
| **Convergence** | one row per fit (every fold and λ, then every row): Newton iterations, coordinate sweeps, KKT residual / n, objective, nonzero coefficients, status |
| **Predictions** | one row per worksheet row: source row, label, status, fold, observed class, event (0/1), linear predictor, P(event), out-of-fold P(event) and log-loss at the chosen λ, reason |
| **Out-of-fold predictions** | the fold of every used row, the event and the out-of-fold P(event) for every λ tried |
| **External predictions** | with a prediction sheet only: one row per sheet row, with status, linear predictor, P(event) and reason |
| **Prediction mapping** | with a prediction sheet only: the column read for each predictor |
| **Notes** | model, scale, method and stopping rules, fold rule, path, choice of λ, limits |

With a fixed λ the *Coefficient path* has one row; *Lambda comparison*, *Folds* and *Out-of-fold predictions* exist with cross-validation only. On screen, on the clipboard and in the files there are **all the digits** of the results.

Categorical predictors, weights, interactions, α = 1 and standard errors are not provided.

## Checking

The acceptance package (`tests/data/enet_logit/`) holds the data, an independent oracle and the verifier. `python tests/enet_logit_adapter.py FOLDER` writes `FOLDER/motore.json` from the results of the engine; `python tests/data/enet_logit/verifica.py FOLDER/motore.json` compares it with `atteso.json` (five cases, tolerance 1e-8). The same comparison runs on the values shown by the window and on the linked graph with `python -m trama_qt.enet_logit_smoke FOLDER` (`finestra.json`). When R and the glmnet package are installed, `Rscript glmnet_riferimento.R glmnet.json` (from the package folder) runs the five cases with glmnet (`standardize = FALSE` on Trama's standardization, λ_R = λ / n) and `python confronto_glmnet.py motore.json glmnet.json` compares them at 1e-7.
