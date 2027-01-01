# Paired Hodges–Lehmann estimate for Wilcoxon

**Analyze → Wilcoxon signed-rank** can add the paired Hodges–Lehmann estimate. The option is off until it is requested. A saved recipe without the key stays off. The Wilcoxon statistic, p value, ranks, row identity, graphs and their exports stay the same.

On **Options**, **Paired Hodges–Lehmann estimate** is off by default. The two-sided level is 90%, 95% or 99%, and 95% is the default. The level is available only while the estimate is on. The direction is First minus Second. The estimate uses every complete pair, including zero differences, even when the test discards those zeros. It is the median of the Walsh averages `(d_i + d_j) / 2` with `i ≤ j`. It is not the median of the raw differences. The p-value method and a one-sided alternative do not change the interval, which stays two-sided.

The optional sheet reports the number of pairs, the zero count, the zero convention used by the test, the number of Walsh averages, the estimate, the raw median, the requested level, the limits, the achieved coverage, the critical index, the interval method and the outcome. The grid, the copy and the CSV keep every stored digit. The sheet does not list the averages, and the option adds no graph.

The exact interval is computed only when there are at most 60 pairs, every difference is nonzero, the absolute differences are distinct and the Walsh averages are distinct. S is the sum of a uniform subset of the ranks 1 to n. The critical index is the largest c with `2 P(S ≤ c) ≤ 1 − level`. With the Walsh averages in increasing order, numbered from 1, the limits are the order statistics c+1 and N−c. The achieved coverage is `1 − 2 P(S ≤ c)`. If no index is admissible, if a zero is present, if absolute differences or Walsh averages are tied, or if there are more than 60 pairs, the estimate stays and the limits stay empty, with the reason. A sample that is too small is reported separately from a sample that exceeds the limit. These are limits of this version. They do not mean that no interval method exists. No approximate interval is substituted.

If every difference is zero, the estimate is zero. If there is no complete pair, the original Wilcoxon error stays. A historical Wilcoxon recipe keeps the original test and the original sheet. Turning the estimate on adds only the new sheet and does not introduce the P value option.

## Example

Open the [sample project](examples/Prima-Seconda-wilcoxon-walsh.alab) and select the paired Hodges–Lehmann sheet.

Prima is −53, −29, −27, −8, 29, 30, 70, 156, 200 and 210. Seconda is 10 on every row. The differences are Prima minus Seconda. The estimate is 41.5. The raw median of the differences is 19.5. The 95% interval runs from −27.5 to 110, with critical index 8 and achieved coverage 0.951171875. Swapping the columns changes the sign of the estimate and reverses the limits.
