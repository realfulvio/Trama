# Fine–Gray regression

Choose **Survival Analysis → Fine–Gray regression** (Italian: *Analisi di sopravvivenza → Regressione di Fine–Gray*) when subjects can end in one of several ways, one of them prevents the others, and you want to know how **predictors** change the **cumulative incidence** of one cause. [Competing risks](competing-risks.md) describes the cumulative incidence of each cause and compares groups with Gray's test; Fine–Gray adds a regression model with numeric and categorical predictors and predicts the incidence for the profiles you write.

## What the coefficients mean

The model is the proportional subdistribution hazards model of Fine and Gray (1999). The subdistribution hazard of cause *k* keeps in the risk set the subjects who already had a competing event, so exp(coefficient) is a **subdistribution hazard ratio (sHR)**. An sHR above 1 means a higher cumulative incidence of cause *k* at every time; it is **not** a cause-specific hazard ratio and does not compare the rate of cause *k* among subjects still free of every event. For that question fit a Cox model on cause *k* with the competing events treated as censored. The two can disagree, and both are correct for their own question.

## Data

One row per subject, with fixed covariates.

| Field | Meaning |
|---|---|
| Time | Time to the first event or to censoring, zero or positive. |
| Status | The censor code or one of the event codes. Codes are read as the column holds them: whole numbers for a numeric column, text as written (`relapse`, `other`, `censored`). |
| Censor code | The code of a censored subject. |
| Event codes | Every event code, separated by semicolons, for example `1; 2` or `relapse; other`. Up to six. |
| Cause of interest | The event code that is modelled. Every other event code is a competing event. |
| Predictors | Up to 16 columns. A text column is always categorical; tick **Categorical** to code a numeric column by its levels. |

A row with a blank or excluded time, status or predictor is left out of the model and counted under *Rows omitted (incomplete)*. A status that is neither the censor code nor an event code stops the analysis with the worksheet row; so does a negative or non-numeric time, or text in a numeric predictor. The dialog proposes the codes from the Status column it reads (a `0` or a code starting with `cens` as the censor code).

Censoring is one Kaplan–Meier distribution for all subjects together. Delayed entry, time-varying covariates, clusters, case weights and censoring that depends on covariates are not supported.

### Categorical predictors

Each categorical predictor gets one indicator per level except the **reference level**, chosen on the **Model** page; the coefficient of a level compares it with the reference. The other levels keep the order of the list, and the order is saved with the recipe, so reopening a project gives the same terms. Up to 50 levels per predictor and 60 model terms in all.

## Prediction and graph

The **Profiles** grid has a label and one column per predictor. A blank numeric value is 0 and a blank category is the reference level, so a profile with every cell blank is the **baseline** profile. Without profiles the baseline is used.

**Times** lists the times, separated by semicolons, at which the predicted cumulative incidence

  F(t | x) = 1 − exp(−H₀(t)·exp(x′β))

is reported for every profile. H₀ is the Breslow cumulative subdistribution hazard at the baseline profile. F is a right-continuous step function in [0, 1]. A time after the last observed time is left blank and marked **Beyond follow-up**; the model says nothing there.

**Show graph** draws F(t | x) as step curves, one per profile, from 0 to the last observed time. It is an ordinary Trama graph: the Inspector, Format Graph and the exports work on it.

Changing only the profiles, the times or the graph reuses the fitted model; changing the data, the codes or the predictors fits it again.

## Results

* **Fine–Gray coefficients**: Term, Coefficient, Robust SE, z, p, sHR and its confidence interval.
* **Fine–Gray model**: subjects used, rows omitted, events of interest, competing events, censored subjects, distinct event times, last observed time, last time with an event of interest, log pseudo-likelihood, iterations, and the robust Wald chi-square of all coefficients with its df and p.
* **Fine–Gray reference levels** (only with categorical predictors): the reference and the levels in order.
* **Fine–Gray baseline**: at every time with an event of interest, the events, the weighted number at risk, H₀(t) and the baseline cumulative incidence.
* **Fine–Gray profiles**: the values used for each profile, its linear predictor x′β and its sHR against the baseline.
* **Fine–Gray predicted incidence** (only when Times is filled): Profile, Time, Cumulative incidence and Status.
* **Fine–Gray settings**: the recipe and the conventions below, in words.

Every number keeps the digits of the calculation; copy and export write them all.

## How it is computed

The estimate is the weighted Cox partial likelihood that R obtains with `survival::finegray` followed by `coxph(..., weights = fgwt, cluster = id)`:

* A subject with a competing event at time T stays in the risk set after T with weight G(t−)/G(T−), where G is the Kaplan–Meier estimate of the censoring distribution; a censoring tied with an event is counted just after it.
* Ties are handled with Breslow's method; the fit is Newton–Raphson with step halving.
* The standard errors are the **robust sandwich** I⁻¹(Σᵢ UᵢUᵢ′)I⁻¹, with the weighted score residuals summed over each subject. The censoring weights are treated as known, as `coxph` does. This is the variance R reports as `robust se` and it can differ slightly from the variance of the `cmprsk::crr` function, which also accounts for the estimation of G.
* Intervals and p values are Wald on the coefficient, the interval exponentiated for the sHR.

The work grows with n·p², not n², so 50 000 subjects with four covariates fit in a fraction of a second. **Cancel** in the progress window stops the fit.

### Refusals

The analysis stops with a message on the field to fix when the cause of interest never occurs, when a predictor is constant or a linear combination of the others (the term is named), when a predictor is chosen twice, when a coefficient diverges (separation: one level or one side of a predictor has no events of interest, the term is named), and when Newton–Raphson does not converge in 60 iterations.

## Checks against R

`tests/data/fine_gray/` holds the data, the R script (`oracolo.R`) and the expected values for both causes of the 120-subject example: coefficients, robust SE, sHR and predicted incidence for the profiles A0 (x = 0, group A) and B1 (x = 1, group B) at times 3, 8 and 14. Trama matches them to better than 1e-6. A second, independent data set with ties and with distinct times is checked the same way, and with no competing events the coefficients and robust SE equal those of `coxph`.

The example project `docs/examples/Fine-Gray.alab` opens with the data and the analysis ready.

## Not included

Time-varying covariates, delayed entry, clustered or weighted subjects, censoring that depends on covariates or strata, the variance of `cmprsk::crr`, and confidence bands of the predicted incidence.

## References

* J. P. Fine, R. J. Gray (1999), *A proportional hazards model for the subdistribution of a competing risk*, Journal of the American Statistical Association 94, 496–509.
* R. B. Geskus (2011), *Cause-specific cumulative incidence estimation and the Fine and Gray model under both left truncation and right censoring*, Biometrics 67, 39–49.
* T. Therneau, C. Crowson, E. Atkinson, *The Fine–Gray model*, vignette `compete` of the R package survival.
