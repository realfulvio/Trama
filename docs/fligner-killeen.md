# Fligner–Killeen variance check

**Analyze → Group comparison → One-way ANOVA → Diagnostics/Assumptions.** The checkbox sits with Brown–Forsythe and Bartlett and is off for a new analysis and for a recipe saved before it existed. It is available only when Method is Ordinary. Welch keeps a previously selected flag and does not run the check. There is no graph, and the ANOVA fit is unchanged.

The hypothesis is about dispersion between groups, not about their means. Each group is centered on its median. The absolute deviations are ranked, turned into normal scores, and compared with a chi-square on k − 1 degrees of freedom. df2 stays empty. A group with fewer than two complete observations, or a set of scores with no variance, leaves the chi-square, the degrees of freedom and p empty and names the reason. A group that is constant but has at least two observations can still be used when the scores vary overall. The decision uses the alpha already on the page. Turning the check on does not switch Method to Welch.

The example project is [examples/Fligner-Killeen.alab](examples/Fligner-Killeen.alab). Offscreen screenshots are in [examples/fligner-killeen](examples/fligner-killeen).
