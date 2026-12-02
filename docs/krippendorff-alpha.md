# Krippendorff's alpha

Choose **Group Comparison → Krippendorff's alpha** when two or more raters classify or measure the same subjects and **not every rater judged every subject**. Alpha uses every subject with at least two ratings and offers three metrics: nominal, ordinal and interval. When every subject has the same number of nominal ratings, [Fleiss' kappa](fleiss-kappa.md) also applies; for two raters there is [Cohen's kappa](cohen-kappa.md).

The worksheet is only read: the analysis never changes a cell.

## An example

`esempio-iniziale.alab` (source `tests/data/krippendorff_alpha/`; in the portable build `docs/examples/alfa-krippendorff.alab` already holds the three analyses) has four raters V1–V4 and eight subjects with levels 1, 2 and 4. The uneven spacing is deliberate: the three metrics give different values.

| Subject | V1 | V2 | V3 | V4 | Ratings |
|---|---|---|---|---|---|
| S1 | 1 | 1 | 1 | 2 | 4 |
| S2 | 1 | | 2 | | 2 (partial) |
| S3 | 4 | 4 | | 2 | 3 (partial) |
| S4 | 2 | 4 | 2 | 2 | 4 |
| S5 | | 2 | | 2 | 2 (partial) |
| S6 | 4 | | | | 1: omitted |
| S7 | | | | | 0: omitted |
| S8 | 1 | 4 | 4 | 4 | 4 |

Six subjects and n = 19 pairable ratings remain:

| Metric | Observed disagreement Do | Expected disagreement De | α |
|---|---|---|---|
| Nominal | 0.5263157894736842 | 0.6900584795321637 | 0.23728813559322035 |
| Ordinal | 38.39473684210526 | 55.611111111111114 | 0.30958515169041484 |
| Interval | 2 | 2.935672514619883 | 0.3187250996015936 |

`irr::kripp.alpha` (R) and the Python package `krippendorff` give the same values (differences below 10⁻¹⁵).

## Data

One row per subject (unit), one column per rater. On the **Ratings** page:

| Field | Meaning |
|---|---|
| Subject (optional) | A column with a descriptive identifier, used in the result sheets. The dialog proposes a leading text column of distinct values. |
| Rater columns | Two or more columns, in list order (Up, Down). The order of the raters does not change α. |
| Metric | **Nominal**, **Ordinal** or **Interval**. |
| Category order | Ordinal metric only: the complete list of categories, see below. |

* **Missing ratings.** Blank, excluded and space-only cells are missing ratings, **never the category 0**: a 0 typed in the worksheet is a category like any other.
* **Subjects used.** Every row with at least two ratings counts, also when other ratings are missing. Rows with zero or one rating are **left out before the marginal frequencies are counted** and listed with their reason (*No ratings*, *One rating only*). A category found only in an omitted row does not enter the calculation.
* **Categories.** Text is kept as written, spaces and symbols included (`A` and `A ` differ). Whole numbers stay exact however large (`100000000000000000001`), other numbers take their shortest exact form, logical values read True and False. Text and numbers are different categories; the text `7` together with the number `7` is refused.
* **Interval** needs every category to be a finite number: a text or logical category stops the analysis on the Metric field.
* An **information banner** (never an error) points out two ticked columns with the same value in every row. Replicated columns are still accepted.

Project exclusions reach the analysis as blank cells. **View → Filter rows…** only changes the rows shown: as for the other analyses, the calculation uses the whole worksheet and its exclusions.

### Category order (ordinal)

With the ordinal metric the dialog lists **every category** of the subjects with two or more ratings, in automatic order (numbers ascending, then False and True, then text ignoring case). **Up**, **Down**, **Alt+Up** and **Alt+Down** move the selected category, **Reverse** turns the list around and **Automatic** goes back to the automatic order. An order set by hand is saved with the analysis; when the data change, new categories appear at the end with a note and those no longer present stay listed without effect. With the nominal and interval metrics the field is hidden and keeps its order.

The order changes **only** the ordinal metric, and reversing the whole order leaves the ordinal α unchanged.

## Calculation

For a subject u with mᵤ ratings, every ordered pair of two different ratings (c, k) adds 1/(mᵤ − 1) to the coincidence o(c,k). The row totals n(c) are the pairable ratings of category c and n = Σ n(c).

```text
e(c,k) = n(c) · (n(k) − [c = k]) / (n − 1)
Do = Σ o(c,k) δ²(c,k) / n
De = Σ e(c,k) δ²(c,k) / n
α  = 1 − Do / De
```

| Metric | δ²(c,k) |
|---|---|
| Nominal | 1 if c ≠ k, else 0 |
| Ordinal | (Σ n(g) for g from c to k − (n(c) + n(k)) / 2)², in the category order (Krippendorff) |
| Interval | (c − k)² |

All sums are exact fractions and every reported value is rounded once. When every pairable rating has the same value De = 0 and α is **not estimable**: the Status says so and the coincidences stay visible. A negative α (more disagreement than expected) keeps its sign. Without any subject with two or more ratings the analysis stops with a message.

### Bootstrap interval

On the **Interval and graph** page choose **Bootstrap percentile**. Level (default 95%), Resamples (199 to 20,000, default 1,999) and Seed (0 to 2⁶⁴ − 1) appear only with the bootstrap; while hidden they are neither checked nor rewritten.

Each resample draws **whole subjects** with replacement. Subjects with the same counts per category are interchangeable, so a resample is one multinomial draw over the distinct count vectors: no subject × resample matrix is built. Each resample recomputes the marginal frequencies, the expected disagreement and, for the ordinal metric, the distances. A resample with a single value has no α and is counted apart. The interval is a two-sided percentile interval with linear interpolation between order statistics (`numpy.quantile(..., method="linear")`) and needs at least two valid resamples. The same seed gives the same interval; a calculation with the bootstrap has a **Cancel** button and never publishes a partial result.

This is a bootstrap of subjects, not Krippendorff's bootstrap of pairable values: intervals may differ from other programs.

## Results

1. **Krippendorff's alpha**: Metric, Subjects, Pairable ratings, Rows without ratings, Rows with one rating, Categories, Observed disagreement, Expected disagreement, Alpha, CI lower, CI upper, Valid resamples, Non-estimable resamples, Status.
2. **Coincidences**: the matrix o(c,k) with the totals n(c); the grand total is n.
3. **Expected coincidences**: the matrix e(c,k).
4. **Distances**: δ²(c,k) of the chosen metric.
5. **Subjects**: source row, subject, number of ratings and counts per category of every subject used.
6. **Omitted rows** (only when there are some): source row, subject, reason and number of ratings.
7. **Settings**: columns, metric, order, categories, formulas and bootstrap parameters.

The grid shows every stored digit and **Copy** writes them as stored. The categories of the matrices follow the order of the metric (for the ordinal metric, the chosen order).

The graph is the **map of the observed coincidences**: rows and columns are the categories in the order of the sheet, the diagonal of agreement is outlined and every cell writes its coincidence (whole numbers exactly, others with four significant digits). The graph follows the data and is recalculated with the worksheet. Title, style and **Show graph** never repeat the bootstrap.

## Limits

Not included: the ratio and circular metrics, Krippendorff's bootstrap of pairable values and p values against a minimum alpha. Up to 200 raters, 100 categories and 200,000 pairable subjects.

On a 2.1 GHz Xeon (4 logical CPUs) 50,000 subjects × 8 raters with 20% missing ratings and 5 categories take about 0.25 s without an interval and 0.6 s with 1,999 resamples, for each metric, with a traced memory peak below 17 MB (`tests/bench_krippendorff_alpha.py`).

Reference: K. Krippendorff, *Computing Krippendorff's Alpha-Reliability* (2011).
