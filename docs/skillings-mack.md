# Skillings–Mack test

Choose **Group Comparison → Skillings–Mack test** (in Italian *Test di Skillings–Mack*), next to Friedman and Page. Each row is a block and each selected column is a condition: three to twelve distinct numeric columns, kept in the order you confirm. The block column only names the rows. There is no graph.

A block with at least two finite observations is ranked on those observations. Ties use the average rank, and the rank increases with the value. A block with fewer than two finite observations stays on the **Blocks** sheet with the reason, and does not enter Q. A missing cell and an excluded cell are counted separately; either one removes only that observation, not the rest of the block.

## What is computed

For a block with k observed values, each observed condition receives `sqrt(12 / (k + 1)) * (rank − (k + 1) / 2)`. The covariance is the Laplacian of the co-occurrence counts. The diagonal is the number of times the condition was observed together with each of the others, summed. An off-diagonal entry is the opposite of the number of blocks in which both conditions appear. This is not Friedman's tie correction, and the guide states that on purpose: the correction is a single factor for a complete table, and it is not applied to an incomplete one.

On a **connected** design the statistic Q is the quadratic form from the reduced Laplacian (the last condition in the confirmed order is the one dropped). The degrees of freedom are K − 1. The asymptotic p-value is the upper chi-square tail. Reversing or permuting the columns does not change Q or that p-value; it reorders the tables.

When the design is complete and there are no ties, Q equals Friedman's statistic. When the design is complete and there are ties, Q still uses the average ranks and this Laplacian, so it stays with the Friedman formula that does not divide by the tie correction. It then differs from the tie-corrected Friedman statistic.

When every included block is constant, Q is 0 and the asymptotic p-value is left empty. The exact p-value is 1, because every reassignment has the same statistic.

When the co-occurrence design has more than one component, the **Components** cell lists them in column order and no omnibus p-value is published. Compare conditions that were observed together.

## p-value method

| Choice | What is reported |
|---|---|
| Asymptotic | The chi-square tail. |
| Exact permutation | The upper tail over the distinct ways to reassign the observed values inside each block. The covariance is not recomputed. The product of the multinomial counts is checked against 200,000 before any permutation is generated. Above that limit the exact p-value stays empty and the note says why; the chi-square tail is still shown. |
| Monte Carlo permutation | The same reassignments, drawn with a saved seed. p = (tail + 1) / (replications + 1). Cancel stops the worker and does not keep a partial result. |
| Automatic | Exact when the reassignment count is within 200,000, including the exact p-value 1 for constant blocks; otherwise the chi-square tail, and the note names the method that was used. |

The summary shows the requested method and the effective method, Q, the degrees of freedom, both p-values when they were computed, and the assignment count or the replications.

## Limits

- 3 to 12 conditions.
- Up to 2,000,000 rows.
- Exact enumeration stops before it starts once the distinct reassignments exceed 200,000.
- Monte Carlo accepts 1 to 100,000 replications, and refuses the run when replications times blocks exceed 50,000,000.
- A count that is not a finite number, including a Boolean, stops on that cell.

The example [Skillings-Mack.alab](examples/Skillings-Mack.alab) is the complete four-block table, with the confirmed order A, B, C.

Recipes keep the English field names whatever language the interface shows. Condition names and block labels are not translated.
