# Lepage test

**Analyze → Group comparison → Lepage test**, next to Brunner–Munzel. Two samples, as two measurement columns or as a response and a group. There is no graph.

The null hypothesis is that the two samples are exchangeable. The joint p-value refers to distributions that differ in location, dispersion, or both. The location component is the rank and the dispersion component is the Ansari–Bradley score. Their signs are diagnostics and they do not have separate p-values. Swapping the samples leaves L and p unchanged and flips both signs. If either score variance is zero, L and p are empty.

Exact fixes the first sample size and includes allocations equal to the observed statistic. When assignments exceed 200,000, Trama leaves the count and p-value blank and explains why. Monte Carlo reports (extremes + 1) / (replications + 1), saves the seed, and shows the standard error of that estimate. It refuses the draw when replications times N exceed 50,000,000. Cancel returns no result.

The example project is [examples/Lepage.alab](examples/Lepage.alab). Offscreen screenshots are in [examples/lepage](examples/lepage).
