# Quadratic discriminant analysis

**Analyze → Quadratic discriminant analysis…** assigns observations to known classes. Use it when the spread or relationships among predictors may vary by class. To fit one covariance matrix across all classes, see [Linear discriminant analysis](lda.en.md).

## Try the example

1. Open [Quadratic discrimination](examples/Discriminante-quadratica.alab). On the **Data** page, Classe identifies the groups, X and Y are the predictors and ID labels the points.
2. Find E07 in the new cases. Empirical priors assign it to Zeta. Switch to **Uniform** priors in **Options** and run the analysis again. E07 now belongs to `B $` even though the training rows stayed the same.
3. In **Validation**, Fold assigns each row to one of three folds. Use the out-of-fold confusion matrix to assess predictions for rows withheld from training. Rows are observed classes and columns are predicted classes.
4. Under **New cases**, X maps to AltX and Y to AltY even though the worksheet lists them in reverse order. E08 has no prediction because AltX is missing. Its row gives the reason.

## Reading the results

Select 2–32 numeric predictors and 2–20 classes. Every class needs more usable rows than predictors, and centered predictors must be linearly independent in every class. These requirements also apply to each training split. Check row counts and reasons for excluded, incomplete and invalid observations.

For class g, the model uses its mean μ, sample covariance S with divisor n−1 and prior π. Its score is log(π) − ½ [log det(S) + (x−μ)ᵀ S⁻¹ (x−μ)]. Trama uses QR factorization and triangular solves. It subtracts the maximum before exponentiating and normalizes to get probabilities. Scores within 10⁻¹² of the maximum tie. The first class encountered among usable rows wins a tie.

Empirical priors use training class frequencies. Uniform priors give every class the same weight. Optional validation with 2–10 folds holds out one fold at a time and estimates all parameters on the remaining folds. External predictions always use the full model. Map each predictor to a distinct column of the second worksheet.

With two predictors, link a decision region graph. The background shows the full model's predictions on a 161 × 161 grid in worksheet units. Filled markers show observed classes and hollow markers show predicted classes for new cases. Consult table probabilities near boundaries. All numerical results remain available with more than two predictors.
