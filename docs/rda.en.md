# Regularized discriminant analysis

**Analyze → Regularized discriminant analysis…** assigns observations to known classes with a model between the [linear](lda.en.md) one, which fits a single covariance matrix for all classes, and the [quadratic](qda.en.md) one, which fits one per class. Use it when classes differ in spread but have few rows, or when predictors are so closely related that the quadratic model cannot be estimated.

Two parameters from 0 to 1 control the covariance of each class. The dialog accepts decimals with a point or a comma.

- **Covariance sharing a**: at 0 each class keeps its own covariance, at 1 all classes use the pooled one.
- **Spherical shrinkage b**: at 0 nothing is added, at 1 each class has the same variance in every direction and no covariance between predictors.

Setting a = 0 and b = 0 gives quadratic discriminant analysis. Setting a = 1 and b = 0 gives the linear one.

## Try the example

1. Open [Regularized discrimination](examples/Discriminante-regolarizzata.alab). Classe holds the classes, X and Y are the predictors, Fold splits the rows into three groups and ID names each row. The stima sheet has two analyses of the same data.
2. The first uses a = 0.5 and b = 0.1, the values the dialog starts with. Its out-of-fold log-loss is about 0.3213 and 19 of 24 rows are classified correctly out of fold.
3. The second has **Automatic selection** on. **Candidate parameters** lists the 12 pairs it tried. The lowest log-loss, about 0.3068, belongs to a = 0 and b = 0.5. The linked graph shows every pair and marks the chosen one with a star.
4. Find E07 in the **New cases** of the first analysis. The model picks Zeta with probability 0.561. Switch to **Uniform** priors in **Options** and run it again. The prediction becomes `B $` by a hair (0.501 against 0.499). E08 has no prediction because AltX is missing, and its row says so.

## Choosing a and b

Automatic selection is on the **Validation** page and needs a fold column. It tries a = 0, 0.5, 1 with b = 0, 0.1, 0.5, 1. For each pair it leaves out one fold at a time, estimates means, covariances and priors again on the others, and computes the log-loss of the rows left out: the mean of −log of the probability given to the observed class. The pair with the lowest mean wins. Pairs within 10⁻¹² of each other tie, and the first in table order wins. The final model is then fitted on all rows.

A pair that cannot be estimated in even one fold is excluded, with the reason in the table. If no pair is left, Trama reports the table with the reasons and fits no model. New cases never take part in the choice.

The log-loss of the chosen pair was used to choose it, so it is slightly optimistic. The same holds for the out-of-fold accuracy and confusion matrix of that analysis. To estimate the error on new data, set aside rows of known class before choosing.

## Reading the results

Select 2–32 numeric predictors and 2–20 classes. Every class needs at least two usable rows, also in the training rows that remain when a fold is left out.

Predictors stay in worksheet units. Spherical shrinkage adds the same variance to all of them, so it depends on the units: with one predictor in millimetres and another in kilometres, b acts mostly on the second. With b above 0, prefer columns on comparable scales, for example already standardized.

If a covariance matrix is not positive definite, Trama names the class, the fold and, when it can tell, the predictor that depends on the others. It does not fix the matrix silently. Raise a or b, or remove a predictor.

For class g, with N rows, G classes and p predictors:

- Sₚ = Σ (n_g − 1) S_g / (N − G) is the pooled covariance;
- M_g = (1 − a) S_g + a Sₚ;
- C_g = (1 − b) M_g + b tr(M_g)/p I is the matrix in **Effective covariance matrices**;
- the score is log π_g − ½ [log det C_g + (x − μ_g)ᵀ C_g⁻¹ (x − μ_g)].

Trama uses QR factorizations and triangular solves and inverts no matrix. Probabilities and log-loss come from differences between scores and are never clipped, so a row with almost no probability for its own class counts in full. Scores within 10⁻¹² of the maximum tie, and the first class encountered wins.
