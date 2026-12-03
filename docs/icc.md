# Intraclass correlation (ICC)

[Guide index](index.en.md) · [Italiano](icc.it.md)

Use **Group Comparison → Intraclass correlation** when several raters or instruments measure the **same subjects** on a continuous scale and you want one number for how well they agree. Each worksheet row is a subject; each column you tick under **Raters** is a rater, an instrument or an occasion.

## Which tool

| You have | Use |
|---|---|
| Continuous measurements, two or more raters, one reliability coefficient | **Intraclass correlation** (this page) |
| Two methods, and you want the size of the differences in measurement units | **Bland–Altman**, or [Bland–Altman for repeated pairs](bland-altman-repeated.md) |
| Categories (yes/no, grades) | [Cohen's kappa](cohen-kappa.md) for two raters, [Fleiss' kappa](fleiss-kappa.md) for more |

A high ICC does not mean the methods are interchangeable: the differences can still be too large for the purpose. Compare them with an acceptable difference chosen in advance.

## Two choices

**Definition**

* **Absolute agreement** (default): do the raters give the *same values*? A rater who reads 5 units higher than the others lowers the ICC.
* **Consistency**: do the raters *rank and space the subjects alike*? A constant offset between raters does not count.

**Unit**

* **Single measure** (default): the reliability of one rater's reading. Use it when in practice a single rater will measure.
* **Mean of raters**: the reliability of the average of all the ticked raters. Use it when the average will be the value you report.

## Example

`docs/examples/ICC-valutatori.alab`: 12 subjects measured by three raters, in mg/dl. Subject P-05 has no value from rater C and is left out, so N = 11.

| Definition | Unit | ICC | 95% bootstrap CI |
|---|---|---:|---|
| Absolute agreement | Single measure | 0.932 | 0.858 – 0.962 |
| Absolute agreement | Mean of raters | 0.976 | 0.948 – 0.987 |
| Consistency | Single measure | 0.950 | 0.897 – 0.978 |
| Consistency | Mean of raters | 0.983 | 0.963 – 0.993 |

(999 bootstrap replicates, seed 2026.) Consistency is a little higher than absolute agreement because the raters differ slightly on average: rater B tends to read higher. The profile graph shows it.

## Options

| Field | What it does |
|---|---|
| Raters | Two or more numeric columns, up to 64. The order in which you tick them is the order in the graph; it does not change the estimate. |
| Subject | Optional label column, used only to name rows in the result sheets. |
| Definition | **Absolute agreement** or **Consistency**. |
| Unit | **Single measure** or **Mean of raters**. |
| Bootstrap CI | Adds a percentile confidence interval. Off by default. |
| Confidence level (%), Bootstrap replicates, Seed | Shown with the bootstrap. Default 95%, 2,000 replicates (199 to 5,000). The same seed gives the same interval. |
| Profile graph | One line per subject across the raters (on by default). |

The dialog shows a summary with the complete subjects, the rows left out and the chosen definition and unit.

## Missing and invalid values

At least three complete subjects are needed. A row with an empty or excluded cell in any rater column is left out entirely and listed in **Excluded rows** with the raters that have no value. Text that is not a number and infinite values are refused, with the row number. Negative values are fine.

## How it is computed

The model is the two-way layout with one measurement per subject and rater (McGraw and Wong, 1996). With n subjects and k raters, a two-way ANOVA gives the mean squares for subjects (MSo), raters (MSr) and residual (MSe). With D = MSo − MSe:

| Definition | Unit | Formula | Form |
|---|---|---|---|
| Absolute agreement | Single measure | D / [MSo + (k−1) MSe + k (MSr − MSe) / n] | ICC(A,1) |
| Absolute agreement | Mean of raters | D / [MSo + (MSr − MSe) / n] | ICC(A,k) |
| Consistency | Single measure | D / [MSo + (k−1) MSe] | ICC(C,1) |
| Consistency | Mean of raters | D / MSo | ICC(C,k) |

The ICC does not change if all values are shifted or multiplied by the same constant.

The ICC can be negative: the raters then disagree more than the subjects differ, and Trama reports the value as it is. When the formula has a zero denominator (for example constant data), the estimate is empty and **Status** says why.

**Bootstrap.** Subjects are resampled with replacement, each with all its ratings; the raters stay the same. The interval therefore describes the uncertainty due to the sample of subjects, for these raters. If fewer than 80% of the replicates give a defined ICC, the interval stays empty with a note. A long bootstrap can be cancelled; the previous result is kept.

## Results

* **ICC**: definition, unit, estimate, N, number of raters, status and, with the bootstrap, the interval.
* **ANOVA components**: SS, df and MS for subjects, raters and residual.
* **Subjects**: for each complete subject, mean, SD, minimum, maximum and range across raters.
* **Settings**: model, McGraw–Wong form, counts, rater order and bootstrap settings.
* **Excluded rows**: only when something was left out.

The **profile graph** draws one line per subject and a thick line with each rater's mean. With more than 60 subjects it draws 60 evenly spaced ones and says so in the legend; the sheets always contain all of them.

## Reading the result

* Commonly quoted thresholds (below 0.5 poor, 0.5–0.75 moderate, 0.75–0.9 good, above 0.9 excellent) vary by field. Always report definition and unit, because ICC(A,1) and ICC(C,k) of the same data can be far apart.
* Consistency close to 1 with a clearly lower absolute agreement means one rater reads systematically higher or lower: look at the rater means in the graph.
* The ICC depends on how different the subjects are: the same raters give a lower ICC in a more homogeneous sample.
* The model assumes one measurement per subject and rater, similar variances, and subjects that are a random sample.

## Reference

McGraw KO, Wong SP. Forming inferences about some intraclass correlation coefficients. *Psychological Methods* 1996;1:30–46. [doi:10.1037/1082-989X.1.1.30](https://doi.org/10.1037/1082-989X.1.1.30)
