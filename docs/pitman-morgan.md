# Pitman–Morgan paired variances

**Analyze → Group Comparison → Pitman–Morgan paired variances**, immediately after the exact sign test. It compares the variability of two measurements on the same row. The other paired tests are unchanged.

The inference assumes independent pairs and bivariate normality. Pairing follows the row even when the identifier is repeated. Only an incomplete or excluded pair is dropped, and the Exclusions sheet says why. Text or an infinity in an included cell is an error. At least three pairs are required.

## Statistic

S = X + Y and D = X − Y, after the two columns are centered. r is the Pearson correlation of S and D. t = r √((n − 2) / (1 − r²)) on n − 2 degrees of freedom: the factor comes from the determinant, without subtracting r² from 1. The tails use the t distribution and survival functions. The two-sided p is twice the smaller tail, and at most 1.

The ratio is the sample variance of X divided by the sample variance of Y, with divisor n − 1. When Y does not vary and X does, the ratio stays empty. When X does not vary and Y does, the ratio is 0.

Swapping the columns changes the sign of t, takes the reciprocal of the ratio and swaps the two one-sided tails. The two-sided p does not change. A different translation of each column, or one common scale factor, does not move t.

## When there is no inference

When a column is constant, the sums or the differences are constant, or the two measures do not have full rank, n, the discarded count, the variances, the ratio and the degrees of freedom remain. r, t and the three p-values stay empty. Rank is judged after centering and one common scale, not by a determinant threshold that depends on the units.

The graph puts S on the horizontal axis and D on the vertical axis. The points return to the source row. The descriptive line is drawn when the sum varies; a constant sum omits the line. Opening the graph does not refit the test.

The example project is [examples/Pitman-Morgan.alab](examples/Pitman-Morgan.alab).
