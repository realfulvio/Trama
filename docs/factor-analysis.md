# Exploratory factor analysis

Choose **Data Exploration and Summary → Exploratory factor analysis** (right after principal component analysis) when several numeric variables should depend on a few common latent factors and you want to estimate how much each variable depends on each factor. Estimation is maximum likelihood on the correlation matrix, as in R's `factanal`; rotation is Varimax or none. Unlike [PCA](pca-reports.md), the model splits each variable into a common part (communality) and a part of its own (uniqueness).

The sheet is only read: the analysis changes no cell.

## An example

`esempio-iniziale.alab` (source `tests/data/factor_analysis/`; in the portable build `docs/examples/analisi-fattoriale.alab` already holds the analyses) has three sheets:

- `due-fattori`: 240 rows, six variables built from two factors.
- `un-fattore`: 125 rows, five variables with one factor; rows r002 and r124 have no X1 and are omitted.
- `singolare`: the `Copia` column repeats X1, so the correlation matrix is singular and the analysis is refused before any estimate.

With `due-fattori`, 2 factors and Varimax:

| Variable | Factor 1 | Factor 2 | Uniqueness |
|---|---|---|---|
| X1 | 0.9374974953115431 | 0.00847632682523708 | 0.12102659841208481 |
| X2 | 0.8075702516137955 | 0.006730014821745666 | 0.34778499329738766 |
| X3 | −0.8124017476610244 | 0.06994867342041759 | 0.335110582298377 |
| X4 | −0.03190547991248306 | 0.8102643205174542 | 0.3424537705957981 |
| X5 | 0.12719511420464555 | −0.7846227256137188 | 0.36818858092048934 |
| X6 | 0.05350582090504191 | 0.5974717024101279 | 0.6401646854100257 |

Goodness of fit: χ² = 0.4531355525928126 on 4 degrees of freedom, p = 0.9778999320172015. Overall KMO 0.7096938543110494; Bartlett χ² = 624.1795612346021 on 15 degrees of freedom.

With `un-fattore` and 1 factor: 123 rows used, 2 omitted, χ² = 2.5305513488662275 on 5 degrees of freedom, p = 0.7718871125509307.

R gives the same values with `factanal(..., rotation = "varimax")` (`oracolo.R` in the same folder). Uniquenesses agree with R within 4·10⁻⁷; loadings are within the package tolerances (absolute 5·10⁻⁶, relative 5·10⁻⁵) after the ordering and signs described below.

## Data

One row per observation, one column per variable. On the **Variables** page:

| Field | Meaning |
|---|---|
| Variables | At least 4 numeric columns. The dialog proposes every numeric column of the sheet. |
| Row identifier (optional) | A column with a name for each row, shown in the scores and omitted rows sheets. The dialog proposes a leading text column whose values are all different. |

A row enters the calculation only if it has a finite number in **every** chosen variable. An empty, excluded, text or non-finite cell omits the whole row, which appears in the **omitted rows** sheet with its source row, its row identity (`base:N`, the same one other linked sheets use), its identifier and the reason (for example "X1 missing"). If you exclude the whole row, the identifier is excluded too: the row stays recognisable by its source row and identity.

Before any estimate the dialog refuses:

- fewer than 4 variables, or no more complete rows than variables;
- a constant column;
- a singular correlation matrix: the message gives the rank and, when there is one, the pair of perfectly correlated columns;
- a number of factors for which the degrees of freedom ((p − k)² − p − k) / 2 are negative. A note under the field says how many factors the chosen variables allow at most.

With zero degrees of freedom the model is estimated and published, but there is no χ² test: p stays empty and a note explains why.

## Model page

| Field | Meaning |
|---|---|
| Factors | k ≥ 1, within the identification limit given by the note. |
| Rotation | **Varimax** (default) or **None**. With one factor there is nothing to rotate. |
| Varimax tolerance | Shown only with Varimax. Default 1e-05, as in R's `varimax`; values in (0, 0.01] are accepted. |
| Factor scores | Adds the scores sheet, one row per used observation. |
| Show scree plot | Creates the linked eigenvalue graph. |

## Calculation

**Estimate.** Trama minimizes `factanal`'s maximum likelihood discrepancy over the uniquenesses Ψ, with L-BFGS-B and bounds 0.005 ≤ ψ ≤ 1. Unrotated loadings come from the eigenvectors of Ψ^−½ R Ψ^−½. The search starts from five fixed points (R's start (1 − k/2p)/diag(R⁻¹), then 0.3, 0.6, 0.9 and half of R's start) and keeps the best: the same data always give the same result. No pseudoinverse and no perturbation of the data are used.

The outcomes are separate statuses in the **model fit** sheet:

- **OK**;
- **Uniqueness at the lower bound**: at least one ψ equals 0.005 (Heywood case); the "At lower bound" column of the loadings sheet says which;
- **Ill-conditioned correlation matrix**: condition number above 10⁸; the result is there, but read it with care;
- no start converges: the analysis publishes nothing and the message says so.

**Test.** χ² = (n − 1 − (2p + 5)/6 − 2k/3) · minimum discrepancy, on ((p − k)² − p − k) / 2 degrees of freedom, the same Bartlett correction as `factanal`.

**Varimax.** Orthogonal rotation with Kaiser normalization. With the default tolerance the iterations stop when the criterion grows by less than 1e-05 in relative terms, exactly as R's `varimax`: this keeps the numbers comparable with R. That rule stops a little before the maximum of the criterion: in `due-fattori` fully converged loadings differ by up to 0.006 (44 iterations at 1e-05, 157 at 1e-10). If you need the maximum, choose a smaller tolerance, for example 1e-10.

**Order and signs.** Factors are ordered by decreasing sum of squared loadings (ties follow column order); in each factor the loading with the largest absolute value is positive. Scores and the rotation matrix follow the same order and signs.

**Scores.** Thomson's regression method: scores = Z · R⁻¹ Λ, with Z the standardized data of the used rows.

## Results

| Sheet | Contents |
|---|---|
| loadings | Loadings per factor, communality, uniqueness and the lower bound flag. |
| factor variance | Sum of squared loadings, proportion of variance and cumulative proportion per factor. |
| model fit | Rows used and omitted, variables, factors, rotation, discrepancy, χ², degrees of freedom, p, starts, Varimax iterations, condition number, status. |
| sampling adequacy | KMO per variable and overall. |
| Bartlett sphericity | χ², degrees of freedom, p. |
| eigenvalues | Eigenvalues of R, proportion and cumulative proportion: the data of the scree plot. |
| observed, reproduced, residual correlations | R, ΛΛ' + Ψ and their difference. |
| rotation matrix | Varimax only: the matrix from the published unrotated loadings to the rotated ones. |
| factor scores | When requested: source row, identity, identifier and one score per factor. |
| omitted rows | Only when there are any. |
| settings | The recipe, the method and the reference. |

Every digit shows on screen; Copy and Export write the stored values at full precision.

## Scree plot

The linked graph shows the eigenvalues of the correlation matrix, a dashed line at eigenvalue 1 and a vertical line after the model's number of factors. It is drawn only from the stored eigenvalues: opening it, changing its title or format, exporting it to PNG, SVG or PDF or placing it in a layout does not repeat the estimate.

## Recalculation and reopening

Each estimate stays in memory, keyed by the correlation matrix, the number of rows and the number of factors. Changing the rotation, the tolerance or the scores does not repeat the maximum likelihood fit. A cell edit or a row exclusion changes the matrix and makes a new estimate; Undo and Redo return to estimates already made without recomputing them. A saved project reopens with the same tables.

The estimate can be stopped with **Cancel** in the status bar: a cancelled calculation leaves no partial results.

## Performance

On 50,000 rows × 12 variables with k = 3, Varimax and scores (`python tests/bench_factor_analysis.py`, Linux container): correlation and checks 0.045 s, estimate 0.036 s, sheets with scores 0.37 s, scree plot with PNG 0.11 s; one estimate in total, none when repeating with a rotation change.

## References

- Lawley D. N., Maxwell A. E. *Factor Analysis as a Statistical Method*, 2nd ed. Butterworths, 1971.
- Jöreskog K. G. Some contributions to maximum likelihood factor analysis. *Psychometrika* 32 (1967) 443–482.
- Kaiser H. F. The varimax criterion for analytic rotation in factor analysis. *Psychometrika* 23 (1958) 187–200.
- R Core Team, `stats::factanal` and `stats::varimax`.

## Not included

Oblique rotations (Promax, Oblimin), principal axis or minimum residual estimation, polychoric correlations, Bartlett scores, parallel analysis to choose k.
