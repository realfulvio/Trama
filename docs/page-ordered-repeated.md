# Page's test for ordered repeated measures

Page's test asks whether repeated measurements on the same subject tend to increase in an order you confirm. Each row is one block. Choose 3 to 10 numeric columns and arrange them in the predicted increasing order. The test is one-sided. Reverse the order to ask the opposite question. The order is not a slope, and there is no second alternative.

Choose **Group Comparison → Page's test for ordered repeated measures**, next to Friedman. A subject column used only to name the rows does not enter the calculation.

## Ranks and L

Only rows that are complete on every selected condition are used. A blank cell or an excluded cell makes that block incomplete. Fewer than two complete blocks is a data error. The result reports how many blocks were used and how many were discarded, split into missing and excluded.

Within each row, tied values share the average rank. L is the sum, over blocks and conditions, of the observed rank times the predicted rank of that condition. Predicted ranks are 1 through k in the confirmed order. The integer used internally is 2L.

The conditions sheet lists each condition in the predicted order, with its predicted rank and its rank sum. The settings sheet names the order, for example V1 → V2 → V3, and states that reversing it tests the other direction.

## p-value

The exact null gives every assignment of the predicted labels the same weight, independently in each block. Ties keep the multiplicity of labelled permutations, so the number of assignments is (k!) raised to the number of blocks. The p-value is the inclusive upper tail.

Exact enumeration is limited to 200,000 assignments. The count is checked with saturated multiplications before the search. Above that limit an explicit exact request still reports L, the null mean and the null variance, keeps Exact as the requested method, and leaves the p-value empty with a reason. Automatic switches to the normal approximation and says so.

The normal approximation uses the null expectation m·k·(k+1)²/4 and the permutation variance within each block. z is (L − expectation) / sqrt(variance), with no continuity correction, and the p-value is the upper tail. When every complete block is constant the variance is 0: Exact and Automatic report p = 1 without enumerating, and the normal approximation leaves z and p empty.

There is no Monte Carlo and no post-hoc comparison.

## Example

`docs/examples/Page-misure-ripetute.alab` stores the four subjects without ties, in the order V1, V2, V3, with the exact method. L is 53 and the exact p-value is 0.05632716049382716. The same sheet with the order reversed has L = 43.

Windows at native 100% and 150% DPI was not part of this check. Offscreen screenshots are kept with the test notes and are a separate check from a Windows desktop session.
