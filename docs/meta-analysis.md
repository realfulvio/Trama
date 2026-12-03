# Meta-analysis of effect estimates

[Guide index](index.en.md) · [Italiano](meta-analysis.it.md)

Use **Data Exploration and Summary → Meta-analysis of effect estimates** when you have an effect estimate and its standard error from each of several independent studies and want one combined effect: **what is the overall effect, how precise is it, and how much do the studies disagree?**

To explain the differences between studies with study-level variables (dose, year, population) use [meta-regression](meta-regression.md). The older **Forest plot** in Graphing only draws intervals you already have; this analysis computes the pooled estimate and draws its own forest plot.

## Data

One row per study, on the **Studies** page:

| Field | What it does |
|---|---|
| Study | Optional labels; an empty one becomes *Row n*. |
| Estimate | The effect of each study. A decimal comma is accepted. |
| Standard error | Its standard error, greater than 0. |
| Measure | **Difference** (mean difference, risk difference, values already on a log scale…) or **Ratio** (odds, risk or hazard ratios). |

With **Ratio**, enter the ratios as they are (for example `1.25`, not its logarithm) and, as standard error, the **SE of ln(ratio)**; the field caption changes to remind you. The calculation runs on the log scale and the results are shown back as ratios.

Rows with an empty or excluded estimate or SE are left out and counted. From 2 to 200 studies.

## Options

On the **Model and output** page:

| Field | What it does |
|---|---|
| Pooling model | **Common effect**: one true effect shared by all studies, weights 1/SE². **Random effects (Paule–Mandel)**: the true effects vary between studies with variance τ², weights 1/(SE² + τ²). |
| Random interval | With random effects: **Modified Knapp–Hartung** (default) or **Normal**. |
| Confidence level (%) | Default 95. |
| Prediction interval | With random effects: where the effect of a new study would probably fall. Off by default. |
| Leave one out | Repeats the analysis leaving out one study at a time. |
| Show graph | The forest plot (on by default). |

**Common or random effects?** If the studies differ in population, dose or design, the true effects probably differ too, and the random-effects model is the honest choice. The common-effect model answers a narrower question: the effect in these studies, assuming they all measure the same thing.

## Example

Four studies with estimates 0.2, 0.6, 1.0 and 1.4, each with SE 0.2:

| | Common effect | Random effects, modified Knapp–Hartung |
|---|---|---|
| Estimate | 0.8 | 0.8 |
| SE | 0.1 | 0.258 |
| 95% CI | 0.604 to 0.996 | −0.022 to 1.622 |
| Q (3 df), p | 20, 0.00017 | 20, 0.00017 |
| I² | 85% | 85% |
| τ² | | 0.227 |
| 95% prediction interval | | −1.530 to 3.130 |

The studies disagree much more than their standard errors explain (I² = 85%). The common-effect model ignores that and gives a narrow interval; the random-effects interval is wider and includes 0. The prediction interval is wider still: a new study could find anything from a negative effect to a large one.

## How it is computed

* **Cochran's Q** = Σ wᵢ (yᵢ − m)² with wᵢ = 1/SEᵢ² and k − 1 degrees of freedom. Its p value tests whether the studies disagree more than chance; it is not the p of the pooled effect. **I²** = max(0, 1 − (k − 1)/Q), the share of variability due to real differences between studies.
* **τ² (Paule–Mandel)**: the value that makes Q equal to k − 1 when the random-effects weights are used; 0 when Q is already below k − 1.
* **Modified Knapp–Hartung**: the SE is √(max(1, q\*) / Σwᵢ), with q\* = Q(τ²)/(k − 1), and the interval uses t with k − 1 df. It is never narrower than the normal interval. **Normal** uses √(1/Σwᵢ) and the normal quantile.
* **Prediction interval**: m ± t(k − 2) · √(τ² + SE²), from 3 studies upwards.

## Results

Sheet names stay in English in both languages.

1. **Studies**: each study with estimate, SE, interval and weight (%).
2. **Pooled**: number of studies, omitted rows, model, interval method, estimate, SE (on the log scale for ratios), interval and prediction interval.
3. **Heterogeneity**: Q, df, p, I² and τ².
4. **Leave one out** (when requested): the pooled result without each study in turn.

The forest plot shows each study with a square proportional to its weight and its interval, the pooled diamond, the prediction interval on its own row and a dashed no-effect line at 0 (or 1 for ratios, on a log axis).

## Reading the result

* The studies must be independent: several estimates from the same study cannot be entered as separate rows.
* With few studies τ² is very uncertain. With 2 studies the Knapp–Hartung interval uses t with 1 degree of freedom and is very wide.
* A meta-analysis combines what was published. It cannot correct for studies that were never published; tests for publication bias are not included.

## References

Paule RC, Mandel J. Consensus values and weighting factors. *J Res Natl Bur Stand* 1982;87:377–385. [doi:10.6028/jres.087.022](https://doi.org/10.6028/jres.087.022)

Knapp G, Hartung J. Improved tests for a random effects meta-regression with a single covariate. *Stat Med* 2003;22:2693–2710. [doi:10.1002/sim.1482](https://doi.org/10.1002/sim.1482)
