# Bland–Altman for repeated pairs

[Guide index](index.en.md) · [Italiano](bland-altman-repeated.it.md)

Use **Group Comparison → Bland–Altman for repeated pairs** when two methods measure the **same subject more than once**, for example two glucose meters used on each patient at several visits. The ordinary **Bland–Altman** analysis treats every row as a different subject; with repeated measurements that makes the limits of agreement too narrow, because it ignores that pairs from the same subject resemble each other.

## Data

One row per pair: the subject, optionally the occasion (visit, day), and the two measurements taken together. You do the pairing; Trama never pairs values from different rows.

| Field | What it does |
|---|---|
| Subject | Required. Labels are taken literally: `P1` and `P1 ` (with a space) are different subjects. |
| Occasion | Optional. Two pairs with the same subject and occasion are refused, with both row numbers. |
| First, Second | The two methods, in two different numeric columns. |
| Mode | **Difference** (First − Second, default) or **Log ratio** (log First − log Second, reported as a ratio). |
| Coverage | The share of new differences the limits should contain, default 95%. |
| Confidence intervals | **None** (default) or **Subject bootstrap**. |
| Confidence level (%), Bootstrap replicates, Seed | Shown with the bootstrap. Replicates from 199 to 20,000. The same seed gives the same intervals. |
| Graph | **Pairs** (default) or **Subject diagnostics**. |

You need at least three subjects and at least one subject with two pairs. Subjects with a single pair are allowed.

A row with an empty or excluded Subject, First or Second is not used and is listed in **Excluded rows** with the reason.

## Example

`docs/examples/Bland-Altman-ripetute.alab`: glucose in mg/dl measured with methods A and B on 6 patients at several visits, 14 complete pairs (one incomplete row is left out).

| | Value |
|---|---:|
| Bias (A − B) | 4.57 mg/dl |
| Within-subject variance | 3.41 |
| Between-subject variance | 5.24 |
| Total SD | 2.94 |
| 95% limits of agreement | −1.19 to 10.33 mg/dl |
| Bootstrap 95% CI of the bias | 2.75 to 6.07 |

Method A reads on average 4.6 mg/dl higher than B, and for a new patient measured once with both methods the difference is expected between −1.2 and 10.3 mg/dl. Whether that is acceptable depends on the clinical use, not on the statistics.

## How it is computed

The model is the one of Bland and Altman (2007) for a quantity that may change between occasions: each difference is bias + subject effect + within-subject error. Subject s has mₛ pairs with mean difference d̄ₛ; there are N pairs and g subjects.

| Quantity | Formula |
|---|---|
| Bias | mean of all N differences |
| MS within | sum of squared deviations from each d̄ₛ / (N − g) |
| MS between | Σ mₛ (d̄ₛ − bias)² / (g − 1) |
| m₀ | (N² − Σ mₛ²) / ((g − 1) N) |
| Within-subject variance | MS within |
| Between-subject variance | (MS between − MS within) / m₀, set to 0 if negative |
| Limits of agreement | bias ± z · √(within + between), with z = 1.96 for 95% |

When the between-subject estimate comes out negative it is set to 0; the sheet keeps the raw value and says **At boundary (set to 0)**.

The limits say where the difference of **one new pair on one new subject** should fall. They are not confidence intervals.

With **Log ratio**, bias and limits are given as ratios First / Second (and also on the log scale); the variances stay on the log scale. Zero and negative values are refused in this mode.

**Subject bootstrap.** Subjects are resampled with replacement, each with all its pairs, and the whole calculation is repeated. The percentile intervals show how uncertain the bias and the limits are with this number of subjects; they do not widen the limits. A replicate where every drawn subject has only one pair cannot estimate the within-subject variance and is skipped. If fewer than 90% of the replicates are usable, the intervals stay empty with a note.

## Results

* **Agreement**: bias, the two variances, the limits, all the intermediate values (MS, degrees of freedom, m₀, z), the bootstrap intervals and a note.
* **Subjects**: for each subject the number of pairs, the mean difference and the within-subject SD.
* **Pairs**: each pair used, with its source row, mean of the two methods and difference.
* **Excluded rows**: only when something was left out.

## Graphs

* **Pairs**: each pair at the mean of the two methods (geometric mean with Log ratio) against the difference, with the bias, the limits, the zero line and, with the bootstrap, shaded intervals.
* **Subject diagnostics**: each subject's within-subject SD against its mean value, with the pooled SD. Use it to see whether the spread grows with the size of the measurement.

## Reading the result

* The model assumes a bias that is the same across the range, roughly normal subject effects and errors, and the same within-subject variance for every subject.
* If the Pairs graph fans out, or the within-subject SD grows with the value, the error is proportional: try **Log ratio**.
* If the differences trend with the size of the measurement, the bias is not constant and the limits mix different biases.
* Narrow limits alone do not prove two methods are interchangeable. Decide beforehand what difference is acceptable and compare the limits with it.

## Reference

Bland JM, Altman DG. Agreement between methods of measurement with multiple observations per individual. *J Biopharm Stat* 2007;17:571–582. [doi:10.1080/10543400701329422](https://doi.org/10.1080/10543400701329422)
