# PERMANOVA

Choose **Data Exploration and Summary → PERMANOVA** (right after distance correlation) to ask whether two or more groups differ on **several responses at once**, without assuming multivariate normality. One-factor PERMANOVA (Anderson 2001) splits the squared distances between rows into a between-group and a within-group part, as in an ANOVA, and judges the pseudo-F by permuting the group labels.

The worksheet is only read: the analysis changes no cell.

## An example

`docs/examples/PERMANOVA.alab` (source `tests/data/permanova/`) holds the delivered `blocchi` worksheet, the synthetic `tre-gruppi` worksheet and seven calculated analyses.

| Sheet | Distance | Block | N | Pseudo-F | R² | p | Assignments |
|---|---|---|---|---|---|---|---|
| blocchi | Euclidean | Blocco | 6 | 11.222222222222223 | 0.7372262773722629 | 0.25 exact (2 / 8) | 8 |
| blocchi | Bray–Curtis | Blocco | 6 | 10.21867110050786 | 0.7186797576422506 | 0.25 exact (2 / 8) | 8 |
| blocchi | Euclidean | none | 6 | 11.222222222222223 | 0.7372262773722629 | 0.1 exact (2 / 20) | 20 |
| tre-gruppi | Euclidean | Blocco | 12 | 41.04545454545455 | 0.9011976047904192 | 0.0007407407407407407 exact (6 / 8,100) | 8,100 |
| tre-gruppi | Euclidean (standardized) | none | 12 | 38.26632462488786 | 0.8947770228218016 | 0.00017316017316017316 exact (6 / 34,650) | 34,650 |
| tre-gruppi | Bray–Curtis | Blocco | 12 | 38.76121038341167 | 0.895980718983177 | 0.0007407407407407407 exact (6 / 8,100) | 8,100 |
| tre-gruppi | Euclidean | Blocco | 12 | 41.04545454545455 | 0.9011976047904192 | 0.0008 Monte Carlo (B = 9,999, seed 2026) | 8,100 |

In `blocchi` the three A/B pairs give only 8 distinct assignments of the labels within the blocks, the observed one included: two have a pseudo-F at least as large as the observed one, so p = 2/8. Without the block there are 20 assignments and p = 2/20. Row u13 of `tre-gruppi` has no Sp1: it is left out and listed with the reason `Sp1: missing`.

R with **vegan** 2.6.4 gives the same values (`adonis2` with the matrix of every non-identity permutation: the delivered `oracolo.R` and `oracolo-esteso.R`, results in `riferimento-vegan.tsv`), with relative differences below 4·10⁻¹⁶ on sums of squares, R², pseudo-F and p.

## Data page

| Field | Meaning |
|---|---|
| Responses | Two or more numeric columns, ticked in the wanted order (arrows to reorder). |
| Factor | The column that defines the groups (text or numbers); at least 2 levels and more rows than groups. |
| Block (optional) | The column that defines the **exchangeable** rows: the factor labels are permuted only within each block and the count of each group in each block stays the same. The block is not a term of the model. |
| Row identifier (optional) | A column that names the omitted rows. |

Only rows with a finite number in every response and a level of the factor (and block) are used; the others (blank, text, non-finite or excluded cell) go to the omitted-rows sheet with column and reason. Below the fields a note shows the complete rows, groups, blocks and the number of distinct label assignments before you press OK. A second note recalls that a **difference in dispersion** between groups can also make pseudo-F large.

## Options page

| Field | Choices |
|---|---|
| Distance | **Euclidean** on the worksheet values. **Euclidean (standardized)**: each response centred and divided by its SD (N − 1) on the rows used; a constant response is an error on the field. **Bray–Curtis**: Σ\|x − y\| / Σ(x + y) on the original values, which must not be negative; two rows that are all 0 have no dissimilarity. Both errors name the rows involved. |
| P value | **Automatic** (default): exact when the distinct assignments fit the limit, otherwise Monte Carlo, and the result says so (`Exact (automatic)` or `Monte Carlo (automatic: too many assignments for the exact test)`). **Exact**: every distinct assignment, the observed one included. **Monte Carlo**: B random permutations within the blocks. |
| Permutations, Seed | For Automatic and Monte Carlo: B from 99 to 1,000,000 (default 999), seed from 0 to 2⁶⁴ − 1. The same seed with the same data gives the same p. |

Sums of squares come from the squared distances: total SS = Σ_{i<j} d²_ij / N, residual SS = Σ_groups Σ_{i<j in the group} d²_ij / n_group, group SS = total − residual; pseudo-F = (group SS / (groups − 1)) / (residual SS / (N − groups)) and R² = group SS / total SS. An assignment is *extreme* when its pseudo-F is at least the observed one, with a tolerance of 2⁻³⁶ · total SS so that numerical ties are kept; the tail always includes the observed assignment. Exact: p = extreme / distinct assignments. Monte Carlo: p = (extreme + 1) / (B + 1), with its Monte Carlo standard error; each permutation draws N random keys from `numpy Generator(PCG64(seed))` and orders the labels of each block by their keys.

p stays blank, with the reason in the status, when the residual variance is zero (rows identical within every group) or when the labels have a single distinct assignment, for example when every block holds one group. When all rows are identical, pseudo-F and R² are blank too.

## Limits and performance

The Euclidean distance never builds the N × N matrix: the sums come from the group centroids. Bray–Curtis keeps one N × N matrix of squared distances and reuses it when only the seed or the permutations change. The limits are checked **before** the start and a refused calculation is never subsampled:

| Calculation | Limit |
|---|---|
| Euclidean, permutations | permutations · N · responses ≤ 2·10⁹ (50,000 × 6 with up to 6,666 permutations) |
| Bray–Curtis, matrix | N ≤ 5,000 (200 MB) and N² · responses ≤ 2.5·10⁹ |
| Bray–Curtis, permutations | permutations · N² · groups ≤ 2.5·10¹⁰ |
| Exact | at most 100,000 distinct assignments and 2·10⁹ operations |

The calculation can be cancelled at any time: no partial result is kept. Timings and memory are in the pull request and in `tests/bench_permanova.py`.

## Result sheets

- **PERMANOVA**: factor, block, distance, N, omitted rows, groups, blocks, pseudo-F, R², p, the method used for p, distinct assignments, permutations evaluated, extreme ones, Monte Carlo SE, seed and status.
- **PERMANOVA table**: groups, residual and total with degrees of freedom, sums and mean squares, R², pseudo-F and p.
- **PERMANOVA groups** (count per group), **PERMANOVA blocks** (count per group and distinct assignments of each block), **PERMANOVA omitted rows**, **PERMANOVA settings** (definitions, exchangeability, limits in force).

Every digit is shown; copies and exports use the full values.

The dispersion test (PERMDISP), pairwise comparisons and designs with more than one factor are not part of this analysis.

References: Anderson M. J. (2001), *Austral Ecology* 26, 32–46; McArdle B. H., Anderson M. J. (2001), *Ecology* 82, 290–297; Oksanen J. et al., R package vegan, `adonis2`.
