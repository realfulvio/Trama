# Multifactor ANOVA

[Guide index](index.en.md) · [Italiano](qt-anova-095.md)

Use **Group Comparison → Multifactor ANOVA** when a numeric response depends on one or more categorical factors (treatment, time, sex, batch…) and you want to know which factors, and which combinations of them, explain the differences. With one factor it is a one-way ANOVA; with two or more you can also estimate **interactions**, that is, whether the effect of one factor changes with the level of another.

## Data

Long format: one row per observation, one column for the response and one column per factor.

| Response | Treatment | Time |
|---:|---|---|
| 9 | Control | Start |
| 13 | Control | End |
| 15 | Drug | Start |
| … | … | … |

You can use 1 to 8 factors, each with 2–128 levels in the rows used. Rows with an empty or excluded cell in the response or in a factor are left out. Column and level names are taken literally: spaces, `:` and `$` are fine.

If the data are in a **Grouped** table (rows and columns of groups with replicates), use **Grouped two-way ANOVA**, which reads that layout directly; to switch to long format see [Long to wide and back](reshape-long-wide.md).

## The model: which terms

**Term selection** decides what goes into the model.

* **Full hierarchy** (default): every main effect and every interaction up to the **Interaction order**. With order 1 (the starting value) there are main effects only; with 2 the two-way interactions are added, and so on.
* **Selected terms**: you tick the terms, grouped as **Main effects**, **Two-way interactions** and **Three-way interactions**. You start from the full model and remove what you do not need. Interactions go up to order 3.

An interaction always needs its lower-order terms (strong hierarchy): `Treatment:Time` also needs `Treatment` and `Time`. If one is missing the dialog says so, and **Add required terms** puts them back. If you untick a factor, the terms that use it are set aside and come back when you tick it again; **Remove unavailable terms** deletes them for good.

## Sums of squares

When the groups have different sizes (an unbalanced design), the share of variability given to each term depends on how it is computed. **Sums of squares** has three choices:

| Type | Each term is tested… | When to use it |
|---|---|---|
| **Type III** (default) | after every other term | The usual choice; it does not depend on the order of the factors. |
| **Type I** | after the terms before it, in the **Factor order** | When there is a natural order (a nuisance factor before the one of interest). |
| **Type II** | after the terms that do not contain it | Models without important interactions. |

With Type I, **Factor order** appears: select a factor and move it with **Up** and **Down** (Ctrl+Up and Ctrl+Down work too); below it you can read the order in which the terms enter. With a balanced design the three types give the same result. More detail: [Type I, II and III sums of squares](anova-ss-types.md).

## Example

Eleven measurements of a response with two treatments and two times, unbalanced (2, 3, 2 and 4 replicates):

| | Start | End |
|---|---|---|
| Control | 9, 11, 12 | 13, 15 |
| Drug | 15, 17 | 23, 25, 22, 26 |

With **Full hierarchy**, **Interaction order** 2 and **Type III**:

| Term | SS | df | F | p |
|---|---:|---:|---:|---:|
| Treatment | 148.491 | 1 | 55.684 | 0.00014 |
| Time | 81.123 | 1 | 30.421 | 0.00089 |
| Treatment:Time | 13.754 | 1 | 5.158 | 0.057 |
| Residual | 18.667 | 7 | | |

Treatment and time both matter; the interaction (the drug seems to rise more from start to end) does not reach 0.05 with so few data. With **Type I** the SS of Treatment is 237.576 when Treatment enters first and 153.712 when it enters after Time: in an unbalanced design the order matters. The interaction and residual SS do not change.

## Results

* **ANOVA (type III)** (or *type I* / *type II*): for each term SS, df, MS, F, p, eta² and partial eta², plus the residual row.
* **Model terms**: with **Selected terms**, the list of terms with their order and degrees of freedom.
* **Multiple comparisons**: appears when you choose a factor under **Compare marginal means by** (or factors under **Cell comparison factors**). For each pair of levels it gives the difference, SE, t, raw p, adjusted p and interval, with the chosen **Correction** (Holm by default; also Tukey, Dunnett with the **Control level(s)**, Šídák, Bonferroni and others). In the example, Control − Drug = −7.667 (CI −10.10 to −5.24).

Other options in the dialog add sheets of their own:

* [Estimated marginal means](anova-marginal-means.md), the mean of each level corrected for imbalance;
* [Planned contrasts](anova-planned-contrasts.md);
* [Residual diagnostics](anova-diagnostics-070.md);
* numeric covariates in the model: [Covariates in Multifactor ANOVA](covariate-anova.md) and [Extended ANCOVA](ancova-estesa.en.md);
* a graph of the cell means: [Interaction plot](interaction-plot.md).

## Reading the result

* When an interaction matters, read the main effects of the factors involved with care: the average effect of one factor can hide opposite effects at different levels of the other. Look at the interaction plot.
* The model assumes independent observations, roughly normal residuals and the same variance in every cell. When the same units are measured more than once, use [repeated measures ANOVA](rm-anova-sphericity.md).
* A small p says the means are not all equal, not how different they are: report the means and their intervals too.
* Empty cells (a combination of levels with no data) can make the model impossible to identify; Trama says so and points to the field to change.
