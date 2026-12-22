# Linear discriminant analysis

**Analyze → Multivariate analysis → Linear discriminant analysis…** (the last entry of *Data Exploration and Summary* in the list of analyses) learns to recognise known classes from numeric measurements. For every row it gives the probability of each class and the most probable one. It can measure how often it is wrong with a **fold validation** and classify the rows of a **second worksheet** of the project.

It is available in the Classic Qt interface. The recipe is saved in the project (`.alab`) and the result follows the edits of the worksheets; the tables export to CSV, the graph to PNG, SVG and PDF. Ready-made example: `docs/examples/Analisi-Discriminante.alab`.

## The model

One **class column** (2 to 20 classes) and **2 to 32 distinct numeric predictors**. Within each class the predictors are assumed to be normal with their own mean and **one covariance common to every class**. The score of a class is

log(prior) − ½ (x − mean)ᵀ S⁻¹ (x − mean)

where S is the within-class covariance divided by *rows − classes*. The probabilities come from the scores and add up to 1. A tie goes to the class listed first.

The classes keep the order in which they appear among the usable rows, written as in the worksheet, spaces and symbols included.

### Prior probabilities

- **Empirical** (proposed): the share of each class in the rows used. Suitable when the sample reflects how common the classes are.
- **Uniform**: the same probability for every class. Useful when the sample sizes were chosen, for example 50 cases and 50 controls of a rare condition.

The priors move the probabilities, not the means or the covariance: changing them does not fit again. In the example, case E04 goes from 0.505 to 0.449 for class Zeta.

## Apparent and out-of-fold accuracy

The **apparent classification** applies the model to the rows that estimated it, so it is optimistic. The **out-of-fold classification** assigns each group of rows with means, covariance and priors estimated on the other groups only, and tells better what to expect from new cases. In the example, with 21 rows and 3 folds:

| | Classified correctly | Accuracy | Mean recall |
| --- | ---: | ---: | ---: |
| Apparent | 19 of 21 | 0.905 | 0.917 |
| Out of fold | 15 of 21 | 0.714 | 0.708 |

The **recall** of a class is the share of its rows that are recognised. Mean recall gives every class the same weight, even when one is much larger.

The folds come from a worksheet column with **2 to 10 groups**. Trama does not create them and does not drop rows to make them work: a usable row without a fold stops the analysis and its row number is given. Outside every fold each class needs at least two rows and the covariance must be estimable; otherwise the message names the fold and the class, and the apparent classification is not used in its place. If several rows come from the same subject, put them in the same fold.

## The dialog

**Enter** runs, **Esc** cancels, **F1** opens the shortcuts, **Tab** and **Shift+Tab** go through every field.

1. **Data.** *Class column*, the list of *Predictors* (tick, *Up* and *Down* for the order), *Row labels*. Below it you read how many rows are usable, how many are discarded and how many each class has. A text column is listed among the predictors when most of its cells read as numbers.
2. **Options.** *Prior probabilities* and *Linked discriminant graph*.
3. **Validation.** *Fold validation* and *Fold column*. The chosen column is remembered when you turn the validation off.
4. **New cases.** *New cases sheet*, the table predictor → column, *Match by name*, *New cases row labels*. The class is not needed. Columns with the same name are proposed and can be changed; two predictors cannot read the same column.

A column has one role: choosing it as class or fold removes it from the predictors, and the other way round. An error takes you to the right page and field with every choice kept.

## Rows used and discarded

The class and the chosen predictors count. A row is **Excluded** if one of those cells is excluded, **Incomplete** if one is missing, has an **Invalid value** if a predictor holds text or a number that is not finite, **Used** otherwise, in this order. Nothing is imputed. The discarded rows stay in the table, in their place, with the reason; the same holds for the new cases. The row filter only changes the view: hidden rows are used, as in the other analyses.

## Results

| Table | Content |
| --- | --- |
| **Summary** | chosen columns and priors, rows used and discarded by reason, degrees of freedom, axes, accuracy and mean recall, apparent and out of fold, new cases classified |
| **Classes** | rows used and actual prior of each class |
| **Class means**, **Pooled covariance** | the model, in worksheet units |
| **Apparent classification**, **Out-of-fold classification** | one row for every worksheet row: source row, identity, label, status, observed and predicted class, every probability, reason |
| **Apparent** and **out-of-fold confusion matrix** | observed classes in rows, predicted in columns, recall |
| **New cases**, **New cases mapping** | probabilities and class of every row of the second worksheet, or why they are missing; the columns read |
| **Discriminant axes**, **Discriminant coefficients** | variance between the classes along each axis and its share; coefficients in worksheet units and standardized within the classes |
| **Discriminant scores** | the coordinates LD1, LD2, … of the rows used and of the new cases |
| **Notes** | method, conventions, limits |

On screen, on the clipboard and in files the numbers keep **every digit**.

### The graph

It shows **LD1 and LD2** of the full model: filled symbols for the rows used, in the colour of the observed class; hollow symbols for the new cases, in the colour and shape of the predicted class. With two classes there is a single axis and each class has a **band**; the height inside the band only separates the points. Every point is drawn, even with tens of thousands of rows.

A click on a point reads its row and values; a double click, or **Show source row**, opens the row in its worksheet: the one of the model for the rows used, the one of the new cases for the others. It also works from the tables with one row per observation, and after the worksheets are reordered.

The sign of an axis is a convention: here the largest standardized coefficient in absolute value is positive. Another program may show the same graph mirrored.

## When the model is fitted again

| Change | Effect |
| --- | --- |
| a used cell or an exclusion in the class or the predictors | the model and the folds that hold the row are fitted again |
| predictors, class column, fold column | new fits only for samples not seen before |
| priors, new cases sheet, mapped columns, labels | **no fit** |
| graph, style, language | **no fit** |
| Undo / Redo, reopening in the same session | already calculated, **no fit** |

The project saves the recipe, not the tables: after Trama is restarted the first opening calculates once. Renaming the new cases sheet keeps the link; if you rename one of its *columns*, the dialog marks it as missing and asks for it again. If the sheet is missing (incomplete project), the model stays valid and the new cases are not shown, never with old values.

## When Trama refuses

- **Fewer than two classes**, or fewer than two usable rows in a class.
- **Too few rows** for the covariance: the rows must exceed the classes by at least the number of predictors.
- **A predictor constant** within every class, or a **linear combination** of the others. The message names it. Trama adds no hidden correction to the covariance.
- **Folds** that are missing, fewer than 2 or more than 10, or that take a class away from the model.

A row of the second worksheet that cannot be classified never stops the others. The calculation can be cancelled at any time and leaves no partial result.

## Limits

- When the covariances of the classes are very different the probabilities can be unreliable, even if the predicted class is often right.
- The probabilities always add up to 1 over the known classes: a case that belongs to none of them still receives a class. Look at where it falls in the graph.
- The validation holds for a model chosen before looking at it. Trying many sets of predictors and keeping the best makes it optimistic again.

## Performance and checks

Two worksheets of 50,000 rows, 8 predictors, 4 classes and 5 folds: about 0.6 s for the whole calculation, 0.5 s for the predictions alone, 62 MiB of peak memory (Linux, 4 cores, `python tests/bench_lda.py`). No explicit inverse and no rows × rows matrix.

The probabilities of the cases in `tests/data/lda/` agree with `lda` of the R package MASS within 1e-9, the axes up to their sign (`oracolo.R`, `oracolo-assi.R`). R is only used for the checks, not by Trama.
