# Competing risks

[Guide index](index.en.md) · [Italiano](competing-risks.it.md)

Use **Survival Analysis → Competing risks** when a subject can end in one of several ways and one of them prevents the others. A patient who dies of another cause can no longer relapse; a device that is returned can no longer fail in service. The question is: **how likely is cause *k* to have happened by time *t*, with the other causes also at work?**

The answer is the **cumulative incidence** of each cause (Aalen–Johansen estimator), with an optional **Gray test** to compare groups. To estimate the effect of covariates on the incidence of one cause, use [Fine–Gray regression](fine-gray.md).

## Why not 1 − Kaplan–Meier

Kaplan–Meier treats a competing event as a censoring, as if the subject could still go on to have cause *k*. When the competing event is real that is false, and 1 − KM **overestimates** the probability of cause *k*; with several causes the 1 − KM curves can add up to more than 1. The cumulative incidences of all causes plus the event-free probability always add up to 1.

Eight subjects (status 0 = censored, 1 and 2 = two causes):

| Time | 3 | 1 | 5 | 1 | 0 | 1 | 2 | 4 |
|---|---|---|---|---|---|---|---|---|
| Status | 2 | 1 | 1 | 0 | 0 | 2 | 1 | 0 |

| Time | At risk | 1 − KM for cause 1 | Cumulative incidence of cause 1 |
|---|---:|---:|---:|
| 1 | 7 | 0.1429 | 0.1429 |
| 2 | 4 | 0.3571 | 0.3214 |
| 3 to 4 | 3, 2 | 0.3571 | 0.3214 |
| 5 | 1 | 1.0000 | 0.6786 |

At time 5 the last subject has cause 1, so 1 − KM jumps to 1, as if no one had ended with cause 2. The cumulative incidence stops at 0.6786 because 0.3214 of the subjects ended with cause 2.

## Data and options

One row per subject. On the **Data** page:

| Field | What it does |
|---|---|
| Time | Time to the event or to censoring, 0 or more. |
| Status | How each subject ended. Whole-number or text codes, one kind per column. |
| Group | Optional, up to 12 groups. Without it the single series is called *All*. |
| Censor code | The status of a subject with no event (default `0`). |
| Event codes | One code per line, 1 to 6 causes, in the order of the tables. A cause that never occurs has a zero curve. |

On the **Estimates** page:

| Field | What it does |
|---|---|
| Times | Optional, up to 200: times at which to report the estimates as well. A decimal comma is accepted. |
| Confidence level (%) | Default 95. Pointwise interval, cut to [0, 1]. |
| Gray tests | **Off**, **Omnibus** (all groups together, for each cause) or **Omnibus and pairwise** (every pair of groups too, Holm-adjusted within each cause). |

On the **Graph** page: **Graph** (**Selected cause**, chosen in **Graph cause**, or **All causes**), **Display** (**Fraction** or **Percent**, the graph only) and **Show confidence bands**.

A row is used only when it has every chosen value; excluded cells count as missing.

## How it is computed

At each time *t*, with Y(t) at risk, d_k(t) events of cause *k* and d(t) events of any cause:

```text
F_k(t) = F_k(t−) + S(t−) · d_k(t) / Y(t)
S(t)   = S(t−) · (1 − d(t) / Y(t))
```

A censoring at *t* still counts as at risk at *t*. The variance is Aalen's delta-method variance with the tie correction used by the R package `cmprsk`. The **Gray test** compares the subdistribution hazards of the groups with a chi-square on *G* − 1 degrees of freedom. When it cannot be computed (one group, a cause with no events, a group without the cause) the cell says **Unavailable** with the reason. The results have been checked against `cmprsk` on thousands of random datasets.

## Results

Sheet names stay in English in both languages.

1. **Cumulative incidence**: for each group, time and cause: at risk, events, censored, event-free probability, CIF, variance and interval.
2. **Time estimates** (with **Times**): the estimates at the requested times; **Beyond follow-up** after the last follow-up of a group.
3. **Gray tests** and **Gray pairwise** (when requested): chi-square, df, p and, for pairs, the Holm-adjusted p.
4. **Settings**: rows used and omitted, groups, causes and methods.

The graph draws the step curves of the cumulative incidence: one line per group, or with **All causes** colour for the group and dash for the cause. Beyond 12 lines it splits into one panel per cause.

## Reading the result

* The cumulative incidence of a cause depends on the other causes too: a treatment that reduces deaths from other causes can raise the incidence of relapse simply because more patients live long enough to relapse.
* The Gray test compares cumulative incidences, not cause-specific hazards. The two can lead to different conclusions; say which one you report.
* The intervals are pointwise, one time at a time.
* Limits: 100,000 rows, 12 groups, 6 causes, 200 requested times. A long Gray calculation can be cancelled; the previous result is kept.

## References

Aalen OO, Johansen S. An empirical transition matrix for non-homogeneous Markov chains based on censored observations. *Scand J Stat* 1978;5:141–150.

Gray RJ. A class of K-sample tests for comparing the cumulative incidence of a competing risk. *Ann Stat* 1988;16:1141–1154. [doi:10.1214/aos/1176350951](https://doi.org/10.1214/aos/1176350951)
