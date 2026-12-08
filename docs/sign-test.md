# Exact sign test

Choose **Analyze → Exact sign test…** (in the analysis window it is under **Group Comparison**, right after Wilcoxon) when all you need to know is whether the values fall above or below a threshold more often, with no assumption about the shape of the distribution. It works on a single column or on two paired columns, and the p value comes from the exact binomial distribution.

The worksheet is only read: the analysis never changes a cell.

## An example

`docs/examples/Test-esatto-dei-segni.alab` holds the three sheets used below (source `tests/data/sign_test/dati/`), a `bordi` sheet with an empty column, an infinity and one excluded member of a pair, and the analyses already set up.

The `coppie` sheet has ten subjects measured before and after a treatment. Row 9 has no *Dopo* value and row 10 has no *Prima*: both are left out and listed among the omitted rows with their reason.

| ID | Prima | Dopo |
|---|---|---|
| 1 | 11 | 9 |
| 2 | 12 | 12 |
| 3 | 13 | 15 |
| 4 | 14 | 18 |
| 5 | 15 | 20 |
| 6 | 16 | 22 |
| 7 | 17 | 26 |
| 8 | 18 | 28 |
| 9 | 19 | |
| 10 | | 20 |

With **Paired columns**, First = `Prima`, Second = `Dopo` and δ = 0, Z = Dopo − Prima is −2, 0, 2, 4, 5, 6, 9, 10 on the eight complete rows: 6 positive, 1 negative, 1 tied, so M = 7.

| Analysis | n | + | − | tied | Median | 95% CI | Coverage | two-sided p | greater p | less p |
|---|---|---|---|---|---|---|---|---|---|---|
| `segni`, one sample, δ = 0 | 10 | 7 | 2 | 1 | 2.5 | [−1, 7] | 0.978515625 | 0.1796875 | 0.08984375 | 0.98046875 |
| `coppie`, δ = 0 | 8 | 6 | 1 | 1 | 4.5 | [−2, 10] | 0.9921875 | 0.125 | 0.0625 | 0.9921875 |
| `coppie`, δ = 2 | 8 | 5 | 2 | 1 | 4.5 | [−2, 10] | 0.9921875 | 0.453125 | 0.2265625 | 0.9375 |
| `coppie`, columns swapped | 8 | 1 | 6 | 1 | −4.5 | [−10, 2] | 0.9921875 | 0.125 | 0.9921875 | 0.0625 |
| `piccoli`, one sample on `Piccolo` | 4 | 4 | 0 | 0 | 2.5 | unbounded | 1 | 0.125 | 0.0625 | 1 |
| `piccoli`, one sample on `Pari` (all 0) | 4 | 0 | 0 | 4 | 0 | unbounded | 1 | — | — | — |

The same numbers are in `tests/data/sign_test/atteso.json`; `verifica.py` checks a JSON export against them and `oracolo.R` recomputes them with R's `binom.test`. In the last row M = 0: there is no sign to count, so no p is reported and the status says why.

## Data

**Data** page:

| Field | Meaning |
|---|---|
| Data layout | **One sample**: Z is the value of the column. **Paired columns**: Z = Second − First on the same row. |
| Values | The column for the one-sample case. |
| First, Second | The two columns of the pair. The same column in both is refused at once, in the dialog. |
| Row identifier (optional) | A column naming each row, copied into the detail and omitted-row tables. The dialog proposes a first column named `ID`, or a text column whose values are all different. |

A row is used only when it has a finite number (both numbers, for a pair). A blank, excluded, text or non-finite cell leaves the row out, and the reason names the column, for example "Dopo: missing" or "B: excluded". Values are never moved from one row to another to make a pair. When Second − First overflows the double-precision range the row is left out as "difference not representable (overflow)".

## Test and interval

**Test and interval** page:

| Field | Default | Meaning |
|---|---|---|
| Threshold δ | 0 | The value Z is compared with. A decimal comma is accepted. |
| Alternative | Two-sided | Two-sided, Greater (more Z above δ) or Less (more Z below δ). |
| Interval level (%) | 95 | Between 0 and 100, both excluded. |
| Row detail table | off | One row per worksheet row, with Z and its sign or the reason it was left out. |

The test counts the positives (Z > δ) and negatives (Z < δ) and sets the ties (Z = δ) aside. With M = positive + negative and B = positive:

- Greater: p = Pr(Bin(M, ½) ≥ B)
- Less: p = Pr(Bin(M, ½) ≤ B)
- Two-sided: p = min(1, 2 · min(greater, less))

There is no continuity correction and no normal approximation. For pairs, the sign of Second − First − δ is exact even when the floating-point difference rounds onto δ.

The median and the interval use all n complete values, ties included. The interval is [Z(k), Z(n−k+1)] with the largest k (at most n/2) such that 2 · Pr(Bin(n, ½) ≤ k − 1) ≤ 1 − level; the **Binomial coverage** column reports 1 − 2 · Pr(Bin(n, ½) ≤ k − 1), which can exceed the requested level because the binomial is discrete. When no k ≥ 1 is enough (with few values, as in the `piccoli` sheet with n = 4) the interval stays unbounded and says so. With many values equal to the median the real coverage can be higher than the one reported.

## Precision

Up to 10,000 signs the tails are computed with exact integers; up to 200,000 with exact binomial coefficients and a 192-bit fixed-point series, so the reported p is the correctly rounded exact value. Beyond that SciPy's binomial (Boost) is used, with a relative error of about 10⁻¹². The settings sheet states which path was taken.

When p is below the smallest normal double (about 2.2 · 10⁻³⁰⁸) Trama does not write p = 0: the status says so and **log10 p** still reports the value. On 50,000 pairs the calculation takes about 0.15 seconds, with or without the detail table.

## Results

- **Exact sign test**: one row with layout, threshold, n, M, positive, negative, tied, omitted rows, median, interval with rank k, requested level and binomial coverage, alternative, p, log10 p and p status.
- **Exact sign test omitted rows**: source row, identifier and reason (only when at least one row was left out).
- **Exact sign test rows**: the detail table, when turned on.
- **Exact sign test settings**: the choices made and a description of the method.

The tables export to CSV or JSON like any other. The analysis is saved in the project, reopens with the same choices and recalculates on its own when worksheet cells change (with Undo/Redo).
