# Tolerance intervals

[Guide index](index.en.md) · [Italiano](tolerance-intervals-093.it.md)

Use **Data Exploration and Summary → Tolerance intervals** to find the range that should contain a given share of **all individual values** of a population, for example "90% of the units in a lot", with a stated confidence. It answers a different question from a confidence interval:

| | Describes | With more data |
|---|---|---|
| Confidence interval of the mean | where the **average** probably lies | shrinks towards a point |
| Tolerance interval | where **individual values** probably lie | settles near the real spread of the population |

## Two percentages

* **Population coverage (%)**: the share of all values the interval should contain. Default 90.
* **Confidence level (%)**: how sure you want to be that it really contains at least that share. Default 95. In the long run, about 95% of the intervals built this way contain at least the stated coverage.

## Options

| Field | What it does |
|---|---|
| Variables | 1 to 24 numeric columns, each analysed on its own. |
| Group | Optional. One interval per group and variable, up to 48 groups. Rows with an empty group are left out and counted. |
| Distribution | **Normal** (default) or **Distribution-free**. |
| Sides | **Two-sided** (default), **Lower** (a limit with only a small share below it) or **Upper**. |
| Population coverage (%), Confidence level (%) | As above. |
| Show graph | Off by default. |

**Normal or distribution-free?** The normal interval is narrower but relies on the data being close to normal; check that first (a Q–Q plot helps). The distribution-free interval makes no assumption about the shape, but it needs many more values: with few data it cannot reach the confidence you ask for.

## Example

`docs/examples/tolerance-intervals.csv` in the Windows package (synthetic data): lot A has the values 1 to 60, lot B 81 to 92. Variable **Signal**, Group **Group**, coverage 90%, confidence 95%:

| Lot | N | Mean | SD | k | Lower | Upper |
|---|---:|---:|---:|---:|---:|---:|
| A | 60 | 30.5 | 17.464 | 1.958 | −3.692 | 64.692 |
| B | 12 | 86.5 | 3.606 | 2.655 | 76.928 | 96.072 |

With 95% confidence, at least 90% of lot B lies between 76.9 and 96.1. Lot B has fewer values, so its factor k is larger: less information, a wider margin.

With **Sides = Upper** the upper limits become 58.598 (A, k = 1.609) and 94.469 (B, k = 2.210). With **Distribution-free** and **Lower**, lot A gets the second smallest value, 2, as its limit (achieved confidence 98.62%); lot B says **Insufficient sample**: twelve values can give at most 71.76% confidence for this coverage.

## How it is computed

With *n* values, mean *x̄*, standard deviation *s*, coverage *P* and confidence *γ*:

* **Normal, two-sided** (Howe's approximation): *k* = z((1 + *P*)/2) · √[(*n* − 1)(1 + 1/*n*) / χ²(1 − *γ*; *n* − 1)], limits *x̄* ± *k*·*s*.
* **Normal, one-sided** (exact): *k* is the *γ* quantile of the noncentral t distribution with *n* − 1 degrees of freedom and noncentrality z(*P*)·√*n*, divided by √*n*. Limit *x̄* − *k*·*s* or *x̄* + *k*·*s*.
* **Distribution-free**: the limits are sorted values of the sample, chosen so that the confidence, computed from a beta distribution, reaches the one requested. Trama takes the narrowest interval that does; the real confidence is usually a little higher and is shown as **Achieved confidence (%)**. When even the smallest and largest values are not enough, the result is **Insufficient sample** and **Maximum confidence (%)** shows the best the sample can give.

## Results

* **Tolerance intervals**: one row per variable and group with N, mean, SD, the limits, the factor k (normal), the ranks and the two confidences (distribution-free) and a status. Cells that do not apply stay empty.
* **Settings**: method, formula, choices, missing values and the interpretation.

Status can be **OK**, **Insufficient sample**, **Variance not measurable** (all values equal) or **Calculation unavailable**. The sheet names and status labels stay in English in both languages.

The graph draws a horizontal segment for each two-sided interval and a triangle for a one-sided limit, one panel per variable and one row per group.

## Reading the result

* A tolerance interval needs a stable process: values from a single population, independent of each other. Mixing lots with different means gives an interval that describes neither.
* The distribution-free confidence is exact for continuous data; with many repeated values (from rounding) it is approximate, and **Settings** says so.
* Limits: 100,000 values per variable, 24 variables, 48 groups.
