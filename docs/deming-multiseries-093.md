# Deming regression

[Guide index](index.en.md) · [Italiano](deming-multiseries-093.it.md)

Use **Regression and Curves → Deming regression** when both X and Y are measured with error, typically when comparing two measurement methods on the same samples. Ordinary regression assumes X has no error; when it does, the ordinary slope is pulled towards zero. Deming regression accounts for the error on both axes.

To compare two methods without assumptions on the error distribution see [Passing–Bablok regression](passing-bablok.md); to compare the slopes of two Deming fits on the same samples, [Paired Deming comparison](deming-paired.md).

## Data and options

The dialog has three pages, **Variables**, **Uncertainty** and **Output**.

| Field | What it does |
|---|---|
| X, Y | The two numeric columns. Only rows with both values are used. |
| Y series | Optional, up to 12 columns: several Y fitted separately against the same X. Empty means the single Y. |
| Uncertainty input | **Variance ratio** (default) or **Known SDs**. |
| Y / X error variance | With Variance ratio: the ratio λ between the measurement-error variances of Y and X. 1 means the two methods are equally precise. |
| X error SD, Y error SD | With Known SDs: the measurement-error standard deviations of each method, in its own units (from repeatability studies, not from the spread of the data). Trama uses λ = (SD_Y / SD_X)². |
| Parameter intervals | **None** (default) or **Jackknife (t)**. |
| Confidence level (%) | Default 95. |
| Identity line | Draws the line y = x, useful when comparing methods on the same scale. |
| Show projections | Joins each point to the spot on the line where the Deming model places it. |

With several Y series the same uncertainty applies to all of them, so it makes sense only when the series have similar units and precision.

## Example

Ten samples measured with methods A (X) and B (Y):

| A | 52 | 68 | 75 | 91 | 104 | 118 | 133 | 147 | 160 | 182 |
|---|---|---|---|---|---|---|---|---|---|---|
| B | 55 | 70 | 80 | 95 | 110 | 121 | 140 | 155 | 166 | 191 |

With **Variance ratio** 1 and **Jackknife (t)**:

| | Estimate | SE | 95% CI |
|---|---:|---:|---|
| Slope | 1.0449 | 0.0095 | 1.0235 to 1.0663 |
| Intercept | 0.221 | 1.127 | −2.329 to 2.771 |

The interval of the slope does not include 1, so B reads about 4.5% higher than A across the range (a proportional difference); the interval of the intercept includes 0, so there is no evidence of a constant offset. With **Known SDs** 2 (A) and 3 (B), λ = 2.25 and the slope becomes 1.0448: here the result hardly depends on λ, because the data lie close to a line.

## How it is computed

Deming regression finds the line that minimises λ·(x − x\*)² + (y − y\*)², where (x\*, y\*) is the point on the line attributed to each observation. With λ = 1 these are the perpendicular distances (orthogonal regression). The result depends on the SDs only through λ.

The **Jackknife (t)** intervals refit the line leaving out one pair at a time and use the spread of those fits with a t distribution on n − 1 degrees of freedom. They need at least four pairs.

With **Show projections** each point is joined to

x\* = x + b·r / (λ + b²),  y\* = a + b·x\*,  with r = y − a − b·x.

## Results

Sheet names stay in English in both languages.

* **Deming regression**: N, slope, intercept, the λ used (and the SDs, with Known SDs), and with the jackknife the SE and interval of slope and intercept. With several series, one row per series; **Interval status** explains a missing interval.
* **Data**: the values used.
* **Pairs**: each pair with its source row, fitted Y, vertical residual and, with projections, the projected point.

The graph shows the points, the fitted line and optionally the identity line and the projections; with several series each has its own colour, marker and line.

## Reading the result

* To compare two methods, look at both intervals: slope ≠ 1 means a proportional difference, intercept ≠ 0 a constant one.
* A good fit does not mean the methods agree well enough for practice. For the size of the differences between them, use a Bland–Altman analysis.
* λ matters most when the data are scattered. If you do not know the precision of each method, λ = 1 is the usual starting point, but say so in the report.

## Reference

Linnet K. Evaluation of regression procedures for methods comparison studies. *Clin Chem* 1993;39:424–432. [doi:10.1093/clinchem/39.3.424](https://doi.org/10.1093/clinchem/39.3.424)
