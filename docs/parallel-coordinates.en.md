# Parallel coordinates

**Parallel coordinates** compares **2 to 12 numeric variables** in one view by placing each variable on its own vertical axis. Every observation is drawn as a broken polyline crossing the axes in user-defined order.

## Opening the plot

* **New graph** (`Ctrl+G`) → *Graphing* → **Parallel coordinates**
* **Insert → Parallel coordinates…**
* **Command search** (`Ctrl+K`), typing *Parallel coordinates*

A reopenable example project is provided at [`Coordinate-parallele.alab`](examples/Coordinate-parallele.alab).

## Data controls

* **Axes (variables)**: pick **2 to 12** numeric columns. Use **Move up** / **Move down** (or `Alt+Up` / `Alt+Down` from the keyboard) to set the exact left-to-right axis sequence. Every selected column must contain at least one finite usable value.
* **Invert axis**: toggle axis inversion independently for any variable (\(1 - u\)). Source values stay untouched and the axis tick labels flip accordingly.
* **ID (optional)**: observation label shown in the report and observation selector; duplicate visual IDs remain distinguishable via their 1-based physical `Source row`.
* **Group (optional)**: colors polylines by category with **one legend entry per group**.

## Scaling and missing values

* **Min–max per variable (0–1)** *(default)*: scales each axis onto \([0, 1]\) using **all finite, non-excluded values** of that column across usable rows (even when another column is missing in a row). Constant columns (`min == max`) sit at `0.5` with a single original-value tick. Each vertical axis displays tick labels in its original units.
* **Common scale (original units)**: plots every axis on shared original numeric units and displays the mode clearly above the axes.
* **Missing and excluded cells**: excluded and empty cells never affect column extrema, never bridge across gaps, and **split** the polyline at the missing axis; an isolated valid point without finite adjacent neighbors is drawn with a visible marker. Rows with fewer than 2 valid values go to **Skipped rows**.

## Display limit, interaction, and full report

* **Display limit (lines)** *(default `2000`)*: when usable observations exceed the cap, a deterministic sample representing all groups is plotted and the figure notes the truncation clearly.
* **Interactive highlight**: click any polyline or marker on the canvas, or select an observation in the bottom toolbar selector, to highlight its trajectory and inspect its original values **without recomputing** axis bounds (`Esc` clears the highlight).
* **Full precision report**: **Parallel coordinates data** always contains all usable observations in long format (`Source row`, `ID`, `Group`, `Axis order`, `Variable`, `Original value`, `Normalized position`), preserving full floating-point precision when copying or exporting. Color-only changes in the **Graph inspector** recolor grouped lines in place without re-aggregating data.
