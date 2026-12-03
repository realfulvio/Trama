# Cohen's kappa

[Guide index](index.en.md) · [Italiano](cohen-kappa.it.md)

Use **Group Comparison → Cohen's kappa** when two raters, two instruments or two readings put the same subjects into categories, and you want to know how much they agree **beyond what chance alone would give**. For three or more raters use [Fleiss' kappa](fleiss-kappa.md).

## Data

One row per subject, one column for each rating. Ratings can be text, numbers or logical values. A row with a missing rating (empty, excluded or only spaces) is left out and counted in **Incomplete pairs**. A category used by only one rater still gets its own row and column.

Text and numbers are different categories: the text `01` and the number `1` stay apart. If a text and a number would end up with the same label (the text `1` and the number `1`), Trama refuses the data and asks you to use one type in both columns.

## Example

The Windows package contains `docs/examples/cohen-kappa-ratings.csv`: 32 subjects rated *Mild*, *Moderate $* or *Severe* by two raters (the `$` is part of the label, to test special characters). Two rows have a missing rating, so 30 pairs are complete:

| Rater A ↓ / Rater B → | Mild | Moderate $ | Severe |
|---|---:|---:|---:|
| Mild | 8 | 2 | 1 |
| Moderate $ | 1 | 7 | 2 |
| Severe | 0 | 3 | 6 |

The raters agree on 21 of 30 subjects, an observed agreement of 0.70. From the row totals (11, 10, 9) and column totals (9, 12, 9), chance alone would give 1/3. So kappa = (0.70 − 1/3) / (1 − 1/3) = **0.55**.

With **Linear** weights kappa is **0.615**, with **Quadratic** weights **0.684**. Weighted kappa gives partial credit to near misses (Mild against Moderate) and penalises distant ones (Mild against Severe) more.

## Options

**Ratings** tab

| Field | What it does |
|---|---|
| First rating | Its categories are the rows of the matrix. |
| Second rating | Its categories are the columns. Must be a different column. |
| Weighting | **Unweighted**: every disagreement counts the same. **Linear**: the cost grows with the distance between the two categories in the order. **Quadratic**: with the squared distance. |
| Category order | The order of the categories. Left empty, Trama uses an automatic order (numbers ascending, then False/True, then text alphabetically), allowed only with **Unweighted**. Linear and Quadratic need an explicit order because the weights depend on it. |

Use weights only when the categories have a natural order (mild, moderate, severe). Quadratic weights are the usual choice for ordinal scales and are close to an intraclass correlation.

**The order editor.** **Up** and **Down** (or **Alt+Up** / **Alt+Down**) move a category. A note in orange lists categories found in the data but missing from the order, and categories in the order that are no longer in the data. **Propose** keeps your order, drops the missing categories and adds the new ones at the end. **Restore** brings back the order you started with, **Clear** empties it.

**Interval and graph** tab

| Field | What it does |
|---|---|
| Confidence interval | **None** or **Bootstrap percentile**. |
| Confidence level (%) | Default 95. |
| Resamples | From 199 to 20,000 (default 1,999). |
| Seed | Default 0. The same seed gives the same interval. |
| Show graph | Draws the agreement matrix (on by default). |

## How it is computed

With N complete pairs, nᵢⱼ the counts, rᵢ and cⱼ the row and column totals and wᵢⱼ the cost of a disagreement (0 on the diagonal; 1, |i − j| or (i − j)² elsewhere):

```text
kappa = 1 − N · Σ wᵢⱼ nᵢⱼ / Σ wᵢⱼ rᵢ cⱼ
```

Expected counts are rᵢ · cⱼ / N. Results agree with `statsmodels` on the same order.

The bootstrap draws N whole pairs at a time from the observed table, recomputes kappa and takes the percentiles. A resample with a single category has no kappa and is skipped; if fewer than 90% of the resamples are usable, the interval stays empty and the status says *Too few valid resamples*. A long bootstrap can be stopped with **Cancel**, which keeps the previous result.

## Results

1. **Agreement**: complete and incomplete pairs, observed agreement, kappa, confidence interval, valid resamples and status (**OK**, **Undefined kappa** or **Too few valid resamples**).
2. **Counts**: the agreement matrix.
3. **Expected counts**: what chance would give with the same totals.
4. **Category totals**: how often each rater used each category.
5. **Settings**: everything needed to reproduce the result.

The graph draws the matrix with the count in every cell and the diagonal outlined. The title gives the weighting and kappa. **Format Graph** and the **Inspector** change titles and text without recalculating.

## Reading kappa

* 1 is perfect agreement, 0 is what chance would give, negative values mean less agreement than chance.
* Kappa depends on how the categories are distributed. When one category is very common, kappa can be low even if the raters agree on most subjects. Report the observed agreement and the table along with kappa.
* Published scales ("0.41–0.60 moderate" and similar) are conventions, not rules. Say which weighting you used.
* Kappa is undefined when all complete pairs fall in one category; the observed agreement is still reported.

## Limits and errors

Up to 50,000 complete pairs and 20 categories. Every error keeps the dialog open and names the field. If an edit to the worksheet makes the saved analysis impossible (for example a new category typed in a cell), the last good result stays, marked as out of date, and the dialog reopens on **Category order**, where **Propose** fixes it.

Not included: p values for kappa, custom distances between categories, more than two raters.
