# Find duplicate rows

Open a data sheet and choose **Edit → Find duplicate rows…**. Check whether rows share values across one or more columns, such as a batch and a dose. The search leaves all rows intact.

## Try an example

1. Open [Find duplicate rows](examples/Trova-righe-duplicate.alab). Select D9 on the **Righe** sheet and open the command.
2. Select **Lotto** and **Dose** as keys and choose **Find**. With the default settings the three groups are rows 1 and 4, rows 2, 5, 6 and 16, and rows 19 and 20.
3. Use **Next**, **Previous** or double-click a result to go to its first key column. **Subsequent only** hides the first occurrence of each group in the list, leaving five rows.
4. **Copy list** copies the listed rows and headings as tab-separated text at full precision. **Keep destination** keeps the selected cell. **Cancel** or **Esc** restores the original selection if the sheet is unchanged. During a search, the first **Esc** stops the scan.

## How rows are compared

Choose one to five distinct columns. The comparison uses stored values. The dose of 1.0000000000000002 in row 10 differs from 1 even when both look the same on screen. The text values `001` and `1` are distinct.

- **Ignore case** adds row 3 to the group containing rows 1 and 4. Spaces still matter.
- **Include partially empty keys** compares rows 7 and 8, which contain a batch but no dose. A fully empty key is always skipped.
- **Visible rows only** limits the comparison to rows shown by the worksheet filter.

Row 11 is skipped because it has an excluded cell in **Dose**. Row 5 is included because its excluded cell is in **Misura**. An error in a key also prevents comparison. After editing data or changing the filter, run **Find** again before copying.
