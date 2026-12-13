# Multifactor ANOVA: HC3 robust inference

The classical ANOVA table pools one residual variance across all cells. When the cells have different sizes *and* different spreads, its F tests can be too liberal or too conservative. HC3 keeps the same least-squares fit and replaces only the covariance of the coefficients with a heteroskedasticity-consistent one, so each term gets a Wald test that does not assume equal variances.

Choose **Analyze → Multifactor ANOVA** (*Analisi → ANOVA multifattoriale*) and, on the options page, set **Robust inference** (*Inferenza robusta*) to `HC3`. The default is `None` (*Nessuna*), which is the analysis as before.

The option applies to Type III sums of squares with fixed crossed factors, in Full hierarchy or with Selected terms. With Type I or Type II, or with covariates, the field is hidden in the dialog, and a recipe that asks for HC3 anyway is refused with *HC3 robust inference needs Type III sums of squares and no covariates.* Repeated measures and the ANCOVA of the other dialogs do not change.

Projects saved with HC3 enabled require Trama 0.151 or later. This prevents earlier readers from displaying only the classical tables without a warning. Leaving HC3 off preserves compatibility.

## What is computed

Everything comes from the fit the classical table already uses: same rows (same exclusions and missing values), same sum-to-zero design, coefficients β, residuals e and residual df. Nothing is fitted again.

* Covariance: C = B diag((eᵢ / (1 − hᵢᵢ))²) Bᵀ with B = (XᵀX)⁻¹Xᵀ and hᵢᵢ the leverage of row i (MacKinnon and White, 1985). It is built from a QR factorization of the design, so the memory grows with the design matrix, not with N × N.
* Term test: for the block of coefficients of each term, F = (Lβ)ᵀ (L C Lᵀ)⁻¹ (Lβ) / q, where q is the number of columns of the term. The p value uses F(q, N − rank). That reference is an approximation, and the summary sheet says so.
* Planned contrasts: if the recipe has planned contrasts, the same weight vectors L give a robust standard error √(L C Lᵀ), a t on N − rank df, a two-sided pointwise p and a pointwise t interval at level 1 − alpha of the contrasts. Holm or Bonferroni stay in the classical *Planned contrasts* sheet; the robust sheet does not adjust for the family.

## Sheets

With HC3 three sheets are added. The classical sheets are the same, digit by digit, as without the option.

| Sheet | Content |
|---|---|
| Robust inference summary | Estimator, fit, test, reference distribution, N, rank, residual df, the two tolerances, status and reason. With planned contrasts it also gives their alpha. |
| HC3 Wald tests | Term, Numerator df, Residual df, F, p, Status, Reason. Right after the model terms sheet. |
| HC3 planned contrasts | Contrast, Estimate, SE, df, t, Pointwise p, Pointwise CI low and high, Status. Right after the classical planned contrasts. |

In Italian they are *Riepilogo dell’inferenza robusta*, *Test di Wald HC3* and *Contrasti pianificati HC3*. All cells keep every stored digit, on screen, in Copy and in the exported files.

## When there is no robust answer

The tolerances are fixed and written in the summary. No small number is ever substituted to force a result.

* **Unit leverage**: a row with 1 − hᵢᵢ ≤ 10⁻¹⁰ is alone in its cell of the model, so its HC3 weight is undefined. The status is *Unit leverage*, no Wald or contrast sheet is given, and the sheet *HC3 unit leverage* lists the worksheet row, its cell, the leverage and 1 − leverage. The classical ANOVA is still there.
* **Non-finite weights** or **Degenerate covariance**: the whole robust part is withheld, with the reason.
* **Not estimable** term: when the smallest/largest eigenvalue of the correlation matrix of a term's covariance block is ≤ 10⁻¹², that term's row says *Not estimable* with the reason *Singular covariance block*, and the other terms are still tested.
* **Not estimable** contrast: when its variance is ≤ 10⁻¹² times its Cauchy–Schwarz bound, or the contrast is zero by construction.

## Recipe

One key, canonical English in both languages:

```json
{"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2, "Robust inference": "HC3"}
```

A recipe without the key, or with `"None"`, gives exactly the sheets and numbers of earlier versions, so projects saved before this option reopen unchanged with the option off. A recipe saved without the key keeps not having it when it is opened and confirmed without touching the option.

## Example

`docs/examples/ANOVA-HC3.alab` has two sheets from `tests/data/anova_hc3/`.

`sbilanciata` has 26 rows, A with 2 levels and B with 3, cells of 3 to 6 rows with different spreads. It holds the same recipe twice: first as saved before the option (classical only), then with HC3 and the planned contrast `A0 B0 − A1 B2`.

| Term | Classical F | Classical p | HC3 F | HC3 p |
|---|---:|---:|---:|---:|
| A (1, 20 df) | 13.10051846270028 | 0.0017092687631364604 | 9.493932947482255 | 0.005890262433335969 |
| B (2, 20 df) | 11.19085484775155 | 0.0005476653103754411 | 14.594387692832958 | 0.00012349229240989141 |
| A:B (2, 20 df) | 0.7060118133628978 | 0.505501929202812 | 0.9192291447580861 | 0.41503067869530635 |

For the contrast the estimate is −17.86666666666666 in both sheets; the classical SE is 3.4900493469927394, the HC3 SE 3.7036018504513506, with t = −4.824132665472474, pointwise p = 0.00010309020637164432 and 95% interval from −25.592244749934398 to −10.141088583398922.

`leva-unitaria` has 22 rows and only one in cell A1 × B2 (worksheet row 22): the status is *Unit leverage*, and the classical ANOVA is computed as usual.

## Checked against R

`tests/data/anova_hc3/confronto_car.R` runs `car::Anova(type = 3, white.adjust = "hc3")` (car 3.1.2, R 4.3.3) on `sbilanciata`: F and p agree with Trama with relative differences below 10⁻¹⁴. `oracolo.R` in the same folder builds the covariance by hand and also gives the contrast SE (3.703601850451347). The acceptance values are in `atteso.json`, checked with `verifica.py` on the engine results and on the tables exported from the window.
