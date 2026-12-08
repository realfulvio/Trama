# Calendar heat map

The **calendar heat map** colours the days of a date range by a daily value. Each civil year gets a panel: rows are weekdays (Monday at the top), columns are weeks, and a line separates the months. It shows seasonality, unusual weekdays and gaps in the readings at a glance.

## Where to find it

* **Analyze → Graphs** (`Ctrl+G`) → *Graphing* → **Calendar heat map**, right after *Heat map*
* **Insert → Calendar heat map…**
* **Command search** (`Ctrl+K`), typing *calendar*

A reopenable example is in [`Mappa-calendario.alab`](examples/Mappa-calendario.alab): it holds the acceptance test data and two years of a synthetic daily balance with positive and negative values.

## Data

* **Dates**: the date column. Native worksheet dates and `YYYY-MM-DD` text are accepted. Other spellings (`01/02/2024`, `2024-2-1`, `20240201`) are never guessed: the row goes to **Skipped rows** as *Invalid date*, and so does a day that does not exist, such as `2024-02-30`. A native date with a time counts for the day written, with no time-zone conversion; text with a time (`2024-01-01 10:00`) is not accepted.
* **Values**: the numeric column. Numeric text with a decimal comma is accepted.
* **Row label (optional)**: a column that names the rows in the reading bar, in the **Days** table and in **Skipped rows**.
* **First day** and **Last day**: the range, both ends included, as `YYYY-MM-DD`. Left blank, they take the first and last valid date. An empty range, or one touching more than **5 civil years**, is refused in the dialog before anything is drawn, with the message on *Last day*.

Every row left out of the calendar is listed in **Skipped rows** with its source row, label, the date and value as written in the worksheet, the column and the reason. Reasons, in order of precedence: *Excluded cell*, *Missing date*, *Invalid date*, *Outside the date range*, *Missing value*, *Invalid value*, *Non-finite value*. A sheet with no valid date gives an error on *Dates*.

## Display

* **Value of a day with several rows**: *Sum*, *Mean* or *Count* of the finite values of the day. The sum is exact (compensated summation) and the mean is that sum divided by N. Changing this choice, the palette or the colour bar label does not aggregate again.
* **Palette for values of one sign**: Viridis, Blues, Magma or Greys. When the range holds both positive and negative values, the scale becomes a blue–red diverging scale centred on zero, with the same limit on both sides.
* **Color bar label (units)**: the text under the colour bar, for example `kWh`. Left blank, it reads *Sum of Value* (or *Mean*, *Count*).

The graph always keeps these apart:

* **zero**, which is a value and gets its colour;
* **days without data**, grey and hatched;
* days of the year **outside the range**, white with an outline;
* the squares before 1 January and after 31 December, left empty.

29 February appears once. 31 December and 1 January sit in different panels even when they share a week.

## Reading days and reaching worksheet rows

* Point at a day to read its date, weekday, value, N and the first source rows.
* Click a day, or click the graph and use the keyboard: `Up`/`Down` one day, `Left`/`Right` one week, `Home`/`End` the first and last day, `Esc` clears the selection. The bar under the graph shows the chosen day and is also read by screen readers.
* `Enter`, a double click or **Show rows in worksheet** select the day's rows in the data sheet: the single row if there is one, every row of the day otherwise. Rows are found by identity, so this keeps working after the sheet is reordered. Rows hidden by the row filter are not selected and the message says so. If the sheet changed after the calculation, the message asks for a recalculation.
* In the **Days** result tab the current row selects the same day; a double click or **Show rows in worksheet** go to its rows.
* After a recalculation (new options, an exclusion, Undo/Redo) the selected day stays selected if it is still in the range.

The selection outline is left out of exports and layouts and is not saved in the project.

## Results

* **Days**: one row per day of the range, with date, weekday, shown value, Sum, Mean, N, source rows and labels. Days without data have N = 0 and empty values. Every digit is kept: `Ctrl+C` copies the stored numbers, not the formatted ones.
* **Skipped rows**: see above.
* **Settings**: columns, range, daily value, colour scale, rows used and rows skipped by reason.

## Export, layouts and projects

The graph exports to PNG, SVG and PDF. In SVG and PDF cells, colour bar and text stay vector. It goes into layouts like any other graph. The `.alab` project stores the recipe (columns, range, display choices); on reopening, the calendar is recalculated from the worksheet.

## Limits

* At most 5 civil years per calendar.
* No time zones: a date with a time counts for the day written.
* Dates in other formats must be converted first, for example with a computed column, so that `YYYY-MM-DD` is never ambiguous.
