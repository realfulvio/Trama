# Equivalence test (TOST)

[Guide index](index.en.md) · [Italiano](equivalence-tost-071.it.md)

Use **Group Comparison → Equivalence test (TOST)** when you want to show that a difference is **small enough not to matter**, for example that a new instrument reads like the old one. A non-significant t-test cannot do that: it only fails to find a difference, which may simply mean too few data.

Before looking at the data you declare an **equivalence zone**: how far below and above zero the difference may go and still count as negligible. The test then checks whether the whole interval of the difference lies inside that zone.

## Options

| Field | What it does |
|---|---|
| Design | **One-sample** (default): one column against a fixed value. **Paired**: two columns measured on the same subjects. **Student**: two independent groups with a common variance. **Welch**: two independent groups with separate variances. |
| Response, Reference | One-sample only. The difference is mean(Response) − Reference. |
| First, Second | The other designs. The difference is always **First − Second**. |
| Lower margin, Upper margin | The zone, in the units of the difference, with Lower < 0 < Upper. They need not be symmetric. Both start at 0, so the analysis does not run until you set them. |
| Alpha | Default 0.05. The interval shown has level 1 − 2·Alpha, so 90% for Alpha 0.05. |

The margins come from the science, not from the data: an acceptable difference in a clinical measurement, a tolerance in a specification. Trama does not suggest any. Choose them before the experiment and write them in the report.

For Paired, only rows with both values are used; for Student and Welch, empty cells are dropped from each column separately.

## Example

Twelve samples measured with a new and a standard instrument (Paired design). The mean difference New − Standard is 0.575, with SE 0.126 and a 90% interval from 0.348 to 0.802.

| Zone | p lower | p upper | p TOST | Conclusion |
|---|---:|---:|---:|---|
| −2 to 2 | 2.2 · 10⁻¹⁰ | 1.1 · 10⁻⁷ | 1.1 · 10⁻⁷ | **Equivalent** |
| −0.5 to 0.5 | 0.000002 | 0.718 | 0.718 | **Not demonstrated** |

The new instrument reads slightly higher, and the interval excludes zero: an ordinary paired t-test would call the difference significant. Yet if ±2 units do not matter for the use, the two instruments are equivalent. If the limit is ±0.5, the interval goes beyond 0.5 and equivalence is not shown. The same data, two answers: the zone decides.

## How it is computed

With difference *d*, standard error *se* and degrees of freedom *ν* (n − 1 for One-sample and Paired; n₁ + n₂ − 2 for Student; Welch–Satterthwaite for Welch), the two one-sided tests are:

| Test | Null hypothesis | t | p |
|---|---|---|---|
| Lower | *d* ≤ Lower margin | (*d* − Lower) / *se* | P(T ≥ t) |
| Upper | *d* ≥ Upper margin | (*d* − Upper) / *se* | P(T ≤ t) |

p TOST is the larger of the two. The interval is *d* ± t(1 − Alpha, *ν*) · *se*. The result is **Equivalent** when both p values are below Alpha and the interval lies strictly inside the zone; otherwise it is **Not demonstrated**. "Not demonstrated" does not mean the groups differ: the data are not enough to show equivalence with this zone.

## Results

* **Equivalence summary**: one row with design, labels, N, difference, SE, df, margins, Alpha, the interval, both t and p, p TOST, conclusion and status.
* **Equivalence tests**: the two null hypotheses written out, with statistic, df, p and whether each is rejected.
* **Data used**: the values that entered the test, with their source row (for Paired, also the differences).
* **Settings**: design, margins, Alpha and the decision rule.

The graph shows the estimate with its interval, the two margins as dashed lines, the zone as a shaded band and the zero line. Its title repeats the conclusion of the table.

When the standard error is zero or the numbers cannot be represented, the result says **Inference unavailable** with the reason, and the p values and interval stay empty.

## Reading the result

* The conclusion is only as good as the margins. Narrow margins chosen after seeing the data, or wide ones that make everything equivalent, make the test meaningless.
* The usual t-test assumptions apply: independent observations and roughly normal differences (or means).
* For non-inferiority (only one side matters) or equivalence of ratios, this analysis is not the right tool.

## Reference

Schuirmann DJ. A comparison of the two one-sided tests procedure and the power approach for assessing the equivalence of average bioavailability. *J Pharmacokinet Biopharm* 1987;15:657–680. [doi:10.1007/BF01068419](https://doi.org/10.1007/BF01068419)
