# Principal coordinates and PERMDISP

Choose **Analyze → Principal coordinates and PERMDISP…** (in the analysis window it is under **Data Exploration and Summary**, right after PERMANOVA). The analysis does two things on the distances between the rows:

- **principal coordinates (PCoA)** place the rows on a few axes that keep their distances as closely as possible, so the cloud can be looked at in two dimensions;
- **PERMDISP** (optional) tests whether the groups are equally spread: it measures how far each row lies from the centroid of its own group and compares those distances with a one-way ANOVA, with p from permutations.

The two questions differ from PERMANOVA. PERMANOVA asks whether the groups sit in different places in the space of the distances; PERMDISP asks whether they are equally dispersed. A significant PERMANOVA with very different dispersions can come from the spread rather than from the position, which is why the two are usually read together.

The analysis writes eight sheets and adds two linked graphs: the ordination and, when the test is on, the distances to the centroids. The worksheet is only read.

## An example

`docs/examples/PCoA-PERMDISP.alab` holds two synthetic sheets, both analysed with seed 147 and 999 permutations:

- `Comunità`: counts of five species in 24 samples from three sites, Bray–Curtis distance. The `Margine` samples are more spread than those of `Bosco` and `Prato` (mean distance from the centroid 0.41 against 0.32); PERMDISP gives F = 19.01 and p = 0.001. The ordination graph shows the segments from each sample to its site centroid.
- `Misure`: pH, weight and density of 30 subjects in three groups, standardized Euclidean distance. `Trattato 2` is the most dispersed group (mean distance 2.14 against about 0.8), F = 22.70 and p = 0.001. One weight is blank, so that subject is listed under **Omitted rows** and N = 29.

The delivered acceptance data are in `tests/data/pcoa/` (`dati/euclidea.csv` and the others). On `euclidea` (11 rows, three groups, r11 has a blank Z) with the Euclidean distance:

| Axis | Eigenvalue | Inertia (%) |
|---|---|---|
| 1 | 135.1874415511685 | 65.78464309059292 |
| 2 | 61.18201369089382 | 29.772269435958055 |
| 3 | 9.130544757937754 | 4.443087473449028 |

| Group | N | Mean distance | SD of distances |
|---|---|---|---|
| A | 3 | 1.1146739375265573 | 0.3691246666081258 |
| B | 4 | 3.0318670996681845 | 0.7026444240150928 |
| C | 3 | 1.6355240204967083 | 0.5665025162351481 |

PERMDISP: sums of squares 6.9946406668922405 (groups, 2 df) and 2.395483800597133 (residual, 7 df), F = 10.219748648694802; with seed 147 and 999 permutations p = 0.017.

`oracolo.R` recomputes the expected values with `cmdscale` and `vegan::betadisper` (vegan 2.6.4 agrees on all five cases) and `verifica.py` checks the output of the engine (`python tests/pcoa_adapter.py out.tsv`) or of the window against `atteso.tsv`.

## Data

**Data** page:

| Field | Meaning |
|---|---|
| Variables | At least two distinct numeric columns, ticked in the list; the order you give is the order of the recipe. |
| Group (optional) | Colours the points and is needed for the test. |
| Row identifier (optional) | A label for the points, the tables and the selection banner. It is never used in the calculation; two rows with the same identifier stay two points. |

The three roles must use different columns. A row with a blank, excluded, text or non-finite value in any variable is left out as a whole and listed with its reason; with a group assigned, a row without a group level is left out too.

## Distances

On the **Options** page:

- **Euclidean**: the values as they are. A variable with a larger unit weighs more.
- **Euclidean (standardized)**: each variable becomes (value − mean) / SD, with mean and SD (divisor N − 1) computed on the rows used. A constant column cannot be standardized and the dialog says which one.
- **Bray–Curtis (Lingoes correction)**: Σ|x − y| / Σ(x + y) on the original values. Negative values are refused, naming the rows and columns; one row with every value 0 is allowed, two or more are refused because the dissimilarity between them is undefined. Bray–Curtis keeps N × N matrices, so it is limited to **2,000 complete rows** (the dialog and this guide state the same limit; nothing is subsampled).

Bray–Curtis dissimilarities usually cannot be drawn exactly in a Euclidean space: the double-centred matrix has negative eigenvalues. When the most negative one is beyond rounding noise, the Lingoes correction adds a constant c = −λmin to every squared dissimilarity off the diagonal (d' = √(d² + 2c)); the Summary reports the original minimum eigenvalue and c.

## Ordination

B = −½ J D² J with J = I − 11ᵀ/N; the coordinates of the rows on axis j are v_j √λ_j for every positive eigenvalue λ_j, and the share of inertia of an axis is λ_j / Σ positive λ. With the Euclidean distances Trama gets the same axes from a thin SVD of the centred values, without building any N × N matrix. The sign of each axis is fixed so that its largest coordinate is positive, so the same data always give the same picture.

When every row used is identical there is no positive axis (rank zero): the Summary says so and the graph is not available. With a single positive axis the graph shows the rows along one horizontal line.

## PERMDISP

Tick **Dispersion test (PERMDISP)** to compute, for each row, the distance from the centroid of its group in the space of all positive axes, then a one-way ANOVA of those distances (sums of squares, df, mean squares and F). The test needs a group with at least two levels and at least two complete rows in each level; otherwise the dialog explains what is missing and the ordination alone can still be run with the test unticked.

p comes from permutations of the residuals of the full model (as `vegan::permutest.betadisper`): the residuals are shuffled, added back to the fitted values, and the ANOVA is refitted. A permutation counts as extreme when F* ≥ F − √ε, and p = (extreme + 1) / (B + 1). **Permutations** goes from 99 to 9,999 (999 by default) and **Seed** is an integer: the same seed and the same number of permutations give the same p, also after the project is reopened.

**Small-sample correction** multiplies each distance by √(n_g / (n_g − 1)), as `betadisper(bias.adjust = TRUE)`; it is off by default.

When the distances are equal inside every group the residual variance is zero: F and p are left blank and the Status column says why.

## Results and graphs

- **Summary**: distance, N, omitted rows, variables, positive axes, total inertia, original minimum eigenvalue and Lingoes constant, groups, F, p, permutations, extreme permutations, seed and status.
- **Eigenvalues and inertia**: every positive axis with its eigenvalue, share and cumulative share of inertia.
- **Coordinates**: one row per observation with its source row, identifier, group and coordinates (at most 100 axis columns; the Settings sheet says when more axes exist).
- **Distances to centroids**, **Dispersion by group** (N, mean and SD of the distances), **PERMDISP table**.
- **Omitted rows** with their reason, and **Settings** with the recipe and the formulas.

All numbers are shown, copied and exported with every stored digit.

The **ordination graph** shows two axes (1 and 2 by default) with the share of inertia in the titles, one colour and marker per group, the group centroids (one legend entry) and, optionally, a segment from each point to its centroid. **Axes and segments…** on the graph page changes the axes, the centroids and the segments: this only redraws the graph from the Coordinates sheet, with no new decomposition and no new permutation. The **dispersion graph** shows the distances to the centroid by group with the mean of each group.

Click a point in either graph to select it; the banner names its row, identifier and group. Double-click it, or use **Show source rows**, to select its row in the worksheet. Rows are found by identity, so this still works after the worksheet is reordered or when two rows share an identifier. Both graphs are ordinary graphs for style, export (PNG, SVG, PDF) and layouts; the selection ring is never exported.

Changing the variables, the rows used or the distance recalculates the ordination. Changing only the seed, the number of permutations or the correction, or a group that leaves the same rows, reuses the last ordination.

## Speed

Measured in the build container (4 cores): Euclidean, 50,000 rows × 8 variables in 5 groups, ordination alone about 1 s and with 999 permutations about 6 s, with a traced memory peak of about 70 MiB (one N × N matrix would take 19 GB). Bray–Curtis, 1,500 × 8 with 999 permutations about 0.8 s, and 2,000 rows about 1.3 s. A calculation can be cancelled; the previous results stay as they were.

## Not included

Permutations within blocks, pairwise comparisons of the dispersions, the spatial median as centre, and supplementary rows projected onto the axes.

## References

Gower J. C. (1966), Some distance properties of latent root and vector methods used in multivariate analysis, *Biometrika* 53, 325–338. Legendre P., Legendre L., *Numerical Ecology*, 3rd ed., Elsevier 2012, §9.3. Anderson M. J. (2006), Distance-based tests for homogeneity of multivariate dispersions, *Biometrics* 62, 245–253. Oksanen J. et al., *vegan: Community Ecology Package* (`cmdscale`, `betadisper`, `permutest.betadisper`).
