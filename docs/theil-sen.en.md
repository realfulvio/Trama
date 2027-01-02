# Theil–Sen regression

**Analyze → Theil–Sen regression…** (Italian: *Analizza → Regressione di Theil–Sen…*; in the analysis list it sits under *Regression and Curves*, just after Huber) fits a robust line to X, Y pairs. The slope is the median of the slopes of every pair with different X. One unusual Y moves the line only a little.

It is available in the Classic Qt interface. The recipe is saved in the project (`.alab`). Copy and CSV keep the stored digits. Example: `docs/examples/Regressione-Theil-Sen.alab`.

## Recipe

Two distinct numeric columns, an optional row identifier, the intercept method and the interval level in percent. The defaults are a **separate** intercept and **95%**. The level accepts a decimal comma when the interface is Italian. **Linked graph** starts on.

The dialog counts usable pairs and omitted rows. The fit needs at least three finite pairs and at least two distinct X values. If a recipe column is no longer on the sheet, the message asks you to choose the column again to restore the link.

## Estimate

Every unordered pair with different X contributes one slope, including a zero or a repeated slope. When the number of slopes is even, the median is the midpoint of the two central values.

- **Separate** intercept: median(Y) − slope × median(X).
- **Joint** intercept: median(Y − slope × X).

The interval is for the slope only. It is two-sided and approximate, with Sen's correction for ties in X and in Y. Halves round to even. When Y is constant the line is horizontal and the interval is [0, 0]. When the variance is negative or the indices are undefined, the estimate stays and the limits are reported as not estimable, with the cause in the notes.

## Results

Three sheets: **Estimate** (slope, intercept, limits, method, level), **Counts** (n, omitted, total pairs, pairs with equal X, slopes used) and **Diagnostics** (ID, original row, observed, fitted, residual Y − Ŷ, outcome). Omitted rows stay in the diagnostics. No row is deleted automatically.

The graph shows the admitted points and the line between the minimum and the maximum X, with the intercept method. There is no prediction band.

The calculation stops before allocating more than 2,000,000 valid slopes. Cancel leaves no partial result. Changing the intercept, an aesthetic edit, or reopening a ready figure reuses the slopes when the data have not changed.
