# Cox regression on intervals (start, stop]

[Italiano](cox-intervals.it.md) · [Stratified Cox](cox-strata.md) · [Overview](../README.md)

Use this when a subject is followed over several periods and a covariate changes between them (a dose, a treatment that starts later, a lab value), or when subjects enter the study after time 0 (delayed entry). In **Analyze → Survival Analysis → Cox regression** the **Variables** page has **Time format**. **Single time** is the default and behaves as before: projects saved by earlier versions open on it and give the same sheets, bit for bit. **Intervals (start, stop]** reads one row per interval.

![The Cox dialog with Intervals (start, stop]](media/cox-intervals/dialog-en.png)

## Data

| Field | Meaning |
| --- | --- |
| Subject ID | The subject the interval belongs to. Text or numbers. |
| Start | Start of the interval, 0 or more. The subject is **not** at risk at the start itself. |
| Stop | End of the interval, greater than Start. With Intervals the Time field is called Stop. |
| Event | The event code on the interval that ends with the event, the censor code on the others. |
| Predictors | Constant inside an interval, free to change from one interval to the next. |
| Strata | Optional, one stratum per subject. |

An interval (start, stop] is at risk at time *t* when start < *t* ≤ stop. A subject who enters at an event time is not in the risk set of that time, and a gap between two intervals of a subject means the subject is not at risk during the gap (the **Interval notes** sheet lists those subjects).

**Checks that stop the fit.** The error names the subject and the rows, on the control that holds the column: intervals of one subject that overlap, an event on an interval that is not the last one of the subject, a stratum that changes within a subject, an empty interval (start ≥ stop), a start below 0, a bound that is not a number. A row without Subject ID also stops the fit.

**Subjects left out.** A blank, excluded or non-numeric cell in Start, Stop, Event, a predictor or the stratum excludes **the whole subject**, not only that row: the **Excluded subjects** sheet lists the subject, the rows, the column and the reason. Rows that are entirely blank are ignored.

## Options

- **Ties:** Efron (default) or Breslow. Exact (conditional) ties are refused on the Ties control.
- **Standard errors:** Model-based (default) or Robust (subject clusters), the sandwich estimator summed by subject, as `coxph(..., cluster = ID)`. With robust SE the Coefficients sheet keeps the model-based SE in a **Model SE** column. In Single time the robust choice is refused.

## Results

- **Coefficients:** estimate, SE, 95% interval, p, hazard ratio and its interval.
- **Model:** subjects, intervals, events, excluded subjects and rows, strata with events, log-likelihood of the null and fitted model, likelihood ratio test, iterations.
- **Reference levels**, **Strata** (subjects, intervals and events per stratum).
- **Risk sets:** for each event time and stratum, the intervals at risk, the events, the baseline hazard increment and the **cumulative baseline hazard** at numeric predictors = 0 and categorical predictors at their reference level (not centred: `basehaz(fit, centered = FALSE)`).
- **Interval notes:** ties, standard errors, risk set rule, reference of the baseline, gaps, what is not available.

All digits are kept and shown with Trama's result format; Copy writes the stored digits.

**Not available with intervals:** Exact ties, survival profiles and the survival graph, residuals, Schoenfeld and Cox–Snell diagnostics, the proportional hazards test. The dialog says so above the fields and refuses each one on its own control.

## Calculation

The risk sets are built with one pass over the sorted interval end points and running sums, so time and memory grow with the number of intervals, not with intervals × event times. On a 50,000-interval data set (two strata, four predictors) one fit with sheets takes about a second. The fit can be cancelled; a cancelled fit publishes nothing. The result does not depend on the order of the rows.

## Numerical reference

`survival::coxph(Surv(start, stop, event) ~ X + Arm + strata(Site), ties = "efron" | "breslow", cluster = ID)` and `basehaz(centered = FALSE)`. `tests/data/cox-intervals/` holds the synthetic data, the expected values, the R script and an independent Python oracle; coefficients, SE, hazard ratios, log-likelihood and cumulative hazard agree within 1e-7.

The example project [Cox-intervalli.alab](examples/Cox-intervalli.alab) holds the data and the robust fit.
