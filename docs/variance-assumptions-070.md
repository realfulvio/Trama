# Equal variances in one-way ANOVA

[Guide index](index.en.md) · [Italiano](variance-assumptions-070.it.md)

The ordinary one-way ANOVA assumes that every group has the same variance. **Group Comparison → One-way ANOVA**, with **Method** set to **Ordinary**, can check that with two tests on the **Diagnostics/Assumptions** tab. Both are off by default.

| Field | What it does |
|---|---|
| Brown–Forsythe variance test | Levene's test centred on each group's median. Robust: it works well even when the data are not normal. |
| Bartlett variance test | More powerful when the data are normal, but it also reacts to non-normal data, so a small p may mean "not normal" rather than "different variances". |
| Variance test alpha | Default 0.05. It only sets the **Decision** column. |

The tab is available only with the **Ordinary** method. **Welch** and **Welch and Brown–Forsythe** do not assume equal variances, so they do not need the tests and ignore these fields.

The test called Brown–Forsythe here is about **variances**. It is not the Brown–Forsythe test of **means** offered as a method (**Welch and Brown–Forsythe**), which has the same authors.

## Example

Three groups with very different spreads:

| Group | Values | SD |
|---|---|---:|
| A | 1, 2, 2.5, 3, 4, 5 | 1.43 |
| B | 2, 2.4, 2.7, 3.1, 3.4, 3.8, 4.2 | 0.78 |
| C | 0, 3, 5, 8, 11 | 4.28 |

| Test | Statistic | df | p | Decision at 0.05 |
|---|---:|---|---:|---|
| Brown–Forsythe (median Levene) | 5.798 | 2 and 15 | 0.0136 | Reject |
| Bartlett | 12.976 | 2 | 0.0015 | Reject |

Both tests say the variances differ: group C is much more spread out. The ordinary ANOVA (F = 1.79, p = 0.20) is not reliable here; the Welch ANOVA, which does not need equal variances, gives F = 0.71 on 2 and 7.08 df, p = 0.53.

## How it is computed

* **Brown–Forsythe**: for each value, the absolute distance from its group's median; then an ordinary one-way ANOVA on those distances. F on k − 1 and N − k degrees of freedom.
* **Bartlett**: compares the log of the pooled variance with the logs of the group variances; chi-square on k − 1 degrees of freedom.

## Results

The two sheets appear only when at least one test is on. Sheet names stay in English in both languages.

* **Variance assumptions**: one row per chosen test, with statistic, degrees of freedom (Bartlett has only one), p, alpha, **Decision** (*Reject* when p is below alpha, *Do not reject* otherwise) and a **Reason** when the test cannot be computed.
* **Variance groups**: for each group N, mean, median, SD and the mean absolute deviation from the median.

A group with fewer than two values makes both tests unavailable (*NA*), and the reason names it; a group with zero variance makes Bartlett unavailable. The ANOVA itself is still computed.

## Reading the result

* Do not choose between ordinary ANOVA and Welch only from these p values. With small groups the tests miss real differences; with large groups they flag differences too small to matter. Many people simply use Welch whenever the groups differ in size.
* Look at the **Variance groups** sheet: a ratio of more than about 2 between the largest and smallest SD is worth taking seriously, whatever the p.
* "Do not reject" does not prove the variances are equal.

## References

Brown MB, Forsythe AB. Robust tests for the equality of variances. *J Am Stat Assoc* 1974;69:364–367. [doi:10.1080/01621459.1974.10482955](https://doi.org/10.1080/01621459.1974.10482955)

Bartlett MS. Properties of sufficiency and statistical tests. *Proc R Soc Lond A* 1937;160:268–282. [doi:10.1098/rspa.1937.0109](https://doi.org/10.1098/rspa.1937.0109)
