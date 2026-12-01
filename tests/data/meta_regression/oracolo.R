options(digits = 17)
if (!file.exists("dati.csv")) {
  i <- seq_len(24)
  weeks <- rep(c(0, 3, 5, 9, 12, 16, 20, 25), 3)
  type <- rep(c("Ambulatorio", "Ospedale"), length.out = length(i))
  base <- 0.35 + 0.028 * weeks + 0.21 * (type == "Ospedale")
  noise <- 0.34 * sin(1.7 * i) + 0.19 * cos(0.23 * i)
  d <- data.frame(Studio = paste("Studio", i), Settimane = weeks, Modalita = type,
                  Effetto = base + noise, Rapporto = exp(base + noise), Se = 0.07 + ((i * 3) %% 7) * 0.03,
                  Effetto_quasi_lineare = base + 0.02 * noise)
  d$Effetto[3] <- NA_real_
  d$Rapporto[3] <- NA_real_
  d$Effetto_quasi_lineare[3] <- NA_real_
  d$Settimane[19] <- NA_real_
  d$Studio[8] <- d$Studio[7]
  write.csv(d, "dati.csv", row.names = FALSE, na = "")
}
raw <- read.csv("dati.csv", na.strings = "", stringsAsFactors = FALSE)
fit_weighted <- function(tau2, y, v, X) {
  w <- 1 / (v + tau2)
  fit <- lm.wfit(X, y, w)
  inverse <- chol2inv(chol(crossprod(X, w * X)))
  q <- sum(w * fit$residuals^2)
  criterion <- sum(log(v + tau2)) + as.numeric(determinant(crossprod(X, w * X), logarithm = TRUE)$modulus) + q
  list(coef = fit$coefficients, inv = inverse, qe = q, n2logREML = criterion)
}
answers <- models <- predictions <- list()
for (example in c("difference", "ratio", "boundary")) {
  d <- raw
  d$yi <- switch(example, difference = d$Effetto, ratio = log(d$Rapporto), boundary = d$Effetto_quasi_lineare)
  d <- d[complete.cases(d[c("yi", "Se", "Settimane", "Modalita")]), ]
  d$Modalita <- factor(d$Modalita, levels = c("Ambulatorio", "Ospedale"))
  X <- model.matrix(~ Settimane + Modalita, data = d)
  y <- d$yi
  vi <- d$Se^2
  opt <- optimize(function(t) fit_weighted(t, y, vi, X)$n2logREML,
                  interval = c(0, max(1, 100 * var(y))), tol = 1e-13)
  null <- fit_weighted(0, y, vi, X)
  tau2 <- if (null$n2logREML <= opt$objective) 0 else opt$minimum
  stopifnot((example == "boundary") == (tau2 == 0))
  model <- fit_weighted(tau2, y, vi, X)
  residual_df <- nrow(X) - ncol(X)
  models[[example]] <- data.frame(case = example, N = nrow(X), rank = ncol(X), residual_df = residual_df,
                                  tau2 = tau2, weighted_residual_ss = model$qe, QE_at_zero = null$qe)
  for (inference in c("Wald", "Modified Knapp-Hartung")) {
    kh <- inference != "Wald"
    scale <- if (kh) max(1, model$qe / residual_df) else 1
    se <- sqrt(diag(scale * model$inv))
    critical <- if (kh) qt(0.975, residual_df) else qnorm(0.975)
    statistic <- model$coef / se
    p <- 2 * if (kh) pt(-abs(statistic), residual_df) else pnorm(-abs(statistic))
    answers[[paste(example, inference)]] <- data.frame(case = example, method = inference, term = colnames(X),
          beta = model$coef, se = se, low = model$coef - critical * se, high = model$coef + critical * se, p = p)
    grid <- data.frame(Settimane = rep(c(0, 12, 24), 2), Modalita = factor(rep(levels(d$Modalita), each = 3),
                                                                        levels = levels(d$Modalita)))
    design <- model.matrix(~ Settimane + Modalita, data = grid)
    mean <- drop(design %*% model$coef)
    half <- critical * sqrt(rowSums((design %*% (scale * model$inv)) * design))
    back <- if (example == "ratio") exp else identity
    predictions[[paste(example, inference)]] <- data.frame(case = example, method = inference, grid,
                                   mean = back(mean), low = back(mean - half), high = back(mean + half))
  }
  if (requireNamespace("metafor", quietly = TRUE)) {
    wanted <- metafor::rma.uni(yi = y, vi = vi, mods = X[, -1, drop = FALSE], method = "REML", test = "z")
    stopifnot(max(abs(coef(wanted) - model$coef)) < 1e-5, abs(wanted$tau2 - tau2) < 1e-5)
  }
}
write.csv(do.call(rbind, models), "atteso-modelli.csv", row.names = FALSE)
write.csv(do.call(rbind, answers), "atteso-coefficienti.csv", row.names = FALSE)
write.csv(do.call(rbind, predictions), "atteso-profili.csv", row.names = FALSE)
cat("Oracolo REML eseguito con R", as.character(getRversion()), "\n")
