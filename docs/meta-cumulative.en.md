# Cumulative meta-analysis

[Meta-analysis of effect estimates](meta-analysis.md) can repeat the pooling adding one study at a time, in an order you choose (usually the year of publication). It shows how the estimate and its interval changed as the studies came in. It is an extra page of the same analysis and starts switched off: with the option off the analysis is the one you already had, with the same sheets, graph and numbers. Versione italiana: [Meta-analisi cumulativa](meta-cumulative.md).

## How to switch it on

1. **Analyze → Data Exploration and Summary → Meta-analysis of effect estimates**, or **Change parameters** on an existing analysis.
2. On the **Variables** page choose Study, Estimate, Standard error and Measure as usual; on the **Options** page the pooling model and the interval.
3. On the **Cumulative** page tick **Cumulative analysis**, then choose the **Cumulative order column** and the **Cumulative order direction**.
4. Leave **Add the linked cumulative graph** ticked (field *Cumulative graph*) to get the linked graph as well. Press Run analysis.

The page is not available when a [subgroup](meta-subgroups.en.md) column is chosen: a note says so and the fields stay disabled. It can be used together with *Leave one out*.

## Order

* **(sheet order)**: the studies come in the order of the rows.
* **A numeric column** (for example the year), ascending or descending. Equal values keep the order of the sheet, also in descending order. Large integers (64-bit identifiers) are compared exactly.

Every study used in the pooling needs a finite number in the order column. A blank, excluded, non-numeric or infinite cell stops the analysis with a field error that names the source row, for example `Cumulative order column: source row 3 is blank.` View-only filters and sorts do not change the order. Trama never picks the order on its own and makes no test at each step.

## Calculation

At step *k* the first *k* studies in the chosen order are pooled.

* **Step 1**: the study alone, with its normal interval `y ± z·SE` also when the interval of the analysis is modified Knapp–Hartung. Q, I² and tau² are not defined and stay empty; the *Note* column says so.
* **From step 2**: the same pooling as the main analysis (same model, common effect or Paule–Mandel random effects, same interval, same level) on the first *k* studies. Q and I² use tau² = 0, as in the Heterogeneity sheet: `I² = max(0, 1 − (k − 1)/Q)`.
* **Last step**: equal, digit for digit, to the estimate of the *Pooled* sheet.

With **Ratio** the calculation is on the log scale; estimate and limits are back-transformed once, while the *SE (analysis scale)* column stays on the log scale.

If the Paule–Mandel estimate does not converge at a step, that step stays in the sheet with empty cells and the note `Not calculated: …` followed by the reason; the other steps are calculated anyway. At most 200 studies. The calculation can be cancelled between steps.

## Cumulative sheet

One row per step: *Step*, *Study added*, *Source row*, *Order*, *Studies*, *Estimate*, *SE (analysis scale)*, *Lower*, *Upper*, *Q*, *I² (%)*, *Tau²*, *Note*. The source row tells apart two studies with the same label. Every number shows all its digits on screen, in the copy and in the CSV.

## Cumulative graph

The linked graph reads the Cumulative sheet: one step per row, step 1 at the top, the effect on the X axis and horizontal intervals. Step 1 is an open square, the middle steps filled squares, the last step a dark diamond (it is the pooled estimate). The dashed line marks no effect: 0 for differences, 1 for ratios on a log axis. Labels are taken literally and carry the source row, for example `3. + Studio $ (row 1)`.

The forest plot of the analysis stays as it is. Both graphs reopen with the project and each keeps its own style (title, colours, format). On screen the graph fits the window: with many steps zoom in or export it, because the export uses the height computed from the number of steps.

## Example

The project [Meta-analisi-cumulativa.alab](examples/Meta-analisi-cumulativa.alab) holds the data below (sheet *Studi*, common effect, ordered by Anno ascending) and a second sheet of ratios with Paule–Mandel.

| Studio | Anno | Differenza | SE |
|---|---|---|---|
| Studio $ | 2022 | 4 | 0.5 |
| Studio $ | 2020 | 0 | 0.5 |
| Terzo | 2022 | 1 | 0.5 |
| Quarto | 2021 | 3 | 0.5 |
| Escluso | 2019 | | 0.5 |

*Escluso* has no estimate and is not used. The two 2022 studies keep the order of the sheet (row 1, then row 3):

| Step | Study added | Row | Estimate | SE | Q | I² (%) |
|---|---|---|---|---|---|---|
| 1 | Studio $ | 2 | 0 | 0.5 | | |
| 2 | Quarto | 4 | 1.5 | 0.35355339059327379 | 18 | 94.44444444444444 |
| 3 | Studio $ | 1 | 2.3333333333333330 | 0.28867513459481287 | 34.666666666666664 | 94.23076923076923 |
| 4 | Terzo | 3 | 2 | 0.25 | 40 | 92.5 |

The last step is the pooled estimate: 2 with interval from 1.51000900386498627 to 2.48999099613501373.

## Checks

The case of the acceptance package (`tests/data/meta_cumulative/atteso.json`, `verifica.py`, with the adapter `tests/meta_cumulative_adapter.py`) and an independent comparison with `cumul()` of **metafor** 4.4.0 on R 4.3.3 (`oracolo-metafor.R`, `metafor-cumul.csv`): common effect, Paule–Mandel with the normal interval and with modified Knapp–Hartung, unequal variances, tau² at the boundary; largest relative difference 9.4·10⁻¹⁵. metafor computes I² from the estimated tau², Trama from Q as in the Heterogeneity sheet, so I² is not part of the comparison. The benchmark `benchmark.py` measures 200 studies.

## Limits

* One order per analysis; to compare two orders, duplicate the analysis.
* No test at each step and no correction for repeated looks: the graph describes, it does not decide.
* Not available together with subgroups.
* At most 200 studies.
