# Meta-regression (REML)

Choose **Data Exploration and Summary → Meta-regression (REML)** (Italian: *Esplorazione e sintesi dei dati → Meta-regressione (REML)*) when you have one effect estimate and its standard error for each of several studies and want to know **how the effect changes with study-level moderators**, with the leftover disagreement between studies (τ²) estimated by REML. [Meta-analysis of effect estimates](meta-analysis.md) pools the studies into one number and keeps its own methods; this analysis adds moderators to the same data.

## Data

One row per study, read like the meta-analysis.

| Field | Meaning |
|---|---|
| Study | Optional label. Duplicate labels stay separate studies. |
| Estimate, Standard error | The effect and its SE, greater than zero. A decimal comma is accepted. |
| Measure | **Difference** or **Ratio**. With a ratio, enter the ratios themselves and, as SE, the standard error of **ln(ratio)**. The model is fitted on ln(ratio). |
| Numeric moderators | Columns that enter the model as they are (one coefficient each). A text cell in one of them stops the analysis on this field with the column and the source row. |
| Categorical moderators | Columns whose cells are levels, taken literally as text (a whole number stored as `2.0` is the level `2`). Each gets one indicator for every level except the reference. |
| Reference levels | One `Column = Level` entry per line (or separated by semicolons). Without an entry the first level in alphabetical order is the reference. A reference that is not among the rows used is an error on this field. |

At least one moderator is needed. A row with a blank or excluded cell in **any** chosen column is left out of **every** term, so all terms share one sample. The **Meta-regression model** sheet gives N and the number of omitted rows, and **Meta-regression omitted rows** lists them by their position in the worksheet (counted from 1) with the columns that were blank. A collinear design, or one with no residual degrees of freedom, stops on the field of the offending moderator and publishes nothing.

## Model

`yᵢ = β₀ + β₁x₁ᵢ + … + uᵢ + eᵢ`, with `eᵢ ~ N(0, SEᵢ²)` known and `uᵢ ~ N(0, τ²)`.

* **τ²** minimises the REML criterion `Σ log(SEᵢ² + τ²) + log|X′WX| + Q(τ²)`, `W = diag(1/(SEᵢ² + τ²))`, over `τ² ≥ 0`. The score (derivative) is evaluated on a geometric grid; every sign change from negative to positive is refined with Brent's method; the lowest criterion among those optima and **τ² = 0** wins. When the minimum is on the boundary, τ² is shown as exactly 0 and *Tau² status* says **Boundary at zero**; the sheet also gives the criterion at zero, at the best positive stationary point if there is one, the score at the estimate and the iterations used. An optimum that does not converge stops the analysis.
* **Inference**. **Wald**: normal quantile and `(X′WX)⁻¹`. **Modified Knapp–Hartung**: the covariance is multiplied by `max(1, QE/(N − rank))` (never reduced) and the quantile and p are those of t with `N − rank` degrees of freedom.
* **Weighted residual SS (tau² = 0)** is `Σ (yᵢ − ŷᵢ)²/SEᵢ²` from the fit with weights `1/SEᵢ²`, and the *Residual Q p* uses it. **Weighted residual SS (REML weights)** is the same sum with weights `1/(SEᵢ² + τ²)`, the one used by Knapp–Hartung.
* The sheet also gives `−2 REML log-likelihood` (with its constant, so it can be compared with other programs fitted to the same data) at the estimate and at τ² = 0.
* Calculations go through a QR factorisation of the weighted design, after dividing the effects by a power of two and the columns by powers of two (exact operations), so very large or very small units give the same answer.

With **Ratio** the *Meta-regression coefficients* sheet is on the **ln(ratio)** scale, as its *Scale* column says; only the profile and the graph go back to ratios, with one exponential applied to the mean and its limits.

## Profile and graph

Choose a **Profile variable** among the numeric moderators. The *Meta-regression profile* sheet gives, for every value of that variable and every combination of the levels of the categorical moderators, the mean effect and its confidence interval (for the mean, not for a new study). **Profile values**: numbers separated by semicolons or blanks (a single comma inside a number is the decimal mark: `2,5`); empty means five equally spaced values from the smallest to the largest observed. The other numeric moderators stay at the numbers written in **Fixed moderator values** (`Column = value`, one per line) or, if not written, at their mean in the sample. At most 60 level combinations and 200 profile values.

The graph shows the studies (marker area proportional to the weight, coloured by level combination), the means and their intervals in the units of the effect (a log axis for ratios). It follows the profile: no profile variable, no graph. It is linked to the analysis and is redrawn when the data change.

No interaction between moderators and no correlated-effects structure are modelled.

## Limits and checks

Up to 200,000 rows and 100 terms. The package ships a synthetic worksheet and expected values computed with R (`lm.wfit` and a one-dimensional REML optimisation, with `metafor::rma.uni` as a further check when installed) for three cases: a difference, a ratio and a minimum at the boundary. Trama reproduces them to better than 1e-6 (observed: below 1e-8).
