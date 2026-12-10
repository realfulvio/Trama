# Second reference with R's pls package (NIPALS with orthogonal scores, "oscorespls"): coefficients for k = 1, 2, 3,
# out-of-fold predictions on the three folds of the column Fold (centring and scaling recomputed in each segment)
# and the predictions of the prediction sheet with the k chosen by RMSECV. Writes riferimento_R.json.
#   Rscript oracolo.R    (from this folder; needs the packages pls and jsonlite)
suppressPackageStartupMessages({library(pls); library(jsonlite)})
train <- read.csv("dati/stima.csv")
new <- read.csv("dati/previsione.csv")
x <- as.matrix(train[, c("X1", "X2", "X3")])
y <- train$Y
segments <- lapply(sort(unique(train$Fold)), function(fold) which(train$Fold == fold))
newx <- as.matrix(data.frame(X1 = new$Peso, X2 = new$Temperatura, X3 = new$Indice))
case <- function(scale) {
  fit <- plsr(y ~ x, ncomp = 3, scale = scale, method = "oscorespls", validation = "CV", segments = segments)
  models <- lapply(1:3, function(k) {
    # coef() of a model fitted with scale = TRUE is per unit of the scaled predictors: back to the worksheet units.
    slopes <- drop(coef(fit, ncomp = k)) / fit$scale
    if (is.null(fit$scale)) slopes <- drop(coef(fit, ncomp = k))
    list(intercetta = unname(mean(y) - sum(colMeans(x) * slopes)), coefficienti = unname(slopes),
         addestramento = unname(drop(fitted(fit)[, 1, k])))
  })
  names(models) <- as.character(1:3)
  cv <- fit$validation$pred[, 1, ]
  press <- colSums((y - cv)^2)
  rmsecv <- sqrt(press / length(y))
  best <- which.min(rmsecv)
  complete <- stats::complete.cases(newx)
  predicted <- rep(NA_real_, nrow(newx))
  predicted[complete] <- drop(predict(fit, newdata = list(x = newx[complete, , drop = FALSE]), ncomp = best))
  list(modelli = models, press = unname(press), rmsecv = unname(rmsecv),
       fuori_fold = lapply(1:3, function(k) unname(cv[, k])), k_scelto = best, previsioni = predicted)
}
out <- list(centrata = case(FALSE), standardizzata = case(TRUE), versione = as.character(packageVersion("pls")))
writeLines(toJSON(out, digits = NA, auto_unbox = TRUE, na = "null", pretty = TRUE), "riferimento_R.json")
