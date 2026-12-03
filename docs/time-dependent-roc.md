# Time-dependent ROC

Choose **Survival Analysis → Time-dependent ROC** (Italian: *Analisi di sopravvivenza → ROC dipendente dal tempo*) when a score measured at baseline (a biomarker, a risk score, a model prediction) has to separate the subjects who have the event **by time t** from those still free of it **after t**, and follow-up is censored. An ordinary [ROC curve](independent-roc-curves.md) needs a known outcome for every subject; here the outcome depends on the horizon, and a subject censored before the horizon has no outcome at all.

## Definition

The analysis uses the cumulative/dynamic definition (Heagerty et al. 2000; Blanche et al. 2013). At horizon t:

* **cases** are the subjects with the event at T ≤ t;
* **controls** are the subjects with T > t, whether they later have the event or are censored;
* a subject **censored at or before t** is in neither group.

The censored subjects are replaced by weights (marginal IPCW): a case weighs 1/G(T−) and a control 1/G(t), where G is the Kaplan–Meier estimate of the censoring distribution on the whole cohort. At time u every subject with T ≥ u is at risk, so an event and a censoring at the same time share the risk set just before that time.

The weights are correct when censoring is **independent of the event time and of the score**. If subjects with a high score are lost to follow-up more often, the AUC is biased; this analysis cannot detect or correct that.

## Data

One row per subject, with the score measured once.

| Field | Meaning |
|---|---|
| Time | Time to the event or to censoring, zero or positive. |
| Status | The event code or the censor code. Codes are read as the column holds them: whole numbers for a numeric column, text as written (`death`, `censored`). |
| Event code / Censor code | Proposed from the Status column (`1`/`0`, or a code starting with `cens` as the censor code). |
| Score | A numeric column. |
| Direction | **Higher score, higher risk** or **Lower score, higher risk**. Nothing is guessed from the data. |
| Subject ID | Optional. When given, a repeated ID stops the analysis with both worksheet rows. |

A row with a blank or excluded time, status or score is left out and listed in **Data used** with the reason. A status that is neither code, a negative or non-numeric time, or text in the score stops the analysis with the worksheet row. The cohort and G are fixed before the horizons are read, so adding a horizon never changes the subjects used.

## Horizons and graphs

**Horizons** takes up to 50 finite, distinct times, zero or positive, separated by semicolons: `1; 3,5; 5` or `1; 3.5; 5`. The report lists them in increasing order; the recipe keeps them as typed.

A horizon gets a row in the summary even when nothing can be estimated there. The AUC is then blank and the **Status** column of the summary gives the reason: *No cases by this time*, *No controls after this time*, *No cases and no controls* or *Censoring weight not computable* (G is 0 because every subject still at risk was censored).

**ROC graph** draws one ROC curve per horizon with an AUC, from (0, 0) to (1, 1), with the diagonal of chance. **Add linked AUC graph** (offered when the analysis is created) adds a second graph with the AUC against time, linked to the summary sheet: it follows every recalculation, it can be reopened from the project and formatted on its own, the line is broken where the AUC is not estimable, and the dashed line marks 0.5. Changing only the graphs reuses the estimate.

## Bootstrap interval

Off by default. When it is on, each replicate draws n whole subjects with replacement, the same sample for every horizon, and estimates G and every AUC again on that sample. A replicate without cases or controls at a horizon is discarded for that horizon only; **Valid replicates** counts the others. The percentile limits are shown only when at least 90% of the requested replicates are valid at that horizon, otherwise **Interval** says why they are missing.

* Replicates: 199 to 10 000 (default 1999). Seed: 0 to 2⁶⁴ − 1, saved with the recipe; the same seed gives the same limits.
* The intervals are **pointwise**: each covers the AUC at its own horizon, not the whole curve of AUC over time.
* The work replicates × subjects × horizons is checked before anything is drawn and refused above 400 million; 1999 replicates over 50 000 subjects and 4 horizons is the size of that limit.
* The bootstrap runs in the background with a progress bar. **Cancel** stops it and leaves the project as it was.

## Results

* **AUC summary**: Time, N, Cases, Controls, Censored by time, G(t), the sums of the case and control weights, AUC and Status; with the bootstrap also Valid replicates, the lower and upper limits and Interval.
* **ROC coordinates**: Time, Cutoff, FPR, TPR for every horizon with an AUC. The first point is (0, 0) with an empty cutoff; the last is (1, 1). Cutoffs are in the units of the score; tied scores form one point. A score held only by unclassified subjects (censored before the horizon) gives no point.
* **Data used**: every row of the worksheet with its source row, ID, time, code, score, event or censoring, used or not, and the reason.
* **Time-dependent ROC settings**: the recipe and the conventions above, in words.

Every number keeps the digits of the calculation; copy and export write them all.

## How it is computed

The subjects are sorted by time once and the scores are ranked once. Each horizon is then two weighted counts over the score groups and a cumulative sum, so 50 000 subjects and 8 horizons take well under a second. The AUC is the trapezoidal area under the weighted curve, which equals the weighted share of case–control pairs where the case has the riskier score, with half a point for a tie.

## Checks

`tests/data/time_roc/` holds the 9-subject example of the specification and its verifier. At horizon 3.5 the AUC is 0.8277777777777776 and at 5 it is 0.7791411042944785 with a higher score meaning a higher risk, or 0.22085889570552147 with the opposite direction; horizons 0 and 8 have no AUC, with the reason. The values also match an exact fraction calculation over every case–control pair, and G matches `survival::survfit` on the swapped status.

Against R `timeROC` 0.4.1 (`weighting = "marginal"`, R 4.3.3) the AUC and the curve points agree to 2 × 10⁻¹⁶ on the example and on a 300-subject data set with distinct times. They can differ when an event and a censoring happen at the same time: `timeROC` removes the event from the censoring risk set at that time, Trama keeps both as `survfit` does. On a 300-subject data set with such ties the largest difference was 8.3 × 10⁻⁴. Applying the `timeROC` rule in the test reproduces its numbers exactly.

The example project `docs/examples/ROC-dipendente-dal-tempo.alab` opens with the data, the analysis, both graphs and a bootstrap run.

## Not included

Incident/dynamic and other definitions of cases and controls, competing risks, covariate-dependent censoring (Cox IPCW), scores that change over time, simultaneous confidence bands, standard errors from influence functions and tests comparing two scores.
