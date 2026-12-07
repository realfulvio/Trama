# External validation of a Cox model

A Cox model looks better on the data it was fitted to than it will on new patients. The **Validation** page of **Survival Analysis → Cox regression** measures how the fitted model does on a second cohort, kept in another worksheet of the same project: discrimination (Harrell's and Uno's C), overall accuracy (the Brier score over time) and calibration at one horizon.

The model is never refitted on the second cohort. Coefficients, reference levels and the baseline hazard stay those of the estimation worksheet; the validation rows are only scored.

## Scope

Single time, right censoring, no strata, Breslow or Efron ties. With the interval format (start, stop], with strata or with exact conditional ties the page refuses the recipe before anything is calculated, and says which setting to turn off.

## The Validation page

| Field | Meaning |
|---|---|
| External validation | Off for every existing recipe. A recipe that never turned it on keeps none of its keys. |
| Validation sheet | Another data worksheet of the project. The estimation worksheet itself is refused. |
| Map | One row for Time, one for Event and one for each predictor of the model, each with a column of the validation worksheet. Columns with the same name are proposed; anything else is chosen by hand. A role without a column, a column the worksheet no longer has, or a column used twice is marked in the **Check** column and blocks OK. |
| Validation event value / censor value | The codes of the validation worksheet, copied from the estimation codes when the page is first opened. They can differ from the estimation ones. |
| Same time unit confirmed | Must be ticked. Trama cannot tell days from months; this is the reminder. |
| Brier horizons | Up to 50 distinct positive times, separated by semicolons (`1; 2,5; 4` or `1; 2.5; 4`). |
| Uno horizon τ | Only events by τ enter Uno's C. |
| Calibration horizon, groups | The horizon of the calibration table and graph, and 1 to 10 groups (10 by default). |
| Confidence level | For the Kaplan–Meier interval of each calibration group and for the bootstrap (95% by default). |
| Bootstrap, replicates, seed | Off by default; 100 to 100,000 replicates, seed 0 to 2³² − 1. |
| Linked calibration graph / linked Brier graph | Offered when the validation is turned on; each graph is added once. |

A validation row that cannot be scored stays in **Predictions** with the reason: a missing or excluded cell, text where a number is expected, a negative time, a status that is neither code, or a category of a categorical predictor that the estimation data never had. A column that holds no number at all, or a status column where neither code appears, stops the analysis with a message on the map.

## What is calculated

For a validation subject with predictor row x, the linear predictor is η = x·β and the predicted survival is S(t) = exp(−H₀(t)·e^η), with H₀ the Breslow cumulative hazard of the estimation fit (also after an Efron fit). A higher η means a higher risk; two risks are tied only when they are exactly equal.

**G** is the Kaplan–Meier curve of censoring on the estimation rows the fit used. At a time with both events and censorings, the events leave the risk set first. G is known only up to the last estimation time: a horizon after it is not extrapolated, and its predictions and scores stay empty with the reason *Beyond the estimation follow-up*.

* **Harrell's C.** For every subject i with an event, the partners are the subjects observed later, plus those censored at the same time. Two events at the same time form no pair. A pair is concordant when the subject with the event has the higher risk; equal risks count one half.
* **Uno's C at τ.** The same pairs, only for events at T ≤ τ, each weighted by 1/G(T−)².
* **Brier score at t.** The mean over all N validation subjects of S(t)²/G(T−) for an event by t (an event exactly at t counts), (1 − S(t))²/G(t) for a subject still at risk after t, and 0 for a subject censored by t. When G(t) is 0, or G(T−) is 0 for an event, the horizon has no score and says why.
* **Integrated Brier score.** The trapezoidal mean between the first and the last valid horizon. A horizon without a score in between interrupts it; fewer than two valid horizons give none.
* **Calibration.** The subjects are sorted by predicted risk 1 − S(t) (then by source row) and split into groups as equal as possible; equal risks always stay in one group. Each group shows its mean predicted risk and its observed risk, 1 − Kaplan–Meier at t, with the log-log interval used elsewhere in Trama's survival curves. A group whose last time is before the horizon has no observed risk.

Concordance is counted without looking at every pair: subjects are sorted once by time and risk, and each weighting is a handful of cumulative sums, so 50,000 subjects take well under a second.

## Bootstrap

Each replicate draws N validation subjects with replacement; the model and G stay fixed, so the interval reflects the sampling of the validation cohort only. Copies of one subject never pair with each other. Percentile limits are shown when at least 90% of the requested replicates give a value, otherwise **Interval** says how many were valid. The same seed gives the same limits. The load replicates × subjects is checked before anything is drawn (limit 200 million). The bootstrap runs in the background with the progress bar; **Cancel** leaves the project as it was.

## Results

The usual Cox sheets come first, then:

* **Validation**: Harrell C, Uno C and the integrated Brier score with estimate, interval, valid and discarded replicates, status, the time limit, subjects, events, comparable pairs, concordant, discordant and tied pairs, tied event times and the weight sum.
* **Brier**: one row per horizon with N, events by t, censored by t, at risk after t, G(t), the score, its interval and status.
* **Calibration**: one row per group with N, the risk range, mean predicted risk, events by t, observed risk and its interval.
* **Predictions**: every row of the validation worksheet with its source row, linear predictor, calibration group, outcome (used, or the reason) and S(t) at every horizon.
* **Validation setup**: the recipe and the rules above, in words.

Every number keeps the digits of the calculation; copy and export write them all.

The **calibration graph** plots mean predicted against observed risk with the intervals and the diagonal of perfect calibration. The **Brier graph** joins the scores in time order and breaks the line at a horizon without a score. Both read their sheet only: style, export and reopening never refit or validate again.

## Recalculation

The fit is cached on the estimation data and every fit setting. Editing the validation worksheet, or any field of the Validation page, recalculates the measures with the same fit; editing the estimation worksheet refits. Renaming the validation worksheet updates the recipe. A saved project stores the recipe, not the fit: when it is reopened in a new session the model is fitted once.

## Checks

`tests/data/cox_validation/` holds the packet data. `risultato_motore.py` runs the isolated case (fixture risks and survival in place of a fit) and writes `risultato.json`, which `verifica.py` checks against `atteso.json`: Harrell C 0.75 on 8 pairs, Uno C at τ = 4 0.6402877697841727 with weight sum 8.6875, Brier 0.258125 and 0.213, and the two calibration groups. `confronto_r.py` fits the R cohorts (120 + 54 subjects) in Trama and compares with R 4.6.2 and survival 3.8.12 (`oracolo.R`): predictions first (linear predictor within 1.3·10⁻¹², survival within 2.7·10⁻¹³), then Harrell C, Uno C and the Brier scores (within 2·10⁻¹⁴).

Where Trama and the R script differ on purpose: Trama counts a partner censored at the same time as an event in Uno's C (as in Harrell's), the script only T_j > T_i (the R cohorts have no such tie, so the numbers agree); G removes the events before the censorings at the same time; nothing is extrapolated beyond the estimation follow-up; the baseline is Breslow even after an Efron fit, whereas `survfit` on a `coxph` fit with Efron and tied times uses the Efron baseline.

The example project `docs/examples/Validazione-esterna-Cox.alab` opens with both cohorts, the analysis and the two linked graphs.

## Not included

Strata, time-varying data (start, stop], competing risks, recalibration of the model, decision curves and time-dependent ROC curves of the validation cohort (see [time-dependent ROC](time-dependent-roc.md) for a score already in a worksheet).
