# Shewhart control charts

Choose **Analyze → Control charts…** (in the analysis window it is under **Data Exploration and Summary**, after tolerance intervals) to follow a measurement over time against limits estimated from a reference period. Two charts are available:

- **I–MR**: one point per row, the individual value and the moving range of two consecutive values;
- **X̄–R**: one point per subgroup of n rows (2 to 10), the subgroup mean and its range.

The analysis writes six sheets (Statistics, Limits, Signals, Omitted rows, Points, Settings) and adds two linked charts, values and dispersion, with the same sequence axis. The worksheet is only read: the analysis never changes a cell, never fills a gap and never moves a value.

Control limits describe how the reference process varied. They are not specification limits, and the analysis has no field for those.

## An example

`docs/examples/Carte-di-controllo.alab` holds the two sheets below (source `tests/data/control_chart/dati/`), both analyses with their charts, and two layouts that put the values chart above the dispersion chart.

The `individuali` sheet has 19 rows: I01–I08 are the reference (`base`), I09–I19 the monitoring. I11 is blank. With **Chart** = I–MR, **Measurement** = `Valore`, **Phase column** = `Fase`, reference `base`, monitoring `monitoraggio` and the run rule on:

| Chart | Center | LCL | UCL |
|---|---|---|---|
| Individuals | 10 | 6.96048632218845 | 13.03951367781155 |
| Moving range | 1.1428571428571428 | 0 | 3.7337142857142855 |

The reference mean is 10 and the mean of its seven moving ranges is 8/7; σ̂ = MR̄/1.128 = 1.0131712259371835. I10 = 14 is beyond the UCL. I11 is a gap: the line breaks there, the moving range of I12 is empty because it would span the gap, and the Omitted rows sheet says "Valore: missing". I12–I19 rise slowly above the center line: with the run rule on, I19 is the eighth consecutive point on the same side and is marked.

The `sottogruppi` sheet has seven lots of three rows (A–D reference, E–G monitoring). With **Chart** = X̄–R, **Subgroup** = `Lotto` and n = 3:

| Chart | Center | LCL | UCL |
|---|---|---|---|
| Subgroup means | 10.083333333333334 | 8.037333333333333 | 12.129333333333333 |
| Subgroup ranges | 2 | 0 | 5.148 |

Lot E (mean 15) is beyond the UCL of the means, lot G (range 15) beyond the UCL of the ranges. Lot F has one blank value: it is listed as omitted with n expected 3 and n valid 2, and it stays in the sequence as a gap at position 6.

The same numbers are in `tests/data/control_chart/atteso.json`; `oracolo.py` recomputes them from the CSV files and `verifica.py` checks a JSON export against them.

## Data

**Data** page:

| Field | Meaning |
|---|---|
| Chart | I–MR or X̄–R. |
| Measurement | The numeric column. |
| Phase column | The column that says which rows are the reference and which the monitoring. |
| Reference phase, Monitoring phase | Two different levels of the phase column. Rows with another level, or a blank phase, between the first and the last row of the two phases are gaps; rows outside that stretch are left out. |
| Order | **Worksheet order** (top to bottom) or a numeric or date column, ascending. Ties keep the worksheet order. A row without an order value is left out and listed. |
| Row identifier (optional) | A column naming each point (I–MR) in the tables, the charts and the selection banner. Without it the point is named by its worksheet row. |
| Subgroup, Subgroup size n | X̄–R only. The rows of one subgroup must be contiguous in the chosen order and in one phase; a subgroup that appears in two stretches, or in both phases, is refused with its rows named. |

Every reference row must come before every monitoring row in the chosen order. When a reference row comes after a monitoring row, the dialog refuses the recipe and names both rows.

A blank, excluded, text or non-finite value is a gap. It keeps its position in the sequence; the line breaks there and nothing is interpolated. In I–MR the moving range also breaks at a gap and at the change of phase, so the first valid point after a break has no moving range. In X̄–R a subgroup is complete only when it has exactly n rows with a valid value. Incomplete subgroups stay in the sequence as gaps and are listed with their position, n expected and n valid; a subgroup with more than n rows is refused.

## Limits

The limits come from the reference phase only, at three sigma, with the tabulated constants:

- I–MR: X̄ ± 3·MR̄/d2 with d2 = 1.128; moving range limits D3·MR̄ and D4·MR̄ with D3 = 0, D4 = 3.267.
- X̄–R: X̿ ± A2·R̄; range limits D3·R̄ and D4·R̄, with A2, D3 and D4 for the chosen n (for n ≥ 7, D3 > 0 and the range chart has a positive lower limit).

Means, ranges and limits are computed in exact rational arithmetic on the stored values and on the constants as printed (1.128, not its binary neighbour), rounded once at the end: they match the package oracle to the last digit. The LCL of the values can be negative; it is not cut at zero. I–MR needs at least two valid moving ranges in the reference, X̄–R at least two complete reference subgroups: otherwise the dialog explains what is missing before running. When the reference has no variability (all values equal) the limits collapse onto the center, the Note column of the Limits sheet says so and a warning is shown above the results.

## Signals

A point is a signal when it lies strictly beyond a limit; a point exactly on a limit is not. The optional run rule on the **Options** page (off by default) marks the eighth consecutive point on the same side of the center line; the count restarts at a point equal to the center, at a gap and at the change of phase. Signals are written in words in the Points and Signals sheets and drawn with shapes that do not rely on colour: an open square beyond a limit, a triangle for the run rule, a cross at the bottom of the axis for a gap. Signals never change the data.

## Results and charts

- **Statistics**: points, reference and monitoring points, gaps, reference estimates (mean, mean moving range or mean range, σ̂), signal points and omitted rows.
- **Limits**: center, LCL and UCL of both charts with their constants and formula.
- **Signals**: one row per signal with its position, point, worksheet rows, chart, value, limit and rule.
- **Omitted rows**: rows and subgroups left out or shown as gaps, with the reason.
- **Points**: the whole sequence, with values, limits, signals and the state of each point. Both charts read this sheet.
- **Settings**: the recipe, the order rule, the reference and monitoring intervals and the references.

All numbers are shown and copied with every stored digit.

Click a point of either chart to select it: a ring marks it and the banner names its position, point, worksheet rows and state. Double-click it, or use **Show source rows**, to select its rows in the worksheet. The rows are found by identity, so after the worksheet is reordered the point still opens its own rows. In the results, double-click a row of Points, Signals or Omitted rows to do the same.

The two charts are ordinary graphs: style, export (PNG, SVG, PDF, TIFF) and layouts work as for any other graph and do not recalculate the analysis. The selection ring is never exported. Both charts keep the same fixed margins, so one above the other in a layout their sequence axes line up point by point.

Editing a monitoring value updates its point and leaves the limits bit for bit unchanged; editing a reference value recalculates the limits once. Undo and redo do the same. A `.alab` project keeps the chart, phase column and levels, order, identifier, subgroup, n and run rule.

On 50,000 rows the calculation takes about 0.15 s; each chart is drawn in about 0.3 s, and an edit with its recalculation takes about half a second in the window.

## Not included

Attribute charts (p, np, c, u), EWMA, CUSUM, specification limits and capability indices (they are in [process capability](process-capability.md)), Western Electric rules other than the optional eighth point, and limits from a standard (known σ).

## References

NIST/SEMATECH e-Handbook of Statistical Methods, §6.3.2.1–6.3.2.2. Montgomery D. C., *Introduction to Statistical Quality Control*, 8th ed., Wiley 2019, ch. 6.
