# Restricted mean survival time (RMST)

[Guide index](index.en.md) · [Italiano](restricted-mean-survival.it.md)

Use **Survival Analysis → Restricted mean survival time** to sum up a survival curve with one number in units of time: **over the first τ units of follow-up, how long does a subject survive on average?** The RMST is the area under the Kaplan–Meier curve from 0 to the horizon τ. With two groups the analysis also gives the difference and the ratio of the two areas.

Unlike the median, the RMST exists even when the curve never falls to one half. Unlike a hazard ratio, it does not assume proportional hazards, so it stays easy to read when the curves cross. It does depend on τ: always report the horizon with the result.

## Data

One row per subject:

| Field | What it does |
|---|---|
| Time | Time from the common origin to the event or to censoring, 0 or more. |
| Status | Whether the subject had the event. Whole-number or text codes, one kind per column. |
| Group | Optional. Empty for a single cohort, or a column with **exactly two** groups. |
| Reference group | With a Group: the group the other is compared with. It comes first in every sheet. |

A row is used only when it has every chosen value; excluded cells count as missing. The **Settings** sheet reports how many rows were complete. Up to 50,000 rows.

## Options

On the **Codes and estimate** page:

| Field | What it does |
|---|---|
| Horizon | τ, in the units of Time. Required, no default. It must be greater than 0 and no larger than the longest follow-up of **every** group; the line under the field shows the largest usable value. |
| Event code, Censor code | The status values for event (default `1`) and censoring (default `0`). For text columns they are read exactly as typed. |
| Confidence level (%) | Default 95. |
| Show graph | Draws the curves with their shaded areas. |

**Choosing τ.** Choose it from the question, before looking at the curves: a clinically meaningful time, such as 5 years. τ must not go beyond the follow-up of either group, because after that point the curve is unknown.

## Example

`docs/examples/rmst-cohorts.csv` in the Windows package: two synthetic cohorts of 6 subjects, *Reference* (followed up to 8) and *Series $B* (up to 9; the `$` is part of the name). With τ = 6.5:

| Group | RMST | SE | 95% CI |
|---|---:|---:|---|
| Reference | 4.2778 | 0.9288 | 2.4574 to 6.0982 |
| Series $B | 5.0000 | 0.9742 | 3.0906 to 6.9094 |

Over the first 6.5 time units, Series $B survives on average 0.72 units longer (95% CI −1.92 to 3.36, p = 0.59); the ratio of the areas is 1.169 (0.660 to 2.070, p = 0.59). With 12 subjects the difference is well within chance.

## How it is computed

The Kaplan–Meier curve S(t) is the usual step function; the RMST is the exact area of its rectangles from 0 to τ. The variance is the integrated Greenwood sum over the event times before τ:

```text
Var = Σ over event times t < τ of  d(t) / [n(t) (n(t) − d(t))] · A(t)²
```

where n(t) is the number at risk, d(t) the events at t and A(t) the area under S from t to τ. The interval is RMST ± z · SE.

With two groups:

* **Difference** = compared − reference, SE = √(SE₁² + SE₂²), normal p value.
* **Ratio** = compared / reference, with inference on the log scale: SE(log ratio) = √((SE₁/RMST₁)² + (SE₂/RMST₂)²).

Swapping the reference changes the sign of the difference and inverts the ratio; the p values stay the same. The values have been checked against an exact rational calculation and against the R package `survRM2`.

## Results

Sheet names stay in English in both languages.

1. **RMST**: one row per group with N, events up to the horizon, maximum follow-up, horizon, RMST, SE, interval and status.
2. **RMST comparison** (with a Group): one row for the difference and one for the ratio, with estimate, SE, scale, interval and p.
3. **Integration steps**: the rectangles of the area for each group; their Area column adds up to the RMST.
4. **Settings**: columns, codes, horizon, level, complete rows and methods.

**Status** says **OK**, or why something is empty: **Zero variance** (no events before τ, so no interval), **Undefined ratio** (the reference RMST is 0), **Log inference unavailable** (the compared RMST is 0).

The graph shows each group's Kaplan–Meier curve from 0 to τ with the area under it shaded, and a dashed line at τ.

If you later edit the data so that a group no longer reaches τ, Trama keeps the last result marked as out of date and reopens the dialog on **Horizon** with the new largest usable value.

## Reading the result

* The RMST answers "how much survival time, on average, within τ". A difference of 0.7 months over 12 months is easy to explain to anyone.
* The intervals are asymptotic and can be unreliable with few events.
* Not available: adjustment for covariates, more than two groups, delayed entry, weights and competing risks (for those see [Competing risks](competing-risks.md)).

## Reference

Royston P, Parmar MKB. Restricted mean survival time: an alternative to the hazard ratio for the design and analysis of randomized trials with a time-to-event outcome. *BMC Med Res Methodol* 2013;13:152. [doi:10.1186/1471-2288-13-152](https://doi.org/10.1186/1471-2288-13-152)
