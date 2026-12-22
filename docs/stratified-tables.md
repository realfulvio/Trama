# Stratified 2×2 tables

Analyze → Stratified 2×2 tables, immediately after Contingency table. The analysis keeps one 2×2 table per stratum. It is not a pooled table and it is not a comparison of survival curves.

The odds ratio is the Mantel–Haenszel estimator, Σ(ad/n) / Σ(bc/n), with no added 0.5. Zero is a finite value. A zero denominator with a positive numerator is infinite, and 0/0 is indefinite: the number is missing and the status says which. Swapping the groups exchanges the rows, the mini-table, the labels, and the sentence that says what OR > 1 means.

Under the null, the exposed-event count in a stratum is hypergeometric with the margins fixed. T is the sum of those counts. A stratum with only one admissible count, including a stratum of one subject, shifts T and the mean, has variance 0, and is named on the strata sheet. With positive variance, Z = (T − ΣE) / √ΣV and χ² = Z² on 1 degree of freedom. There is no continuity correction. One-sided normal tails use the signed Z; a small upper tail is not computed as one minus a cdf.

The exact p-value is the convolution of those hypergeometric masses. The two-sided exact p sums every mass at most the observed mass, including ties. It is not twice the smaller tail. The conditional-distribution sheet is written only when that enumeration runs.

Automatic uses the exact distribution while it fits, and the asymptotic chi-square when it does not, and the note says why. An explicit exact request past the limit leaves the exact p empty and still reports the asymptotic chi-square. The limits, checked before any binomial coefficient, are 10,000 informative subjects, 2,000,000 products of weights in source order, and 20,000 values in the final support. Deterministic shifts are not charged to that budget. Cancelling publishes no partial result.

Counts are one row per stratum: a name and four distinct columns. The mini-table is always the exposed row (event, other) over the control row. An empty cell is not zero. Fractions, non-finite values, a row that sums to zero, a repeated or blank stratum name, and a total above 2^53 name the row and the field. Stratum names are text, so a leading zero is kept.

Observations are one row per subject, with a stratum, a group, and an outcome. Each variable needs two levels in the whole sheet; a level may be absent inside one stratum, and that cell is zero. Incomplete rows and excluded cells are counted on their own sheet and are not a third group. If a saved level is no longer in the data, the dialog asks before replacing it.

The summary stores the informative-stratum count, T, its expectation and variance, the odds ratio and its status, the chi-square, the asymptotic two-sided p, the three exact tails when they were computed, the support, the method, and the orientation. Copy, the grid, and CSV keep the stored digits. Missing numbers are empty cells.

Homogeneity of odds ratios (Breslow–Day) is off unless the recipe asks for it. A saved recipe without that key stays off. The null hypothesis is that the stratum odds ratios are equal. It is not the hypothesis of no association: the centres can share one odds ratio different from 1, or they can differ. The common odds ratio is the same Mantel–Haenszel estimate. Each informative stratum contributes the exposed-event count expected under that odds ratio. Q is the Breslow–Day statistic; the Tarone row subtracts the correction that uses the same residuals. Both p-values are chi-square tails on one fewer degree of freedom than the included strata. A stratum with a degenerate margin is named and left out. Fewer than two informative strata, or a common odds ratio that is zero, infinite or undefined, leave Q, the degrees of freedom and the p-value empty and keep the other sheets. A fitted count below 5 adds a note and does not change the test. There is no chart. Turning the option on or off does not change the Mantel–Haenszel estimate, the association test, or the exact tail.

In the hospital example a common odds ratio can sit beside unequal stratum odds ratios. Nord is close to the common value, while Sud and Centro pull in opposite directions, so the homogeneity p-value is small even though the question is not whether the common odds ratio equals 1.

The worked example is [Tabelle-stratificate.alab](examples/Tabelle-stratificate.alab).
