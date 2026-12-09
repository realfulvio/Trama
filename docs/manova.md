# MANOVA

Choose **Analyze → MANOVA…** (in the analysis window it is under **Group Comparison**, right after ANCOVA) to test whether two to ten numeric responses, taken together, differ between the levels of one or two fixed factors, with up to two covariates. Each term of the model gets one multivariate test instead of one ANOVA per response.

The worksheet is only read: the analysis never changes a cell.

## An example

`docs/examples/MANOVA.alab` holds the two sheets used below (source `tests/data/manova/dati/`) and three analyses already set up.

The `fattoriale` sheet has 45 rows: an identifier `id`, two factors `Gruppo` (G1, G2, G3) and `Regime` (R1, R2), a covariate `Dose` and three responses `R1`, `R2`, `R3`. Row 15 (`M015`) has no `R3`, so it is left out of every analysis that uses `R3` and listed in the omitted rows as "R3: missing". 44 rows remain.

With Responses = R1, R2, R3, Factor A = Gruppo, Factor B = Regime, the interaction ticked and Covariates = Dose, the model is `R1, R2, R3 ~ Gruppo + Regime + Dose + Gruppo:Regime`, with 37 residual degrees of freedom. The Pillai–Bartlett trace of each term:

| Term | Df | Pillai | Approx. F | Num df | Den df | p |
|---|---|---|---|---|---|---|
| Gruppo | 2 | 0.83014427308227678 | 8.51535026736500988 | 6 | 72 | 5.3939467498e-07 |
| Regime | 1 | 0.58922195136906197 | 16.73472115225385792 | 3 | 35 | 6.5214298134e-07 |
| Dose | 1 | 0.60085791512268083 | 17.56269076942666985 | 3 | 35 | 3.9794936426e-07 |
| Gruppo:Regime | 2 | 0.43461807944389336 | 3.33172172543932765 | 6 | 72 | 0.00594667135496022 |

With Factor A alone (no Factor B, no covariate) Pillai for `Gruppo` is 0.76304877404527549, F = 8.22504836121113314 on 6 and 80 df.

The `collineari` sheet adds a column `Doppio_R1` equal to twice `R1`. Ticking R1, R2 and Doppio_R1 as responses is refused: the message names the two dependent responses and the dialog reopens on the Responses list, with no result.

The reference values are in `tests/data/manova/atteso.csv` (computed by R with `oracolo.R`); `verifica.py` checks an export of the tests sheet against them. `oracolo_casi.R` adds the cases without covariates, additive, reversed order of the responses, rescaled units and one factor with a covariate.

## Data

**Data** page:

| Field | Meaning |
|---|---|
| Responses (in order) | Tick 2 to 10 numeric columns. The tables keep the order of this list; **Up** and **Down** move the selected row. A column used as a covariate cannot also be a response: ticking it in one list unticks it in the other. |
| Row identifier (optional) | A column naming each row, copied into the omitted-rows sheet. |

Below the fields a preview reads the worksheet and says how many rows enter the analysis, the number of complete rows in each cell of the factors, any combination left with no complete row, the first omitted rows and the model.

One row is one observation. A row enters the analysis only when every chosen response, factor and covariate is valid: a blank, excluded, non-numeric or non-finite cell leaves the row out, and the **MANOVA omitted rows** sheet lists it with its reason (for example "R3: missing" or "Dose: excluded"). View filters only change the rows shown; the analysis reads the whole worksheet and its exclusions.

## Model

**Model** page:

| Field | Default | Meaning |
|---|---|---|
| Factor A | proposed | A fixed factor with at least 2 levels (at most 50). The dialog proposes the first text columns with repeated values. |
| Factor B (optional) | proposed | A second fixed factor, or None. It must be a different column. |
| Interaction A × B | ticked | Only with two factors. With the interaction every combination of levels needs at least one complete row; without it the model is additive. |
| Covariates (optional, up to 2) | none | Numeric columns, entered additively and centred on the mean of the rows used (the centre is reported in the settings). |
| Test statistic | Pillai–Bartlett trace | Pillai–Bartlett, Wilks' lambda, Hotelling–Lawley, Roy's largest root, or all four. |
| E and H matrices | Not shown | Adds a sheet with E and the H of each term, as sums of squares and products or divided by their degrees of freedom. |

Levels are kept by value and type: the text `1` and the number 1 are two different levels, 1 and 1.0 are the same.

Changing only the statistic or the matrices reuses the fit already computed: the matrices are not calculated again.

## Method

The responses are fitted together by ordinary least squares on the complete rows. Factors use sum-to-zero contrasts (level j minus the last level); interaction columns are the products of the factor columns.

Each term is tested by comparing the full model with the model without the columns of that term, all other columns kept, also when the interaction is present (the usual type III comparison). E is the residual matrix of the full model, H the increase of the residual matrix when the term is removed. The roots of E⁻¹H come from the Cholesky factor of E, obtained from a QR decomposition of the design and the responses, and from triangular solves; no matrix of all rows against all rows is built. With p responses, q degrees of freedom of the term and roots λ:

| Statistic | Value |
|---|---|
| Pillai–Bartlett | V = Σ λ/(1 + λ) |
| Wilks | Λ = Π 1/(1 + λ) |
| Hotelling–Lawley | U = Σ λ |
| Roy | θ = max λ |

The F approximations are those of R `summary.manova` and `anova.mlm` (Rao's F for Wilks). For Roy with q > 1, F is an upper bound and p a lower bound: the Note column says so. When an approximation has no positive denominator degrees of freedom, or is not defined for those degrees of freedom, the statistic is still shown and F, df and p stay empty, with the reason in the Note column of the same row. A p smaller than 5e-324, the smallest number a double can hold, is shown as 0 and the Note says so.

### What is refused

The analysis stops with a message on the field to fix, and publishes nothing, when:

- a response is constant on the rows used, or the responses are linearly dependent after the model (E would be singular): **Responses**;
- a factor has fewer than 2 levels on the rows used, or more than 50: the factor field;
- with the interaction, a combination of levels has no complete row; without it, the two factors are confounded: **Interaction A × B** or **Factor B**;
- a covariate is constant or a combination of the factors: **Covariates**;
- the residual degrees of freedom are fewer than the number of responses: **Responses**.

Rank checks use a pivoted QR of the columns scaled to unit length and the singular values of the residual responses scaled the same way, with relative tolerance 1e-9, so multiplying a response or a covariate by a constant does not change the outcome.

## Results

| Sheet | Content |
|---|---|
| MANOVA tests | One row per term and statistic: Df of the term, value, approximate F, numerator and denominator df, p, note. |
| MANOVA cell statistics | For each cell of the factors and each response: n, mean and standard deviation, then the same for all rows used. |
| MANOVA matrices | Only when asked: E and the H of each term, one row per response with its unit (taken from a trailing `(unit)` or `[unit]` in the column name). |
| MANOVA omitted rows | Source row, identifier and reason of every row left out. |
| MANOVA settings | Responses, factors, covariates and their centre, levels, rows used, residual df, the test type, contrasts, approximations, rank check and references. |

Every digit of the stored values is shown, and **Copy** takes them all. The analysis is saved in the `.alab` project and recalculated when the data change; **Cancel** during the calculation keeps the previous result.

## Not covered

Repeated measures, random effects, post hoc comparisons, diagnostic plots, interactions with covariates, more than two factors.

## References

Rencher A. C., Christensen W. F. *Methods of Multivariate Analysis*, 3rd ed. Wiley 2012, chapter 6. R Core Team, `stats::summary.manova` and `stats::anova.mlm`.
