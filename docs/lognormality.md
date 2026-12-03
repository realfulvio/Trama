# Normal and lognormal distributions

[Guide index](index.en.md) · [Italiano](lognormality.it.md)

Many biological measurements (concentrations, titres, times, sizes) are skewed to the right: most values are small and a few are much larger. Often their logarithms are roughly normal, which means the data follow a **lognormal** distribution. **Data Exploration and Summary → Normality tests** can test the data for normality, for lognormality or both, and can tell you which of the two distributions fits better.

## Options

| Field | What it does |
|---|---|
| Variables | The columns to test. Each column is tested on its own. |
| Distribution | **Normal** (default), **Lognormal** or **Both**. |
| Tests | Shapiro–Wilk, D’Agostino–Pearson, Anderson–Darling, Kolmogorov–Smirnov (Lilliefors). |
| Alpha | The significance level used in the results (default 0.05). |
| Compare distributions | Adds a table that compares the normal and lognormal fit of each column. Off by default. |
| Q–Q plot, Q–Q variable | A Q–Q plot of one of the chosen columns. With **Both** you get a normal and a lognormal panel. |

**Lognormal** runs the same tests on the natural logarithms of the data. A lognormal distribution has only positive values, so a column with a zero or a negative value gets **Not tested** with the reason; the other columns and the normal tests are unaffected. Trama never drops those values to make a column look lognormal. Blank and excluded cells are left out, as in every analysis.

## Comparing the two distributions

With **Compare distributions** Trama fits a normal and a lognormal distribution to each column by maximum likelihood and compares them with Akaike's criterion (AIC). Both models have two parameters, so the comparison comes down to which likelihood is higher. The table, **Distribution comparison**, gives for each model the estimated location and scale, the log likelihood, AIC, ΔAIC and the **relative weight**, a percentage that adds up to 100 over the two models.

For the lognormal model, location and scale are the mean and standard deviation of the natural logarithms. Its likelihood is computed on the original values, so the two AIC values can be compared directly.

### Example

Twelve concentrations:

`2.1, 3.4, 1.8, 7.9, 4.2, 2.9, 12.5, 3.1, 5.6, 2.4, 1.5, 9.8`

| Distribution | Location | Scale | Log likelihood | AIC | ΔAIC | Relative weight (%) |
|---|---:|---:|---:|---:|---:|---:|
| Normal | 4.7667 | 3.3700 | −31.606 | 67.213 | 7.245 | 2.60 |
| Lognormal | 1.3386 | 0.6534 | −27.984 | 59.968 | 0 | 97.40 |

Shapiro–Wilk rejects normality of the raw values (W = 0.837, p = 0.025) and does not reject it for the logarithms (W = 0.950, p = 0.64). The comparison agrees: the lognormal model has an AIC 7.2 lower and 97% of the relative weight. The geometric mean is e^1.3386 ≈ 3.81.

### How to read the weight

The relative weight says which of these **two** models the data support more. It is not a p value and not the probability that the data really are lognormal. If neither model describes the data well (for example a bimodal sample), one of them still gets most of the weight. Look at the Q–Q plot before relying on it.

With fewer than three values, identical values, or a zero or negative value, the comparison is not computed and the table says why. Trama does not fill in a 50/50 or 100/0 split in those cases.

## Q–Q plot

With **Both**, the Q–Q output has a normal panel and a lognormal panel for the chosen variable. In the lognormal panel the points are the logarithms of the data, centred on the largest value; the axis title says so and the settings sheet gives the offset. The centring does not change the shape of the plot. The Q–Q variable must have only positive values if a lognormal panel is requested.

## Results

Result sheet and column names stay in English in both languages, so a saved project or an exported file does not depend on the interface language. Lognormal tests are in **Lognormality tests**, the comparison in **Distribution comparison**, the lognormal Q–Q points in **Lognormal Q–Q coordinates**.

Projects saved before these options existed open as before and give the same results.
