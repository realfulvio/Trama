# XY traces per replicate

On an XY worksheet with replicates in side-by-side subcolumns, **XY traces per replicate** draws one line for each subcolumn instead of the mean with an error bar. Use it when each replicate is a subject, a well or a run that you want to follow over time or dose: you see which one drifts away and where measurements are missing.

## Where to find it

* **Analyze → Graphs** (`Ctrl+G`) → *Graphing* → **XY traces per replicate**, right after *XY series*
* **Insert → XY traces per replicate…**
* **Command search** (`Ctrl+K`), typing *traces*

## Data

* **X**: the X column of the worksheet.
* **Subcolumns**: every Y subcolumn, listed as *Data set · Y1*, *Data set · Y2*… A subcolumn title written in the worksheet follows the dash. You can check subcolumns from different data sets; at least two are needed.

The choice follows the column identity, not its name. Rename a subcolumn or move columns and the graph keeps following it. Delete it and the graph reports it as missing and draws the others. A new column with the same name is a different column and does not take its place.

A worksheet of summary values (mean with SD, SEM or N, upper and lower limits) has no replicates to follow: the dialog says so and points to *XY series*. The same holds for a worksheet with one subcolumn per data set.

### Naming replicates in Classic Qt

Open **Change → Format data table…**. When you increase the number of replicates per series, you can name them immediately on the **Subcolumn titles** tab. Keep shared titles enabled to use the same names for every series. Clear the option to edit each series separately.

Select the starting row and paste a single row or column of titles. Cut, Copy and Paste also work with Ctrl+X, Ctrl+C and Ctrl+V. For example, copy `001`, `002` and `003` from three spreadsheet cells. Leading zeros are preserved. If the list does not fit, the grid stays unchanged.

Check the preview on the first tab. **OK** applies titles and replicate count together in one undoable step. **Cancel** leaves the worksheet unchanged.

## How points are joined

* Points of a subcolumn are joined in worksheet row order. Equal X values are all kept, nothing is averaged or sorted: sort the worksheet and the traces follow the new order.
* A missing or excluded X breaks every trace on that row. A missing or excluded Y breaks only its own.
* A point left alone between two breaks is still drawn.
* On a log axis, values not greater than 0 cannot be drawn and break the trace; a notice says so.

## Options

* **Draw**: *Points and lines* (default) or *Lines, points only where a value is isolated*.
* **Legend entries shown**: an unchecked trace is not drawn but stays in the values sheet with *In graph* = No.

Each trace takes the color of its data set and a symbol for its position (Y1 circle, Y2 square…). Colors, symbols and lines are changed from **Format graph**, as for XY series. When two subcolumns of the same data set share a title, the legend adds the position: *Control · Reading (Y1)*.

## Replicate values

The **Replicate values** result sheet has one row per drawn point: worksheet row, row title, data set, replicate, subcolumn, X, Y, segment number and *In graph*. X and Y are the worksheet values with every digit; `Ctrl+C` copies the stored values.

## From graph to worksheet and back

**Dock source sheet** opens the data sheet next to the graph: click a row to highlight its points, click a point to select its row. It works with repeated row titles too, because each point remembers its row. **Explore points** (`Ctrl+Alt+I`) lists overlapping points.

## Recalculation, export and project

The graph is recalculated after edits, exclusions, sorting and Undo/Redo. A subcolumn title changed in the worksheet reaches the legend at the next recalculation. PNG, SVG and PDF keep the line breaks and the isolated points. The graph goes into layouts like any other. The project stores the chosen subcolumns, the draw mode and the hidden entries; existing projects open as before.
