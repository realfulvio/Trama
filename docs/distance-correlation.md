# Distance correlation

Choose **Data Exploration and Summary → Distance correlation** (right after Partial correlation) to ask whether two groups of numeric variables are **dependent in any way**, not only along a straight line. Distance correlation (Székely, Rizzo and Bakirov 2007) compares the distances between rows in the X block with those in the Y block: in the population it is 0 only when the blocks are independent, and each block may hold several columns.

The worksheet is only read: the analysis changes no cell.

## Pearson's r does not see a parabola

In the `non-lineare` sheet Y is exactly X². The dependence is complete but symmetric, so Pearson's r is 0. Distance correlation sees it: **dCor = 0.5053197494397452** on 7 rows. With so few rows the exact test over all 5,040 permutations gives **p = 0.573015873015873** (2,888 permutations at least as extreme): the value describes the data, the test says 7 points cannot rule out chance.

## Example

`docs/examples/Correlazione-di-distanza.alab` (source `tests/data/distance_correlation/`) holds the four delivered sheets and the five analyses already calculated.

| Case | Blocks | Scale | Statistic | N | Value | Exact test |
|---|---|---|---|---|---|---|
| non-lineare | X / Y | original | dCor | 7 | 0.5053197494397452 | p = 0.573015873015873 (2,888 / 5,040) |
| multivariata | X1, X2 / Y1, Y2 | original | dCor | 7 | 0.7925930652426291 | p = 0.1111111111111111 (560 / 5,040) |
| multivariata | X1, X2 / Y1, Y2 | z-scores | dCor | 7 | 0.8149726112857301 | p = 0.14801587301587302 (746 / 5,040) |
| negativa | X / Y | original | bias-corrected dCor² | 6 | −0.42857142857142855 | p = 1 (720 / 720) |
| costante | X / Y | original | dCor | 5 | not estimable (X constant) | not run |

Row m8 of `multivariata` has no X2: it is omitted and listed with the reason `X2: missing`.

The same values come from the delivered oracle (`oracolo.py`) and from R with **energy** 1.7.11 (`oracolo-energy.R`, results in `riferimento-energy.tsv`: `dcov`, `dcor` for the classical statistic, `dcovU`, `bcdcor` for the corrected one), within 10⁻¹², also on a 300-row file with a block shifted by 5·10⁴. One intended difference: for a constant block energy returns dCor = 0, Trama reports *not estimable* because dVar² = 0 and the ratio is undefined.

## Variables page

| Field | Meaning |
|---|---|
| X variables | Numeric columns of the first block, ticked in the wanted order (arrows reorder them). |
| Y variables | Columns of the second block. A column cannot be in both blocks. |
| Row identifier | Optional text column that names the omitted rows. |

Only rows complete in **all** columns of both blocks are used; the others (blank, text, non-finite or excluded cell) go to the omitted-rows sheet with column and reason. Below the fields a note shows how many complete rows there are and whether the estimate and the test are within the limits, before OK.

## Statistic and test page

| Field | Choices |
|---|---|
| Scale | **Original**: Euclidean distances on the worksheet values. **Z-scores (complete cases)**: each column standardised with the mean and SD (N − 1) of the rows used, for columns in different units. A constant column with z-scores is a field error. |
| Statistic | **dCor (classical)**: double centring, divisor N², value between 0 and 1. **Bias-corrected dCor² (U-centred)**: unbiased estimator with divisor N(N − 3), may be negative (about 0 under independence); needs N ≥ 4. |
| Permutation test | **None**, **Exact** (all N! permutations of the Y block rows; identical rows count separately) or **Monte Carlo** (p = (extreme + 1) / (B + 1), with the standard error and the 99% Clopper–Pearson interval of the extreme share). |
| Permutations, Seed | Monte Carlo only: B from 199 to 100,000 (default 1,999), seed from 0 to 2⁶⁴ − 1. The same seed gives the same permutations. |
| Scatter plot | One column per block only: X against Y on the rows used, dCor in the title; points are linked to the worksheet rows. |

A permutation is *extreme* when its dCov² is at least the observed one, with a relative tolerance of 2⁻³⁶ so numerical ties are kept.

## Limits and performance

The estimate never builds an N × N matrix: distances are computed in blocks of rows over two passes with compensated sums. Limits are checked **before** the calculation starts, and a refused calculation is never subsampled:

| Calculation | Limit |
|---|---|
| Estimate | N² · (X columns + Y columns) ≤ 2.5·10⁹ (about 35,000 rows with one column per block) |
| Permutation test | N ≤ 3,000 (both centred matrices kept in memory) |
| Exact test | N! ≤ 362,880 and N! · N² ≤ 3·10⁷ (at most 9 rows) |
| Monte Carlo | B · N² ≤ 2.5·10⁹ |

The test can be cancelled at any time and leaves no partial result. Changing only the graph does not recompute the estimate or the test. Timings and memory (1,000, 5,000, 50,000 rows) are in `tests/bench_distance_correlation.py`.

## Result sheets

- **Distance correlation**: blocks, N, omitted rows, scale, statistic, dCov², dVarX², dVarY², dCor or bias-corrected dCor², status.
- **Distance correlation test**: method, permutations, extreme, p, tail rule, Monte Carlo SE and interval, seed.
- **Variables**, **Omitted rows**, **Settings** (with the limits in force).

Every digit is shown; copies and exports use the full values.

References: Székely G. J., Rizzo M. L., Bakirov N. K. (2007), *Annals of Statistics* 35, 2769–2794; Székely G. J., Rizzo M. L. (2014), *Annals of Statistics* 42, 2382–2412 (bias-corrected version).
