# Brant test for ordinal logistic regression

The [ordinal logistic regression](ordinal-logit.md) assumes **proportional odds**: one coefficient per predictor, the same at every threshold. The Brant test checks that assumption. It is an option of the same analysis, off by default and off for every recipe saved before it existed. Italian version: [Test di Brant](ordinal-brant.md).

## How to turn it on

1. **Analyze → Regression and Curves → Ordinal logistic regression**, or **Change parameters** on an existing analysis.
2. On the **Options** page tick **Brant test**.
3. Run Analysis.

The test uses exactly the rows, the category order, the dummy coding and the reference levels of the ordinal fit. Turning it on adds three sheets after the others and changes nothing in the coefficients, thresholds, fitted probabilities or profiles. Changing only the profiles or *Show graph* repeats neither the ordinal fit nor the test.

## What it computes

With *J* ordered categories the test fits *J* − 1 separate, unpenalized binary logistic regressions, one per threshold: *Y* above category *j* against *Y* at or below it. Each has an intercept and the same predictor columns as the ordinal model. If the odds are proportional, the slopes of these binary fits estimate the same coefficient at every threshold.

The Wald statistic compares the slopes of thresholds 2 … *J* − 1 with those of threshold 1:

```text
χ² = δ' [C V C']⁻¹ δ        δ = (b₂ − b₁, …, b_(J−1) − b₁)        df = (J − 2) · q
```

*q* is the number of slope columns and *V* the joint covariance of the binary slopes (Brant, 1990). Writing p̂ⱼ for the fitted probabilities of fit *j* and Aⱼ = W′ diag(p̂ⱼ(1 − p̂ⱼ)) W, the block (*j*, *l*) with *j* ≤ *l* is Aⱼ⁻¹ [W′ diag(p̂ₗ(1 − p̂ⱼ)) W] Aₗ⁻¹; the block (*l*, *j*) is its transpose. The weighted products are formed without any N × N matrix.

The test of one predictor uses only its columns, with df = (*J* − 2) per column. A categorical predictor is tested jointly, all its dummies together, so its result does not depend on which level is the reference. Reversing the category order changes the sign of the slopes and the labels of the thresholds, not χ² or p.

Two things to keep in mind:

* the binary fits are separate maximum likelihood fits and the statistic is referred to a χ² distribution: the p value is an approximation that needs enough subjects on both sides of every threshold;
* the fitted binary probabilities can cross between thresholds. Trama keeps the classic calculation and does not reorder or truncate them.

## Results

1. **Brant test**: one row per predictor and a last row *Global*, with Chi-square, df, p and Note.
2. **Brant binary fits**: for every threshold (`Stage > Low`, `Stage > Medium`, …) the intercept and the slopes with Estimate and SE on the units of the worksheet, and the counts of the two outcomes, *N above* and *N at or below*.
3. **Brant diagnostics**: for every threshold the Status, the Newton iterations, N and *Incomplete rows*; the last row *Global* gives the status of the whole test.

Every number keeps all its digits on screen, in a copy and in the CSV export.

## When the test cannot be computed

The ordinal fit and its sheets stay as they are. The Brant sheets are still written, with Chi-square and p empty, and the Note names the cause:

| Status | Meaning |
|---|---|
| Separation | A predictor orders the two outcomes of a threshold (almost) perfectly, so the binary slopes are not finite. That threshold has no estimates. |
| Not converged | The binary fit of a threshold did not converge in 100 Newton iterations. |
| Singular information | The information of a binary fit cannot be inverted. |
| Covariance not usable | The covariance of the slope differences is not positive definite. |
| Not applicable | Fewer than 3 categories or no predictor. The ordinal analysis already refuses both, so this appears only in recipes built outside the dialog. |

## Example

`tests/data/ordinal_brant/dati/non-proporzionale.csv` has 200 rows: *Stage* (Low, Medium, High) and *Treatment* (0 or 1). Choose Response *Stage*, Predictors *Treatment*, order *Low, Medium, High*, tick **Brant test**.

| Threshold | Treatment slope |
|---|---|
| Stage > Low | 1.7917594692278476 (log 6) |
| Stage > Medium | 2.5818989157741274 |

χ² = 7.089697436526224 with 1 df, p = 0.007752833502677076: the effect of the treatment is clearly larger at the upper threshold. The same data with the order *High, Medium, Low* give the slopes −2.581898915774128 and −1.7917594692278467 and the same χ². In `proporzionale.csv` the odds ratio is 2 at both thresholds and χ² is 0 to rounding (p = 1).

## Verification

* `tests/data/ordinal_brant/oracolo.R` recomputes every case with R `glm.fit` and the cross covariance written out; `verifica.py` compares Trama with it within 10⁻⁷ absolute or 10⁻⁶ relative. `adattatore.py motore` reads the results of the engine, `adattatore.py finestra FOLDER` the CSV exported from the window by the smoke test.
* `brant-pacchetto.R` repeats the test with `brant::brant(by.var = TRUE)` on `MASS::polr`. That package fits the binary models with the default glm tolerance, so it agrees to about three significant digits.

## Cost

On a 4-core 2.1 GHz Xeon (Linux), 50,000 rows, 5 categories and 4 predictors (one categorical with 3 levels): the ordinal fit takes about 2.5 s, the Brant test 0.1 s more, with a peak of about 7 MiB of traced memory. Cancel stops the binary fits within one iteration. The ordinal analysis itself reads up to 40,000 complete rows; the benchmark lifts that limit for its own process (`tests/data/ordinal_brant/benchmark.py`).

## Reference

Brant R. *Assessing proportionality in the proportional odds model for ordinal logistic regression.* Biometrics 1990; 46: 1171–1178. [PubMed](https://pubmed.ncbi.nlm.nih.gov/2085632/)
