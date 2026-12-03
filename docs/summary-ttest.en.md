# Unpaired t-test from summaries

[Guide index](index.en.md) · [Italiano](summary-ttest.md)

Use **Group Comparison → Unpaired t-test from summaries** when you need to compare two independent groups but only have the mean, the spread and the size of each, for example from a paper. If you have the individual values, use the ordinary t-test: it also lets you check how the data are distributed.

## Data

Two layouts, chosen under **Input**:

* **Groups in rows**: one row per group, with columns for **Group** (optional), **Mean**, **Dispersion** and **Sample size**.
* **Summary subcolumns**: columns named like `A [Mean]`, `A [SD]`, `A [N]`, one set per group, chosen under **Variables**; **Summary row** says which row to read.

**Dispersion type** says what the column holds: **SD**, **SEM** or **CV (%)**. Trama converts it to an SD: SD = SEM × √N, or SD = |mean| × CV / 100 (a zero mean cannot convert a CV). Check this choice carefully: mixing up SD and SEM changes the result a lot.

You need exactly two complete groups, each with a whole-number N of at least 2, and at least one positive SD. Rows with an empty or excluded cell are skipped and listed in the **Omitted groups** sheet.

## Options

| Field | What it does |
|---|---|
| Design | **Welch** (default): separate variances, Welch–Satterthwaite degrees of freedom. **Student**: common variance, N₁ + N₂ − 2 degrees of freedom. |
| Null difference | The difference under the null hypothesis, 0 by default. |
| Confidence level (%) | Default 95. It changes the interval, not the p value. |

The test is two-sided. The difference is always **first group minus second**, in the order they appear in the sheet.

**Welch or Student?** Welch works whether the variances are equal or not, and costs very little when they are equal: it is the safer choice. Student is right only when the two variances really are similar.

## Example

Systolic pressure in two groups from a paper: placebo mean 142.0, SD 12.0, N 24; drug mean 134.5, SD 15.0, N 20.

| Design | Difference | SE | df | t | p | 95% CI |
|---|---:|---:|---:|---:|---:|---|
| Welch | 7.5 | 4.153 | 36.17 | 1.806 | 0.079 | −0.92 to 15.92 |
| Student | 7.5 | 4.069 | 42 | 1.843 | 0.072 | −0.71 to 15.71 |

The drug lowers the mean by 7.5 mmHg, but the interval includes zero: with these numbers the difference is not shown. Entering the standard errors (2.449 and 3.354) with **SEM** gives the same result.

## Results

* **t-test**: the two groups with their source rows, difference, SE, interval, null difference, t, df, p, and a note when something cannot be represented.
* **Summaries used**: the mean, SD and N actually used, after conversion.
* **Omitted groups**: the skipped rows and why.
* **Settings**: the choices made.

The graph shows the difference of the means with its interval.

## Reading the result

* The test assumes independent groups and roughly normal means. Summaries cannot show the distribution, outliers, or whether the measurements were paired: check that in the source of the data.
* For paired groups (the same people before and after) this test is wrong: you need the individual differences.
* The interval estimates the difference between the means, not where a new observation will fall.
