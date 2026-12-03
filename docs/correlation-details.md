# Correlation in detail

[Guide index](index.en.md) · [Italiano](correlation-details.it.md)

Three analyses under **Data Exploration and Summary** measure how strongly two numeric columns move together:

| Analysis | Use it for |
|---|---|
| **Correlation** | One pair of columns: the coefficient, its p value and, with **Detailed results**, an interval. |
| **Correlate against control** | One column against up to 24 others, with an adjustment for the many p values. |
| **Compare independent correlations** | The same X–Y correlation in two separate groups: is it different? |

For a whole matrix of correlations use the correlation matrix; to remove the effect of other variables, [partial correlation](partial-correlation.md); for subjects measured several times, [repeated measures correlation](repeated-measures-correlation.md).

## Correlation

| Field | What it does |
|---|---|
| X, Y | Two different numeric columns. A row is used only when both cells have a value. |
| Method | **Pearson** (linear relation), **Spearman** (monotonic relation, on ranks) or **Kendall** (tau-b, on concordant and discordant pairs). |
| Detailed results | Off by default: the sheet then has only N, coefficient and p. On, it adds the fields below and the interval. |
| Alternative | **Two-sided** (default), **Positive** (ρ > 0) or **Negative** (ρ < 0). |
| Confidence level (%) | Default 95. The interval is always two-sided, even with a one-sided test. |
| Spearman p values | **Automatic**, **Exact** or **Approximate**. Only for Spearman. |
| Spearman exact budget | **Extended (17 pairs)** (default for new analyses) or **Standard (9 pairs)**: up to how many pairs the exact p is computed. |

**Automatic** uses the exact p when the number of pairs is within the budget and the t approximation beyond it, saying why in **Reason**. **Exact** refuses data beyond the budget instead of switching silently. More in [Exact Spearman](spearman-exact-extended.md).

### Example

Body weight (kg) and systolic pressure (mmHg) in 12 people:

| Weight | 52 | 58 | 61 | 64 | 67 | 70 | 73 | 77 | 80 | 86 | 90 | 95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Pressure | 118 | 121 | 127 | 124 | 131 | 129 | 138 | 135 | 142 | 140 | 151 | 149 |

With **Detailed results**:

| Method | Coefficient | p | 95% CI | Notes |
|---|---:|---:|---|---|
| Pearson | 0.9635 | 4.8 · 10⁻⁷ | 0.872 – 0.990 | R² = 0.928 |
| Spearman | 0.9650 | 3.5 · 10⁻⁶ (exact) | 0.841 – 0.993 | |
| Kendall | 0.8485 | 0.00012 | none | Kendall has no interval here |

The three methods agree: pressure rises steadily with weight. A correlation this strong says nothing about cause.

### How it is computed

* **Pearson**: p from the t statistic on n − 2 degrees of freedom; interval by Fisher's z (SE = 1/√(n − 3)), from 4 pairs. R² is given only for Pearson.
* **Spearman**: Pearson on the ranks, with average ranks for ties. The exact p comes from all the permutations of the Y order, ties included; the approximation is t = ρ √((n − 2) / (1 − ρ²)). The Bonett–Wright interval needs at least 11 pairs; below that the limits stay empty.
* **Kendall**: tau-b with its asymptotic p. No interval.

### Results

* **Correlation**: N, coefficient and p in the first three rows; with Detailed results also the limits, R², the p and interval methods, and the **Reason** for anything left empty.
* **Pairs**: the source row, X and Y of every complete pair.
* **Ranks**: only with Spearman.
* **Settings**: the choices used.

The scatter plot uses the original values, not the ranks, and draws no regression line.

## Correlate against control

**X** is the shared column; **Variables** lists 1 to 24 other columns. Method **Pearson** or **Spearman**, with the same Alternative, level and Spearman options as above. Also:

| Field | What it does |
|---|---|
| Missing values | **Pairwise complete**: for each variable, the rows where X and that variable both have a value. **Listwise complete**: only rows where X and every chosen variable have a value. |
| P adjustment | **None**, **Holm** or **Benjamini–Hochberg**. |
| Show intervals | Draws the intervals in the graph (on by default). |

A variable that is constant or has fewer than three complete pairs stays in the table as **Unavailable**, with the reason; the others are computed anyway. The adjustment applies to the p values only: the intervals stay pointwise, one at a time.

The table has one row per variable, in the chosen order. The graph shows each coefficient on a −1 to 1 scale, with its interval and a zero line.

## Compare independent correlations

The sheet is in long format: X, Y and **Group**. Exactly two groups are used, in the order they first appear; rows with an empty group are left out and counted. Each group needs at least four complete pairs.

Trama computes the Pearson correlation in each group, with its interval, and compares them with Fisher's z: z = artanh(r), SE = √(1/(n₁ − 3) + 1/(n₂ − 3)), Z = (z₁ − z₂) / SE. **Positive** tests ρ₁ > ρ₂, **Negative** ρ₁ < ρ₂. The difference r₁ − r₂ is descriptive; the interval of the comparison is on the z scale and is not converted back to r. When one of the coefficients is exactly ±1 the comparison cannot be made, and the sheet says so.

The two groups must be independent: different subjects in each. Trama cannot check that from the data. For two correlations measured on the same subjects, this test is not the right one.

## Reading the result

* Pearson measures a straight-line relation. A strong curved relation can give a low Pearson coefficient: look at the scatter plot before you trust the number.
* Spearman and Kendall work on order only and are less sensitive to outliers.
* A single extreme point can create or hide a correlation. Check the **Pairs** sheet and the graph.
* With many pairs even a weak correlation becomes significant. The size of the coefficient matters more than the p value.
