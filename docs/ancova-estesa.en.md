# Extended ANCOVA: interactions, means at chosen values, simple slopes and prediction profiles

This guide covers the additions to **Multifactor ANOVA** with covariates (Classic interface). All four parts share **one** least-squares fit. After reopening a project, the first visit to the results or graph recalculates the fit from the saved data and recipe. Further visits and exports reuse the available result. A recipe that was saved before this release keeps its additive model and gets none of the new tables.

## 1. Covariate interactions

On **Options → Covariates**, tick one or two numeric columns. A list of **interaction terms** appears: covariate × factor, covariate × two factors (when the factor interaction is in the model) and covariate × covariate. Ticking a term ticks the lower terms it needs (strong hierarchy); a lower term cannot be unticked while a higher one needs it. More than two covariates keep the additive model.

- Each covariate is centred on its reference and scaled inside the fit; coefficients, slopes and values on screen are always in the units of the worksheet.
- Factors keep the sum-to-zero coding and the tests are **Type III** (Type I/II stay unavailable with covariates).
- With interaction terms the main effects are **conditional**: each is the effect at the reference of every covariate. The dialog says so.
- Names of columns and levels are literal text: spaces, apostrophes, brackets and `×` are fine and are never read as a formula.
- A model without full rank, an empty cell, or a cancelled calculation leaves the previous recipe and results as they were.

## 2. Means at chosen covariate values

With **Estimated marginal means** on, each covariate has a **Values** field (several numbers separated by comma, semicolon or space; in Italian a semicolon or space, decimal comma). An empty field uses the reference. The table has one row per combination of the values and the factor levels, with the covariate values, estimate, SE, df and confidence interval. Factors that are not listed are averaged with equal weight. **Outside observed range** flags a combination whose value lies outside the range seen in that factor combination. With two covariates the note says the marginal ranges do not show whether the pair is inside the joint support.

## 3. Simple slopes and comparisons

On **Covariate analyses → Simple slopes** choose the covariate, the factors that give the rows, and the values at which the other covariate is held. The table gives the slope (units of the worksheet per unit of the covariate), SE, df, t, p and the interval. **Compare slopes** adds all pairs of levels or each level against a reference level, with the direction written in the table (**Level − Versus**) and a switch to reverse it. Raw and **Holm** p are reported inside each family (the comparisons that share the same held values). The intervals are pointwise t intervals and say so.

## 4. Prediction profile and linked graph

**Covariate analyses → Prediction profile**: the covariate on X, the groups (one curve each), the held values of the other covariate, the number of grid points and the X range (empty = observed range). The band is either the **confidence interval for the mean** or the **prediction interval for an individual observation** (the residual variance is added). **Show the complete observations** adds the data rows to the sheet and the graph. **Add a linked graph** draws the sheet: dotted stretches and a lighter band lie outside the range observed in that group. **Format graph**, zoom, PNG/SVG/PDF export and saving in `.alab` work as for other graphs. Changing the response or excluding a cell recalculates the tables and redraws the graph; if the calculation fails, the graph is marked with the error and the last good figure stays visible.

With long labels the graph uses fewer legend columns. If more room is needed, scroll the figure to read every entry.

## Limits

At most 64 values per covariate; 4096 rows for the means, slopes and comparisons; 2000 grid points and 120,000 profile rows. A larger request is refused with the number of rows and the limit **before** the model is fitted.

## Check it

- `python tests/ancova_extended_reference.py` compares every table with the base-R oracle (`tests/data/ancova-extended/oracolo.R`, tolerance 1e-8 absolute, 1e-7 relative).
- `docs/examples/Ancova-estesa-bilanciato.alab` and `Ancova-estesa-sbilanciato.alab` reopen with the recipe, the excluded cells and the linked graph; `python tests/ancova_extended_projects.py check` recalculates them against the oracle.
- `python tests/bench_ancova_extended.py --window` measures 50,000 observations.
