# Mann–Kendall trend

Analyze → Group Comparison → Mann–Kendall trend… tests one numeric response Y for a monotone trend in time.

Time is an optional numeric column, different from Y. The complete pairs are sorted by increasing time. With no Time column, the time is the physical row number, so a gap left by a missing or excluded row stays a gap in the slope. A row with a blank, excluded, non-numeric or non-finite cell is left out and listed with its original row and the reason. Equal times on the rows that remain are refused on the Time field, and the message names those rows. At least three complete pairs are required. The worksheet is not changed.

S is the number of concordant pairs minus the number of discordant pairs. The pairs are counted with a merge sort after the time sort, in O(n log n), not by listing every pair. Tied Y values are not inversions. Kendall's τ-b is S / √(N(N − T)), where N = n(n − 1) / 2 and T is the number of tied Y pairs. The variance of S is [n(n − 1)(2n + 5) − Σ t(t − 1)(2t + 5)] / 18 over the sizes of the Y tie groups. There is no time-tie term, because equal times are refused. The counts are integers. When every Y is equal, S is 0, τ and p stay empty, and the status says that all values are equal.

The p-value method has three choices.

- **Automatic** uses the exact distribution of S when there are no ties in Y and n ≤ 50, and the normal approximation otherwise. The result says which one was used.
- **Exact** uses that distribution in the same region. With ties, or with more than 50 observations, S and τ are still reported and p stays empty, with the reason.
- **Normal** always uses the normal approximation.

The exact p uses the integer distribution of inversion counts. Both tails include the observed value. The two-sided p is the minimum of 1 and twice the smaller tail. The normal approximation has no continuity correction. Increasing, decreasing and two-sided are all available. Cancellation stops the calculation and publishes nothing.

The Sen slope is optional. It is the median of (Yj − Yi) / (Xj − Xi) over the pairs i < j, in units of Time: Y per unit of X, or Y per row when Time is absent. The result names the unit. At most 2,000,000 slopes are computed. The count is checked before those differences are stored; beyond the limit the slope stays empty and the status says why. There is no square matrix, no rounding of the slope, and no confidence interval.

A standard p value can be invalid when the series is serially dependent or seasonal. This test does not correct for autocorrelation or seasonality, and it does not give an interval for the Sen slope. Seasonality and autocorrelation corrections are out of scope.

The recipe is stored in the project. A project saved by an earlier version, which has no Mann–Kendall analysis, still opens. A project that contains this analysis opens with the same options, including the p-value method and a cell exclusion.

## Example

`docs/examples/Mann-Kendall.alab` holds the delivered series. Row 6 of Valore is excluded and row 7 is empty. The project contains the exact and the normal two-sided analyses, both with the Sen slope.
