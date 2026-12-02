# Fleiss' kappa

Choose **Group Comparison → Fleiss' kappa** (Italian: *Confronto tra gruppi → Concordanza tra più valutatori (kappa di Fleiss)*) when each subject gets **three or more nominal ratings** and you want to know how much they agree beyond chance. The raters need not be the same people for every subject, but every subject must have the same number of ratings. For two raters, with linear or quadratic weights, use [Cohen's kappa](cohen-kappa.md); for quantitative measurements use the [intraclass correlation](icc.md).

The worksheet is only read: nothing in it changes.

## A worked example

`esempio-iniziale.alab` (in the portable bundle as `docs/examples/kappa-fleiss.alab`, source `tests/data/fleiss_kappa/`) has two worksheets with the same data; `docs/examples/Fleiss-per-categoria.alab` also includes saved recipes with per-category detail, bootstrap intervals and the per-category dot plot.

In **dati**, four raters V1–V4 put seven subjects into *A*, *B* or *C $*. S07 has no V2 rating, so it is discarded and six subjects with m = 4 ratings remain. **conteggi** has, for the same six subjects, how many raters chose each category:

| Subject | A | B | C $ | Pᵢ |
|---|---|---|---|---|
| S01 | 4 | 0 | 0 | 1 |
| S02 | 2 | 2 | 0 | 1/3 |
| S03 | 0 | 3 | 1 | 1/2 |
| S04 | 0 | 0 | 4 | 1 |
| S05 | 0 | 2 | 2 | 1/3 |
| S06 | 1 | 1 | 2 | 1/6 |

The observed agreement is P̄o = 5/9 ≈ 0.5556. The 24 ratings fall 7/24, 8/24 and 9/24 into the three categories, so the expected agreement is P̄e = 97/288 ≈ 0.3368 and **κ = 63/191 ≈ 0.3298**. With per-category kappa enabled, the three categories give κ = 9/17 ≈ 0.5294 (*A*), κ = 1/8 = 0.125 (*B*) and κ = 47/135 ≈ 0.3481 (*C $*). Both formats give the same values to the last digit.

## Data

The dialog has two pages. On **Ratings** choose the format:

| Field | Meaning |
|---|---|
| Input format | **One column per rater** or **Counts per category**. The dialog proposes the one that fits the worksheet. |
| Subject (optional) | A column that labels the subjects in the result sheets and the graph. It cannot also be a rating or count column. The dialog proposes a leading text column with distinct values. |
| Rater columns | With **One column per rater**: three or more columns, each cell the category given by one rater. |
| Category count columns | With **Counts per category**: two or more columns, one per category, each cell the number of raters who chose it. The column name is the category label and the order of the list (Up, Down, Alt+Up, Alt+Down) is the order of presentation. |

The list of the other format stays hidden with its ticks: the recipe saves both lists, so a reopened analysis comes back exactly as it was.

An **information banner** (never an error) points out two ticked columns with the same value in every row, for example one column added twice under two names, and rater columns that hold only whole numbers with one row total, which are probably counts.

### One column per rater

* Categories follow the rules of Cohen's kappa. Text is kept as written, spaces and symbols included (`C $`, `_x_{1}`). A whole number is written without decimals (`1`, also for `1.0`), other numbers in their shortest exact form (`2.5`), and logical values as `True` and `False`.
* Text and numbers are different categories: the text `01` and the number `1` stay apart. Two categories of different types with the same label, such as the text `1` and the number `1`, are refused instead of merged.
* **Only complete subjects** are used. A blank, excluded or space-only rating discards the subject, which is listed in the discarded subjects with its worksheet row and the missing columns.
* Automatic category order: numbers ascending, then False and True, then text ignoring case.

### Counts per category

* Every count must be a **whole number from 0 up**; 4.0 is 4. A fraction (1.5), a negative, an infinite, a text or a logical value stops the analysis on the count field, with its row and column. Nothing is rounded.
* A **blank or excluded count is never zero**: the subject is discarded and listed with the reason.
* Every subject used must have the **same total m ≥ 3**. A different total is refused and the message names both rows.

Project exclusions reach the analysis as blank cells and follow the rule of the format. The filters of **View → Filter rows…** only change which rows are shown: as in every other analysis, the calculation uses the whole worksheet and its exclusions.

## How it is computed

With N subjects, m ratings per subject and nᵢⱼ the ratings of subject i in category j:

```text
Pᵢ = Σⱼ nᵢⱼ(nᵢⱼ − 1) / (m(m − 1))
P̄o = mean of Pᵢ
pⱼ = Σᵢ nᵢⱼ / (N·m)
P̄e = Σⱼ pⱼ²
κ  = (P̄o − P̄e) / (1 − P̄e)
```

Pᵢ is the share of agreeing pairs of ratings for subject i. The expected agreement uses the **common marginal proportions** pⱼ of all ratings, as in Fleiss (1971), not one marginal distribution per rater. All sums are exact integers and every value is rounded once. Kappa agrees with `statsmodels.stats.inter_rater.fleiss_kappa(..., method="fleiss")`.

* Kappa can be **negative**, when ratings agree less than chance.
* When every rating falls in one category, P̄e = 1 and kappa is **not estimable**: the Status says so and both agreements are still reported.
* Labels, the order of the categories and the order of the raters change neither κ nor the interval.

### Per-category kappa

On **Interval and graph**, **Per-category kappa** starts off so previously saved recipes keep their original output. When enabled, for each category j:

```text
pⱼ = Σᵢ nᵢⱼ / (N·m)
qⱼ = Σᵢ nᵢⱼ(nᵢⱼ − 1) / [N·m(m − 1)]
κⱼ = (qⱼ − pⱼ²) / [pⱼ(1 − pⱼ)]
```

* The mean of κⱼ weighted by positive weights pⱼ(1 − pⱼ) reproduces global κ exactly.
* For an **empty** category (pⱼ = 0, such as an all-zero column in the counts format) or a **unanimous** category (pⱼ = 1), the row remains in the table with an explicit Status and blank κ, without affecting other categories.
* Category κ can be **negative** under systematic disagreement.

### Bootstrap interval

On **Interval and graph** choose **Bootstrap percentile**. Confidence level (default 95, a decimal comma is accepted), Resamples (199 to 20,000, default 1,999) and Seed (0 to 2⁶⁴ − 1) appear only with the bootstrap. While hidden they are neither checked nor cleared.

Each resample draws N **whole subjects** with replacement, never single ratings. Subjects with the same vector of counts are interchangeable, so a resample is one multinomial draw over the distinct vectors. The distribution is the same as drawing row indices, and the draw is much faster with many subjects. A resample whose ratings all fall in one category is **non-estimable**: it is counted apart and left out of the interval. The interval is two-sided percentile with linear interpolation between order statistics (the rule of `numpy.quantile(..., method="linear")`), worked out in exact fractions. It needs at least **two valid resamples**. The same seed gives the same interval, and a bootstrap run has a **Cancel** button.

When **Per-category kappa** is enabled with the bootstrap, per-category resamples **reuse the exact same resampled subjects** as global kappa without changing the global draw sequence. Estimable resamples (0 < pⱼ* < 1) and non-estimable resamples are recorded per category, using the same at-least-two-valid-resamples rule for intervals.

## Results

1. **Fleiss' kappa**: Subjects, Discarded subjects, Ratings per subject, Categories, Observed agreement, Expected agreement, Kappa, CI lower, CI upper, Valid resamples, Non-estimable resamples and Status. Status is *OK*, *Not estimable*, *No interval: fewer than 2 valid resamples* or *No interval: every resample has all its ratings in one category*.
2. **Categories**: the original category label, ratings and proportion pⱼ. When **Per-category kappa** is on, the table also reports **Pair agreement (q)**, **Kappa**, **CI lower**, **CI upper**, **Valid resamples**, **Non-estimable resamples** and **Status** (including explicit statuses for empty, unanimous or unestimable-interval categories).
3. **Subjects**: source row, subject, the count in each category and the agreement Pᵢ. If a label equals a fixed header (Source row, Subject, Agreement), the category columns become `Count · label`.
4. **Discarded subjects** (only when there are any): source row, subject, reason and the blank or excluded columns.
5. **Settings**: format, columns, category order, rules, formulas, per-category detail, graph type and the bootstrap settings.

On screen every real number shows all its digits (the shortest text that reads back as the same value, for example 0.3298429319371728) unless you give the column a number format. Copy and CSV exports keep every digit too.

The **graph** (**Show graph**, on by default) shows:

* **Subject agreement** (the only graph when **Per-category kappa** is off): the share of agreeing pairs Pᵢ of each subject up to 40 subjects, or the distribution of Pᵢ above 40 subjects, with dashed lines for observed and expected agreement.
* **Per-category kappa** (selectable via **Graph** when both **Per-category kappa** and **Show graph** are on): a horizontal dot plot in exact category order, with a reference line at zero, a global κ line, negative κ support, optional bootstrap CI error bars and a readable label when a category or its interval is not estimable.

Worksheet text is drawn literally (`$`, `_` and braces are not formulas). **Format Graph** and the **Inspector** change text and style without calculating again. Switching between result sheets and the graph, hiding or showing the graph, or switching the graph type does not repeat the bootstrap either, because the resamples already drawn for the same data and seed are reused.

Editing or excluding a cell recalculates the analysis, and one Undo brings it back. The recipe is saved with the project and the results are identical after reopening.

## Limits

100,000 complete subjects, 3 to 200 ratings per subject, 50 categories, 200 rater columns and 5,000,000 worksheet rows. The resampling time grows with the number of distinct count vectors, not with the number of subjects, and per-category intervals reuse the same draws without repeating the bootstrap.

## Not included

Weighted or ordinal agreement, p values and asymptotic standard errors, subjects with different numbers of ratings, and an order editor for the categories in the one-column-per-rater format.

## References

* J. L. Fleiss (1971), *Measuring nominal scale agreement among many raters*, Psychological Bulletin 76, 378–382.
* J. L. Fleiss, B. Levin, M. C. Paik (2003), *Statistical Methods for Rates and Proportions*, 3rd ed., chapter 18, Wiley.
