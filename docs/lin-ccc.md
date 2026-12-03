# Lin's concordance correlation coefficient

Choose **Group Comparison → Lin's concordance correlation coefficient** (next to the two Bland–Altman analyses) when two methods measure the same quantity on the same samples and you want to know how closely the values lie on the line **Y = X**. The CCC (Lin 1989) combines precision (how close the points are to a line: Pearson r) and accuracy (how close that line is to the identity: the factor Cb) in one number. To see *where* and *by how much* the methods differ, use [Bland–Altman](bland-altman-repeated.md) as well; for a line that estimates the relation between the methods there is [Deming regression](deming-paired.md).

The worksheet is only read: the analysis never changes a cell.

## Pearson r is not agreement

In the example project the column `affine` is exactly 2·X + 1. Every point lies on a line, so **Pearson r = 1**, but that line is not Y = X: one method always gives twice the other plus one. The CCC says so: **CCC = 0.5132743362831859**, with Cb = 0.5132743362831859 (CCC = r · Cb). In the graph the points move away from the dashed identity line.

## An example

`esempio-iniziale.alab` (source `tests/data/lin_ccc/`; in the portable build `docs/examples/concordanza-lin.alab` already holds the six comparisons) has a reference method X and six columns to compare with X. Row s06 has no X: it is left out of every comparison and listed among the omitted rows.

| id | X | Y | affine | opposta | identica | costante | incompleta |
|---|---|---|---|---|---|---|---|
| s01 | 0 | 1 | 1 | 6 | 0 | 4 | 1 |
| s02 | 1 | 1.5 | 3 | 5 | 1 | 4 | |
| s03 | 2 | 1.75 | 5 | 4 | 2 | 4 | 2 |
| s04 | 4 | 5 | 9 | 2 | 4 | 4 | 4 |
| s05 | 6 | 5.25 | 13 | 0 | 6 | 4 | 6 |
| s06 | | 99 | 99 | 99 | 99 | 4 | 99 |

| Compared with X | Pairs | CCC | Pearson r | Cb | Mean difference Y − X |
|---|---|---|---|---|---|
| Y | 5 | 0.9289684990735022 | 0.9515603127202037 | 0.9762581379816916 | 0.3 |
| affine | 5 | 0.5132743362831859 | 1 | 0.5132743362831859 | 3.6 |
| opposta | 5 | −0.9354838709677419 | −1 | 0.9354838709677419 | 0.8 |
| identica | 5 | 1 | 1 | 1 | 0 |
| costante | 5 | 0 | not estimable | 0 | 1.4 |
| incompleta | 4 | 0.9714285714285714 | 0.9897782665572894 | 0.9814608021324381 | 0.25 |

The package oracle (`oracolo.py`, standard library only) and R, `DescTools::CCC` and `epiR::epi.ccc` (`oracolo.R`), give the same values. Trama computes from exact sums, so in a few cases the last digit is the correctly rounded one rather than the floating-point oracle's (for example r = 0.9515603127202037 instead of …036). One deliberate difference: for `costante` (SD of Y = 0) both R packages return NA, while Trama follows the convention of the specification: D > 0, so CCC = 2 cov / D = 0 and only r is not estimable. The Fisher z interval agrees with R within 10⁻¹⁰ wherever it is defined.

## Data

One row per pair: the same subject or sample measured by both methods. On the **Methods** page:

| Field | Meaning |
|---|---|
| Method X | The column of the first method (usually the reference). |
| Method Y | The column of the second method. The mean difference is Y − X: swapping X and Y only changes the sign of the difference and of the location shift; CCC, r and Cb stay identical. |
| Row identifier (optional) | A column naming each row, shown in the pairs and omitted rows sheets. The dialog proposes a leading text column with distinct values. |

The same column in X and Y is refused at once, in the dialog. Two different columns with identical values are a valid comparison (the dialog notes it): the CCC is 1.

A row is used only with a finite number in **both** methods. A blank, excluded, text, logical or non-finite cell leaves the whole row out; it appears in the **omitted rows** sheet with its source row, identifier, both values and the reason (for example "X missing", "Y excluded", "Y not a number").

## Calculation

Central moments with divisor N, the covariance included:

- D = var X + var Y + (mean X − mean Y)²
- CCC = 2 cov / D
- r = cov / (SD X · SD Y), Cb = 2 SD X SD Y / D, hence CCC = r · Cb
- scale shift v = SD Y / SD X, location shift u = (mean Y − mean X) / √(SD X · SD Y)

When an SD is 0, r is not estimable but the CCC is defined while D > 0 (it is 0). When D = 0, every pair having one same constant value in both methods, the CCC is not estimable and the status says why.

The sums are exact: every input value is an integer multiple of one power of two, so the sums of x, y, x², y² and xy are integer sums and every reported value is one rounding of the exact value. A large common offset (for example 10⁹ added to both methods) changes nothing beyond the rounding of the data themselves; converting the unit of both methods does not change the CCC.

## Confidence interval

On the **Interval and graph** page:

- **None**: the estimates only.
- **Asymptotic (Fisher z)**: Lin's interval on the atanh(CCC) scale, with the 1989 variance as corrected in 2000, the same as `DescTools::CCC(ci = "z-transform")` and `epiR::epi.ccc`. It needs 3 or more pairs, r defined and not 0 and |CCC| < 1; otherwise the interval status says why it is missing.
- **Bootstrap percentile**: resamples whole pairs with replacement. For every resample Trama draws N row indices from `Generator(PCG64(seed))` and uses **the same indices for X and Y**. A resample with D = 0 has no CCC: it is counted among the "non-estimable resamples". The limits are the linear quantiles at the chosen level of the valid resamples (at least 2 are needed). The same seed and data always give the same interval. No pairs × resamples matrix is ever built: 50,000 pairs and 1,999 resamples take about one second and a few megabytes.

The bootstrap can be stopped with **Cancel** in the status bar: a cancelled calculation leaves no partial result. The last resamples are kept in memory, so changing the title or format of the graph, hiding and showing it, or changing only the level does not resample again.

## Results

| Sheet | Content |
|---|---|
| Lin's CCC | Methods, pairs, omitted rows, CCC with its interval, Pearson r, Cb, mean difference Y − X, scale and location shifts, covariance, valid and non-estimable resamples, status of the CCC and of the interval. |
| methods | For X and Y: column, pairs, mean, SD and variance with divisor N, minimum and maximum. |
| pairs | Source row, identifier, X, Y, difference Y − X and mean of X and Y of every pair used. |
| omitted rows | Only when there are some: source row, identifier, values and reason. |
| settings | The recipe, the formulas and the reference. |

Every digit is shown on screen; Copy and Export write the stored values at full precision.

## Graph

The linked graph puts method X on the horizontal axis and method Y on the vertical axis, with the dashed identity line Y = X, equal units on both axes and common limits that include every valid pair. Each point keeps its worksheet row: in the Inspector it is read, formatted or labelled as in any scatter plot. It exports to PNG, SVG and PDF (vector) and can be placed in a layout.

## References

- Lin L. I-K. A concordance correlation coefficient to evaluate reproducibility. *Biometrics* 45 (1989) 255–268. https://pubmed.ncbi.nlm.nih.gov/2720055/
- Lin L. I-K. A note on the concordance correlation coefficient. *Biometrics* 56 (2000) 324–325.

## Not included

Replicated measurements per subject, an overall CCC for more than two methods, weighted pairs, tests against a minimum CCC.
