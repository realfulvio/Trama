# Several projects in one window (Qt)

The Qt window opens each project in its own tab, above the command bar. A tab keeps its own data, results, graphs,
layouts, Info sheets, undo history and unsaved state, so projects never mix, even when they use the same sheet
names and the same internal identifiers.

## Open, create and close

- **New project** (Ctrl+N, or the **+** beside the last tab) adds an empty tab.
- **Open** (Ctrl+O), a file dropped on the window, or a file named on the command line opens a project in a new tab.
  The first, empty tab is reused. Opening a project that is already open shows its tab and loses nothing, even if
  the path is spelled differently or reached through a link.
- **Import** and data files (CSV, TSV, text, XLSX) add their tables to the active tab, as before.
- **Close project** (Ctrl+W or Ctrl+F4, or the × on a tab) asks Save, Discard or Cancel only for that project.
  If saving fails or you cancel, the project and its selection stay. Closing the last tab leaves one empty tab.
- **File → Close all projects** (Ctrl+Shift+W) asks about each project with changes before saving any of them.
  Cancel keeps every tab open and skips the saves. If a save fails, every tab stays open. Once all decisions
  and saves succeed, Trama returns to the start page with one empty tab.
- Closing the window asks about every project with changes first, one tab after the other, and only then saves or
  closes anything. Cancel (or a save that fails) keeps the window and all its tabs. A tab with unsaved changes is marked with **•** and the tooltip says so.
- Up to six projects are open at once, as in the classic window.

## Switching

Open **Window** to see a numbered list of the open projects and their current sheets. The checkmark
identifies the active project. A dot marks unsaved changes. If two projects have the same name, look
for the folder in the label or hover to see the full path. Choose an entry or press its number while
the menu is open.

You can also click a tab or use **View → Navigation → Next project** or **Previous project**.
Each project remembers its
current cell, scroll position, result tab and Inspector choice. Cancelling an Inspector prompt keeps the
original project and draft open.

**Ctrl+Tab** and **Ctrl+Shift+Tab** switch projects except when a result contains several tables.
There they move between tables, wrapping at either end. Use **View → Go to results tab** to select any
table by name. **Ctrl+1** through **Ctrl+9** select the first nine directly.

**View → Go to sheet** lists visible sheets in the current section, in the same order as the bottom picker.
**Ctrl+PgUp** and **Ctrl+PgDn** stop at the ends of the section. Choose **View → Go to section** to
switch between data, Info, results, graphs and layouts.

## While a calculation runs

Calculations stay one at a time. Until one ends, tabs, New, Open and Close are disabled; **Cancel calculation**
stays available. A file that arrives meanwhile (dropped on the window, command line) opens when the calculation
ends. Closing the window during a calculation cancels it, then closes the window (asking about unsaved projects).

## Save as and tab names

**Save as** never overwrites a project that is open in another tab: choose another file or close that project
first. Tabs with the same name show the folder that tells them apart; the tooltip shows the full path.

**File → Save a copy…** writes the current data and confirmed edits to a separate `.alab`. The current tab
continues to use its original file and keeps its unsaved status and undo history. Choose a destination
that belongs to neither the active project nor another open tab.

## Files

Tabs are session state. A `.alab` file holds one project, exactly as before; nothing about the tabs is stored in it
and preferences are unchanged.
