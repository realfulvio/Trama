# Getting started with Trama

[Overview](../README.en.md) · [Features](features.md) · [Guide index](index.en.md) · [Italiano](getting-started.md)

## Installing the Windows version

1. Open the [download](https://github.com/realfulvio/Trama/releases/latest) page.
2. Download **`Trama-<version>-Windows-x64-Setup.exe`** to install it, or **`Trama-<version>-Windows-x64.zip`** if you prefer a folder you can use without installing. You do not need the source code archive.
3. With the ZIP, extract the **whole** folder somewhere you can write, and start **Trama.exe**, keeping it next to the `_internal` folder.

It runs on 64-bit Windows 10 and 11 and does not need Python. The screen must be at least 1024 × 768 pixels.

Change the language under **Settings → Language…**; it applies from the next start. Changing language does not change your projects: analysis settings are saved the same way in English and Italian.

## A first experiment

1. **Insert → New table** (Ctrl+T) and pick the type:
   * **XY**: one X and one or more Y series, for curves and regressions;
   * **Column**: one group per column, to compare independent groups;
   * **Grouped**: rows and columns of groups with replicates, for two-factor experiments.
2. Select a cell and paste data from Excel with Ctrl+V. Or use **File → Import into project…** for CSV, TSV and XLSX.
3. **Analyze → Analyze…** (Ctrl+Shift+A): choose the method, set the columns and press **Run analysis**. The results appear in new sheets, under **Results** in the Navigator.
4. **Insert → New graph…** (Ctrl+G) graphs the data. **Change → Format Graph** (Ctrl+Shift+F) and the **Inspector** (Ctrl+Shift+I) change how it looks.
5. **Insert → New layout…** (Ctrl+L) puts several graphs on one page.

When you edit the data, the linked analyses and graphs update. To leave a value out without deleting it, select it and press Ctrl+E (**Exclude / include cell**): it stays in the sheet but is left out of the calculations. A result can become a new data sheet with **Analyze → Use result as data**.

## Saving and exporting

Projects are saved as `.alab` files (Ctrl+S): tables, formulas, exclusions, analysis settings, graphs, layouts and notes. **File → Export…** saves a table as CSV or a figure as SVG, PDF, PNG or TIFF; **File → Export multiple sheets to PDF…** puts several figures in one PDF.

## Example project

[Laboratorio.alab](examples/Laboratorio.alab) contains made-up data only: XY replicates, a global fit of two series with a shared plateau, a treatment comparison and a layout. It is there to try the program; the estimates do not come from real experiments. More example projects, one per analysis, are in the [examples](examples/) folder and are used in the guides.

## Category order

To choose the order in which a column's categories appear, select one of its cells and open **Change → Category order…**. Move entries with **Move up** and **Move down**. The order applies to grouped distribution graphs and to scatter plot legends; categories added later go at the end. **Use automatic order** goes back to the order in which they appear in the data. The choice is saved in the project and can be undone with Ctrl+Z.

## Useful shortcuts

| Action | Shortcut |
| --- | --- |
| Copy / paste | Ctrl+C / Ctrl+V |
| Paste special | Ctrl+Shift+V |
| Paste transposed | Ctrl+Shift+T |
| Undo / redo | Ctrl+Z / Ctrl+Y |
| Exclude or include the cell | Ctrl+E |
| Recalculate | F9 |
| Full list of shortcuts | F1 |

## Where next

* [Guide index](index.en.md), by topic.
* [Formats and compatibility](compatibility.md), to bring in projects from other programs.
* [License and validation limits](legal.md).
