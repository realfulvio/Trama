# Worksheet conditional formatting

[Italiano](worksheet-conditional-formatting.md)

To highlight measurements above a threshold, select a cell in the column and choose **Change → Conditional formatting…**. You can also find the command in the worksheet’s context menu.

1. Choose **Add…**, name the rule, and select its target columns.
2. Choose **Greater than or equal to (≥)**, enter the threshold, and pick a color. Click **OK** to see the rule in the preview.
3. Click **Apply** to commit the worksheet rules in one undoable step. **Cancel** discards changes that are still in the preview.

You can also highlight values below a threshold, values between two inclusive bounds, empty cells, or cells containing text. Text matching ignores case and treats symbols literally. Numeric conditions compare stored and calculated values at full precision. A value of `9.999` displayed as `10` is still below a threshold of `10`.

A manual background takes precedence. The first active matching rule supplies the background for other cells. Use **Move up** or **Move down** to adjust the order. Rules skip excluded cells and formula errors. Text consisting of whitespace counts as empty.

Rules are saved in the `.alab` project and update as the data changes. They follow a column when you rename it, move it, or freeze a formula. The rule manager marks deleted columns as missing. Choose **Edit…** to select a new target column.

Print preview and worksheet PDFs include the backgrounds. Plain-text copying and CSV exports contain the cell values. Press **F1** in the rule manager to review precedence.
