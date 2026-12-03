# Paired nominal comparisons (Stuart–Maxwell and Bowker)

Choose **Group Comparison → Paired nominal comparisons** (in Italian *Confronti nominali appaiati*) when the same subjects, or matched pairs, are classified twice into the same set of categories: before and after, or by two raters. The command reports two tests and no graph.

- **Stuart–Maxwell** asks whether the two marginal distributions are the same.
- **Bowker** asks whether the table is symmetric, that is whether each transition and its reverse are equally frequent.

For a binary outcome the existing **Paired proportions** command remains the one that offers the exact test, the mid-p test and the chi-square test with continuity correction. On an informative 2×2 table both statistics of this command equal (b − c)² / (b + c): asymptotic McNemar **without** a continuity correction. That number differs from the continuity-corrected statistic used by Paired proportions.

## Orientation: Before → After

Rows are Before and columns are After. A count n_ij is the number of pairs that were category i before and category j after. Delta on the margin sheet is After − Before (the minus sign is U+2212). Swapping the two columns swaps the margins and changes the sign of every delta; both test statistics stay the same. A confirmed category order only reorders the tables.

## Input formats

| Field | Meaning |
|---|---|
| Input format | **Observations** (default, unless the sheet is already a count matrix) or **Count matrix**. |
| Before, After | Observations only. Two different columns, one pair per row. |
| Row labels, Count columns | Count matrix only. The label column plus one numeric column per category. |
| Category order | The order used in every result table. The dialog proposes the order found on the sheet; confirm it or rearrange it. |

Hidden fields are not validated and are not written to the recipe. Recipes keep the English field names and values whatever language the interface shows. Category labels are shown as stored and are not translated: a category named Bowker stays Bowker.

### Observations

A pair with an empty or excluded cell in either column is **discarded as a whole**. The discarded count is on the Test sheet. The integer 1 and the text `"1"` are different categories. Their labels are disambiguated, for example `1 (int)` and `1 (str)`. The proposed order is the first-seen order on the complete pairs: down the Before column, then any new label in the After column. From 2 to 32 categories are accepted.

### Count matrix

The matrix must be square. Row and column categories are the same set, matched by identity, even when the physical column order differs. A completely empty row is skipped. An excluded or missing cell in a used row is refused, as are a duplicate label, a different row and column set, a negative, fractional, Boolean or non-finite count, and a total of zero. More than 32 categories is refused before the table is allocated. A count, and the total, above 2^53 is refused.

## What is computed

There is no graph. The four sheets are **Transition matrix**, **Margins**, **Test** and **Bowker contributions**.

### Stuart–Maxwell

For each category, d_i is the Before count minus the After count. Categories joined by a discordant pair (n_ij + n_ji > 0) form a component. The degrees of freedom are the sum, over components, of (size − 1). A category that only agrees with itself stays in the table and adds no degree of freedom. The statistic uses the reduced block of each component; when every kept difference is zero the statistic is exactly zero and no system is solved. It is **not** k − 1 when the discordant network is disconnected. The nominal degrees of freedom are left empty, so a disconnected table is not reported as if it had k − 1.

### Bowker

Each pair of categories with i before j in the confirmed order contributes (n_ij − n_ji)² / (n_ij + n_ji) when the denominator is positive. The statistic is that sum. The **effective** degrees of freedom are the number of informative pairs, and the p value uses those. The **nominal** degrees of freedom k(k − 1)/2 are reported beside them. The note lists pairs whose positive total is below 5 (up to eight, then `+N`) and the number of pairs whose total is zero. The chi-square tail is approximate.

### p values

Both p values are the upper tail of the chi-square distribution, computed in the same way as the assignment oracle (the complementary error function and the log-gamma recurrence), not by calling SciPy. Zero degrees of freedom leave the p value empty: the status says **p-value not computed**. A zero statistic with positive degrees of freedom has p = 1. There is no exact test, no mid-p and no continuity correction. An empty p value is stored as a missing value and becomes JSON `null`; it is never a displayed NaN.

When there are no discordant pairs both statistics are 0, both effective degrees of freedom are 0 and both p values are empty. Bowker still reports its nominal degrees of freedom and the number of zero-total pairs.

## Limits

- 2 to 32 categories.
- Up to 2,000,000 observation rows.
- Each count, and the total, at most 2^53. A larger value is refused.
- Category labels are kept and saved with the recipe order.

The example [Confronti-nominali-appaiati.alab](examples/Confronti-nominali-appaiati.alab) is the cycle of fifty complete pairs and one discarded pair, with the confirmed order A, B, C.
