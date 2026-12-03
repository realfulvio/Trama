# Robust curve fit

[Guide index](index.en.md) · [Italiano](robust-curve-073.it.md)

Use **Regression and Curves → Robust curve fit** when a few points lie far from the others and you do not want them to pull the curve. In an ordinary least-squares fit every point counts the same, so one wild value can bend the whole curve. A robust fit gives less weight to points far from the curve, while all the observations stay in the worksheet, in the tables and in the graph.

![Robust and ordinary fit of the same data](media/robust-curve-073.png)

## Data

One X column and one or more Y columns, with an optional Group column. Each Y column, and each level of the group, is fitted separately on its own complete (X, Y) pairs. The limits are 24 fits, 12 parameters per model and 100,000 pairs.

## Options

| Field | What it does |
|---|---|
| Model | **Straight line** by default, or a model from the catalog (**Browse…**). Models that need a fixed or shared parameter are not offered. |
| Initial parameters | **Catalog starting values** by default, proposed from the data of the first fit. **Edit…** opens a table with the proposed value, your value and the limits of each parameter. You set all of them or none; **Reset** goes back to the catalog. |
| Loss | **Cauchy** (default), **Huber** or **Soft L1**. Cauchy gives the least weight to very distant points, Huber the most. |
| Scale method | **Fixed** (default) uses the residual scale you type. **Pilot MAD** estimates it from a first ordinary fit. |
| Residual scale | The scale used by **Fixed**, a number greater than 0 (default 1), in the units of Y. |
| Maximum evaluations | From 50 to 100,000 (default 20,000). |
| Low weight threshold | Between 0 and 1 (default 0.25). Points whose weight falls below it are circled in the graph. |
| Compare ordinary fit | Adds the least-squares fit of the same pairs to the tables and as a dashed line in the graph. |
| Graph display | **Curve**, **Residuals** or **Weights**. You can change it later with **Graph settings…** without refitting. |

With **Fixed**, choose a scale comparable to the normal scatter of the points around the curve: a residual a few times larger than the scale is treated as distant. If you do not know the scatter, use **Pilot MAD**.

## How it works

For each point the residual *r* = Y − f(X) is divided by the scale *s*, giving *u* = *r*/*s*. The fit minimises the sum of ρ(*u*²), where ρ depends on the loss:

* **Cauchy:** ρ(z) = log(1 + z); weight 1/(1 + z).
* **Soft L1:** ρ(z) = 2(√(1 + z) − 1); weight 1/√(1 + z).
* **Huber:** ρ(z) = z when |*u*| ≤ 1, otherwise 2|*u*| − 1; weight 1 or 1/|*u*|.

**Pilot MAD** first fits the model by ordinary least squares and takes *s* = 1.4826 × the median absolute deviation of those residuals. The factor 1.4826 makes *s* comparable to a standard deviation when the residuals are normal. If the MAD is zero, Trama uses the 0.6827 quantile of |*r*|, then the median of the nonzero |*r*|, and the results say which one it used. If the pilot fit fails, the analysis stops with an error; it never falls back to least squares without telling you.

## Results

1. **Robust parameters**: the estimate of each parameter, for each series and group.
2. **Robust fit**: one row per fit with N, number of parameters, loss, residual scale and how it was obtained, objective, residual sum of squares, RSDR, number of low-weight points and status.
3. **Robust residuals**: one row per observation with the original row, X, observed and predicted Y, residual, standardised residual, **Influence weight** and **Low weight**.
4. **Robust curve**: 201 points over the observed X range, on a log scale when the model needs it.
5. **Ordinary comparison** (if requested): the parameters and residual sum of squares of both fits. If the ordinary fit fails, the table says so and the robust result stays.

The graph circles low-weight points without removing them. **Residuals** shows the residual against X with the zero line; **Weights** shows each point's weight on a 0–1 axis with the threshold line.

## Reading the weights

A weight tells you how much a point was down-weighted in this fit. Use it to spot points worth a second look, then decide on the data, not on the number alone. The weight is not a probability and not the result of an outlier test.

The robust fit gives estimates only: no standard errors, confidence intervals, p values or AICc. RSDR describes the spread of the residuals. For intervals and model comparison use **Nonlinear regression** or **Fit custom equation**.

A point with an extreme X can still pull the curve, because the weights are computed from the vertical residuals.

## Errors

A wrong value keeps the dialog open and names the field, down to the single starting value that is wrong. If the problem appears only during the fit (no convergence, parameters that the data cannot separate), the dialog reopens with your values and a message; the previous result is kept until a new fit succeeds.
