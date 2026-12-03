# Generalized ESD test (Rosner)

**Analyze → Data processing → Generalized ESD test (Rosner)**, next to Identify outliers. One or more numeric columns. Maximum suspects `r` defaults to 3 and alpha to 0.05. Alpha applies separately to each column. The procedure assumes the column is approximately normal. There is no global p-value and no graph.

At step i, with m values still in the column, R is the largest absolute deviation from the mean divided by the sample standard deviation. The earlier source row wins a tie. The threshold is Rosner's lambda, using the upper Student tail at alpha / (2m) on m − 2 degrees of freedom. Every requested step is computed. The flagged rows run through the last step that exceeds its own threshold, including earlier steps that did not. The critical values are more accurate from N = 25. A column needs at least 15 finite values, and r must be from 1 to min(50, floor(N/4)). r is never lowered to fit a column: that column reports its own status and the others continue.

A column that is constant at the start reports Constant and no steps. A later sample standard deviation of zero stops that column, keeps the steps already computed, and reports Constant remainder. Missing cells are ignored. An excluded cell is discarded and is not also counted as missing. The source sheet, including exclusions, is left unchanged. View-only row filters are not applied. **Show source row** selects the worksheet row of the current step or flagged observation. The status color is drawn behind the status words.

The mean and standard deviation are computed after subtracting the first eligible value, so a shift does not decide the extreme. A positive rescaling leaves R and lambda unchanged. Changing only the presentation of the result does not recalculate it.

The example project is [examples/Rosner-ESD.alab](examples/Rosner-ESD.alab). Recipes stay in English. Offscreen screenshots of the dialog and the three sheets, in English and Italian and in both themes, are in [examples/rosner-esd](examples/rosner-esd).
