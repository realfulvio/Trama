# K-means: new observations

**New observations** are rows of another worksheet assigned to the clusters of a **K-means** fit that already ran.
Each row goes to the **nearest final center**, in the distance and column scaling chosen for the fit. New rows **never
change the fit**: centers, clusters of the estimation rows, sums of squares and reports come from the worksheet of the
analysis only.

## How to use it (Classic)

1. Open the worksheet with the estimation data and choose **Analysis → Analyze data… → K-means**.
2. On the **Data**, **Options** and **Output** tabs set variables, number of clusters, scaling, distance and algorithm
   as usual.
3. On the **New observations** tab:
   - turn on **Assign new observations**;
   - choose the **New observations sheet** (another data worksheet of the project);
   - in the map, pair each K-means **variable** with a **column** of that worksheet. Columns with the same name are
     proposed; any other pairing is explicit. The column order of the worksheet does not matter. The **Check** column
     reports *Not assigned*, *Column not found* or *Assigned twice* at once, and OK stays blocked with the focus on
     the first row to fix;
   - optional: the **Label column** (for example `id`) and **Report distances to every cluster**.
4. **Run analysis**.

Tab moves between controls, inside the map too; Enter confirms the dialog, Esc closes it without changes, F1 opens the
keyboard shortcuts. The tab exists for **K-means clustering** only, not for model selection.

## What you get

- **New observation assignments**: one row for every non-empty row of the worksheet, with **Source row** (position in
  the worksheet, from 1), **Row identity** (the stable identity of the row, unchanged when rows move), the optional
  **Label**, the **Cluster**, the **Distance** to its center, the next nearest **Second cluster**, the **Second
  distance**, the **Margin** (second distance minus distance) and the **Status**. Two rows with the same label stay two
  separate rows.
- A row with a missing, excluded or non-numeric value in a mapped column stays in the table without a cluster, and the
  status names the variable and the column (for example *Missing value in "X" (column "misura_x")*). With the
  **cosine** distance a zero vector, and with the **Pearson correlation** a constant row, stay without a cluster with
  their reason; the other rows are assigned as usual.
- A row whose distance to a center exceeds the numeric range is marked and remains unassigned.
- Projects using the second worksheet require ALAB 42. Older readers reject this version rather than opening an incomplete analysis.
- **New observation model**: for each variable the column read, the **shift** and **divisor** of the scaling, and the
  cluster centers in **original units**.
- **New observation rule**: rule, distance, scaling, tie handling, how many rows were assigned, tied or not assigned,
  and how many estimation rows are not in the cluster of their nearest center.
- With **Report distances to every cluster**: **New observation distances**, the distance of every row to every
  center.

Distances are **not probabilities** and Trama computes none. Every stored digit is shown on screen and Copy writes all
of them.

## The calculation

For each complete row `z = (x − shift) / divisor`, with the scaling of the fit: none (0 and 1), centered (the means of
the complete estimation rows) or standardized (the means and sample standard deviations, n − 1). The centers are the
final centers of the fit, in the same scaling and in the order the fit stored them; they are never read back from the
rounded digits of the grid. The distance is the one of the fit: **Euclidean** (the distance, not its square),
**Manhattan**, **cosine** (1 − cos) or **Pearson correlation** (1 − r).

- **Tie**: when two clusters have exactly the same computed distance, the row goes to the first in fit order, the
  status is *Tie* and both distances stay.
- **One cluster**: second cluster, second distance and margin are empty.
- **Hartigan–Wong**: the fit places the estimation rows by transfers that minimize the squared Euclidean
  within-cluster sum of squares, so an estimation row can sit in a cluster whose center is not its nearest. New rows
  still follow the nearest-center rule, and the rule table says how many estimation rows are exceptions.

## Recalculation, Undo and projects

- Editing **only the new-observation worksheet** recalculates the assignment with the fit already made (no new
  K-means).
- Editing the **estimation worksheet**, or a fit setting, fits K-means again **once**.
- Undo/Redo of a data edit returns the assignment to its previous state in one step.
- A cancelled calculation, an error or a project switch leave no partial results.
- The recipe (worksheet, map, labels, per-cluster distances) is saved in the `.alab` and reopens unchanged. Renaming
  the new-observation worksheet updates the recipe. If a mapped column disappears, or the worksheet is deleted, the
  dialog shows it as *(missing)* and asks for a new map before calculating.
- A K-means saved without this option gains no new key and gives the same results as before.

## Limits

Up to 1,000,000 rows in the new-observation worksheet. The per-cluster distance table holds at most 5,000,000 cells
(rows × clusters): the limit is checked before it is allocated. New observations are not drawn on the K-means graph.

## How to verify

- `python -m unittest tests.test_kmeans_new_observations` compares Trama with the independent Euclidean oracle
  (`tests/data/kmeans_new_observations/atteso.csv`, unscaled, centered and standardized), with the elementary
  definitions of Manhattan, cosine and Pearson and, when installed, with scikit-learn.
- `docs/examples/K-means-nuove-osservazioni.alab` reopens with both worksheets and the map.
- `python tests/bench_kmeans_new_observations.py` measures 50,000 new rows × 6 variables with k = 8.
