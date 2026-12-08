# Validation of the multinomial logistic regression

A multinomial model always classifies the rows it was fitted on better than new ones. The **Validation** page of **Multinomial logistic regression** measures how the model holds up outside the estimation sample, in one of two ways: cross-validation on the same worksheet, or a second worksheet of the project scored with the fit already made.

The page is off in every existing recipe. Until it is turned on, the recipe gets none of its keys and the result sheets are exactly what they were before.

## The Validation page

| Field | Meaning |
|---|---|
| Validation mode | Off, Cross-validation or External worksheet. Not available for the intercept-only model. |
| Validation folds | 2 to 10 (5 by default), for stratified folds. |
| Validation seed | 0 to 2³² − 1. Same seed, same folds: the seed is saved with the recipe. |
| Validation fold column | *(stratified by class)*, or a column of the estimation worksheet with 2 to 10 distinct values, numbers or text. Columns of the model are not offered. |
| Validation sheet | Another data worksheet of the project. The estimation worksheet itself is not listed. |
| Validation columns | One row for the observed class and one per predictor, each with a column of the external worksheet. Columns with the same name are proposed; anything else is an explicit choice. |
| Calibration bins | 2 to 20 (10 by default). |
| Linked calibration graph | Offered for a new validation; the graph is added once. |

Errors that need no fit (a seed that is not a whole number, no worksheet chosen, a column unmapped, missing or used twice, a fold column that is also a column of the model) are reported on the page before the calculation starts, with the cursor on the field to fix. A fold column with a single value, more than ten, or an empty cell on a row of the model only shows up once the rows in use are read: the main fit stays, the validation is **Incomplete** and the note of the summary names the row or the count.

## Cross-validation

The rows the model uses are split into K folds. With stratified folds, a `PCG64` generator seeded with the seed shuffles the rows of each class (in the class order of the recipe) and deals them round-robin from fold 1 on; within each class the folds differ by one row at most. A fold column uses its own values, text included.

Every fold is fitted once, on its training rows only: the standardization of continuous predictors and the levels of categorical predictors come from those rows too. The held-out rows get the probabilities of the fit that did not see them. That makes K + 1 fits in all: the main one and one per fold.

A fold that cannot be fitted is never dropped silently. That happens when its training rows lack a class, lack a level its held-out rows need, are too few for the coefficients, or when the fit stops on separation, rank or convergence. The **Validation folds** sheet says which fold and why; the main fit and its sheets stay, the folds that worked keep their measures, the overall measures stay empty and the state reads **Incomplete**.

## External worksheet

The second worksheet is scored with the fit of the estimation worksheet, without refitting. Every row gets a status:

* **OK**: predicted and counted.
* **Missing value**, **Excluded**, **Not a number**, **New level**: a predictor cannot be used, so the row has no prediction.
* **Unknown class** or **No observed class**: the row is predicted but stays out of every measure.

Rows empty in every cell are skipped. Nothing is written back to the source worksheets.

## Measures

The measures pool every evaluable row; they are not averages over folds.

* **Accuracy**: share of rows whose predicted class is the observed one. The predicted class has the highest probability; a tie within a relative 10⁻¹² goes to the class listed first, as in the main regression.
* **Log loss**: −mean(ln p of the observed class), with ln p from the stable log-softmax of the linear scores, so a tiny probability never becomes ln 0.
* **Multiclass Brier score**: mean over rows of the sum over classes of (p − observed)². It is not divided by the number of classes, so it runs from 0 to 2.

The summary also reports how many rows were read, predicted and evaluated, and how many were left out. With no evaluable row the measures stay empty and the note says why.

## Calibration

Per class, one against the rest: equal-width bins on [0, 1], closed on the left and open on the right, the last one also holding 1. A probability within 10⁻¹⁰ of an edge (on the scale of the bin count) goes to the bin that starts there, so a value such as 2/5 does not slip into the bin below through rounding. Empty bins stay in the table with n = 0 and empty statistics.

The **calibration graph** plots, per class, the mean predicted probability against the observed fraction over the non-empty bins only, with the diagonal of perfect calibration and the row count next to each point. It reads only its own sheet: changing its style, exporting it to PNG, SVG or PDF or reopening the project fits nothing.

## Results

First the usual sheets of the multinomial regression (and the prediction of another worksheet, if any), then:

* **Validation summary**: mode, state, rows read, predicted, evaluated and outside the measures, accuracy, log loss, Brier score and note.
* **Validation folds** (cross-validation only): training and held-out rows, measures, iterations, status and reason of every fold.
* **Validation rows**: rows per status, and whether they are predicted and counted.
* **Validation predictions**: every row with its source row, fold, observed and predicted class, P(class) for every class, status, whether it counts and the reason.
* **Validation confusion**: observed rows, predicted columns. Cross-validation adds **Validation fold confusion**.
* **Validation calibration** and **Validation setup**, with the rules above written out.

Every number keeps the digits of the calculation; copy and export write them all.

## Recalculation

The main fit stays in memory until the estimation data or the model change; the fold fits stay in memory for the same data and the same split. So:

* changing the external worksheet, or switching from cross-validation to the external worksheet, fits nothing;
* changing only the bins or the graph style fits nothing;
* renaming the external worksheet updates the recipe;
* **Cancel** during the calculation leaves the project as it was, with no partial results.

A saved project keeps the recipe, not the fits: reopened, it recomputes K + 1 fits with the same seed and gets the same sheets.

## Checks

`tests/data/multinomial_validation/` holds the data of the package (44 estimation rows in three folds, 7 external rows). `risultato_motore.py` writes `risultato.json` from the result sheets and `verifica.py` compares it with `atteso.json`; the largest difference is 2.8·10⁻¹⁶. `oracolo.R` fits the same folds with `nnet::multinom`, and the probabilities agree within 2.2·10⁻⁸ (the convergence tolerance of `nnet`). The tests also cover numeric predictors, unordered text levels, ties in the predicted class, a class missing from a fold, a missing numeric predictor, and collinearity and separation inside a fold.

The example project `docs/examples/Validazione-multinomiale.alab` opens with both worksheets and two analyses, each with its linked graph: cross-validation on the Fold column and validation on the `valida` worksheet. Reopened, it makes four fits: the main one, shared by both analyses, and one for each of the three folds.

## Not included

Repeated cross-validation, bootstrap of the measures, multiclass AUC, recalibration of the model and automatic choice of predictors.
