# Quantile regression

**Analyze → Quantile regression…** (Italian: Analizza → Regressione quantile…; in the list of the analysis dialog it sits under *Regression and Curves*, after multiple regression and negative binomial regression) estimates how a **quantile** of the response, such as the median or the 90th percentile, changes with the predictors. Use it when a part of the distribution matters more than the mean, or when the spread changes with the predictors or there are outliers.

It is available in the Classic Qt interface. The result is recalculated when the sheet changes, is saved in the project (`.alab`) with its recipe, tables export to CSV and the graph to PNG, SVG and PDF. Ready-made example: `docs/examples/Regressione-quantile.alab`.

## The model

For each quantile τ (0 < τ < 1) the coefficients minimize, separately, the Koenker–Bassett check loss

    L_τ(b) = Σ ρ_τ(y_i − x_i'b),   ρ_τ(u) = τ·u for u ≥ 0,  (τ − 1)·u for u < 0

This is a linear programme: Trama solves its dual with HiGHS (dual simplex below 5,000 rows, interior point with crossover from 5,000 rows), never building an *n*×*n* matrix. Coefficients are in the units of the worksheet. τ = 0.5 is median (least absolute deviations) regression.

- Numeric **response**.
- Up to **8 predictors**, numeric or categorical, and up to **24 coefficients** including the intercept. Text predictors, and numbers marked *categorical*, enter with a **reference level** that is chosen and saved in the recipe, plus one term per other level (`Dose $ [B]`).
- **Intercept only**: quantiles of the response alone.
- **1 to 5 distinct quantiles** in one recipe, always shown in ascending order. Each quantile is fitted separately.

**Non-unique minimum.** With few rows, or tied values, several coefficient vectors can reach the same minimum loss (the median of 1, 2, 5, 9 is any value between 2 and 5). Trama always keeps a deterministic vertex of the solution and says so: *Solution* = *Not unique* and a note. The loss is the minimum either way.

**Crossing quantiles.** The lines of different quantiles are fitted separately and can cross inside the data (quantile 0.25 above 0.75 on some rows). Trama does not adjust them: it marks those rows in the *Crossing* column and counts them in the notes.

## Bootstrap intervals (optional)

*Intervals* page, off by default. They are **percentile** intervals: rows (response and predictors together) are resampled with a generator whose **seed** is saved in the recipe, so the same project always gives the same intervals.

- *Bootstrap replicates*: 99 to 9,999 (199 to 1,999 suggested; default 999).
- One resample serves every quantile of a replicate.
- A replicate in which a level of a categorical predictor is missing, or the design loses rank, is discarded as a whole; the *Bootstrap* table counts discarded replicates by reason.
- Limits are empirical quantiles (linear interpolation) of the valid replicates, computed only when at least **80%** of replicates are valid; otherwise they stay empty and the note says why.
- No standard errors or p values from least-squares formulas.

## The dialog

Five pages; **Enter** runs, **Esc** cancels, **F1** opens the shortcuts, **Tab** walks through every table and box. The dialog fits 1024×768.

1. **Data.** *Response*, the *Predictors* table (tick and *Categorical*; text columns are always categorical), *Row labels*.
2. **Model.** *Quantiles*: values separated by semicolons (`0.25; 0.5; 0.75`; in Italian with the decimal comma). Buttons 0.1 · 0.25 · 0.5 · 0.75 · 0.9 add or remove a common value. Then *Reference levels* and *Intercept only*.
3. **Intervals.** *Bootstrap intervals*, *Bootstrap replicates*, *Random seed*, *Confidence level (%)*.
4. **Prediction.** The sheet to apply the model to and, for each predictor, the column to read it from; *Prediction row labels*.
5. **Graph.** *Show graph*, the continuous predictor on the X axis, fixed values for the others (empty = mean or reference level) and the *Band between quantiles* (from the lowest to the highest quantile).

An error brings the dialog back to the right page and field. Repeated quantiles, values outside (0, 1) or more than five are refused before any calculation; a constant term, or one that is a combination of the previous terms, is refused with its name (**rank deficient**).

## Rows used, excluded and incomplete

Only the response and the chosen predictors count. A row is **excluded** when one of those cells is excluded with *Edit → Exclude*, **incomplete** when a value is missing, **used** otherwise. More used rows than coefficients are needed. A row with complete predictors but no response still gets its fitted quantiles (status *Predicted only*).

## Results

| Table | Content |
| --- | --- |
| **Coefficients** | quantile, term, estimate, [CI lower and upper with the bootstrap], solution (unique / not unique) |
| **Fit summary** | per quantile: loss, intercept-only loss, Koenker–Machado pseudo R1, rows used / excluded / incomplete, parameters, zero residuals, solution, status, HiGHS method |
| **Fitted quantiles** | one row per worksheet row: source row, label, status, observed, one value per quantile `Q(0.25)`…, crossing, reason |
| **Predictors** | type, reference level, levels and terms |
| **Bootstrap** | replicates requested and valid, discarded by reason, minimum valid, seed, level |
| **Prediction mapping**, **Predictions on sheet** | with a prediction sheet, see below |
| **Graph profile**, **Graph curve data** | with the graph |
| **Notes** | non-unique solutions, crossings, bootstrap |

Every digit of the results is on screen and in the files.

## Applying the model to another sheet

**Predictions on sheet** has one row per row of the chosen sheet, in sheet order, with a status: *OK*, *Unseen level* (a level not in the estimation data), *Missing value* or *Invalid value*, and the reason.

| Change | Effect |
| --- | --- |
| a cell of the **prediction** sheet | only the predictions are redone: **no new fit, no new bootstrap** |
| a cell, an exclusion or a row of the **estimation** sheet | each quantile is fitted again **once** |
| Undo / Redo | the earlier results come back without refitting |
| graph (title, band, style, export) | no new fit |

The calculation can be **cancelled** between quantiles and between replicates: the last complete result stays, never a partial one.

## Comparison with R

On the delivered cases estimates and losses match `quantreg::rq` (method `br`) and the Python oracle. On 5 synthetic sets up to 20,000 rows (with ties), wherever the solution is unique the estimates match `rq` within about 5e-15 relative and the losses within 3e-16; where `rq` warns "Solution may be nonunique" Trama marks *Not unique* on the same cases (the estimates can be another vertex with the same loss). The script is in `tests/data/quantile_regression/confronto_R/`; Trama does not depend on R.

## Performance

Linux container, Python 3.13: 50,000 rows, 6 predictors (8 coefficients), 3 quantiles in about 2.9 s with a Python/NumPy memory peak of about 26 MiB; the same recipe a second time about 0.1 s. Bootstrap on 2,000 rows, 199 replicates, 3 quantiles: about 12 s. Cancelling stops the calculation at the end of the current fit or replicate: under 1 s on the 50,000 rows, a few hundredths of a second in the bootstrap. The bootstrap is limited to 20 million rows × replicates × quantiles. The script is `tests/bench_quantile.py`.
