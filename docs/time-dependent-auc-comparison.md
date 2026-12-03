# Comparing two time-dependent AUCs

Choose **Survival Analysis → Compare time-dependent AUCs** when two baseline scores measured **on the same subjects** (a new biomarker and an established one, or two risk models) must be compared in how well they separate subjects with the event by time t from those still event-free after t, with censored follow-up. Each AUC is the one of the [time-dependent ROC](time-dependent-roc.md); here both AUCs share the cohort and the weights, and the summary gives their difference at every horizon.

## Data

One worksheet, one row per subject, one set of times and status.

| Field | Meaning |
|---|---|
| Time, Status, Event code, Censor code | As in the time-dependent ROC, with the same checks. |
| Score A, Direction A | The first score and which end points to the event. |
| Score B, Direction B | The second score with its own direction. A and B must be two different columns; equal values are allowed. |
| Subject ID | Optional; a repeated ID stops the analysis with both worksheet rows. |

The cohort is fixed **before** the horizons: it holds the rows with a time, a status, score A **and** score B. A row missing either score leaves both AUCs and is listed in **Data used** with the exact reason (*Blank or excluded score A*, *… score B*, *… scores A and B*). Both AUCs therefore always have the same subjects, cases, controls, weights and denominators.

## What is estimated

At each horizon t: AUC(A), AUC(B) and **Difference (B − A) = AUC(B) − AUC(A)**. Swapping A and B changes the sign; two identical columns give exactly 0. Cases, controls and marginal IPCW weights (cases 1/G(T−), controls 1/G(t), G the Kaplan–Meier of censoring on the whole cohort, an event and a censoring at the same time in the same risk set) are those of the single-score ROC. A horizon without cases, without controls or with G = 0 keeps its row with the reason and blank cells. Each score has its own direction and its cutoffs are in its own units.

## Bootstrap interval

Off by default. Each replicate draws n whole subjects once with replacement (`Generator(PCG64(seed))`, the same subjects as the single-score ROC with the same seed), uses that sample for **both** scores and **every** horizon, computes **one** censoring curve on it and takes the difference inside the replicate. A replicate is valid at a horizon when both AUCs are estimable there. The pointwise percentile interval (linear quantiles) is published only when at least 90% of the requested replicates are valid; otherwise **Interval** says why and **Valid replicates** how many there are.

The load replicates × subjects × horizons × **2 scores** is checked before the calculation against the limit of the single-score ROC (400 million): 50,000 subjects and 8 horizons allow up to 500 replicates. The calculation runs in the background with progress; **Cancel** leaves the project unchanged.

Not included: p-values, IID (influence function) inference as in `timeROC::compare`, competing risks, left truncation, simultaneous correction over the horizons.

## Results and graphs

* **AUC comparison**: Time, Status, (Interval), N, Cases, Controls, Censored by time, G(t), weight sums, AUC A, AUC B, Difference (B − A) and, with the bootstrap, Valid replicates and both limits of the difference. Status and Interval sit on the left, visible in a narrow window.
* **ROC coordinates**: long format with Score (A/B), Time, Cutoff, FPR, TPR.
* **Data used** and **AUC comparison settings**: rows used and reasons; original column names, directions, horizons, seed and rules.
* **Difference of AUC over time** (the analysis graph): the difference with the zero line, broken where it cannot be estimated, with bootstrap limits where they exist.
* **AUC of both scores over time** (optional, *Add linked graph of both AUCs*): reads the summary only; it follows recalculations and reopens and formats without repeating the calculation.

Every number keeps all its digits on screen, in Copy and in exports.

## Checks

`tests/data/time_roc_compare/`: `oracolo.py` computes the four packet cases (forward, A/B swapped, B lower, identity) with exact fractions over every case–control pair, 199 replicates and seed 20261203; `verifica.py` checks the window sheets against `atteso.json`. `confronto-timeROC.R` compares the points with `timeROC` 0.4.1 on `coorte.csv` (distinct times, horizons between observed times): largest gap 3·10⁻¹⁶. With an event and a censoring at the same time `timeROC` takes the event out of the risk set of the censoring and counts only T < t as cases, while Trama (like `survival::survfit`) keeps them together and uses T ≤ t, so values may differ slightly there.

The example project `docs/examples/Confronto-AUC-temporali.alab` opens with the packet data and its four cases (forward, A/B swapped, B lower, identity with column C), the linked graph of both AUCs and the 300-subject cohort with a 199-replicate bootstrap.
