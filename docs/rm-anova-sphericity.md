# Repeated measures ANOVA: sphericity corrections

[Guide index](index.en.md) · [Italiano](rm-anova-sphericity.it.md)

When the same subjects are measured under several conditions, the F tests of a repeated measures ANOVA assume **sphericity**: the differences between any two conditions have the same variance. Real data often break this assumption, and then the uncorrected p values are too small. Trama can correct the tests with one or two within-subject factors.

Open **Group Comparison → Repeated measures ANOVA** and, on the **Options** tab, choose a **Sphericity correction**:

| Choice | Use |
|---|---|
| **None** (default) | No correction. |
| **Geisser–Greenhouse** | The usual correction. Slightly conservative. |
| **Huynh–Feldt** | Less conservative; useful with small samples, where the Greenhouse–Geisser estimate is biased downwards. |
| **Lower bound** | The most conservative test. It does not depend on the data. |

![The Options tab with the correction chosen](media/rm-sphericity/rm-sphericity-fields-en.png)

## Data

One row per measurement, in long format: a **Subject** column, one or two within-subject **Factors** (for example Visit and Condition) and the **Response**.

Every correction needs a complete design: each subject must have exactly one numeric value in every combination of the factor levels. Nothing is imputed. If a cell is missing, the dialog stays open, names the field and the subject, for example:

> Subject S1 has no measurement for Visit = Visit 1; Condition = Condition 2 (subjects with missing cells: 2). Each subject needs one Response in each of the 9 combinations of Visit × Condition.

For incomplete data use the mixed model (see [below](#incomplete-data-and-the-mixed-model)).

## What the correction does

The correction does not change the sums of squares, the mean squares or F. It multiplies both degrees of freedom of each F test by a factor ε (epsilon), between 1/d and 1, where d is the number of contrasts of the effect (levels − 1, or the product for an interaction). ε = 1 means the data are spherical and the test is unchanged; the smaller ε, the stronger the correction. The p value is then taken from the F distribution with the corrected, usually fractional, degrees of freedom.

Each effect gets its own ε: Visit, Condition and Visit × Condition are corrected separately.

How ε is estimated, for an effect with d contrasts and n subjects:

* **Geisser–Greenhouse:** each subject's data are reduced to d orthonormal contrast scores for that effect, S is their covariance matrix and ε = (tr S)² / (d · tr S²).
* **Huynh–Feldt:** ε = (n·d·ε_GG − 2) / (d·(n − 1 − d·ε_GG)), the same formula used by R. The estimate can exceed 1; it is then set to 1, and the **Note** column keeps the original value.
* **Lower bound:** ε = 1/d, so the test has 1 and n − 1 degrees of freedom whatever the data.

Fractional degrees of freedom such as 1.135 are correct: p is computed with them exactly. Do not round them.

## Example: 5 subjects, 3 visits, 3 conditions

The [example project](examples/rm-two-way-sphericity.alab) contains synthetic data (45 rows) and the analysis. With Geisser–Greenhouse:

| Term | SS | df | F | F df1 | F df2 | GG ε | p | uncorrected p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Visit | 572.93 | 2 | 123.06 | 1.959 | 7.836 | 0.9795 | 1.25e-06 | 9.82e-07 |
| Condition | 320.53 | 2 | 85.35 | 1.135 | 4.541 | 0.5677 | 3.72e-04 | 4.02e-06 |
| Visit:Condition | 19.73 | 4 | 1.232 | 2.586 | 10.345 | 0.6466 | 0.3418 | 0.3364 |

Visit is nearly spherical (ε ≈ 0.98) and its p hardly moves. Condition is far from spherical (ε ≈ 0.57): the same F of 85.35 is judged on 1.135 and 4.541 degrees of freedom instead of 2 and 8, and p becomes about a hundred times larger.

The same data with the four choices:

| Term | F | d | ε GG | ε HF | ε lower bound | p uncorrected | p GG | p HF | p lower bound |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Visit | 123.1 | 2 | 0.9795 | 1 (estimate 1.9096) | 0.5 | 9.82e-07 | 1.25e-06 | 9.82e-07 | 3.76e-04 |
| Condition | 85.35 | 2 | 0.5677 | 0.6418 | 0.5 | 4.02e-06 | 3.72e-04 | 1.70e-04 | 7.63e-04 |
| Visit:Condition | 1.232 | 4 | 0.6466 | 1 (estimate 1.9332) | 0.25 | 0.3364 | 0.3418 | 0.3364 | 0.3292 |

With only five subjects the Huynh–Feldt estimate is above 1 for two effects, so those tests are not corrected. For Condition it corrects less than Geisser–Greenhouse.

![The ANOVA sheet of the 3 × 3 example](media/rm-sphericity/rm-sphericity-reopened-en.png)

## Things worth knowing

* **Estimating ε is not testing sphericity.** Trama has no Mauchly test and does not pick a correction for you by a rule such as "Huynh–Feldt when ε is above 0.75". Choose the correction before looking at the p values.
* **A corrected p can be smaller than the uncorrected one** when F is close to 1 or below, as for the interaction above with the lower bound. That is the shape of the F distribution.
* **With one contrast (two levels) ε is exactly 1**: there is nothing to correct.
* **Huynh–Feldt can be undefined** when n − 1 − d·ε_GG is zero, for example with two subjects. That effect then has empty ε, degrees of freedom and p, with a note; the other effects keep their numbers.
* The corrections apply to the overall F tests. They do not add multiple comparisons.

## Results

* **ANOVA**: SS, df, MS, F, F df1, F df2 and p for each effect, with its error row (for example Participant:Visit). df is the degrees of freedom of the sum of squares; F df1 and F df2 are those of the corrected test. The GG ε column follows, and Applied epsilon with Huynh–Feldt or Lower bound.
* **Sphericity**: one row per effect with the number of contrasts, GG ε, the applied epsilon, F, the corrected degrees of freedom, corrected and uncorrected p, and a note.

Result sheet and column names stay in English in both interface languages.

## Incomplete data and the mixed model

On the same **Options** tab you can choose the method:

* **Repeated measures ANOVA** uses the sphericity correction you chose and needs a complete design.
* **Mixed-effects model (REML)** uses all available measurements, including subjects with missing ones. Choose Kenward–Roger or Satterthwaite for the denominator degrees of freedom.
* **Choose from completeness of repeated measurements** uses ANOVA with Geisser–Greenhouse when the design is complete and switches to REML with Kenward–Roger when a value is missing. The results say which model was fitted.

The mixed model assumes that whether a value is missing does not depend on the value itself once the observed data are taken into account. If that is not plausible, its estimates can be biased.

For designs with between-subject factors use **Group Comparison → Mixed-effects model (REML)**.

With a single within-subject factor two more options are available:

* **Report effectiveness of matching** tests whether pairing the measurements by subject was useful: an F test of subjects in ANOVA, or a χ² test of the subject variance in the mixed model.
* **Show one-factor results summary** adds a compact table with the condition test and the counts of subjects, observations and missing values. In ANOVA it also gives R² for the condition, SS(condition) / [SS(condition) + SS(subject × condition)].

## Checks

The Geisser–Greenhouse, Huynh–Feldt and lower-bound results were compared with R 4.3.3 (`stats::anova.mlm`, `test = "Spherical"`) on a second synthetic data set (8 subjects × 4 times × 3 doses, `tests/data/rm_sphericity/`), with a relative difference below 10⁻⁷. The five-subject example was checked against the closed formulas.
