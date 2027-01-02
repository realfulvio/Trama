# Filtering by a list of distinct values

In **View → Filter rows…** (`Ctrl+Shift+L`) or from a column header menu, choose **One of the values…** to select multiple distinct values from the same column inside a single condition. The filter remains view-only and session-only: data, Undo/Redo history, saved `.alab` files, full exports, and analyses remain untouched.

## Try an example

1. Open [Distinct values filter](examples/Filtro-valori-distinti.alab) and select the **Campioni** worksheet.
2. Open **View → Filter rows…**, choose the **Centro** column and the **One of the values…** criterion, then click **Choose values…**.
3. The list shows distinct values in first-appearance order with aligned frequencies across all source rows of the column, including **(Empty)** for missing or blank cells.
4. Type `caff` in **Search**: both `Caffè` (2, combining composed NFC and decomposed NFD forms) and `Caffe` (1) appear. Accents are never stripped.
5. Use successive searches to select `Nord`, `B $`, and `(Empty)`. Whenever checked items fall outside the active search results, a notice reports how many selections are hidden. **Select results** and **Deselect results** act only on visible search matches; clearing **Search** preserves every checked item.
6. Add a second condition on **Dose** (`>= 4`) and compare **All conditions (AND)** against **At least one condition (OR)**.
7. Try the **Segnale** column separately (formatted to 1 decimal): `1.2345678901234567` and `1.24` both display as `1.2` in the grid, while the value picker displays full distinguishing digits. Copying the visible cell preserves all stored digits.

## Key rules

- Value keys are typed and immutable: numeric `1` and `1.0` coincide, whereas text `"1"` and booleans remain distinct; integers beyond `2^53` never undergo lossy float conversion.
- Search uses literal substring matching (including `$` and parentheses) with Unicode NFC and `casefold`, without stripping accents.
- Formula errors are never confused with empty cells.
- **Space** toggles the focused entry, **Tab** reaches all controls, **Esc** or **X** in the picker discards only the draft and returns focus to the originating condition row, and a single **Apply** in the main dialog updates the sheet and banner.
- Selecting all values creates an explicit set: newly typed values are not auto-included. If a selected value disappears after an edit, it stays editable in the picker with count `0`.
