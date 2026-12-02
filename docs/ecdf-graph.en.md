# Empirical cumulative distribution (ECDF)

The **Empirical cumulative distribution** command (under **Graphing**) computes, compares, and exports right-continuous step ECDF curves for 1 to 12 series, with an optional Dvoretzky–Kiefer–Wolfowitz–Massart **Simultaneous confidence band**.

## Statistical definition

For a non-empty sample of $N$ finite observations $x_1, \dots, x_N$, the empirical cumulative distribution function at $x \in \mathbb{R}$ is:

$$\hat{F}(x) = \frac{1}{N} \sum_{i=1}^{N} \mathbf{1}(x_i \le x)$$

- **Sorting and ties**: distinct $X$ values are sorted in strictly ascending order; tied observations (including `0.0` and `-0.0`) collapse into a single jump of size $\text{Count} / N$.
- **Right-continuity**: each horizontal plateau extends to the right of its jump (`steps-post`), with zero slope between jumps.
- **Visible outer plateaus**: the plot shows the initial $0$ level to the left of the minimum and the final $1$ (or $100\%$) level to the right of the maximum without adding synthetic rows to `ECDF points`.
- **Constant and single-value series**: a series with a single distinct value $c$ (including $N = 1$) renders as one jump from $0$ to $1$ at $x = c$ (one row in `ECDF points`).

### Simultaneous confidence band (DKW–Massart, 1990)

When **Simultaneous confidence band** is enabled (off by default and in previously saved recipes), for each series with $n$ valid observations and confidence level $100(1 - \alpha)\%$ in **90–99.9%** (default **95%**), Trama computes the Massart (1990) half-width:

$$\varepsilon = \sqrt{\frac{\ln(2 / \alpha)}{2n}}, \qquad \alpha = 1 - \text{level}$$

Bounds at every abscissa $x$ are clamped to $[0, 1]$:

$$L(x) = \max\!\bigl(0,\; \hat{F}(x) - \varepsilon\bigr), \qquad U(x) = \min\!\bigl(1,\; \hat{F}(x) + \varepsilon\bigr)$$

- **Before the first jump and after the last jump**: because $\hat{F}(x) = 0$ before the minimum, the step band equals $[0,\, \min(1, \varepsilon)]$ on the left plateau; because $\hat{F}(x) = 1$ from the maximum onward, it equals $[\max(0, 1 - \varepsilon),\, 1]$ on the right plateau.
- **Per-curve coverage**: the nominal $1 - \alpha$ coverage is **simultaneous along the entire $X$ axis for a single distribution** ($\mathbb{P}(\sup_x |\hat{F}(x) - F(x)| \le \varepsilon) \ge 1 - \alpha$). When multiple curves are plotted, each band holds simultaneous coverage for its own curve; it is not a joint band across all series simultaneously.
- **Primary reference**: Massart, P. (1990), *The tight constant in the Dvoretzky–Kiefer–Wolfowitz inequality*, The Annals of Probability, 18(3), 1269–1283 ([doi:10.1214/aop/1176990746](https://doi.org/10.1214/aop/1176990746)).

## Input modes and data handling

The command supports both input modes and stores canonical English recipe keys in `.alab` projects:

1. **Single response**:
   - **Response**: numeric $X$ column.
   - **Group** (optional): grouping column. Leave empty to plot a single `All` curve.
   - Group labels keep typed identities (e.g. integer `1` and string `"1"` remain distinct) and respect worksheet category ordering, otherwise first-appearance order. Literal characters such as `$` (e.g. `B $`) are rendered literally without mathtext parsing.
2. **Separate columns**:
   - **Variables**: 1 to 12 distinct numeric columns.
   - Exact check order is preserved during calculation and when reopening the recipe.
   - Missing cells and cell exclusions are handled independently per column.

### Missing data, exclusions, view row filters, and validation

- **Missing cells and exclusions**: missing (`NaN`/blank) and excluded worksheet cells are omitted from $\hat{F}$ and $\varepsilon$ and reported in `Excluded` on `ECDF summary`.
- **Worksheet view row filters**: row filters apply **only to the worksheet view** for the current session; they do not remove rows from ECDF calculations or simultaneous bands, which always use all non-excluded rows. Use cell exclusion to omit specific observations from the calculation.
- **Validation**: text, complex, or non-finite (`±inf`) values in selected columns, empty series/groups with no valid numeric observations, more than **12 curves**, or a **Confidence level (%)** outside `[90, 99.9]` raise a field-specific error.

## Result sheets and exports

The command produces three result sheets (four when simultaneous confidence bands are active) plus a native graph:

- **`ECDF points`**: long table with `Group`, `X`, `Count`, `Cumulative count`, `Probability`. `Probability` always remains in $[0, 1]$ at full `float64` precision regardless of the Y-axis unit.
- **`Simultaneous confidence bands`** *(added only when Simultaneous confidence band is active)*: long table with `Group`, `X`, `Count`, `Cumulative count`, `Probability`, `Simultaneous CI lower`, `Simultaneous CI upper`, `Half-width (epsilon)`. All probabilities and bounds remain strictly in $[0, 1]$ independent of Y-axis units.
- **`ECDF summary`**: per-series summary with `Group`, `N`, `Excluded`, `Distinct values`, `Minimum`, `Maximum`, `Half-width (epsilon)` *(when band is active)*, and `Note`.
- **`Settings`**: recipe parameters, curve and observation counts, step convention, DKW–Massart formula, and per-curve simultaneous coverage note.

Copying from result sheets always writes the full stored numerical precision.

## Graph presentation and customization

- **Y axis**: choose **Proportion** ($0\text{–}1$) or **Percent** ($0\%\text{–}100\%$). Switching to Percent scales only the plotted Y coordinates of curves and step bands; exported tables remain unchanged in $[0, 1]$.
- **Colors, visibility, and legend**: each step band uses its series color with translucent fill and a readable legend key. Hiding a series in **Format graph** or **Graph inspector** (or setting line style to none without markers) automatically hides its corresponding band; changing a series color updates its band. Enabling or editing bands preserves already configured series colors, names, legend placement, and curve order.
- **Export and persistence**: supports light and dark themes, **Format graph**, **Graph inspector**, linked axes, Undo/Redo, live recalculation after worksheet edits, and vector **SVG**/**PDF** plus **PNG** export.

At 100% graph zoom, the legend stays beside the curves even in a narrow window. You can read the confidence level with the Navigator open.

![Two distributions with 95% bands and a legend beside the curves, at 150% Windows display scaling](media/agreement-and-competing-risks/ecdf-windows-150-en.png)

## Included example

The reopenable project [`docs/examples/Bande-ECDF.alab`](examples/Bande-ECDF.alab) contains the `dati` worksheet (groups `A` and `B $` with ties, unequal sample sizes $n = 8$ and $n = 5$, and a missing value) together with a configured 95% DKW–Massart ECDF analysis.

## Programmatic contract

In `analisi/ecdf_graph.py`:
- `ecdf_points(values)` accepts a non-empty 1D finite numeric vector and returns a `pandas.DataFrame` with `["X", "Count", "Cumulative count", "Probability"]`.
- `dkw_epsilon(n, level=95.0)` computes $\varepsilon = \sqrt{\ln(2 / \alpha) / (2n)}$ for $n \ge 1$ and `level` in `[90.0, 99.9]`.
- `ecdf_confidence_band(values, level=95.0)` returns a `pandas.DataFrame` with the `ecdf_points` columns plus `Simultaneous CI lower`, `Simultaneous CI upper`, and `Half-width (epsilon)`.
