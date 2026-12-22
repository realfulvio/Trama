# Process capability

Choose **Analyze → Data summaries and quality → Process capability…** (in the analysis window it is under **Data Exploration and Summary**, after the measurement system study) to compare a measurement with its specification limits. The analysis reports the observed spread within and between subgroups, the capability indices Cp, Cpk, Cpl, Cpu (within-subgroup SD) and Pp, Ppk, Ppl, Ppu (overall SD), and how many measurements actually fall outside the limits.

The analysis writes seven sheets (Summary, Indices, Subgroups, Discarded rows, Outside specification, Histogram data, Settings) and, unless you turn it off, adds a linked histogram with the limits and two normal curves. The worksheet is only read.

Specification limits come from the requirement (drawing, contract, standard), not from the data. They are not control limits: to see whether the process is stable, use the [control charts](control-charts.md) first.

## An example

`docs/examples/Capacita-di-processo.alab` holds the `lotti` sheet below (source `tests/data/process_capability/dati/`) with two analyses and their histograms.

The sheet has 12 rows in five lots. L51 has no measurement and L61 has no lot: both are discarded and listed. With **Measurement** = `Misura`, **Subgroup** = `Lotto`, **Row identifier** = `ID`, LSL = 8 and USL = 14:

| | Value |
|---|---|
| Valid measurements N | 10 |
| Subgroups k | 4 (one of them, lot 4, has a single measurement) |
| Mean | 11 |
| Within-subgroup SD (N − k = 6 df) | 1.9472202409246537 |
| Overall SD (N − 1 = 9 df) | 2.6666666666666665 |
| Cp = Cpk | 0.5135525910130956 |
| Pp = Ppk | 0.375 |
| Below LSL / above USL | 1 (L41 = 7) / 1 (L34 = 16) |

With only USL = 10 the mean is beyond the limit: Cpu = −0.17118419700436519 and Ppu = −0.125, kept negative; Cpk and Ppk are the one-sided indices of the upper side, and Cp, Pp, Cpl and Ppl are not defined.

The same numbers, and those of the other delivered cases (all values repeated within each lot, lots of one measurement, L34 changed from 16 to 13), are in `tests/data/process_capability/atteso.json`; `oracolo.py` recomputes them from the CSV files, `verifica.py` compares an extracted JSON with them and `controllo.R` checks the within-subgroup SD against R `lm(Misura ~ factor(Lotto))`.

## Data

Page **Data**:

| Field | Meaning |
|---|---|
| Measurement | The numeric column. |
| Subgroup | The column that says which subgroup each row belongs to (a lot, a shift, a day). Rows with the same value form one subgroup wherever they are in the sheet: they do not need to be adjacent and subgroups can have different sizes. Subgroups are listed in the order of their first row. |
| Row identifier (optional) | A column that names the rows in Discarded rows and Outside specification. Without it the rows are named by their sheet number. |

A row is discarded, and listed with its reason, when its measurement is empty, excluded, text or not finite, or when it has no subgroup. At least two valid measurements are needed; otherwise the window says so before running.

Page **Specification**:

| Field | Meaning |
|---|---|
| Lower specification limit (LSL), Upper specification limit (USL) | At least one, as a finite number; with both, LSL must be below USL. A decimal comma is accepted in Italian. The value you type is kept with all its digits. |
| Unit (optional) | Shown on the histogram axis and in Settings; up to 40 characters on one line. |
| Add the histogram with the specification limits | On by default. |

A refused recipe marks the field in error, moves to its page and gives it the focus; no table is built.

## Calculation

- Mean: the mean of all N valid measurements (each subgroup weighted by its size).
- Within-subgroup SD: √( ΣΣ (x − x̄ᵢ)² / (N − k) ), the pooled SD of the subgroups. A subgroup of one measurement contributes to N and to the mean but adds no degree of freedom. When N − k = 0 (every subgroup has one measurement) the within-subgroup SD is not estimable and the Cp family stays empty.
- Overall SD: the sample SD of the N measurements, with N − 1 degrees of freedom.
- No c4 or d2 correction is applied.
- Indices: Cpl = (mean − LSL)/(3 s), Cpu = (USL − mean)/(3 s), Cp = (USL − LSL)/(6 s), Cpk = min(Cpl, Cpu), with s the within-subgroup SD; Pp, Ppk, Ppl and Ppu the same with the overall SD. Negative values are reported as they are.
- With one limit only, the index of that side is computed and Cpk (Ppk) is that one-sided index, said explicitly in the Note column; Cp, Pp and the other side are not defined.
- An SD of zero is shown as 0, and the indices that would divide by it are reported as not estimable, with a note.

The sums are computed in exact rational arithmetic on the stored values, with one rounding at the end, so a constant offset (even 10¹²) added to every measurement leaves the SDs and the indices unchanged.

The counts below LSL and above USL are strict: a measurement exactly on a limit conforms. Shares and observed PPM are the counts divided by N. Nothing is extrapolated from the normal curves: the analysis does not estimate an expected defect rate and gives no verdict. The indices describe the data; reading them as a property of the process assumes the process is stable and that the normal model fits.

## Results and histogram

- **Summary**: N, k, subgroups of one measurement, discarded rows, mean, the two SDs with their degrees of freedom, the limits, counts, shares and observed PPM.
- **Indices**: the eight indices with dispersion, side, value, SD used, formula and note.
- **Subgroups**: n, mean, SD, within sum of squares and degrees of freedom of each subgroup.
- **Discarded rows**: sheet row, identifier, subgroup and reason.
- **Outside specification**: each measurement below LSL or above USL, the limit and how far beyond it.
- **Histogram data**: the bins the histogram reads.
- **Settings**: the recipe, the formulas used and the reference.

All numbers are shown and copied with every stored digit. A double click on a row of Discarded rows or Outside specification, or **Show source rows**, selects its row in the worksheet; the row is found by identity, so this works also after the worksheet is reordered.

The histogram shows the density of the measurements, the limits as dash-dot lines labelled LSL and USL, the mean as a dotted line, the normal curve with the within-subgroup SD as a solid line and the one with the overall SD as a dashed line: the two curves differ by line style, not only by colour. A curve whose SD is zero or not estimable is left out. A limit far outside the data is marked by an arrow at the edge of the axis, with its value in the legend. The legend sits below the plot and keeps every digit. The histogram is a normal graph: style, export (PNG, SVG, PDF, TIFF) and layouts work as for other graphs and do not recalculate the analysis.

## Edits and recalculation

Editing, excluding or reordering rows recalculates the analysis once; one Undo restores the previous results exactly, and Redo repeats the edit. Changing only the limits, the unit or the histogram option (Change parameters…) reuses the statistics already computed for the same measurements and subgroups, so it does not go through the data again. In Trama, Edit → Undo covers worksheet edits; a change of the recipe is reverted by opening Change parameters… again (Cancel leaves the recipe and the results as they were). A `.alab` project keeps the recipe.

On the delivered load sample (50,000 measurements in 7,001 subgroups that are not adjacent) the calculation takes about 0.1 s and the histogram about 0.15 s; in the window the first result with its histogram appears in under a second (Linux container, 4 CPUs; `tests/bench_process_capability.py`).

## Not included

Expected defect rates or PPM from the normal curves, confidence intervals for the indices, Cpm and target values, non-normal capability (transformations, percentile methods), stability checks (use the control charts), and a pass/fail judgement.

## References

NIST/SEMATECH e-Handbook of Statistical Methods, §6.1.6 (process capability). Montgomery D. C., *Introduction to Statistical Quality Control*, 8th ed., Wiley 2019, ch. 8. ISO 22514-2:2017, *Statistical methods in process management — Capability and performance — Part 2*.
