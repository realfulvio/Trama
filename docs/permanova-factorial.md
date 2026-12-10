# Factorial PERMANOVA

Choose **Analyze → Factorial PERMANOVA…** (in the analysis window it is under **Data Exploration and Summary**, right after principal coordinates and PERMDISP). It extends the [one-factor PERMANOVA](permanova.md) to two crossed fixed factors: several numeric responses are analysed together through their Euclidean distances, as a multivariate linear model, and each effect is judged with a pseudo-F and permutations of residuals.

The one-factor PERMANOVA stays where it was and gives the same results as before. The worksheet is only read.

## An example

`docs/examples/PERMANOVA-fattoriale.alab` holds the delivered `fattoriale` worksheet (source `tests/data/permanova_factorial/dati/`), the synthetic `campi` worksheet (`tests/data/permanova_factorial/esempio-campi.csv`) and four calculated analyses.

| Sheet | Model | Comparison | Df | SS term | Pseudo-F | R² | p |
|---|---|---|---|---|---|---|---|
| fattoriale | A + B + A×B | omnibus (against 1) | 3, 5 | 134.27777777777797 | 10.409130060292862 | 0.8619828815977189 | 0.004629629629629629 exact (1 / 216) |
| fattoriale | A + B + A×B | A×B (against A + B) | 1, 5 | 18.681818181818194 | 4.344608879492601 | 0.11992607962650767 | 0.10185185185185185 exact (22 / 216) |
| fattoriale | A + B | omnibus (against 1) | 2, 6 | 115.5959595959598 | 8.630467571644058 | 0.7420568019712113 | 0.023148148148148147 exact (5 / 216) |
| fattoriale | A + B | A (against B) | 1, 6 | 112.81818181818187 | 16.846153846153854 | 0.7242251329269878 | 0.032407407407407406 exact (7 / 216) |
| fattoriale | A + B | B (against A) | 1, 6 | 4.0181818181818185 | 0.6000000000000001 | 0.025794319802879006 | 0.5509259259259259 exact (119 / 216) |
| campi | A + B + A×B, standardized | omnibus | 5, 37 | 112.64085838643288 | 62.394903517834265 | 0.8939750665589912 | 0.0001 Monte Carlo (automatic, B = 9,999, seed 2026) |
| campi | A + B + A×B, standardized | A×B | 2, 37 | 3.242284720358798 | 4.489979151483941 | 0.025732418415546018 | 0.0003 Monte Carlo (automatic) |
| campi | A + B, standardized | Concimazione (against Irrigazione) | 2, 39 | 71.08786314309285 | 83.49965258451984 | 0.5641893900245464 | 0.0001 Monte Carlo (B = 9,999, seed 2026) |
| campi | A + B, standardized | Irrigazione (against Concimazione) | 1, 39 | 28.322085378114426 | 66.53412228136284 | 0.22477845538186053 | 0.0001 Monte Carlo |

In `fattoriale` the three blocks hold three rows each, so the rows can be exchanged in 3!·3!·3! = 216 ways inside the blocks; every one is evaluated, the identity included. In `campi` the four plots hold 10 or 11 complete rows and the permutations within blocks are far beyond the exact limit, so Automatic switches to Monte Carlo and says so in the p method. Row c07 has no Fosforo: it is left out of every model and listed with the reason `Fosforo: missing`.

R with **vegan** 2.6.4 gives the same sums of squares, pseudo-F and R² (`adonis2` with `by = NULL`, `"margin"` and `"terms"`; script `tests/data/permanova_factorial/oracolo-vegan-esteso.R`, output in `riferimento-vegan.tsv`), with relative differences below 2·10⁻¹⁴. The permutation tails agree for the omnibus tests; for the single terms vegan permutes in a different way (see *Permutations* below), so its counts differ by design.

## Data page

| Field | Meaning |
|---|---|
| Responses | Two or more numeric columns, ticked in the wanted order. |
| Factor A, Factor B | Two different columns (text or numbers) with at least two levels each. Level values keep their type and their label. |
| Permutation block (optional) | Rows are exchanged only within each block. The block is not a term of the model. |
| Row identifier (optional) | A column that names the omitted rows. |

One mask is used for every model: a row enters only with a finite number in every response and a level of both factors (and of the block). The others go to the omitted-rows sheet with the column and the reason. Below the fields the dialog shows the complete rows, the count of every A × B cell, the blocks with the permutations they allow and the exact limit, before anything is calculated.

## Model and test page

| Field | Choices |
|---|---|
| Model | **With interaction: A + B + A×B** (default) or **Additive: A + B**, both with an intercept. |
| Distance | **Euclidean** on the worksheet values, or **Euclidean (standardized)**: each response centred and divided by its SD (divisor N − 1) on the rows used. A response that is constant on those rows is refused only with the standardized distance, where it cannot be scaled. |
| P value | **Automatic**: exact when the permutations within blocks fit 100,000, otherwise Monte Carlo. **Exact**: every permutation, the identity once. **Monte Carlo**: B random permutations. |
| Permutations, Seed | Monte Carlo and Automatic only: B from 99 to 1,000,000 (default 999), seed from 0 to 2⁶⁴ − 1. |

What is tested:

- **Additive model**: the omnibus test (A + B against the intercept), **A adjusted for B** (A + B against B) and **B adjusted for A** (A + B against A).
- **Model with interaction**: the omnibus test and **A×B** (A + B + A×B against A + B). Main effects are not tested in a model with interaction: their meaning depends on the coding when the interaction is present, so no p is given for them.

For each comparison, with Q the orthonormal basis of a design: SS term = ‖(Q_full Q_fullᵀ − Q_reduced Q_reducedᵀ) Y‖², SS residual = ‖(I − Q_full Q_fullᵀ) Y‖², SS total = ‖Y − Ȳ‖². Degrees of freedom are the ranks of the designs (so an empty cell or a confounded pair of factors is seen, not hidden). Pseudo-F = (SS term / Df term) / (SS residual / Df residual). **R² = SS term / SS total**: the share of the total sum of squares, not a partial R²; adjusted sums of squares need not add up to the total.

## Permutations

The test uses **Freedman–Lane** permutations of residuals: the reduced model is fitted, its residuals are permuted and added back to its fitted values, and the full and reduced models are fitted again on the result. The design matrices never move. This is not the label permutation of the one-factor PERMANOVA, and with an unbalanced design it gives different counts from it.

With a block, the residuals are exchanged only between rows of the same block. Exact: every combination of the permutations of each block, built as one product and enumerated once, with the identity counted. Monte Carlo: `numpy Generator(PCG64(seed))`, a fresh generator for each comparison, p = (extreme + 1) / (B + 1) with its Monte Carlo standard error; the seed, B and the count of extreme permutations are written in the result. A permutation is extreme when pseudo-F ≥ observed − 10⁻¹⁰ · max(1, observed), so that numerical ties are kept.

The p values rely on the exchangeability of the residuals of the reduced model, also when every permutation is enumerated: they are approximate and exact only in special cases. When the blocks allow no exchange at all (one row per block, for example) p stays blank and the status says why; the same happens when the full model fits every row exactly.

A large pseudo-F can also come from groups that are spread differently rather than placed differently. The dialog recalls it: [PCoA and PERMDISP](pcoa-permdisp.md) checks the dispersions.

## Designs that cannot be estimated

The design is checked before any permutation:

- **Factors confounded**: the cells with data split into separate groups, so the effect of A cannot be told apart from that of B (for example every level of B appears with a single level of A). The rank is lower than the model needs; the error is on Factor B and names the two columns.
- **Empty cells** with the interaction model: the combinations without complete rows are listed and the interaction model is refused; the additive model may still work.
- **No residual**: as many rows as the rank of the full model (for example one row per cell with interaction).
- **No variation**: every row identical in every response.

The delivered `rango-ridotto` worksheet is refused on Factor B for rank deficiency.

## Limits and performance

Everything comes from the N × responses matrix and from QR factorizations of the designs: no N × N matrix is built. The limits are checked before the start and a refused calculation is never subsampled:

| Quantity | Limit |
|---|---|
| Rows | 5,000,000 |
| Design columns of the largest model | 1,000 |
| QR work, N · columns² over the comparisons | 10¹⁰ |
| Permutation work, permutations · N · rank · responses over the comparisons | 2·10¹⁰ |
| Exact test | 100,000 permutations within blocks |

On 50,000 rows × 6 responses, 4 × 3 levels and 99 permutations the model with interaction takes about 1.5 s and the additive model about 2 s, with a peak below 70 MiB (`tests/bench_permanova_factorial.py`). Cancel stops the work within a fraction of a second and keeps no partial result.

## Result sheets

- **Factorial PERMANOVA model test**: the omnibus test.
- **Factorial PERMANOVA term tests**: A and B (additive model) or A×B (model with interaction).

Both have full and reduced model, N, Df term, Df residual, SS term, SS residual, SS total, pseudo-F, R² (SS term / SS total), p, the method used for p, permutations, extreme permutations, Monte Carlo SE, seed and status.

- **Factorial PERMANOVA design**: count of each A × B cell, and for each block its rows and the permutations it allows.
- **Factorial PERMANOVA omitted rows** (only when rows were left out): source row, identifier and reason.
- **Factorial PERMANOVA settings**: definitions, coding, comparisons, exchangeability, validity and the limits in force.

Every digit is shown; copies and exports use the full values.

Not part of this analysis: random or nested factors, more than two factors, covariates, pairwise comparisons, non-Euclidean distances.

References: Anderson M. J. (2001), *Austral Ecology* 26, 32–46; Anderson M. J. (2001), *Can. J. Fish. Aquat. Sci.* 58, 626–639; Freedman D., Lane D. (1983), *J. Bus. Econ. Stat.* 1, 292–298; Oksanen J. et al., R package vegan, `adonis2`.
