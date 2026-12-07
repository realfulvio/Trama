# k-sample Anderson–Darling test

**Analyze → Group Comparison → Anderson–Darling k-sample test.** It compares two to sixteen independent samples. The one-sample Anderson–Darling normality test is a different command and is unchanged.

The statistic is the unstandardized Scholz–Stephens A² (their equation 7), using midranks. A strictly monotone transformation, and reordering rows or groups, leaves A² unchanged. Duplicate values are separate observations. When every finite value is identical, A² and p are empty and the assignment count is 0.

## Exact and Monte Carlo tails

The exact tail counts label permutations with the group sizes held fixed and A²* ≥ A², including ties. The float comparison uses a tolerance of 1e-8 × max(1, |A²|) and matches a rational enumeration on the small packet samples. Automatic enumerates while the assignment count is at most 200,000 and the observation visits stay within 50,000,000; otherwise it draws a Monte Carlo sample. It does not fall back to a normal approximation. Explicit Exact past either limit keeps A² and leaves p empty.

Monte Carlo shuffles a label array with the sizes fixed, so every allocation is equally likely. It reports (exceedances + 1) / (B + 1), the standard error of that estimate, and the Clopper–Pearson 99% interval for the exceedance count out of B. The seed is saved. The draw is refused when B × N exceeds 50,000,000. The same visit budget covers the global test, the replications, and the selected pairs, and it is checked before any permutation is built. Cancel discards the partial result.

## Pairs and the graph

Pairwise comparisons are off by default. Each selected pair uses the same requested method and replication count, with a seed derived from the master seed and the two labels, so the pair is the same in either order and does not depend on the other pairs. The global A² and p do not change when pairs are added. Holm is applied only to the pairs whose p-value is estimable. A constant pair, or a pair past the budget, keeps an empty p and stays out of the family.

The ECDF is off by default. Proportion or percent changes only the figure. The points table stays in [0, 1]. The optional simultaneous band uses the Dvoretzky–Kiefer–Wolfowitz epsilon. The confidence level, from 90 to 99.9, is saved only when the band is on. The seed, the replication count, and the selected pairs stay in the recipe when those controls are hidden.

Each sample needs at least two finite values. Missing and excluded cells are counted by group.

The example project is [examples/Anderson-Darling.alab](examples/Anderson-Darling.alab). Offscreen screenshots are in [examples/anderson-darling-campioni](examples/anderson-darling-campioni).
