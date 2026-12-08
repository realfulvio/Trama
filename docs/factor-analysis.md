# Exploratory factor analysis

Choose **Data Exploration and Summary → Exploratory factor analysis** (right after principal component analysis) when several numeric variables should depend on a few common latent factors and you want to estimate how much each variable depends on each factor. Estimation is maximum likelihood on the correlation matrix, as in R's `factanal`; rotation is Varimax, Promax or none. An optional parallel analysis compares the eigenvalues with those of random data, to help choose the number of factors. Unlike [PCA](pca-reports.md), the model splits each variable into a common part (communality) and a part of its own (uniqueness).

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

### Correlated factors: Promax and parallel analysis

`docs/examples/Analisi-fattoriale-Promax.alab` (data in `tests/data/factor_promax/fattori-correlati.csv`) has 96 rows and six variables built from two correlated factors. Row F023 has no X4 and is omitted, so 95 rows are used. The saved analysis asks for 2 factors, Promax with power 4, scores, the scree plot and a parallel analysis with 499 simulations, 95th percentile, seed 144056.

Pattern (the loadings) and factor correlations:

| Variable | Factor 1 | Factor 2 | Uniqueness |
|---|---|---|---|
| X1 | 0.9443731956386907 | −0.03900040431164396 | 0.14990707813292434 |
| X2 | 0.8552876161894354 | −0.016595429896715426 | 0.28488258006210526 |
| X3 | −0.8370165631865311 | −0.04704071510766031 | 0.2509341896566089 |
| X4 | −0.04157803996102246 | 1.0213528324492427 | 0.005 |
| X5 | 0.04940421886740131 | 0.8433872073981382 | 0.23730714509584153 |
| X6 | −0.03420447565937286 | −0.6816794450465447 | 0.5067510642372383 |

Φ₁₂ = 0.5873980728600461. X4 sits at the lower bound 0.005 (a Heywood case; R's `factanal` stops there too), which is why its pattern loading goes above 1: in an oblique solution a pattern loading is a regression weight, not a correlation. The structure matrix gives the correlations, for X4 0.5583626455298122 and 0.9969299719028402. χ² = 7.099308663633488 on 4 degrees of freedom, p = 0.13073236344187322.

The parallel analysis finds one eigenvalue above the threshold: the second observed eigenvalue, 1.1416898564864137, stays below the 95th percentile of the simulated ones, 1.2762268099207734. The summary sheet says so (recommended factors 1, identified up to 3, factors in the model 2), but the model keeps the 2 factors you asked for: the recommendation is information, not a change of recipe.

`riferimento.R` in the same folder runs `factanal` and `promax` for powers 2 to 6, and `tests/factor_promax_check.py` compares: the fit is within 3·10⁻⁷ of R, and Promax applied to the same Varimax loadings agrees with R's `promax` to about 10⁻¹⁵.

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
| Rotation | **Varimax** (default), **Promax** or **None**. With one factor there is nothing to rotate. |
| Promax power | Shown only with Promax. A whole number from 2 to 6, default 4 as in R's `promax`. |
| Varimax tolerance | Shown with Varimax and Promax (Promax starts from Varimax). Default 1e-05, as in R's `varimax`; values in (0, 0.01] are accepted. |
| Factor scores | Adds the scores sheet, one row per used observation. |
| Show scree plot | Creates the linked eigenvalue graph. |

## Parallel analysis page

| Field | Meaning |
|---|---|
| Run the parallel analysis | Off by default. When it is off the fields below are hidden, nothing is simulated and the recipe keeps the values you typed. |
| Simulations | B, from 99 to 4,999, default 499. |
| Percentile | From 90 to 99, default 95. |
| Seed | A whole number from 0 to 2⁶⁴ − 1, default 0. The same seed gives the same thresholds. |

Before simulating, the dialog checks the work N · p · (p + 4) · B. Above 10¹¹ it refuses and says how many simulations the data allow at most, or that the rows are too many even for 99 simulations.

## Calculation

**Estimate.** Trama minimizes `factanal`'s maximum likelihood discrepancy over the uniquenesses Ψ, with L-BFGS-B and bounds 0.005 ≤ ψ ≤ 1. Unrotated loadings come from the eigenvectors of Ψ^−½ R Ψ^−½. The search starts from five fixed points (R's start (1 − k/2p)/diag(R⁻¹), then 0.3, 0.6, 0.9 and half of R's start) and keeps the best: the same data always give the same result. No pseudoinverse and no perturbation of the data are used.

The outcomes are separate statuses in the **model fit** sheet:

- **OK**;
- **Uniqueness at the lower bound**: at least one ψ equals 0.005 (Heywood case); the "At lower bound" column of the loadings sheet says which;
- **Ill-conditioned correlation matrix**: condition number above 10⁸; the result is there, but read it with care;
- no start converges: the analysis publishes nothing and the message says so.

**Test.** χ² = (n − 1 − (2p + 5)/6 − 2k/3) · minimum discrepancy, on ((p − k)² − p − k) / 2 degrees of freedom, the same Bartlett correction as `factanal`.

**Varimax.** Orthogonal rotation with Kaiser normalization. With the default tolerance the iterations stop when the criterion grows by less than 1e-05 in relative terms, exactly as R's `varimax`: this keeps the numbers comparable with R. That rule stops a little before the maximum of the criterion: in `due-fattori` fully converged loadings differ by up to 0.006 (44 iterations at 1e-05, 157 at 1e-10). If you need the maximum, choose a smaller tolerance, for example 1e-10.

**Promax.** Exactly R's `promax`: Varimax with Kaiser normalization (same tolerance), then the target Q = V·|V|^(m − 1) element by element, the least squares fit U = (VᵀV)⁻¹VᵀQ through a QR decomposition, columns rescaled with √diag((UᵀU)⁻¹), pattern Λ = V U. The factor correlations are Φ = (T⁻¹)(T⁻¹)ᵀ, with T the whole rotation from the unrotated loadings; the structure is Λ Φ. Φ is checked before publishing (symmetric, unit diagonal, positive semidefinite within 10⁻⁸) and published with its diagonal set to exactly 1. If V has rank below k (singular values below 10⁻⁷ times the largest, the tolerance of R's `lm.fit`) or UᵀU is singular, the analysis is refused with a message instead of publishing a rotation R would not give. With one factor nothing is rotated and Φ = 1.

**Order and signs.** Factors are ordered by decreasing sum of squared loadings (ties follow column order); in each factor the loading with the largest absolute value is positive. With Promax the order and signs are those of the Varimax solution it starts from, so the factors stay recognisable when you switch rotation. Scores and the rotation matrix follow the same order and signs.

**Scores.** Thomson's regression method: scores = Z · R⁻¹ Λ for orthogonal factors, Z · R⁻¹ Λ Φ for Promax, with Z the standardized data of the used rows.

**Variance with correlated factors.** With Promax the factors overlap, so their sums of squares do not add up to the common variance. The factor variance sheet gives, for each factor, the sum of squared structure loadings (the variance the factor explains taken alone), the sum of squared pattern loadings and the proportion of the factor alone; there is no cumulative proportion. The common variance sheet gives the total common variance (the sum of communalities, diag(Λ Φ Λᵀ)), its proportion of the total, the sum of the factors taken alone and the overlap, the difference between the last two.

**Parallel analysis.** Horn's method on the eigenvalues of the Pearson correlation matrix (not the reduced one), with the same complete rows N and variables p as the model. Each of the B simulations draws an N × p matrix of independent standard normal values from its own PCG64 stream (`SeedSequence(seed).spawn(B)`), so simulation b does not depend on B: the first 499 of 999 simulations are those of 499. Rows are drawn in blocks of 2¹⁸ values and the correlation is accumulated block by block, so memory stays small with many rows. The threshold of each component is the chosen percentile of its simulated eigenvalues, with linear interpolation (R's `quantile` type 7). The recommendation is the number of leading components whose observed eigenvalue is above the threshold, stopping at the first one that is not. When it exceeds the identification limit the summary shows both and a notice says so; when it is 0 a notice says so as well. Results are the same on every computer up to the last digit or so, because the linear algebra library can change the rounding.

## Results

| Sheet | Contents |
|---|---|
| loadings | Loadings per factor (the pattern with Promax), communality, uniqueness and the lower bound flag. |
| structure matrix | Promax only: correlations of the variables with the factors (Λ Φ). |
| factor correlations | Promax only: Φ. |
| factor variance | Sum of squared loadings, proportion of variance and cumulative proportion per factor; with Promax the quantities described above. |
| common variance | Promax only: total common variance, proportion, sum of the factors alone, overlap. |
| model fit | Rows used and omitted, variables, factors, rotation, discrepancy, χ², degrees of freedom, p, starts, Varimax iterations, condition number, status. |
| sampling adequacy | KMO per variable and overall. |
| Bartlett sphericity | χ², degrees of freedom, p. |
| eigenvalues | Eigenvalues of R, proportion and cumulative proportion: the data of the scree plot. |
| parallel analysis | When requested: observed eigenvalue, simulated mean, threshold and whether it is above, per component. |
| parallel analysis summary | When requested: rows, variables, simulations, percentile, seed, recommended factors, identification limit, factors in the model and a note. |
| observed, reproduced, residual correlations | R, Λ Φ Λ' + Ψ (Φ = I without Promax) and their difference. |
| rotation matrix | Varimax and Promax: the matrix from the published unrotated loadings to the rotated ones. |
| factor scores | When requested: source row, identity, identifier and one score per factor. |
| omitted rows | Only when there are any. |
| settings | The recipe, the method and the reference. |

Every digit shows on screen; Copy and Export write the stored values at full precision.

## Scree plot

The linked graph shows the eigenvalues of the correlation matrix, a dashed line at eigenvalue 1 and a vertical line after the model's number of factors. With the parallel analysis it adds the threshold curve, in orange, labelled with the percentile and the number of simulations. It is drawn only from the stored values: opening it, changing its title or format, exporting it to PNG, SVG or PDF or placing it in a layout does not repeat the estimate.

## Recalculation and reopening

Each estimate stays in memory, keyed by the correlation matrix, the number of rows and the number of factors. Changing the rotation, the Promax power, the tolerance or the scores does not repeat the maximum likelihood fit. Simulations are kept apart, keyed by N, p, B and seed (the last four sets): changing the percentile, the rotation or the number of factors does not simulate again, and neither does turning the parallel analysis off and on. A cell edit or a row exclusion changes the matrix and makes a new estimate; Undo and Redo return to estimates already made without recomputing them. A saved project reopens with the same tables.

The estimate and the simulations run in the background with a progress bar (simulation b of B) and can be stopped with **Cancel** in the status bar: a cancelled calculation leaves no partial results and no partial simulations in memory.

## Performance

On 50,000 rows × 12 variables with k = 3, Varimax and scores (`python tests/bench_factor_analysis.py`, Linux container): correlation and checks 0.045 s, estimate 0.036 s, sheets with scores 0.37 s, scree plot with PNG 0.11 s; one estimate in total, none when repeating with a rotation change.

Promax and parallel analysis (`python tests/bench_factor_promax.py`, same container):

| Case | Estimate + Promax | Simulation | Peak memory | Percentile and rotation change | Cancel |
|---|---|---|---|---|---|
| 20,000 rows × 12 variables, k = 3, B = 199 | 0.020 s | 0.77 s | 2.0 MiB | 0.12 s, no fit, no simulation | 0.2 ms |
| 96 rows × 6 variables, k = 2, B = 1,999 | 0.014 s | 0.33 s | 0.8 MiB | 0.023 s, no fit, no simulation | 0.4 ms |

## References

- Lawley D. N., Maxwell A. E. *Factor Analysis as a Statistical Method*, 2nd ed. Butterworths, 1971.
- Jöreskog K. G. Some contributions to maximum likelihood factor analysis. *Psychometrika* 32 (1967) 443–482.
- Kaiser H. F. The varimax criterion for analytic rotation in factor analysis. *Psychometrika* 23 (1958) 187–200.
- Hendrickson A. E., White P. O. Promax: a quick method for rotation to oblique simple structure. *British Journal of Statistical Psychology* 17 (1964) 65–70.
- Horn J. L. A rationale and test for the number of factors in factor analysis. *Psychometrika* 30 (1965) 179–185.
- R Core Team, `stats::factanal`, `stats::varimax`, `stats::promax` and `stats::quantile`.

## Not included

Other oblique rotations (Oblimin, Geomin), principal axis or minimum residual estimation, polychoric correlations, Bartlett scores, parallel analysis on the reduced correlation matrix or on resampled data.
