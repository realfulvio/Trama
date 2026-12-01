# Cochran's Q for repeated measures

Choose **Group Comparison → Cochran's Q for repeated measures** (Italian: *Confronto fra gruppi → Q di Cochran per misure ripetute*) when the same subjects give a **binary** answer (0 or 1) under **three or more** conditions, for example four visits, and you want to know whether the proportion of 1s changes between conditions. For two conditions use [Paired proportions](paired-proportions.md) (McNemar). This Q is not the heterogeneity Q of the [meta-analysis](meta-analysis.md).

## Data

One row per subject.

| Field | Meaning |
|---|---|
| Subject (optional) | A descriptive column that only labels the rows of the omitted-subjects sheet. A blank label is allowed. It cannot also be a condition. |
| Conditions (in order) | Three or more columns holding **0** or **1**. Tick them in the list; **Up** and **Down** (or **Alt+Up** and **Alt+Down** on the current row) set their order, which is the order of the tables, of the pairs and of the bars. |

Cells may be numbers, or text such as `1`, `0`, `1,0`. Anything else (2, `yes`, a Boolean, an infinite value) stops the analysis before any calculation, on the Conditions field, with the column and the worksheet row. A column chosen twice is refused. With **two** conditions the dialog shows a note and sends you to Paired proportions; with fewer than two it asks for three.

A subject with a **blank or excluded** cell in any chosen condition is **omitted as a whole**: the global test, the proportions and every pairwise test use the same complete subjects. The omitted subjects are listed by worksheet row (counted from 1) with the conditions that were blank. Subjects that answer the same in every condition stay in: they count in the proportions and add nothing to Q.

The dialog proposes a leading text column as Subject and every column that holds only 0, 1 and blanks as a condition. A new worksheet column that is not a 0/1 column starts unticked.

## Test

With k conditions, rᵢ the 1s of subject i, Sⱼ the 1s of condition j and T = Σ rᵢ:

  Q = (k − 1)·(k·Σ Sⱼ² − T²) / (k·T − Σ rᵢ²)

with the **asymptotic chi-square** distribution and k − 1 degrees of freedom. All sums are exact integers. For 0/1 data Q equals Friedman's statistic with the correction for ties.

* When every subject gives the same answer in all conditions the denominator is zero: **Q and p are left empty** and the Note says why.
* When the column totals are equal and some subject varies, **Q = 0 and p = 1**.

### Pairwise comparisons (option)

**Pairwise exact McNemar tests with Holm correction** compares every pair of conditions, in the chosen order, on the same complete subjects as Q. **b** counts subjects with 0 in the first condition and 1 in the second, **c** the opposite. p is the two-sided exact McNemar p (the same code as Paired proportions); with b + c = 0 it is 1. **p (Holm)** applies Holm's step-down correction over all k(k − 1)/2 pairs. Changing the order of the conditions reorders the rows and swaps b and c within a pair; it never changes a p value.

## Results

* **Cochran's Q test**: Subjects, Omitted subjects, Conditions, Q, df, p, Distribution and Note.
* **Cochran's Q conditions**: Condition, Successes, N and Proportion (Successes / N) for every condition.
* **Cochran's Q omitted subjects** (only when some subject is omitted): Source row, Subject and the blank or excluded conditions.
* **Cochran's Q pairwise McNemar** (with the option): First, Second, b, c, p and p (Holm).

Every number keeps the digits of the calculation; copy and export write them all.

The optional **graph** shows the observed proportion of each condition as a bar, in the chosen order, labelled with successes/N. It is an ordinary Trama graph: the Inspector and Format Graph work on it.

Editing a cell, excluding it or undoing recalculates the analysis; the recipe is saved with the project and the result is the same after reopening.

## Not included

Exact or permutation versions of Q, confidence intervals for the proportions or their differences, other multiplicity corrections, and categorical answers with more than two levels.

## References

* W. G. Cochran (1950), *The comparison of percentages in matched samples*, Biometrika 37, 256–266.
* S. Holm (1979), *A simple sequentially rejective multiple test procedure*, Scandinavian Journal of Statistics 6, 65–70.
* Q. McNemar (1947), *Note on the sampling error of the difference between correlated proportions or percentages*, Psychometrika 12, 153–157.
