# Pivot table

Choose **Analyze → Pivot table…** (in the analysis window it is under **Data Processing**, after Reshape long and wide) to summarise a worksheet by one to three row keys and, optionally, one column key: counts, sums, means, medians, SDs, minima and maxima of numeric columns, with totals.

The result is an analysis like any other. It is recalculated when the worksheet changes (edits, exclusions, sorting, Undo and Redo), exported as CSV, opened with **Analyze this result…** (a live link) or copied into a worksheet with **Use Result as Data**. Every cell can show the worksheet rows it was made of. The worksheet itself is never changed.

## An example

`docs/examples/Pivot-table.alab` holds the sheet `vendite` (source `tests/data/pivot_table/dati/vendite.csv`): 12 rows with ID, Filiale (branch), Visita (visit) and Importo (amount). Filiale has a branch called `001` and one called `Totale`; Visita has a text value `Livello mancante`; R10 has no visit, R11 no branch, R03 and R09 no amount. The project has two pivot tables: row key Filiale, column key Visita, the measures Rows (row count), N, Sum, Mean and SD of Importo, total row and total column. The first omits the rows with a missing key, the second includes them as a missing level.

With the missing keys omitted (R10 and R11 are listed in Omitted rows):

| Filiale | Rows · A | N · A | Sum · A | Mean · A | SD · A | Rows · [Total] | Sum · [Total] | Mean · [Total] |
|---|---|---|---|---|---|---|---|---|
| Nord | 3 | 2 | 6 | 3 | 1.4142135623730951 | 4 | 26 | 8.666666666666666 |
| 001 | 1 | 1 | 11 | 11 | | 3 | 19 | 6.333333333333333 |
| Totale | 1 | 1 | 9 | 9 | | 3 | 21 | 10.5 |
| [Total] | 5 | 4 | 26 | 6.5 | 4.203173404306164 | 10 | 66 | 8.25 |

Nord × A has three rows (R01, R02, R03) but only two amounts, so Rows is 3, N is 2, the sum 6 and the mean 3. The grand total is 66. With the missing level included it rises to 92: R10 (Nord, no visit, 10) goes to Nord × [Missing level] and R11 (no branch, A, 16) to a [Missing level] row.

The group called `Totale` stays a group: the total row is `[Total]` (`[Totale]` in Italian), with an identity of its own. The text `Livello mancante` is a column of its own too, next to `[Missing level]`.

`tests/data/pivot_table/atteso.json` holds three cases (missing keys omitted, missing keys included, and keys that are the number 1, the text "1" and the text "001"), computed by `oracolo.py` with plain Python. `verifica.py` compares them with the records written by `tests/pivot_table_adapter.py` from the engine, and by `trama_qt/pivot_table_smoke.py` from the window: there the numbers come from the sheets exported as CSV and the row lists from the **Show source rows…** dialog of every cell.

## Keys

**Keys** page:

| Field | Meaning |
|---|---|
| Row keys | One to three columns, checked in the list and used from top to bottom (the arrows move the current column). The result has one row per combination that occurs. |
| Column key | Optional. Each level becomes a group of columns, one per measure. A column cannot be a row key and the column key at once. |
| Missing keys | **Omit and report** (default): a row with a blank key in any key column stays out and is listed in Omitted rows with the key that is missing. **Include as missing level**: the blank becomes the level `[Missing level]`. |
| Total row, Total column | A last row and a last group of columns with the totals. The total column needs a column key. |

Levels keep their type. The number 1 and 1.0 are the same level; the number 1, the text "1" and the text "001" are three levels; "001" keeps its leading zeros. When two levels would show the same text, the text level is shown in quotes (`"1"`), and a level that would look like a reserved label (`[Total]`, `[Missing level]` and their Italian forms) is quoted too. The Rows and Columns sheets give the kind (Number, Text, Logical, Date, Missing, Total), the stored value and the label of every level.

Levels are in order of first appearance in the worksheet. If the column has a category order (**Change → Category order…**), that order wins, and levels it does not list follow in order of appearance. With two or three row keys, the rows follow the first appearance of each combination.

A row blank in every chosen column is skipped and counted in Settings.

## Measures

**Measures** page: one line per measure, in the order of the result.

| Field | Meaning |
|---|---|
| Statistic | Row count, N (numeric), Sum, Mean, Median, Sample SD, Minimum, Maximum. |
| Column | The column measured. Row count has none. |
| Name in the result | The name of the measure in the column titles. It is proposed from the statistic and the column (Rows, Mean of Importo) until you type one. Names must be unique; a duplicate is refused on its field before the calculation. |

**Add measure** adds a line; the arrows move a line up or down, × removes it (at least one measure stays). The same column can have several statistics.

Row count counts the rows with valid keys in the cell. The other statistics use only finite numbers: a blank, excluded, text, logical or non-finite (NaN, ±∞) value does not count in N or in any statistic. N = 0 leaves the statistics blank; the SD needs two values. A combination that does not occur has Row count 0 and N 0 and blank statistics.

Totals are calculated from the rows underneath, not from the cell statistics: the mean of a total is the mean of all its values, and its SD is not a combination of the cell SDs.

## Calculation

Sum and mean are computed with exactly rounded sums (`math.fsum`), so the order of the rows does not change them. The SD is the sample SD (n − 1) with a compensated two-pass formula. The median of an even count is the mean of the two middle values, as `numpy.median` computes it; when both are beyond half the largest float it is taken as the sum of the halves instead of overflowing.

## Preview and limits

The **Preview** page shows the size of the result, the rows used and omitted, and the first 25 rows and 12 columns. It updates while you change the recipe. If the recipe cannot run, it says why.

Before any table is built, the keys and levels are counted and the size is checked: at most 512 columns and 2,000,000 cells (the limits of a worksheet), a source map of at most 666,666 rows, and at most 60,000,000 values visited by the calculation. A recipe beyond a limit is refused in the dialog with the size it would have; nothing is allocated. Stopping a running calculation leaves the previous result as it was.

## Results

- **Pivot table**: the key columns, then for each measure one column per column level (and the total). Column titles are `name · level`; if two titles coincide, the later one gets ` (2)`.
- **Rows**: for each result row and key column, the kind, stored value and label of the level.
- **Columns**: for each result column its title, role (row key or measure), measure name, statistic, measured column and the kind, value and label of its level.
- **Source map**: for each source row used, its worksheet row, its result row and its column level.
- **Omitted rows**: the worksheet row and the reason (the key that is missing).
- **Settings**: the recipe, the rows used, omitted and skipped, the excluded values and the size of the result.

Every number is shown and copied with all its stored digits.

**Use Result as Data** copies the stored table, as for every analysis: the new worksheet is called `Pivot table` and keeps the stored labels (`[Total]`, `[Missing level]`) whatever the language of the window.

## Source rows of a cell

Select a cell of the Pivot table sheet and choose **Show source rows…** (from the cell menu or the button above the results, or press Enter; a double click does the same). The dialog lists the records of the cell with their current worksheet row, their state, the keys and the value used.

- A Row count cell lists the rows counted; a cell of another statistic lists the rows whose value was used, and says how many rows of the cell gave none.
- A key cell lists every row of its result row.
- A total lists the union of the rows of its cells.

Rows are found by identity, not by position. After the worksheet is sorted or rows are moved, the dialog shows them at their new rows ("moved from row 3"). A row that was deleted is shown as no longer in the worksheet, and **Go to source row** does not select anything in its place. **Go to source row** (or Enter, or a double click) selects the row in the worksheet.

## Editing, saving, linking

Editing, excluding or sorting the worksheet recalculates the pivot table once; Undo and Redo do the same. An `.alab` project keeps the recipe and the rows behind every cell. A linked analysis of the pivot table (for example Descriptive statistics of a total column) follows its recalculations.

On 50,000 rows with three row keys (5 × 40 × 25 levels), a column key with 10 levels and six statistics (Row count, N, Sum, Mean, Median, SD) with totals, `tests/bench_pivot_table.py` measures the check before the calculation at about 0.14 s, the preview at about 0.15 s, the calculation (5,001 rows × 69 columns) at about 0.45 s and 13 MiB of Python memory, and the source rows of the grand total (48,934 records) at under a millisecond; refusing the same rows with ID as row key (3,350,067 cells) takes about 0.2 s and allocates no result. In the window the dialog with its preview, the calculation, an edit with its recalculation and its Undo each take under 1.5 s.

## Not included

Calculated fields and formulas between measures, percentages of row, column or total, more than one column key, subtotals for the outer row keys, grouping of dates or numbers into bins, weighted statistics.
