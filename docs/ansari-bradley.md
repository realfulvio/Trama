# Ansari–Bradley scale test

**Analyze → Group Comparison → Ansari–Bradley test**, next to Lepage. It compares the scale of two independent samples. Lepage’s joint result is unchanged.

The permutation null is exchangeability. Reading the result as a difference of scale also assumes a common location. A is the first sample, named explicitly in the long format. Swapping the samples swaps the one-sided tails and leaves the two-sided tail unchanged.

## Scores and tails

Pool the values and give rank r the score min(r, N+1−r). Every member of a tie block, including a block that crosses the centre, receives the mean of the scores in that block. A is the sum of the first sample. E[A] = n_A × mean(scores). The variance is the exact conditional variance n_A n_B / (N(N−1)) × Σ(score − mean)², with no continuity correction. z = (A − E[A]) / √Var.

A greater scale puts more values in the tails, so its sum is smaller. The greater-scale tail counts assignments with A* ≤ A. The smaller-scale tail counts A* ≥ A. The two-sided tail counts |A* − E[A]| ≥ |A − E[A]|, including ties. Those comparisons use the rational scores. The one-sided tails without ties match SciPy 1.18.1. SciPy’s two-sided p is a different convention and is not the one reported here.

## Methods

Automatic enumerates while the assignment count is at most 200,000 and otherwise uses the normal tail of z. The count is estimated before any combination is built, and the product stops once it passes 200,000. Explicit Exact past that limit keeps A and leaves p empty. A sample with no score variance has exact p = 1 inside the budget. The explicit normal approximation then leaves p empty. Automatic, when the exact count is over the budget and the scores do not vary, reports p = 1 with effective method Analytical.

Monte Carlo draws uniform index subsets with a saved seed, reports (exceedances + 1) / (B + 1), the standard error of that estimate, and the Clopper–Pearson 99% interval for the exceedance count out of B. The draw is refused when B × N exceeds 50,000,000. Cancel discards the partial result. The seed and the replication count stay in the recipe when another method is selected.

Each sample needs at least two finite values. Missing and excluded cells are counted by group. Quartiles on the Groups sheet use the linear (type 7) position p(n−1).

The example project is [examples/Ansari-Bradley.alab](examples/Ansari-Bradley.alab). Offscreen screenshots are in [examples/ansari-bradley](examples/ansari-bradley).
