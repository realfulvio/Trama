# Find in project contents

[Italiano](project-search.md)

To search for text or numbers across multiple sheets of the active project, choose **Edit → Find in Project…** or press **Ctrl+Alt+F**. The command is read-only and stays scoped to the active project tab; Navigator sheet search (**Ctrl+F**) and **Edit → Find in Cells…** (**Ctrl+H** for replace) remain available unchanged.

1. Enter the text or number to find in **Find:** and press **Enter** or click **Find**.
2. Independently toggle **Data**, **Available results**, and **Info**. Column headers, graphs, and layouts are out of scope.
3. Use **Match case** and **Entire cell** with the same literal rules as **Find in Cells…**: characters such as `$`, `.`, or `*` are matched literally, and numbers match both their displayed formatted text and their full stored precision.

## Results, filters, exclusions, and navigation

The list displays **Type**, **Sheet**, **Reference**, **Status**, and **Preview**, ordered by sheet, row, column, and position.

- **Go to position:** press **Enter** in the list, double-click an entry, or click **Go to position**. Result matches also switch to the matching result tab; Info sheet and floating note matches (deduplicated by note identity) jump to the exact constant cell or selected note span.
- **Full-precision copy:** **Ctrl+C** or **Copy value** always copies stored numeric precision (`plain_text`), even when a column is formatted with fewer visible decimals.
- **Excluded cells and filtered rows:** exclusions and view-only row filters never hide search matches and are flagged in the **Status** column. Opening a filter-hidden row temporarily reveals it in the sheet without altering the saved view or filter.
- **No automatic recalculation:** only already-computed result tables are searched; any pending uncomputed results are skipped and counted in the notice banner.
- **Chunked scanning and cap:** scanning runs in bounded chunks with progress feedback and a **Cancel** button (marking the list incomplete when stopped). The list shows at most **5,000** entries and reports the exact total count when the scan completes.
- **Stale reference protection:** if the project changes (edit, row deletion or reorder, rename, recalculation, or project tab switch), activating an outdated reference warns and refreshes the search without selecting another cell.

Press **Esc** to close the panel and **F1** to open Keyboard Shortcuts. A minimal reopenable example project is included at [Ricerca-progetto.alab](examples/Ricerca-progetto.alab).

![Find in Project in English (light theme, 1600×1000)](media/project-search/en-light-1600x1000.png)
