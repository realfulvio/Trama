# Hurdle count regression

**Analyze → Hurdle count regression…** (Italian: Analizza → Regressione hurdle per conteggi…; in the analysis dialog it sits under *Regression and Curves*, right after Negative binomial regression) fits a two-part model for **counts with many zeros**: one part decides whether a count is zero or positive, the other how large it is when positive. Use it when there are too many (or too few) zeros for an ordinary Poisson or NB2 model, or when the factors behind "at least one event" differ from those that set how many.

It is available in the Classic Qt interface. The result is an analysis like any other: it recalculates when the worksheet changes, is saved in the project (`.alab`) with its recipe, tables export to CSV and the graph to PNG, SVG and PDF. Ready example: `docs/examples/Regressione-hurdle.alab`. Italian guide: [hurdle-count.md](hurdle-count.md).

## The model

For every row used, with π = P(Y > 0) and the *base* count model with mean μ:

    logit π = Zγ                       (probability of a positive count, on every row used)
    log μ   = Xβ + log E               (count, estimated on the positive rows only)
    P(Y = 0) = 1 − π
    P(Y = k) = π · P_base(k) / (1 − P_base(0))      for k ≥ 1

- **Positive or zero** is a binary logistic regression of `Y > 0`.
- **Count if positive** is a **zero-truncated Poisson** or a **zero-truncated NB2 negative binomial**, with Var_base(Y) = μ + αμ² and α > 0 estimated. The log likelihood of a positive row is `log P_base(y) − log(1 − P_base(0))`; the zero mass and the truncation term are computed on the log scale, so very small or very large means keep their digits.
- The **exposure** E is optional: when chosen, `log E` enters the count part only, with coefficient 1 (offset). It must be a number greater than 0.
- The two parts share no parameter: they are estimated separately and their log likelihoods add up. This is the binomial-logit hurdle of `pscl::hurdle(..., zero.dist = "binomial")` with the offset in the count formula only. It is **not** a hurdle whose binary part is derived from a count distribution.

Each part has its own numeric and categorical predictors, reference levels and an intercept-only option. Text columns are always categorical; the default reference level is the first in worksheet order. Up to 32 coefficients per part including the intercept, up to 500,000 rows.

### Estimation

Both parts work on centred and scaled continuous predictors (indicator variables stay 0/1); estimates and covariances are reported in the worksheet parametrization.

- **Logit**: Newton–Raphson with step halving. Complete or quasi-complete **separation** (a term that alone predicts which counts are positive) stops the analysis and names the term.
- **Truncated Poisson**: Newton–Raphson with the analytic Hessian.
- **Truncated NB2**: maximizes over (β, log α) with the analytic score and a curvature from central differences of the score; score and curvature are checked at the solution. When the maximum is at the **Poisson limit** (α → 0) the analysis stops with a recognizable state and suggests running the zero-truncated Poisson; when α grows without bound (above 1e6), the curvature is singular or there is no convergence, it stops with the reason. A fit that merely "returned" is never shown as a success.

The calculation can be **cancelled**: the last complete result stays.

### Inference

Wald: standard errors from the inverse observed information of each part, intervals estimate ± z·SE, z test and p value. The exponentiated coefficients are labelled for what they are:

- **Odds ratio** (positive or zero): odds of a positive count;
- **Rate ratio** (count): ratio of the means of the untruncated *base* model. The ratio of the conditional means E(Y | Y > 0) also depends on the truncation, so it is not the same.

For NB2 the dispersion has its own row in the **Dispersion** table: estimate, SE and interval are on the **log(α)** scale (the *Scale of SE* column says so), α and its limits are their exponentials, θ = 1/α is the shape parameter of `pscl`.

AIC and BIC count every coefficient of both parts, plus α when estimated; BIC uses the N of the common set of rows.

### Agreement with R (pscl)

On the synthetic data of the package (`tests/data/hurdle_count/`) estimates, log likelihoods, AIC, BIC, α and predicted masses match the R reference within `tolleranze.json` (verifier `verifica.py`: PASS on 6 cases), and the **standard errors** match `pscl::hurdle` 1.5.9 to about 1e-8 (`oracolo-se.R` writes `pscl-se.tsv`, read by the tests). Trama has no dependency on R.

## The dialog

Five pages; **Enter** runs, **Esc** cancels, **Tab** moves through every table and box (in tables the arrows change row and the space bar ticks). The dialog fits 1024×768.

1. **Data.** *Count*, *Exposure* (optional), *Reference levels* (one per categorical predictor of either part), *Confidence level (%)*.
2. **Positive or zero.** The predictor table of the probability of a positive count (*Predictors* and *Categorical*) and *Intercept only*.
3. **Count if positive.** The predictor table of the count, *Intercept only* and the *Count distribution* (zero-truncated Poisson or NB2).
4. **Prediction.** The worksheet to apply the model to, for each variable the column of that worksheet it reads (proposed by name, also after a prefix: `s_z` for `Z`; it can be corrected) and an optional column of row labels.
5. **Graph.** *Show graph*, the row of the prediction worksheet and K, the largest count shown (1 to 50).

The count and the exposure cannot be predictors. An error brings the dialog back to the right page and field, with the message under the title.

## Rows used, excluded and incomplete

Only the chosen columns count (count, exposure, predictors of both parts). A row is:

- **excluded** when one of those cells is excluded with *Edit → Exclude*;
- **incomplete** when one of those cells is empty;
- **used** otherwise.

Missing or excluded rows leave the common set **once**, and that set serves both parts. A filled cell that cannot be used stops the analysis with its **source row** (from 1) and the reason: a fractional, negative or non-numeric count, an exposure that is not a positive number, text in a numeric predictor.

Refused cases, always with a message on the right field and never with a result that looks successful:

- no positive count (all zeros) or no zero;
- separation in the probability of a positive count;
- rank-deficient design in either part (naming the term), a constant term, fewer rows than coefficients;
- a level of a categorical predictor absent among the positive counts (the term is constant in the count part);
- **every positive count equal to 1**: the truncated part has its maximum at the boundary μ → 0 and no finite estimate;
- NB2 at the Poisson limit, unbounded α, singular curvature, no convergence.

## Results

| Table | Content |
| --- | --- |
| **Model summary** | count, exposure, distribution, N, N positive, N zero, rows excluded and incomplete, parameters, α, log likelihood of the zero hurdle, of the count part and joint, AIC, BIC, covariance method, confidence level, iterations and max \|score\| of each part |
| **Zero hurdle coefficients** | Term, Estimate, SE, CI lower and upper, z, p, Odds ratio with limits |
| **Count coefficients** | Term, Estimate, SE, CI, z, p, Rate ratio with limits |
| **Dispersion** | NB2 only: log(α) with SE and CI, α with limits, θ, scale of the SE |
| **Calibration** | observed and expected zeros, observed and expected total count on the sample, with the difference (descriptive, not a test) |
| **Fitted values** | for every row of the estimation worksheet: source row, observed, P(Y > 0), conditional mean, mean, P(Y = 0), status and reason |
| **Predictors** | part, type, reference level, levels and terms |
| **Notes** | the model, what the exponentials mean, the covariance, the scale of the dispersion, the offset |
| **Prediction mapping**, **Predictions on sheet**, **Graph masses** | with a prediction worksheet and the graph, see below |

Every digit is shown on screen and written to files.

## Applying the model to another worksheet

**Predictions on sheet** has one row per worksheet row, in worksheet order, with the source row and the label. For valid rows:

- P(Y > 0) = π;
- **conditional mean** μ / (1 − P_base(0));
- **mean** = π × conditional mean;
- P(Y = 0) = 1 − π and P(Y = k) = π · P_base(k) / (1 − P_base(0)) for k from 1 to K;
- **P(Y > K)** from the numerical tail of the base model, not as 1 minus an already rounded sum.

A row with a missing predictor, a level that was not in the estimation data, an invalid value or a missing or non-positive exposure stays **empty** with its status and reason (naming the column and the value).

Factor codings and model columns are stored with the fitted model, so predictions are rebuilt identically after the project is reopened.

## The graph

**Predicted masses** for one row of the prediction worksheet: a bar for each k from 0 to K and a separate **> K** bar with the tail. When the chosen row is no longer in the worksheet or has no valid prediction, the graph and the *Graph masses* table say so instead of drawing bars. The graph is linked: it updates with the analysis.

## One estimation per data revision

Each part is kept under a digest of its design, outcomes and offsets (and the distribution for the count part). Changing **only** the prediction worksheet, the graph row, K or the look of the graph estimates nothing again; switching between Poisson and NB2 re-estimates only the count part. Editing the estimation worksheet re-estimates only the part that changes.

## Performance

`python tests/bench_hurdle.py` (50,000 rows, 6 predictors across the two parts, exposure) measures the fit, a prediction on a second 50,000-row worksheet, peak memory and the cancel latency. In the Linux development container: NB2 fit about 1.2 s, predictions and graph about 1.5 s (with memory tracing on), peak about 40 MiB, cancel within a few milliseconds.
