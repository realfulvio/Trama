# Heterogeneous covariances in the REML mixed model (CSH, ARH1, UN)

In **Analyze → Group Comparison → Mixed-effects model (REML) → Options → Covariance structure**, next to subject random effects and AR(1), there are three marginal models for a single within-subject factor (for example the visits):

| Structure | Covariance between visits i and j of one subject | Parameters |
|---|---|---|
| Heterogeneous compound symmetry (CSH) | SDᵢ·SDⱼ·ρ, one ρ between −1/(q−1) and 1 | q + 1 |
| Heterogeneous AR(1) for ordered visits (ARH1) | SDᵢ·SDⱼ·ρ^\|i−j\| on the positions of the confirmed order | q + 1 |
| Unstructured (UN) | any symmetric positive definite matrix | q(q+1)/2 |

q is the number of visits. Subjects are independent; there is no random intercept. With ARH1 a negative ρ stays negative at odd distances and positive at even ones.

## Data

The mixed-model formats with **one** within-subject factor apply: long tables (missing visits allowed) and wide repeated measures. Between-subject factors stay in the fixed effects. A subject may have at most one row per visit: repeated rows are reported on the Subject field, with the count and an example, before any calculation.

## Visit order

The **Visit order** list proposes the natural order (V1, V2, V10, V11 even when the worksheet rows are shuffled). Up and Down, or Alt+Up and Alt+Down, change it.

* **ARH1** uses the distance between positions, so confirm the order. A visit a subject skipped keeps its distance.
* **CSH** and **UN** do not depend on the order; it only sets the rows and columns of the tables and of the graph.

The note under the list gives the partial subjects, the responses left out and the test degrees of freedom (N − rank(X)). With UN it also lists the pairs of visits never observed in the same subject, whose covariance cannot be estimated.

## Estimation

REML with the cell means of the full factorial as fixed effects, estimated by GLS. Their covariance is (XᵀV⁻¹X)⁻¹ at the REML estimate. Means, comparisons and the Type III tests are **Wald tests with approximate residual df N − rank(X)**; Satterthwaite and Kenward–Roger stay with subject random effects.

The restricted log-likelihood follows `nlme::gls(method = "REML")`, so AIC = −2ℓ + 2k and BIC = −2ℓ + k·log(N − rank(X)), where k counts the fixed effects and the covariance parameters.

Subjects with the same visits and cells share sufficient statistics: the fit never builds an N × N matrix.

## Results

Besides the usual sheets (Model, Fixed effects, Fixed estimates, Estimated marginal means, Multiple comparisons, Subjects):

* **Visit variances**: position, observations, variance and SD.
* **Visit covariance** and **Visit correlation**: q × q matrices in the confirmed order.
* **Visit pairs**: for each pair the distance, the subjects with both visits, covariance and correlation.
* **Fixed-effect covariance**: the full matrix of the cell means.
* **Covariance comparison**: CSH, ARH1 and UN on the same rows and fixed design, with restricted log-likelihood, parameters, effective N, AIC, BIC and ΔAIC.

The Model sheet gives the structure, status, visit order, ρ (CSH and ARH1), rank of X, residual df, restricted log-likelihood, AIC and BIC with the parameter count and the effective sample size. All numbers are shown at full precision.

When the estimate is not available, the status says why and the counts remain: zero residual df, no variation, a visit without observations, no subject with two visits, even distances only (ARH1), pairs without information (UN, listed), a correlation or SD at a limit, a matrix at the limit of positive definiteness, no convergence.

## Graph

**Options → Graph** chooses between the **estimated marginal means** and the **visit correlation matrix**, in the order of the tables (up to six visits the cells show the values with the table's digits). When the fit is not available, the graph shows the report's status. Changing the graph or the structure reuses the fits already computed on the same data.

## Checks

* R oracle (`nlme::gls` with `corCompSymm`, `corAR1`, `corSymm` and `varIdent`): three datasets with four visits, nine fits, 1374 values. 1367 match at the verifier's tolerances; the other 7 (affine data, UN and ARH1) are where R's `nlminb` stops early on the flat profile: Trama has the higher restricted log-likelihood and R with `optim` reaches its values (1374 of 1374 with the strict oracle).
* Responses transformed to 1000 + 3.25·y: means, SEs, covariances and log-likelihood transform exactly.
* UN on six visits against the dense N × N likelihood.
* 50,529 rows (13,100 subjects, 8 visit blocks): about 0.6–0.8 s per fit and under 10 MB of working memory.
