# ANCOVA with adjusted means

[Guide index](index.en.md) · [Italiano](ancova-090.md)

Use **Group Comparison → ANCOVA** when you compare groups on a numeric response but the groups start from different values of another quantity that affects it, the **covariate**. For example: three diets compared on final weight, in subjects who did not all have the same starting weight. ANCOVA compares the groups **at the same value of the covariate** instead of comparing the raw means.

This page covers ANCOVA with one factor and one covariate. For several factors, two covariates or interactions with covariates, use **Multifactor ANOVA** with covariates: see [Extended ANCOVA](ancova-estesa.en.md).

## Data

Three columns in the same worksheet, one row per observation:

| Field | What it does |
|---|---|
| Response | The quantity to compare. Numeric. |
| Covariate | The quantity to account for. Numeric. |
| Group | The group label. Text or numbers; `1`, `1.0` and `"1"` stay separate groups when they differ in the worksheet. |

Rows with an empty or excluded cell in any of the three fields are left out. Text or infinite values in Response or Covariate are an error, and the dialog points to the field.

You need 2 to 12 groups, at least 3 complete observations per group and, within each group, at least two different covariate values. The limit is 50,000 observations.

## Example

Final weight (kg) of 15 subjects on three diets, with starting weight as the covariate:

| Diet | Starting weight | Final weight |
|---|---:|---:|
| A | 20, 24, 28, 32, 36 | 31, 34, 38, 41, 43 |
| B | 26, 30, 34, 38, 42 | 40, 42, 47, 49, 53 |
| C | 18, 22, 27, 30, 35 | 30, 31, 36, 39, 41 |

The raw final-weight means are 37.4 (A), 46.2 (B) and 35.4 (C): B looks 8.8 kg ahead of A. But group B also started heavier (mean 34 against 28). With **Slope model = Common** and Reference X left empty (the covariate mean, 29.4667):

| Diet | Adjusted mean | SE | 95% CI |
|---|---:|---:|---|
| A | 38.527 | 0.371 | 37.711 – 39.344 |
| B | 42.715 | 0.403 | 41.828 – 43.602 |
| C | 37.757 | 0.384 | 36.913 – 38.602 |

The common slope is 0.769: each kg of starting weight is worth about 0.77 kg of final weight. At the same starting weight B is 4.19 kg above A (95% CI 2.95 to 5.43, Holm p 0.000026), less than half the raw difference. A and C do not clearly differ (0.77 kg, p 0.17). The equal-slopes test gives F = 0.768 on 2 and 9 df, p = 0.49: nothing suggests the lines have different slopes.

## Options

| Field | What it does |
|---|---|
| Slope model | **Common** (default): one slope for all groups. **By group**: each group has its own. |
| Reference X | The covariate value at which the groups are compared. Empty means the mean of all complete covariate values. A decimal comma is accepted. |
| Reference domain | **Common range** (default): the reference must fall within the covariate range that every group observed. **Allow extrapolation**: it may fall outside, and the means say so. |
| Comparisons | **All pairs** (default), **Against control** or **None**. |
| Control group | Shown only with **Against control**. |
| Adjustment | **Holm** (default), **Bonferroni** or **None**, for the p values of the comparisons. |
| Confidence level (%) | Default 95. |
| Graph | **Fitted lines** (default), **Adjusted means** or **Residuals**. |

**Common or by group?** With a common slope the difference between two groups is the same at every covariate value, and the adjusted mean sums it up well. With slopes by group the lines are not parallel: the difference changes along the covariate, and the adjusted mean holds only at the chosen Reference X. Trama always computes the equal-slopes test but does not choose the model for you: decide from the study design and the graph, not from the p value alone.

## How it is computed

With z = X − Xᵣ (the covariate centred on the reference), the model is a linear regression with one intercept per group:

| Model | Line of group j |
|---|---|
| Common | Y = aⱼ + b · z |
| By group | Y = aⱼ + bⱼ · z |

In both cases the adjusted mean of group j is aⱼ, the value of its line at Xᵣ. The fit is ordinary least squares.

**Tests** (sheet **ANCOVA tests**):

* **Equal slopes**: an F test of the common model against the by-group model, with k − 1 numerator degrees of freedom for k groups.
* **Groups at reference**: an F test that the groups have the same adjusted mean at Xᵣ, in the chosen model.

**Comparisons.** Each comparison is the difference **First − Second** between two adjusted means, with a standard error from the full covariance of the coefficients, a t interval at the chosen level and a p value. The intervals are **pointwise**: they are not adjusted for multiple comparisons. Holm or Bonferroni applies to the p values only.

**Exact fit.** When the residuals are practically zero (residual sum of squares at most 10⁻¹² times the total), Trama treats them as zero: standard errors 0, intervals, t, F and p empty, status **Exact fit**.

## Results

* **ANCOVA model**: N, groups, residual degrees of freedom, RSS, MSE, Reference X, the common covariate range, the model and a note.
* **ANCOVA tests**: F, degrees of freedom, p and status of the two tests.
* **Adjusted means**: for each group N, adjusted mean, SE, interval, slope, and **Extrapolated** when the reference lies outside the values observed in that group.
* **ANCOVA contrasts**: the comparisons, with raw and adjusted p. Absent with **Comparisons = None**.
* **ANCOVA fitted**: for each observation used, the source row, the observed value, the fitted value and the residual.

## Graphs

* **Fitted lines**: each group's points, its line over the covariate range it observed, a diamond on the adjusted mean and a dashed line at the Reference X. When a group does not reach the reference, its line continues dotted up to it.
* **Adjusted means**: the means with their intervals; a hollow marker means an extrapolated group.
* **Residuals**: residuals against fitted values, one style per group.

## Reading the result

* The model assumes independent observations, a linear relation between covariate and response within each group, and the same error variance in every group. The Residuals graph helps judge this; it is not a test.
* The covariate should be measured before the treatment, or at least not be affected by it. If the treatment also changes the covariate, adjusting for it removes part of the effect you want to measure.
* If the groups sit in different parts of the covariate range and overlap little, the adjusted means rest on lines extended beyond the data. That is why, by default, the reference must lie within the common range.
* With different slopes, always report the Reference X together with the differences: at another covariate value the differences change.
