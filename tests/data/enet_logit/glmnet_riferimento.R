# Independent reference of the five package cases computed with glmnet (R), written as glmnet.json with the keys of
# atteso.json. Usage, from this folder:  Rscript glmnet_riferimento.R glmnet.json
# For every training block the predictors are standardized here with the population SD (n) of that block, glmnet gets
# standardize = FALSE, a free intercept and lambda_R = lambda_Trama / n_training (glmnet minimizes the MEAN log-loss).
# Convergence is tightened (thresh = 1e-14, maxit = 1e7) instead of relying on the defaults.
suppressMessages(library(glmnet))
args <- commandArgs(trailingOnly = TRUE)
out_path <- if (length(args)) args[1] else "glmnet.json"
read <- function(name) read.csv(file.path("dati", paste0(name, ".csv")), stringsAsFactors = FALSE)
stima <- read("stima")
fit <- function(rows, alpha, lambdas) {
  x <- as.matrix(rows[, c("X", "Z")]); y <- rows$Y; n <- nrow(x)
  centre <- colMeans(x); scale <- sqrt(colMeans(sweep(x, 2, centre)^2))
  z <- sweep(sweep(x, 2, centre), 2, scale, "/")
  grid <- sort(lambdas, decreasing = TRUE)
  model <- glmnet(z, y, family = "binomial", alpha = alpha, lambda = grid / n, standardize = FALSE,
                  intercept = TRUE, control = list(thresh = 1e-14, maxit = 1e7))
  lapply(lambdas, function(l) {
    b <- as.numeric(coef(model, s = l / n, exact = FALSE))
    slopes <- b[-1] / scale
    c(b[1] - sum(slopes * centre), slopes)
  })
}
eta <- function(b, rows) b[1] + b[2] * rows$X + b[3] * rows$Z
loss <- function(y, e) ifelse(y == 1, log1p(exp(-abs(e))) + pmax(-e, 0), log1p(exp(-abs(e))) + pmax(e, 0))
calc <- function(alpha, grid, external) {
  scores <- numeric(0)
  if (length(grid) > 1) {
    total <- numeric(length(grid))
    for (g in 1:3) {
      fits <- fit(stima[stima$Fold != g, ], alpha, grid)
      held <- stima[stima$Fold == g, ]
      for (k in seq_along(grid)) total[k] <- total[k] + sum(loss(held$Y, eta(fits[[k]], held)))
    }
    scores <- total / nrow(stima)
    best <- min(scores)
    chosen <- max(grid[scores - best <= 1e-12])
  } else chosen <- grid[1]
  b <- fit(stima, alpha, chosen)[[1]]
  rows <- read(external)
  probs <- list()
  for (i in seq_len(nrow(rows))) {
    r <- rows[i, ]
    probs[[r$ID]] <- if (is.na(r$X) || is.na(r$Z)) NA else 1 / (1 + exp(-eta(b, r)))
  }
  list(lambda_scelto = chosen, logloss_cv = scores, coefficienti = b, probabilita = probs)
}
grid <- c(.125, .5, 2, 8, 32)
out <- list(fisso = calc(.5, 2, "esterno"), cv = calc(.5, grid, "esterno"), forte = calc(.75, 32, "esterno"),
            modifica = calc(.5, grid, "aggiornato"), ridge = calc(0, 2, "esterno"))
num <- function(v) if (is.na(v)) "null" else formatC(v, digits = 17, format = "g")
vec <- function(v) paste0("[", paste(vapply(v, num, ""), collapse = ", "), "]")
case <- function(c) paste0('{"lambda_scelto": ', num(c$lambda_scelto), ', "logloss_cv": ', vec(c$logloss_cv),
                           ', "coefficienti": ', vec(c$coefficienti), ', "probabilita": {',
                           paste(sprintf('"%s": %s', names(c$probabilita), vapply(c$probabilita, num, "")),
                                 collapse = ", "), "}}")
writeLines(paste0("{", paste(sprintf('"%s": %s', names(out), vapply(out, case, "")), collapse = ",\n "), "}"),
           out_path)
cat(out_path, "\n")
