# Hodges–Lehmann estimate for Mann–Whitney

**Analyze → Mann–Whitney** can add the two-sample Hodges–Lehmann estimate. The option is off until it is requested. A saved recipe without the key stays off. The Mann–Whitney statistic, p value, ranks, row identity, graphs and their exports stay the same.

On **Options**, **Hodges–Lehmann estimate** is off by default. The two-sided level is 90%, 95% or 99%, and 95% is the default. The level is available only while the estimate is on. The direction is the first group minus the second group, using the group names in order of appearance. The estimate assumes a shift: one distribution is the other moved by a constant. It is the median of all differences between the two groups, including repeated differences. It is not the difference of the two sample medians. The p-value alternative does not change the interval, which stays two-sided.

The optional sheet reports the groups, the two sample sizes, the number of differences, the estimate, the requested level, the limits, the achieved coverage, the critical index and the outcome. The grid, the copy and the CSV keep every stored digit. The sheet does not list the pairs, and the option adds no graph.

The exact interval is computed only when the pooled observations have no ties and there are at most 60 observations. The critical index is the largest c with P(U ≤ c) ≤ α/2. With the differences in increasing order, the limits are the order statistics c+1 and M−c. If the observations contain ties, if there are more than 60 observations, or if no index is admissible, the estimate stays and the limits stay empty, with the reason. These are limits of this version. Ties do not mean that no interval method exists.

A historical Mann–Whitney recipe keeps the original test and the original sheet. Turning the estimate on adds only the new sheet and does not introduce the P value option.

## Example

Open the [sample project](examples/Zeta-Alfa-hodges-lehmann.alab) and select the Hodges–Lehmann sheet.

Zeta is 9, 16, 4, 11, 6 and 20. Alfa is 1, 8, 2, 12, 5, 7, 3 and 14. Zeta appears first. The estimate of Zeta minus Alfa is 4. The 95% interval runs from −3 to 12, with critical index 8 and achieved coverage about 0.957. The Mann–Whitney p value can stay above 0.05 while the interval describes the shift: the interval answers how far the groups differ, and the test answers whether a shift of zero remains plausible. Swapping the groups changes the sign of the estimate and reverses the limits.
