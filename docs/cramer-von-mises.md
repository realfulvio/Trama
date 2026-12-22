# Two-sample Cramér–von Mises

**Analyze → Group Comparison → Two-sample Cramér–von Mises**, immediately after Anderson–Darling. It compares two independent samples. The other tests in the menu are unchanged.

The null hypothesis is that the two distributions are equal. Wide format uses two numeric columns: a blank or an exclusion in one column does not drop the other. Long format uses a response and a factor with exactly two included levels, and drops a row when the response or the group is missing. Every drop is listed with its source row and reason.

## Statistic

The finite values are sorted once. At each distinct t, at the end of the tie block, Fa and Fb are the right-continuous distribution functions and h is the combined multiplicity. T = n·m/N² × Σ h·(Fa − Fb)², with N = n + m. Midranks are not used. The numerator is an integer; T is that ratio. Swapping the samples changes only the sign of Fa − Fb.

Without ties, T and the exact p match `scipy.stats.cramervonmises_2samp` (SciPy 1.18.1). With ties, the right-continuous definition in this contract is the reference, not SciPy.

## Tails

The tail is the upper tail, ties included, over the assignments of the N indices that keep n fixed. Within 200,000 assignments the p is exact: extremes / total. The count stops as soon as the product passes the threshold, without building the combinations. Explicit Exact past the threshold shows the limit and leaves p empty. Automatic switches to Monte Carlo and says so in the note. Explicit Monte Carlo uses B from 99 to 99,999, default 999, with the integer seed saved: p = (extremes + 1) / (B + 1). No B × N matrix is built. Cancel discards the partial result.

When every value is equal, T = 0 and p = 1, with effective method Degenerate, including past the budget. The graph, its colour and its legend do not repeat the permutations: the tail stays cached until the included values or the calculation parameters change.

The graph draws both distribution functions as steps (`steps-post`) and the jumps. The point tooltip reports the jump.

The example project is [examples/Cramer-von-Mises.alab](examples/Cramer-von-Mises.alab).
