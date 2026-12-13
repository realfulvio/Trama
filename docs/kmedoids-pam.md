# K-medoids (PAM)

Choose **Analyze → K-medoids (PAM)…** (in the analysis window it is under **Clustering**, after the K-means entries). PAM (Partitioning Around Medoids) splits the rows into k clusters around k **medoids**. A medoid is a real row of the worksheet, not an average: the k rows are chosen so that the sum of the distances from every row to its nearest medoid is as small as the swaps can make it.

Choose Euclidean or Manhattan distance. Each centre corresponds to an observation you can open in the worksheet. PAM keeps the N × N distance matrix in memory and accepts up to 4,000 complete rows.

The analysis writes up to eight sheets and adds two linked graphs: the assignments on two of the variables, and the silhouette of every row by cluster. The worksheet is only read.

## An example

`docs/examples/K-medoids-PAM.alab` holds two synthetic worksheets:

- `Misure`: height, weight and diameter of 45 samples, k = 3, Euclidean distance. The weight of C18 is blank, so C18 is listed under **Omitted rows** and N = 44. The medoids are C02, C06 and C07 (15, 15 and 14 rows), the sum of distances is 83.49353127548416 after one swap, and the mean silhouette is 0.6499758594624672. The assignment graph shows height against diameter.
- `Punti`: the nine points of the delivered `swap.csv`, k = 3, Manhattan distance (see below).

## The delivered cases

The test data are in `tests/data/kmedoids/`. On `swap.csv` (nine rows r1–r9, columns X and Y) with k = 3:

| Distance | Medoids | Sum of distances | Sums after each step |
|---|---|---|---|
| Euclidean | r1, r2, r7 | 56.11480417853184 | 102.09841125558704, 78.03091080843888, 56.72232024041306 (BUILD), 56.11480417853184 (SWAP) |
| Manhattan | r1, r2, r7 | 68 | 129, 99, 76 (BUILD), 70, 68 (SWAP) |

`parita.csv` has r1 = r2 and r4 = r5, and the X of the last row is blank. With k = 2 and the Manhattan distance the medoids are r1 and r4 (the earlier of each pair of equal rows), the sum is 4 and the row `assente` is omitted.

`oracolo.R` recomputes the medoids and the sums of `swap.csv` with `cluster::pam` (cluster 2.1.6 gives r1, r2, r7, 56.11480417853183 and 68), `oracolo.py` tries every candidate of every BUILD and SWAP step, and `verifica.py` compares a result with `atteso.json`. The engine output is checked with `python tests/kmedoids_adapter.py engine out.json` then `python tests/data/kmedoids/verifica.py out.json`; the window output with `python -m trama_qt.kmedoids_smoke FOLDER`.

## Data

**Data** page:

| Field | Meaning |
|---|---|
| Variables | At least two different numeric columns, ticked in the list; the order you give is the order of the recipe and of the columns in the sheets. |
| Row identifier (optional) | A caption for the tables, the graphs and the selection bar. It never enters the calculation; two rows with the same identifier stay two rows. |

A row with a blank, excluded, text or non-finite value in any ticked column is left out as a whole and listed with its reason. The banner under the fields tells how many complete rows, variables and distinct points the choice gives, before you run.

When a variable shares a name with a result column, Trama adds a numeric suffix to the variable in **Medoids** and **Assignments**. For instance, a worksheet variable named `Cluster` stays separate from the computed cluster number. The axis selectors and recipe retain the original name.

If a distance or sum exceeds the numeric range, the calculation stops without saving partial results. Scale all the variables down by the same factor and try again. Distances and their sum will be in the new units.

## Options

**Number of clusters (k)** is a whole number from 2 to the number of complete rows minus 1, and not above the number of distinct points (equal rows count once). The dialog refuses any other value on the field.

**Distance**, on the original values (Trama does not standardize; if the variables have different units, standardize them in the worksheet first):

- **Euclidean**: d(x, y) = √Σ (xᵢ − yᵢ)².
- **Manhattan**: d(x, y) = Σ |xᵢ − yᵢ|.

## How PAM works here

The objective is the sum, over the rows used, of the distance to the nearest medoid.

1. **BUILD** takes k steps. Each step adds the row that lowers the sum the most. A row identical to a medoid already chosen is not a candidate, so the starting medoids are distinct points.
2. **SWAP** then evaluates, in each pass, every exchange of a medoid with a row that is not a medoid (and not identical to one), and makes the exchange with the lowest sum. It stops when no exchange lowers the sum by more than the tie tolerance.

The result is a **local** minimum: no single exchange improves it, but another start could reach a lower sum. The Summary says so in its Status column.

Ties are settled the same way every time:

- two candidates tie when their sums differ by at most the tie tolerance, 10⁻¹² × T, where T is the smallest sum of distances from one row to all the others;
- among tied candidates, the one whose set of medoids, sorted by source row, comes first wins;
- a row at the same distance from two medoids joins the medoid on the earlier source row;
- clusters are numbered in the order of the source rows of their final medoids.

So the same worksheet always gives the same medoids. Moving rows can change which of two equal rows becomes the medoid, because the earlier one wins.

## Results

- **Summary**: distance, k, N, omitted rows, variables, distinct points, sum of distances to the medoids, mean distance to the medoid (the sum divided by N), BUILD steps, swaps, mean silhouette and status.
- **Medoids**: one row per cluster with the source row and identifier of the medoid, the size, the sum and the mean of the distances of its rows, and the values of the medoid.
- **Assignments**: every row used, with its cluster, its medoid, its distance to the medoid, whether it is a medoid, and its values.
- **Objective by step**: every BUILD step and every swap, with the row added, the medoid removed, the sum after the step and the improvement.
- **Silhouette**: every row with a (mean distance to the other rows of its cluster), b (smallest mean distance to another cluster), the nearest other cluster and s = (b − a) / max(a, b). A cluster of one row has s = 0 and a, b blank.
- **Silhouette by cluster**: size, mean, minimum and maximum of s per cluster and for all rows.
- **Omitted rows** (only when there are some), with the reason.
- **Settings**: the recipe, the definitions, the tie tolerance, the work used and the limits.

The sum and the mean distance are always labelled apart. Every number is shown, copied and exported with every stored digit.

## Graphs

The **assignment graph** draws the rows on two of the variables (the first two ticked, or the ones chosen on the **Graphs** page), one colour and marker per cluster, with the medoids as stars. **Change → Change parameters…** on the graph picks other variables or hides the stars: the graph is redrawn from the Assignments sheet, nothing is fitted again.

The **silhouette graph** shows one horizontal bar per row, grouped by cluster (cluster 1 on top, the largest values first inside a cluster), with the overall mean as a dashed line.

Click a point or a bar to select it; the bar under the graph names its row and cluster. A double click, or **Show source row**, selects its row in the worksheet. When several points sit on the same spot, a list lets you choose which one. In the result sheets, a double click on a row of Medoids, Assignments, Silhouette or Omitted rows, or **Show source row**, does the same. Rows are found by identity, so this keeps working after the worksheet is sorted or when two rows have the same identifier.

The two graph check boxes on the **Graphs** page add the graphs once; they are not part of the recipe. Style, export (PNG, SVG, PDF) and layouts work as for any other graph.

## Limits, progress and cancel

- At most **4,000 complete rows**. The N × N matrix (128,000,000 bytes at the limit) is checked before anything is allocated: at 4,001 rows the dialog refuses the analysis on the Variables field and says how much memory the matrix would need.
- At most 50,000,000 values (rows × variables).
- A work budget of 100,000,000,000 distance reads for BUILD and SWAP together (BUILD reads Σ (N − t) · N over its k steps, a SWAP pass reads k · (N − k) · N). If the next SWAP pass would go beyond it, the calculation stops, the dialog comes back on the Clusters field with the number of swaps done and the last sum, and nothing is published.

During the calculation the status bar shows the last BUILD step or swap with its sum and improvement. **Cancel** is checked between blocks of the matrix, between BUILD steps and between SWAP blocks; a cancelled calculation publishes nothing and the previous results stay as they were. The recipe is saved only when the calculation succeeds.

## Speed

Measured in the build container (4 cores, Python 3.13, NumPy 2.5), six variables, k = 8, with `python tests/bench_kmedoids.py`:

| Rows | Matrix | BUILD | SWAP (3 passes) | Silhouette | Whole analysis | Traced memory peak |
|---|---|---|---|---|---|---|
| 500 | 0.003 s | 0.003 s | 0.006 s | < 0.001 s | 0.07 s | 8 MB |
| 1,000 | 0.009 s | 0.011 s | 0.027 s | < 0.001 s | 0.11 s | 32 MB |
| 4,000 | 0.11 s | 0.28 s | 0.58 s | 0.007 s | 1.2 s | 289 MB |

The refusal of 4,001 rows takes about 2 ms. A cancel during the matrix, BUILD or SWAP at 4,000 rows ends the calculation within a few milliseconds; in the window, from the click on Cancel to the end, 0.06–0.10 s. BUILD costs about N² operations per step, so a large k takes longer: at 4,000 rows, k = 100 needs about 5 s of BUILD and k = 400 about 23 s.

## Not included

CLARA and other sampling variants, FastPAM, other distances (Gower, correlation), standardization inside the analysis, a choice of k (silhouette over a range of k), and new rows assigned to existing medoids.

## References

Kaufman L., Rousseeuw P. J. (1990), *Finding Groups in Data: An Introduction to Cluster Analysis*, Wiley, chapter 2. Rousseeuw P. J. (1987), Silhouettes: a graphical aid to the interpretation and validation of cluster analysis, *Journal of Computational and Applied Mathematics* 20, 53–65. Maechler M. et al., *cluster: Cluster Analysis Basics and Extensions* (`pam`).
