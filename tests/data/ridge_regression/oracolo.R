# Independent reference for the ridge regression of Trama, base R + MASS only.
#
#   Rscript tests/data/ridge_regression/oracolo.R > tests/data/ridge_regression/riferimento_R.json
#
# Standardized predictors: MASS::lm.ridge, which centres the predictors and divides them by sqrt(sum(x^2) / n) (the
# population standard deviation), penalizes those scaled coefficients with lambda and does not penalize the intercept;
# coef() gives the coefficients in the units of the data. Unscaled predictors: the normal equations of the centred data
# solve((Xc'Xc + lambda I), Xc'yc). The cross-validation folds are those of Trama's rule (random.Random(seed).shuffle,
# position i to fold i %% K + 1), read from a file because R's generator differs from Python's: R only fits.
suppressPackageStartupMessages(library(MASS))
args <- commandArgs(trailingOnly = FALSE)
here <- dirname(normalizePath(sub("^--file=", "", args[grep("^--file=", args)])))
data_dir <- file.path(here, "dati")

num <- function(x) ifelse(is.na(x), "null", sprintf("%.17g", x))
vec <- function(x) paste0("[", paste(num(x), collapse = ", "), "]")

fit <- function(X, y, lambda, standardize) {
  if (standardize) {
    model <- lm.ridge(y ~ X, lambda = lambda)
    b <- coef(model)
    return(list(intercept = unname(b[1]), slopes = unname(b[-1])))
  }
  centres <- colMeans(X)
  Xc <- sweep(X, 2, centres)
  yc <- y - mean(y)
  slopes <- solve(crossprod(Xc) + lambda * diag(ncol(X)), crossprod(Xc, yc))[, 1]
  list(intercept = mean(y) - sum(centres * slopes), slopes = unname(slopes))
}

cv <- function(X, y, folds, lambdas, standardize) {
  out <- matrix(NA_real_, nrow(X), length(lambdas))
  for (k in sort(unique(folds))) {
    test <- folds == k
    for (j in seq_along(lambdas)) {
      model <- fit(X[!test, , drop = FALSE], y[!test], lambdas[j], standardize)
      out[test, j] <- model$intercept + X[test, , drop = FALSE] %*% model$slopes
    }
  }
  rmse <- sqrt(colMeans((y - out)^2))
  best <- min(rmse)
  chosen <- lambdas[which(rmse - best <= 1e-12 * best)[1]]
  list(rmse = rmse, chosen = chosen, predictions = out)
}

case <- function(name, X, y, lambda, folds, lambdas, standardize) {
  one <- fit(X, y, lambda, standardize)
  cross <- cv(X, y, folds, lambdas, standardize)
  final <- fit(X, y, cross$chosen, standardize)
  paste0('  "', name, '": {"standardize": ', tolower(standardize), ', "lambda": ', num(lambda),
         ', "intercept": ', num(one$intercept), ', "slopes": ', vec(one$slopes),
         ', "lambdas": ', vec(lambdas), ', "rmse": ', vec(cross$rmse), ', "chosen": ', num(cross$chosen),
         ', "final_intercept": ', num(final$intercept), ', "final_slopes": ', vec(final$slopes), "}")
}

small <- read.csv(file.path(data_dir, "collineare.csv"))
small <- small[!is.na(small$Y), ]
small_folds <- c(3, 2, 2, 1, 4, 1, 4, 3)  # atteso.json: seed 17, 4 folds
synthetic <- read.csv(file.path(data_dir, "sintetico.csv"))
synthetic_folds <- read.csv(file.path(data_dir, "sintetico-fold.csv"))$Fold  # seed 29, 5 folds
Xs <- as.matrix(synthetic[, c("X1", "X2", "X3", "X4")])
grid <- c(0.001, 0.01, 0.1, 1, 3, 10, 30, 100, 1000)

cat("{\n")
cat(paste(c(
  paste0('  "R": "', R.version.string, '", "MASS": "', as.character(packageVersion("MASS")), '"'),
  case("collineare_grezzo", as.matrix(small[, c("X1", "X2")]), small$Y, 2.5, small_folds, c(0.5, 2.5, 10), FALSE),
  case("sintetico_standard", Xs, synthetic$Y, 3, synthetic_folds, grid, TRUE),
  case("sintetico_grezzo", Xs, synthetic$Y, 3, synthetic_folds, grid, FALSE)
), collapse = ",\n"))
cat("\n}\n")
