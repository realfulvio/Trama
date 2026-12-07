# Subgroup meta-analysis

[Meta-analysis of effect estimates](meta-analysis.md) can estimate a separate effect for each subgroup of studies (for example adults and children, or two drug classes) and test whether the subgroups differ. It is an extra page of the same analysis: without a subgroup column the analysis is the one you already had, with the same sheets, graph and numbers. Versione italiana: [Meta-analisi per sottogruppi](meta-subgroups.md).

## How to turn it on

1. **Analyze → Data Exploration and Summary → Meta-analysis of effect estimates**, or **Change parameters** on an existing analysis.
2. On the **Variables** page choose Study, Estimate, Standard error and Measure as usual.
3. On the **Subgroups** page choose the **Subgroup column**. The page lists at once the levels found in the usable rows.
4. Choose the heterogeneity model and, if needed, the level order, pairwise comparisons and the graph options. Press Run analysis.

With a subgroup column the *Pooling model*, *Random interval* and *Leave one out* fields of the Options page are disabled: the heterogeneity model replaces them. *Measure*, *Confidence level*, *Prediction interval* and *Show graph* still apply.

## Data

One row per study, as in the plain meta-analysis, plus a categorical column. Levels are taken literally: `01` and `1` are two different subgroups, a number `2.0` becomes the level `2`, leading and trailing spaces are removed, and case matters. Trama never merges two levels.

A row with a blank, excluded or invalid estimate, standard error or subgroup (text, an infinite value, a standard error ≤ 0, a ratio ≤ 0) does not stop the analysis: it goes to the *Subgroup omitted rows* sheet with its source row and cause, for example `Standard error: not positive`. From 2 to 32 subgroups and at most 100,000 studies.

With **Ratio**, enter the ratios as they are and the standard error of ln(ratio). The calculation runs on the log scale; estimates and limits are shown as ratios, exponentiated once. The standard error in the sheets stays on the model scale (column *SE (model scale)*).

## Heterogeneity models

Let *y*ᵢ and *v*ᵢ = SE²ᵢ be the estimate and variance of study *i*, *g*(*i*) its subgroup, *m*_g the number of studies in subgroup *g*, *N* the studies and *G* the subgroups.

| Model | Weights | When it can be used |
|---|---|---|
| **Common effect (tau² = 0)** | 1/*v*ᵢ | always |
| **Shared tau² (REML)** (default) | 1/(*v*ᵢ + τ²), one τ² | when *N* − *G* > 0; a subgroup with a single study is allowed |
| **Separate tau² per subgroup (REML)** | 1/(*v*ᵢ + τ²_g) | when every subgroup has at least 2 studies |

The shared τ² is estimated by REML for the model with one mean per subgroup (*G* fixed parameters), using per-subgroup sums: the cost grows with *N*, not *N*². The root of the REML equation is bracketed on a grid and then found with Brent's method; without a positive root τ² = 0 and the status is *Boundary at zero*. With separate τ² each subgroup has its own REML.

When separate τ² is not possible the choice stays visible but disabled, and a note names the subgroup with a single study. The same check runs before the calculation, so the message names the field and the subgroup.

For each subgroup:

```text
W_g = Σ wᵢ        μ_g = Σ wᵢ yᵢ / W_g        SE(μ_g) = √(1/W_g)        μ_g ± z·SE(μ_g)
```

## Differences between subgroups

```text
Q_M = Σ_g W_g (μ_g − μ_w)²     μ_w = Σ W_g μ_g / Σ W_g     df = G − 1
```

With the common effect and shared τ² this is a Wald test; with separate τ² the weights contain estimated τ²_g and the test is a *Wald plug-in* approximation, as the sheet says.

The sheet also reports **Q_E**, the residual heterogeneity with fixed weights 1/*v*ᵢ around the common-effect subgroup means, with *N* − *G* degrees of freedom. Q_E and Q_M answer different questions: Q_E asks whether studies vary within subgroups, Q_M whether the subgroup means differ.

**Pairwise comparisons** (optional) give μ_g − μ_h for each pair with SE = √(1/W_g + 1/W_h), a Wald interval, z, p and the Holm-adjusted p over all pairs. For ratios the estimate and limits are ratios between subgroups.

## Prediction interval

When requested, for each subgroup with *m*_g ≥ 3 studies:

```text
μ_g ± t(m_g − 2) · √(τ² + SE(μ_g)²)
```

It is approximate. With fewer than 3 studies the *Prediction status* column says so; with the common effect it does not exist (there is no between-study variance).

## Level order

The initial order is the order of first appearance in the rows used. On the Subgroups page move a level with **Move up**/**Move down** or Alt+↑/Alt+↓; **Restore** brings back the order of first appearance. The order is saved with the analysis and applies to the sheets and the graph.

If the data change after saving, saved levels that are still present keep their order, new levels go to the end in order of first appearance and levels that disappeared are dropped. The *Level changes* column of the *Subgroup heterogeneity* sheet reports both, for example `added at the end: Delta`. The page shows the same notice before the calculation.

## Sheets

1. **Subgroup studies**: subgroup, study, source row, estimate, SE, limits and weight in subgroup (%), grouped in the level order.
2. **Subgroup omitted rows**: source row, study, subgroup and cause.
3. **Subgroups**: studies, estimate, SE on the model scale, limits, τ² and its status, Q at τ² = 0 with df and p, I², prediction limits and status.
4. **Subgroup heterogeneity**: studies, subgroups, omitted rows, measure, scale, model, inference, level, shared τ², residual df, level changes.
5. **Subgroup differences**: Q_M and Q_E with statistic, df, p, weights and inference.
6. **Subgroup pairs**: only when requested.

Every number shows all its digits on screen, in the clipboard and in CSV.

## Graph

The forest plot has one header per subgroup with its number of studies (*Alpha (k = 3)*), the studies as squares sized by their weight in the subgroup, a diamond for the subgroup estimate, the prediction interval as a separate dashed line, and the no-effect line (0 for differences, 1 for ratios). With ratios the axis is logarithmic. The legend sits below the axis and says how many studies are drawn out of how many estimated.

*Study order in graph*, *Studies in graph* and *Studies per subgroup in graph* change only the drawing: like the title, colours and graph format they do not refit and leave the sheets untouched.

With many studies: *All studies* draws up to 1,000 studies one by one. Beyond that the analysis asks for an explicit choice: *Largest weights per subgroup* (the heaviest of each subgroup, 1 to 1,000) or *Subgroup summaries only*. Every study stays in the sheets. On screen the graph fits the window: with many rows zoom in or export it, since the export keeps the height computed from the number of rows. PNG, SVG and PDF are vector where the format allows.

## Example

The project [Meta-analisi-sottogruppi.alab](examples/Meta-analisi-sottogruppi.alab) holds the data below with the analysis already set up.

| studio | sottogruppo | effetto | se |
|---|---|---|---|
| S1 | Alpha | −1 | 1 |
| S2 | Alpha | 1 | 1 |
| S3 | Alpha | 3 | 1 |
| S4 | Beta | 1 | 1 |
| S5 | Beta | 3 | 1 |
| S6 | Beta | 5 | 1 |

With shared τ²: τ² = 3, μ_Alpha = 1 and μ_Beta = 3 with SE 1.15470053837925146 each, Q_M = 1.5 with 1 df and p = 0.22067136191984324, Q_E = 16 with 4 df and p = 0.00301916365112261. The Alpha − Beta contrast is −2 with SE 1.63299316185545207.

## Checks

The five cases of the acceptance package (`tests/data/meta_subgroups/atteso.json`, `verifica.py`) and an independent comparison with **metafor** 5.2.1 on R 4.3.3 (`oracolo-metafor.R`, `confronto_metafor.py`) with unequal variances, a single-study subgroup, τ² at the boundary and long labels: largest difference 5.7·10⁻¹⁴. The benchmark `benchmark.py` measures 50,000 studies in 8 subgroups.

## Limits

* One subgroup factor; no meta-regression with several moderators (see [meta-regression](meta-regression.md)).
* Estimates are entered with their standard error; confidence limits cannot replace the SE.
* With separate τ², Q_M is an approximation (Wald plug-in) that ignores the uncertainty of the τ²_g.
* The prediction interval is approximate and needs at least 3 studies in the subgroup.
