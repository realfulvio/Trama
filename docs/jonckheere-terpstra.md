# Jonckheere–Terpstra test

Choose **Group Comparison → Jonckheere–Terpstra test** (Italian: *Confronto tra gruppi → Test di Jonckheere–Terpstra*) when three or more **independent** samples should be compared along an order you choose. The test asks whether the distributions shift in that order. Increasing and decreasing are statements about that order. They are not a line and they are not a slope.

The example project is [Jonckheere-Terpstra.alab](examples/Jonckheere-Terpstra.alab). It reopens the nine-row dose table and recalculates. Italian: [jonckheere-terpstra.it.md](jonckheere-terpstra.it.md).

## Data

Two arrangements.

| Field | Meaning |
|---|---|
| Sample format | **Separate numeric columns**, or **Response and group**. |
| Sample columns | Three or more numeric columns. Their list order is the group order. Tick, then **Up**, **Down** or **Reverse**. **Alt+Up** and **Alt+Down** move the current row. |
| Response, Group | One numeric response and one grouping column. |
| Group order | The levels in the order you want to test. **Up**, **Down**, **Reverse** and **Reset**. **Alt+Up** and **Alt+Down** move the current level. Reset puts back the order proposed from the sheet. |

The proposal lists levels that have a usable response, in the worksheet’s saved category order when there is one, otherwise in the order they first appear. On the dose table that first-seen order is Alta, Bassa, Media. Confirm **Bassa, Media, Alta** before calculating. The confirmed order is stored in the recipe.

If a later edit drops a level or adds one, the dialog keeps your order, shows an information banner, and will not calculate until the order matches the levels that still have a response.

Enter confirms. Esc cancels. Tab moves between controls. F1 lists the shortcuts.

A blank cell is missing. An excluded cell is counted separately. Both are dropped before J is computed, and Settings says how many rows (grouped) or cells (columns) were discarded. A boolean is refused, so true is not read as 1. A decimal comma is refused: type `1.5`, as in the rest of the workbench. At least three levels with a value are required.

## Statistic

For every pair of observations from two different groups, in the order you confirmed, add 1 when the earlier group’s value is lower and 0.5 when the two values tie. The sum is **J**. **M** is the number of those pairs. Under the null, the centre of J is M/2. Within a group the pairs are ties on the group margin and do not enter J.

Tails use the integer 2J.

* **Exact.** Every way of assigning the observed group sizes to the rows has the same weight, including rows whose values happen to be equal. The number of assignments is the multinomial of the sizes and is compared with the budget (200,000) **before** any assignment is built. Tails are inclusive. Two-sided uses the absolute distance of 2J from M. A constant response gives p = 1 without enumeration, because every assignment has the same J.
* **Normal approximation.** Centred on S = 2J − M. The variance is Kendall’s variance with the tie correction on **both** margins and **no** continuity correction. This is not Kendall’s exact p-value, and it is not used when there are ties as a substitute for that exact p-value. If the variance is 0, z and p stay empty.
* **Monte Carlo permutation.** Only when you ask for it. p = (1 + extremes) / (1 + B), with a seed and B saved in the recipe. The same seed repeats the same p. Cancel stops between permutations. A constant response reports p = 1 without drawing.
* **Automatic.** Exact when the assignment count is inside the budget, or when the response is constant. Otherwise it switches to the normal approximation and Settings says why. An explicit Exact or Monte Carlo request that is outside the budget keeps that choice, still reports J, and leaves p empty with the reason.

## The dose table

`tests/data/jonckheere_terpstra/dati.csv`, order Bassa, Media, Alta. Nine rows, sizes 3, 3, 3, 1,680 assignments.

| Order | J | p increasing | p decreasing | p two-sided |
|---|---|---|---|---|
| Bassa, Media, Alta | 25.5 | 1/280 | 1 | 1/140 |
| Alta, Media, Bassa | 1.5 | 1 | 1/280 | 1/140 |

The normal approximation on the same table, matching R `cor.test(..., method="kendall", exact=FALSE, continuity=FALSE)`, has z ≈ 2.7287329256 and two-sided p ≈ 0.006357817216. Reversing the order negates z and keeps p.

## Results

The sheet names stay in English, as in the other recipes. The view translates them.

* **Test:** J, M, N, p, z when the normal approximation has a positive variance, Assignments when the exact distribution was counted, Permutations when Monte Carlo drew, and Status.
* **Groups in chosen order:** Level, N, Median, Q1, Q3. Quartiles are the linear (type 7) quartiles.
* **Settings:** requested method, effective method, the reason, the alternative, the seed and B when they apply, the sample format, the group order, how many rows or cells were discarded, and the note that the alternative is not a line and not a slope.

There is no graph. Copy and export keep the stored digits.

## Limits

* Independent samples. The order is the one you confirm, not a slope.
* Exact enumeration stops at 200,000 assignments. Monte Carlo stops at 100,000 permutations and at 50,000,000 values (permutations × rows). The normal path accepts up to 2,000,000 rows.
* Up to 256 groups.
* Windows at 96 DPI and 144 DPI: **NON PROVATO** on this pass. The offscreen Qt checks covered English and Italian, light and dark, 1024×768 and 1600×1000.

The calculation lives in `analisi/jonckheere_terpstra.py`. The references for the statistic are the clinfun documentation for `jonckheere.test` and the Kendall branch of R’s `cor.test`.
