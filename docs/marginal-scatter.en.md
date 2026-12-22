# Scatter plot with marginal histograms

The **scatter plot with marginal histograms** pairs a central scatter plot (Y vs X) with two external marginal distributions: a top X histogram sharing the horizontal axis and a right-hand horizontal Y histogram sharing the vertical axis. All three panels use the same population of valid pairs and let you trace every worksheet row behind each histogram bar.

## Where to find it

* **New Graph…** / **Analyze…** → *Graphing* → **Scatter plot with marginal histograms**
* **Insert → Specialty graphs → Scatter plot with marginal histograms…**
* **Command search** (`Ctrl+K`), typing *marginal* or *scatter*

A synthetic, reopenable example project is provided in [`Dispersione-istogrammi-marginali.alab`](examples/Dispersione-istogrammi-marginali.alab), including valid pairs, coincident observations, missing values, and an excluded cell.

## Data

* **X column** and **Y column**: two distinct numeric worksheet columns.
* **Row ID (optional)**: an identifier column displayed in bin tables, valid pairs, skipped rows, and the interactive bar inspector.

All three panels share a **single population of valid `(X, Y)` pairs**:

* An **empty** or **excluded** cell on either coordinate removes the pair from the scatter plot and both histograms, recording it in **Skipped rows** (*Excluded cell* or *Missing value*). Values on the remaining coordinate of a skipped pair never extend axis limits.
* **Non-numeric text** or **infinite values** (`inf`, `-inf`) in an included cell stop the calculation with a precise error naming column, row, and value. If that cell is excluded, the pair is skipped normally.
* When no valid pairs remain, no dummy figure is created; Trama explains the problem directly in the dialog or sheet error banner.

## Display and binning

* **X bins** and **Y bins**: two independent integer controls from **2** to **100** (default **10**).
* **Marginal scale**: *Counts (frequency)* or *Percentages (%)*. Both use the exact same bin partition; shares always sum to `1` per axis.
* **Separate marginal visibility**: toggle the top (X) and right (Y) histograms independently.
* **Point and bar style**: point marker, point size, point color, bar color, and bar style (*Filled*, *Outline only*, *Hatched*).

### Binning rules

On each axis, minimum (`lo`) and maximum (`hi`) are computed on the valid-pair population:

* When `lo < hi`, `n` uniform-width bins are formed with edges `lo + (hi − lo) · i / n` (`i = 0, …, n`). Left edges are included and right edges are excluded (`[lo, hi)`), except for the closed last bin (`[lo, hi]`).
* Constant values (`lo == hi = v`) collapse to a single bin `[v − 0.5, v + 0.5]` with share `1`.
* Extreme finite ranges (where `hi − lo` would overflow `float64`) and sub-ULP ranges where `n` distinct floats do not exist are handled without losing or duplicating any count.

### Performance and caching

* Changing bin count on one axis invalidates and recomputes **only that axis**, reusing the population and the opposite axis bins.
* Changing marginal scale (*Counts* / *Percentages*), marginal visibility, or point/bar styles reuses the cached aggregation with zero recomputation.
* Above **10,000** valid pairs, the central scatter plots a deterministic 10,000-point display sample (preserving extrema), declared in the figure footnote and **Settings**. Histograms, tables, bar selection, and exports always use **all** valid pairs.

## Alignment, zoom, and interaction

* Shared numeric axes stay aligned to the exact logical pixel across zoom, reset (*Fit graph*), window resizes, light/dark theme switches, and layout composition.
* During zoom on the central scatter panel, marginal histograms continue to reflect **all** included pairs.
* **Selecting a bar**: click any bar on X or Y on the canvas, or select a bin from the keyboard-accessible **Bar** selector below the plot. Its real points are highlighted in the central scatter and all constituent rows appear in worksheet order below, keeping separate identities even for coincident coordinates.
* **Go to worksheet**: navigates back to the real source row(s) in the worksheet, following row reordering. If a target row is hidden by a view-only row filter, Trama reports a clear warning without changing the analysis.
* **`Esc`** (or **Clear selection**) dismisses the transient selection without modifying permanent exclusions or data selection.

## Results, export, and persistence

The result tabs provide:

* **X bins** and **Y bins**: lower and upper bounds, interval label, `Count`, `Share`, `Percent (%)`, source rows, and optional IDs at full numeric precision.
* **Valid pairs**: complete list with original 1-based source row, optional ID, coordinates, and bin indices.
* **Skipped rows**: excluded or missing pairs with column and reason.
* **Settings**: recipe parameters, counts, binning rule, and any display sampling notice.

Figures export cleanly to **PNG**, **SVG** (vector), and **PDF** (including with either marginal hidden) and compose inside layouts. All recipe parameters are saved in `.alab` files and can be edited after reopening.
