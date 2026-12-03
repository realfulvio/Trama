# Paired proportions (McNemar)

[Guide index](index.en.md) · [Italiano](paired-proportions.it.md)

Use **Group Comparison → Paired proportions** when the same subjects, or matched pairs, are classified twice on a yes/no outcome: before and after a treatment, with two diagnostic tests, by two raters. It compares the two proportions of positives with McNemar's test. The **Contingency table** analysis is not a substitute: it treats the two classifications as independent groups.

## The four cells

Each pair falls in one of four cells, always read **Before → After**:

| | After negative | After positive |
|---|---|---|
| **Before negative** | a: stays negative | b: **gain** |
| **Before positive** | c: **loss** | d: stays positive |

Only the discordant pairs, b and c, say anything about a change. The pairs that did not change (a and d) count in the proportions but not in the test.

## Data

**Input format** offers two layouts.

* **Observations** (default): one row per pair, with the two classifications in **Before** and **After**. **Negative value** and **Positive value** give the codes, 0 and 1 by default. Text codes are case-sensitive (`yes` and `Yes` differ); numbers match by value (`1` and `1.0` are the same). A pair with an empty or excluded cell is dropped as a whole and counted. A value that matches neither code is an error that names the column, the value and the row.
* **Count matrix**: the 2 × 2 table already counted, in two numeric columns, **After negative counts** and **After positive counts**. Row 1 is Before negative and row 2 is Before positive. Counts must be whole numbers ≥ 0.

## Options

| Field | What it does |
|---|---|
| Test | **Exact** (default), **Mid-p** or **Chi-square with continuity correction**. |
| Confidence level (%) | For the odds ratio interval. Default 95. |
| Graph | Off by default. On, it draws four bars with the counts of each cell. |

**Which test?** All three are two-sided and use only b and c. **Exact** is the binomial test of b out of b + c; it is safe but conservative (its real error rate is below the nominal one). **Mid-p** corrects that and is often recommended. The chi-square is the classic large-sample version.

## Example

Sixty patients tested before and after a treatment (Count matrix):

| | After negative | After positive |
|---|---:|---:|
| Before negative | 30 | 12 |
| Before positive | 3 | 15 |

Positives go from 30% before to 45% after, a difference of 0.15. There are 15 discordant pairs: 12 gains and 3 losses.

| Test | Statistic | p |
|---|---:|---:|
| Exact | | 0.0352 |
| Mid-p | | 0.0213 |
| Chi-square with continuity correction | 4.267 | 0.0389 |

The matched odds ratio is 12 / 3 = 4.0, 95% CI 1.08 to 22.09: a discordant pair is four times more likely to be a gain than a loss. The interval is wide because it rests on 15 pairs only.

## How it is computed

With D = b + c discordant pairs and m = min(b, c):

* **Exact**: p = min(1, 2 · P(B ≤ m)) with B ~ Binomial(D, ½).
* **Mid-p**: p = min(1, 2 · P(B ≤ m) − P(B = m)).
* **Chi-square**: χ² = max(|b − c| − 1, 0)² / D, one degree of freedom.
* **Matched odds ratio** b / c, with the Clopper–Pearson exact interval of b out of D written as odds. The interval is the same whatever test you choose.

The difference (b − c) / N between the two proportions is reported without an interval. The interval in the results belongs to the odds ratio, not to that difference.

With no losses (c = 0) the odds ratio and its upper limit are infinite; with no gains (b = 0) they are 0. With no discordant pairs at all, p = 1 and the odds ratio cannot be estimated; the **Note** row says so.

## Results

Sheet names stay in English in both languages.

* **Paired counts**: the 2 × 2 table.
* **Paired proportions**: N pairs, the two proportions of positives, their difference, the discordant pairs, the chi-square (only for that test), p, the matched odds ratio with its interval, the test used, the dropped pairs and a note.
* **Pairs** (Observations only): each pair used with its source row and its transition (*Unchanged negative*, *Gain*, *Loss*, *Unchanged positive*).

## Limits

The outcome must be binary: recode other answers first. For three or more occasions use [Cochran's Q](cochran-q.md). To plan the number of pairs before the study see [Power for paired proportions](mcnemar-power.md). Tables larger than 2 × 2 (Stuart–Maxwell, Bowker) and intervals for the difference of proportions are not available.

## References

McNemar Q. Note on the sampling error of the difference between correlated proportions or percentages. *Psychometrika* 1947;12:153–157. [doi:10.1007/BF02295996](https://doi.org/10.1007/BF02295996)

Clopper CJ, Pearson ES. The use of confidence or fiducial limits illustrated in the case of the binomial. *Biometrika* 1934;26:404–413. [doi:10.1093/biomet/26.4.404](https://doi.org/10.1093/biomet/26.4.404)

Fagerland MW, Lydersen S, Laake P. The McNemar test for binary matched-pairs data: mid-p and asymptotic are better than exact conditional. *BMC Med Res Methodol* 2013;13:91. [doi:10.1186/1471-2288-13-91](https://doi.org/10.1186/1471-2288-13-91)
