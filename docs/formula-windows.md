# Statistics in worksheet formulas

Use **Calculated column** to assign a statistic to the rows of a data table. Add `OVER` to calculate within each group and `WHERE` to select the rows that contribute. Use `COL("Column title")` for literal column names, including titles with spaces.

In a multiple-variables table, select a cell and press `=` to open the formula editor for that column. The **Formula** command also targets a selected empty variable when the table has another source column. On a populated source variable, the command offers to add a named calculated column. Use the empty column at the right to add another variable, including after a calculated variable. Type or paste to add source data, or press `=` to start another formula. The cursor moves to the expression. Leave the name field empty to use the proposed column name, or enter your own name. Adding a block of columns can be undone in one step. You can also type a complete formula into an existing empty variable. Use a column name or its worksheet letter, such as `A * 2`. When a name and a letter coincide, the name takes precedence. Trama saves the referenced column names so formulas keep the same inputs when new columns are inserted. Replacing an existing column's data requires confirmation, and Undo restores its values. Pasting cells keeps treating the clipboard contents as data.

In the Qt interface, the editor opens beside the worksheet, or below it in a narrow window. As you type, each input has a matching colour in the expression, its column heading and the worksheet. Dashed edges mark the input columns, including fixed rows or columns. A separate tint marks the destination. Press Enter in the expression or click **Apply** to calculate. Shift+Enter starts another line for a longer expression. If the destination already contains manual data, the first Enter focuses **Replace values**. Confirm that button to replace the data in one undoable step. **Cancel** or **Esc** discards the draft, as does leaving the worksheet.

The editor shows **Columns** and **Functions** together. [Follow the angle example](formula-dependencies.en.md#example-with-an-angle-in-degrees) to filter by category, insert a nested function and check the active argument. Search for a column by name or worksheet letter. The function list has its own search field, so you can insert a function and its input column without losing either search. Select a function to see its syntax, explanation and an example with the expected result. The examples that use data show the inputs and the result of the first row. You can select and copy the formula from the guide and adapt it to the names in your worksheet.

Press Enter in the search or results, double-click a match, or use **Insert** to put it at the cursor. A column is inserted as a `COL()` reference, including any spaces or punctuation in its name. For a function, the cursor moves inside the parentheses so you can enter its arguments.

```text
=MEAN(COL("Response")) OVER COL("Treatment")
=SUM(COL("Dose")) OVER COL("Subject") WHERE COL("Visit") <= 3
=COL("Response") - (MEAN(COL("Response")) OVER COL("Treatment"))
```

The filter affects the calculation. Each row with a group receives that group's result. Grouping by a comparison, such as `OVER COL("Visit") > 0`, is also supported. A blank partition leaves the result blank on that row. In a `WHERE` comparison, text fields match without regard to case.

`MEAN`, `SUM`, `MIN`, `MAX`, `STDEV`, `STDERR`, `COUNT` and `COUNTA` support these clauses. `STDEV` and `STDERR` use the sample standard deviation and return blank with fewer than two observations. `COUNT` counts numeric values and `COUNTA` counts nonblank values, including text. A formula such as `=STDERR(Response)` uses the full column and repeats the result on each row. Omit `OVER` to use a single group covering the worksheet. Put a statistic and its clauses in parentheses before combining it with a larger formula.

`STDEV` and `STDERR` scale their samples before calculating squared deviations. This preserves differences between measurements on a large baseline and keeps results available when squaring values in the original units would overflow or underflow. The output uses the units of the input column.

Use `MEANIF(values, condition)`, `SUMIF`, `MINIF`, `MAXIF`, `STDEVIF`, `STDERRIF`, `COUNTIF` or `COUNTAIF` to write the condition inside the function. These forms also accept `OVER`. If you add a `WHERE` clause, a row must satisfy both conditions to contribute.

## Calculated columns that use other formulas

A formula can refer to another calculated column on either side of it. For example, an earlier column named `Output` can use `=2 * COL("Adjusted dose")`. Trama calculates the inputs first and keeps the columns in their worksheet order. Editing or excluding a source value updates the dependent results. A direct or indirect circular reference is reported before the edit is applied.

On import, a calculated column between source columns keeps its position. The order also carries over when saving the project, exporting the worksheet, or creating an analysis template.

Select a cell in a calculated column and choose **Edit → Keep calculated values** to make the column editable. You can also right-click the column heading. Apply or cancel any pending formula edit first. The current values, including blanks, stay in the same column. Other formulas can still use the column, and Undo restores its formula.

Seleziona una cella della colonna calcolata e scegli **Modifica → Mantieni i valori calcolati**. Puoi anche fare clic destro sull’intestazione. Se stai modificando una formula, prima applica o annulla la modifica. La colonna diventa modificabile e conserva i valori e le celle vuote. Le altre formule continuano a usarla. **Annulla** ripristina la formula.

## Quick transformations

In **Select and Transform → Calculated variables**, use **Quick transformation…** to add the same operation for several numeric variables. Choose a base-10 or natural logarithm, the reciprocal, or a scale and offset. Each chosen variable adds an editable formula. The formulas use the rows selected by the recipe.

In **Seleziona e trasforma → Variabili calcolate**, apri **Trasformazione rapida…** per applicare la stessa operazione a più variabili numeriche. Puoi scegliere il logaritmo in base 10 o naturale, il reciproco o una conversione con scala e scostamento. Ogni variabile scelta aggiunge una formula modificabile che usa le righe selezionate dalla ricetta.

## Ordered and moving statistics

```text
=SUM(Dose) OVER Subject ORDER BY Visit ROWS UNBOUNDED PRECEDING
=MEAN(Response) OVER Subject ORDER BY Visit ROWS 1 PRECEDING 1 FOLLOWING
=COUNT(Response) OVER Subject ORDER BY Visit DESC ROWS UNBOUNDED PRECEDING
=SUM(Dose) OVER Subject ORDER BY Visit ASC, COL("Recorded time") DESC ROWS UNBOUNDED PRECEDING
```

`ORDER BY` sorts each group by one or more comma-separated expressions. Each key uses ascending order unless marked `DESC`. Later keys break ties in earlier keys. Rows tied on every key keep worksheet order, and missing values sort last at each key. Results return to their original worksheet rows. Without `ROWS`, the statistic uses the whole group. When passing a window expression with several sort keys to another function, wrap the expression and its clauses in parentheses.

`ROWS` takes a nonnegative number of rows or `UNBOUNDED`, followed by `PRECEDING` or `FOLLOWING`. An omitted bound ends at the current row. The first and last windows stop at the group's edges. Without `ORDER BY`, positions follow worksheet order. With a filter, only contributing rows take positions or receive results.

Edits and excluded source cells feed the next calculation. Saving an `.alab` project keeps the formula. Compatible ZIP project formulas using these clauses can reopen with their original column references mapped to the imported worksheet.

## Logarithms and angles

Use `LN` for the natural logarithm, `LOG` or `LOG10` for base 10, and `LOG2` for base 2. Nonpositive inputs leave the log result blank.

`SIN`, `COS` and `TAN` take an angle in radians. `ARCSIN`, `ARCCOS`, `ARCTAN` and `ARCTAN2(y, x)` return an angle in radians. Use `RAD` to convert degrees to radians and `DEG` for the reverse conversion. `=COS(RAD(COL("Angle")))` calculates the cosine of an angle stored in degrees. These functions also remain editable in compatible imported ZIP project formulas.

The hyperbolic functions are `SINH`, `COSH` and `TANH`, with inverses `ARCSINH`, `ARCCOSH` and `ARCTANH`. `LOGIT(p)` returns the log odds for values strictly between zero and one. Values outside a function's domain leave the result blank.

Select an angle or hyperbolic function in the editor to see its spreadsheet and R syntax. When moving a two-argument arctangent formula from Excel, swap the arguments from `ATAN2(x, y)` to `ARCTAN2(y, x)`.

## Arithmetic functions

`CEIL` rounds up and `FLOOR` rounds down. `INT` discards the fractional part toward zero. `SGN` gives −1, 0 or 1 according to sign, and `SQR` squares each value. The same functions are available to editable imported formulas.

`ROUND(x, digits)` rounds to the specified number of decimal places, with halfway
values rounded away from zero. Negative digits round to the left of the decimal
point. Digits may come from another column and must be integers. Existing
`ROUND(x)` formulas keep their ties-to-even rounding.

`x MOD y` computes the remainder with the sign of the divisor. A zero divisor
leaves the result blank. `FACT(n)` accepts nonnegative integers and leaves a
blank when the factorial exceeds the numeric range.

`MIN`, `MAX` and `SUM` with two or more arguments operate across each row.
They skip missing numeric values and leave a row blank when it has no
usable arguments. With one column argument they still use the entire column.
These formulas can remain editable when imported from a compatible ZIP project.

## Special functions

`GAMMA(x)` and `PSI(x)` leave poles blank. `GAMMALN(x)` gives the real
logarithm wherever the gamma function is positive. `IGAMMA(shape, x)` and
`IGAMMAC(shape, x)` give the regularized lower and upper incomplete gamma
functions for positive shape and nonnegative x. `BETA(a, b)` and
`IBETA(a, b, x)` use positive shapes, and the regularized incomplete beta
accepts x from 0 to 1.

`ERF(x)` and `ERFC(x)` give the error function and its complement.
`BESSELJ(order, x)` and `BESSELY(order, x)` give real Bessel values where
defined. `BESSELI(order, x)` and `BESSELK(order, x)` give the modified Bessel
functions, with positive `x` for `BESSELK`. `HYPGEOMETRICM(a, b, x)` and
`HYPGEOMETRICU(a, b, x)` give the two confluent hypergeometric functions.
`HYPGEOMETRICF(a, b, c, x)` gives the Gauss hypergeometric function. The
worksheet keeps finite real results, including well-defined terminating series.

`PERC(x)` divides a percentage by 100. For example,
`=Dose * PERC(12.5)` gives one eighth of each dose. Undefined values and
nonfinite special-function results leave the cell blank.

## Text and conditions

Use `=CONCATENATE(COL("Study group"), " / ", Visit)` to build a label on
each row. Numbers are converted to text, blanks contribute an empty string,
and spaces and punctuation in text arguments are preserved. `AND` and `OR`
take two or more conditions, for example `=AND(Dose > 0, Visit <= 3, IS_DEFINED(Dose))`.

You can also put `AND` and `OR` between conditions and `NOT` before a condition.
For example, `=IF(Dose > 0 AND Visit <= 3, "Include", "Review")` evaluates each row
separately. Comparisons are evaluated before `NOT`, then `AND`, then `OR`.
Use parentheses to group conditions.

`=` and `<>` compare text without regard to case. Existing `==` and `!=`
comparisons outside filters are case-sensitive. Use `CASE_INSENSITIVE(expression)`
to apply case-insensitive comparisons throughout an expression, including ordering
comparisons. Imported formulas use it where needed to preserve their comparison rules.

## Random samples

`GAUSS(mean, sd)` draws from a normal distribution. `RND(lower, upper)` draws
uniformly between two bounds. Each call draws one value per row. Missing
arguments, a negative deviation, and reversed bounds leave that row blank.
A zero deviation returns the mean, and equal bounds return their common value.

When you confirm a calculated column, Trama saves the seed with its formula.
For example, `=WITH_SEED(42, GAUSS(Dose, 1))` uses the same random sequence when
you view, export or reopen the worksheet. Editing a parameter such as `Dose`
recalculates the formula from the saved sequence. Change the seed in the formula
editor for a new sample. Seeds are whole numbers from 0 through 2⁶⁴−1.
The sequence follows worksheet row order, and separate random calls consume
separate draws.

Imported random worksheet columns keep their recorded values. An imported
live transform with random calls receives a seed for a new reproducible result.

## Select and Transform

In Analyze, choose **Select and Transform**. Arrange the output columns in
**Variables**. In **Row filters**, set the first and last source row if you
need a range. Both bounds are inclusive and row numbers start at 1. Within
that range, the result keeps the rows that satisfy every condition. Conditions
can compare a column with a number, text or another column, or check for
missing values.

In **Calculated variables**, enter an output name and expression for each
new column. The formulas use the selected rows and may refer to source
columns or earlier calculated variables. Use `COL("Column name")` for a
name with spaces. To edit the range, conditions or formulas later, open the
result and choose **Change parameters**. Saving the project keeps these
settings with the analysis.

## Distributions

Use [probability, density and quantile formulas](distribution-formulas.md)
for the normal, Student t, chi-square, F and binomial distributions. The guide
lists arguments, tail conventions and examples you can paste into the worksheet.

## Centering, standardizing and ranking

`CENTER(Column)` subtracts the mean of the usable values from each value. `STANDARDIZE(Column)` and `ZSCORE(Column)` divide the centered values by the sample standard deviation. A constant column or a single usable observation leaves standardized values blank.

`RANK(Column)` assigns rank 1 to the smallest usable value and averages the ranks of ties. These functions keep the original worksheet row order. Missing or nonfinite values leave a blank on their own row and are excluded from the statistics. When recognized in an imported ZIP project, the formulas recalculate after edits and remain editable when saved as `.alab`.


These four functions also accept `OVER`, `WHERE`, `ORDER BY` and `ROWS`. For example, `=ZSCORE(Dose) OVER Subject` uses each subject's mean and sample standard deviation. `=RANK(Dose) OVER Subject ORDER BY Visit ROWS 2 PRECEDING 1 FOLLOWING` ranks the current dose within its ordered window, including qualifying following rows.

With `WHERE` and a whole group, qualifying observations form the reference and each row can still receive a result. For a rank against that reference, a value present in the reference receives its mean rank and a value absent from the reference receives its insertion rank, starting at 1. With `ROWS`, only qualifying rows receive results. An empty reference or a blank current value gives a blank result.
