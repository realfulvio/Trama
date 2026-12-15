# Paired rank permutation

Analyze → Group Comparison → Friedman. The global Friedman test is unchanged. When a comparison family is active, **Comparison method** chooses how the pairs are tested. **Dunn** keeps the approximate Dunn comparisons that were already there. **Paired rank permutation** replaces that sheet for the requested family.

The family is still All pairs, Versus control, or Selected pairs. Versus control puts the control in the first column. Selected pairs keep the order typed in the dialog.

## What is ranked

Each subject is ranked across **every level in the analysis**, with average ranks for ties. A pair does not re-rank its two columns alone. Adding or removing a level changes the ranks of the pairs that remain.

For an ordered pair A, B the score of a subject is d = 2 × (rank of A − rank of B), stored as an integer. A tie between those two levels contributes zero. The table shows the mean of (rank of A − rank of B), which is the sum of d divided by 2N, with its sign. N is the number of complete subjects. Nonzero blocks counts subjects with d ≠ 0.

## The null

Within each subject the two levels of the pair are exchangeable. The other levels stay where they are. The test flips the signs of the nonzero scores independently and counts the assignments whose absolute sum is at least the observed absolute sum. The p value is that count divided by 2^m, where m is the number of informative subjects. If m is 0 the tail is 1/1 and p is 1, including when Monte Carlo was requested.

**P-value calculation**

- **Exact** enumerates every sign assignment. It stops at 18 informative subjects in a pair (262,144 assignments). The whole family is checked before any pair is counted. Past the limit the dialog names the pair on this field.
- **Monte Carlo** reports (tail + 1) / (B + 1). The default is 9,999 replications and seed 0. The same recipe and the same seed repeat. Scores that share an absolute value are drawn together from a binomial with probability 1/2, so the work does not grow as replications × subjects.
- **Automatic** uses the exact tail up to 18 informative subjects and Monte Carlo after that. A pair of all ties stays exact with p = 1.

The Method column of each row is the calculation that row used: Exact or Monte Carlo. The notes record the replications and the seed when Monte Carlo was used.

## Holm and Kendall's W

Holm adjusts the raw p values of the requested family only, including a pair whose scores are all zero. It is fixed for this method. The decision uses the full-precision adjusted p and p ≤ alpha. Alpha is the dialog's Dunn alpha.

Kendall's W is W = Q / [N (k − 1)], with Q the tie-corrected Friedman statistic and N the complete subjects. It is an extra table of this method. The global Friedman table is not rewritten.

A recipe that does not contain Comparison method keeps Dunn, with the same tables as before.
