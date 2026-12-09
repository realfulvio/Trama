# Measurement system study (Gage R&R)

Choose **Analyze → Measurement system study (Gage R&R)…** (in the analysis window it is under **Data Exploration and Summary**, right after the control charts) to see how much of the observed variation comes from the gauge and the people measuring, and how much from the parts. The study is crossed: every operator measures every part the same number of times.

Parts and operators are random factors. The variance components come from the two-way ANOVA through the expected mean squares; there is no average-and-range method.

The analysis writes seven sheets (Design, Omitted rows, ANOVA, Variance components, Means, Summary, Settings) and adds two linked graphs: the components and the part × operator interaction. The worksheet is only read: no cell is filled in, corrected or moved.

## An example

`docs/examples/Gage-RR.alab` holds the sheet `Misure` (source `tests/data/gage_rr/dati/incrociato.csv`): 3 parts, 2 operators, 2 trials, 12 measurements. It has two studies: one with the interaction, k = 6 and specification limits 80 and 120; one additive, with k = 5.15 and no limits.

With the interaction model:

| Source | DF | SS | MS | F | p |
|---|---|---|---|---|---|
| Part | 2 | 288 | 144 | 36 | 0.02702702702702703 |
| Operator | 1 | 48 | 48 | 12 | 0.07417990022744854 |
| Part × operator | 2 | 8 | 4 | 2 | 0.21599999999999997 |
| Repeatability | 6 | 12 | 2 | | |
| Total | 11 | 356 | | | |

Part and operator are tested against the interaction, the interaction against repeatability. The components are: repeatability 2, operator (48 − 4)/6 = 7.333333333333333, interaction (4 − 2)/2 = 1, part (144 − 4)/4 = 35. So Gage R&R = 10.333333333333334 (SD 3.2145502536643185) out of a total variance of 45.333333333333336. Gage R&R is 22.794117647058822 % of the variance, 47.74318553161155 % of the study variation and 48.218253804964775 % of the tolerance (6 · 3.2145502536643185 / 40). The number of distinct categories (ndc) is 2.

`tests/data/gage_rr/atteso.tsv` holds 350 values of five cases, computed with R by `oracolo.R`; `verifica.py` compares them with a TSV written by the adapter `tests/gage_rr_adapter.py`.

## Data

One row per measurement, in long format. **Data** page:

| Field | Meaning |
|---|---|
| Measurement | The numeric column. |
| Part | The column that names the part (text or numbers). |
| Operator | The column that names the operator. |
| Replicate (optional) | The number or name of the trial. With this column every combination must have the same replicate identifiers, all different; without it, the valid measurements of each combination are counted. |
| Row identifier (optional) | A column of row names, shown in the omitted rows. |

Each column can have one role only. A blank, excluded, text or non-finite measurement, or a row without part or operator, stays out and is listed with its reason in the Omitted rows sheet.

Below the fields a grid shows how many valid measurements each part × operator combination has, zero included. The study runs only if what remains is balanced: every combination with the same number of measurements, at least 2, and at least 2 parts and 2 operators. If not, the grid colours the combinations that break the balance and the line above it names one, with its worksheet rows. In `sbilanciato.csv`, for example, P3 / O2 has one measurement and the others two: the window says so before calculating and estimates nothing. Excluding the same replicate in every combination keeps the design balanced with one trial less; excluding it in a single combination makes it not estimable.

## Model

**Model** page:

| Field | Meaning |
|---|---|
| Model | **With part × operator interaction** (default) or **Additive (no interaction)**. In the additive model the sums of squares and degrees of freedom of the interaction are pooled into the error, which becomes "Repeatability (pooled)", and part and operator are tested against it. |
| Study variation multiplier k | The study variation is k × SD. Default 6; 5.15 in older practice. A decimal comma is accepted. |
| Lower, Upper specification limit | Optional, but both or neither, with the upper one greater than the lower. They are used only for the % tolerance column. |

The model stays the one you chose, whatever the p value of the interaction: the Summary reports that value for information only.

## Calculation

The sums of squares come from the cell, part and operator totals, in exact rational arithmetic on the stored values, with one final rounding. No design matrix is built, and shifting every measurement (by 10¹², say) does not change the sums of squares.

With a parts, b operators and n trials:

- repeatability σ²ₑ = MSₑ;
- interaction σ²ₚₒ = (MSₚₒ − MSₑ)/n;
- operator σ²ₒ = (MSₒ − MSₚₒ)/(a·n), part σ²ₚ = (MSₚ − MSₚₒ)/(b·n); in the additive model the pooled error takes the place of MSₚₒ;
- reproducibility = operator + interaction; Gage R&R = repeatability + reproducibility; total variation = Gage R&R + part.

A negative estimate is reported as zero; the raw value stays in the "Raw estimate" column and a notice above the results names the truncated components. The percentages are: variance share 100·σ²/σ²ₜₒₜ, % study variation 100·SD/SDₜₒₜ and % tolerance 100·k·SD/(USL − LSL). ndc = ⌊1.41·SDₚ/SD_GRR⌋, at least 1, computed exactly with 141/100. If Gage R&R is zero, ndc cannot be estimated and the Summary says so; if the total variation is zero too, the percentages stay blank.

No acceptance threshold (10 %, 30 % or any other) is applied: interpreting the study is up to you.

## Results

- **Design**: the grid of counts, parts × operators.
- **Omitted rows**: worksheet row, identifier, part, operator and reason.
- **ANOVA**: DF, SS, MS, F with its denominator and denominator DF, p.
- **Variance components**: for each source its kind (component or subtotal), the raw estimate, the variance, the SD, the study variation and the three percentages, with a note on truncated estimates.
- **Means**: for each combination the number of measurements, mean, range, minimum, maximum and worksheet rows. The interaction graph reads this sheet.
- **Summary**: model, counts, k, limits, tolerance, the main Gage R&R values, ndc, the interaction p value and the truncated components.
- **Settings**: the recipe.

Every number is shown and copied with all its stored digits.

## Graphs

The **components** graph shows horizontal bars for the components and, hatched, the subtotals (Gage R&R, reproducibility, total variation), with the full value next to each bar. The **Metric** box below the graph chooses variance share, % study variation or % tolerance; % tolerance is disabled when the study has no specification limits.

The **interaction** graph has the parts on the X axis and one line per operator, with different colours and markers. The **Part order** box chooses worksheet order or ascending or descending part mean. Click a point to select its combination: a ring marks it and the banner below gives part, operator, mean, number of measurements and rows. Double-click it, or use **Show source rows**, to select its worksheet rows. The rows are found by identity, so after the worksheet is reordered the combination still opens its own rows. In the results, a double click on a row of Means, a cell of Design or a row of Omitted rows does the same.

Changing the metric or the order recalculates the graph only, from the sheet it reads: the ANOVA is not repeated. Style, export (PNG, SVG, PDF, TIFF) and layouts work as for any other graph; the selection ring is never exported.

Editing a measurement recalculates the study and both graphs; Undo and Redo do the same. An `.alab` project keeps the columns, model, k and limits.

On 50,000 measurements (500 parts × 10 operators × 10 trials, generated by `genera_benchmark.py`) the calculation takes about 0.16 s and about 13 MiB of Python memory; in the window the study with its two graphs takes about 1 s, an edit with its recalculation about 0.4 s.

## Not included

Nested or unbalanced designs (REML), the average-and-range method, confidence intervals for the components, type 1 studies, bias and linearity, attribute studies.

## References

Automotive Industry Action Group, *Measurement Systems Analysis Reference Manual*, 4th ed., 2010. Montgomery D. C., Runger G. C., "Gauge capability and designed experiments. Part II", *Quality Engineering* 6(2), 1993. Burdick R. K., Borror C. M., Montgomery D. C., *Design and Analysis of Gauge R&R Studies*, SIAM/ASA 2005.
