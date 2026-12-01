suppressPackageStartupMessages(library(survival))
options(digits = 17)
if (!file.exists("dati.csv")) {
  set.seed(12047)
  n <- 84
  centro <- rep(c("Nord", "Sud"), each = n / 2)
  gruppo <- rep(c("A", "B", "C"), length.out = n)
  eta <- round(rnorm(n), 3)
  lp <- 0.30 * eta + c(A = 0, B = 0.2, C = -0.15)[gruppo]
  guasto <- pmax(1, round(rexp(n, rate = exp(lp) * ifelse(centro == "Nord", 0.22, 0.09))))
  censura <- sample(3:17, n, replace = TRUE)
  d <- data.frame(Riga = seq_len(n), Tempo = pmin(guasto, censura), Evento = as.integer(guasto <= censura),
                  X = eta, Gruppo = gruppo, Centro = centro)
  d$X[5] <- NA_real_
  d$Centro[68] <- NA_character_
  write.csv(d, "dati.csv", row.names = FALSE, na = "")
}
d <- read.csv("dati.csv", na.strings = "", stringsAsFactors = FALSE)
d$Gruppo <- factor(d$Gruppo, levels = c("A", "B", "C"))
d <- d[complete.cases(d[c("Tempo", "Evento", "X", "Gruppo", "Centro")]), ]
stopifnot(nrow(d) == 82, length(unique(d$Centro)) == 2)
coefficients <- fits <- baselines <- tests <- list()
for (tie in c("breslow", "efron")) {
  fit <- coxph(Surv(Tempo, Evento) ~ X + Gruppo + strata(Centro), data = d,
              ties = tie, x = TRUE, y = TRUE)
  est <- coef(fit)
  errors <- sqrt(diag(vcov(fit)))
  coefficients[[tie]] <- data.frame(ties = tie, term = names(est), beta = unname(est), se = unname(errors),
                                   hr = exp(unname(est)), p = 2 * pnorm(-abs(unname(est / errors))))
  fits[[tie]] <- data.frame(ties = tie, N = fit$n, events = fit$nevent, logLik = as.numeric(logLik(fit)),
                            nullLogLik = fit$loglik[1])
  model_risk <- exp(drop(fit$x %*% est))
  for (center in sort(unique(d$Centro))) {
    in_center <- d$Centro == center
    times <- sort(unique(d$Tempo[in_center & d$Evento == 1]))
    events <- vapply(times, function(t) sum(in_center & d$Tempo == t & d$Evento == 1), numeric(1L))
    risk <- vapply(times, function(t) sum(model_risk[in_center & d$Tempo >= t]), numeric(1L))
    hazard <- cumsum(events / risk)
    baselines[[paste(tie, center)]] <- data.frame(ties = tie, stratum = center, time = times,
        events = events, hazard = hazard, survival_at_reference = exp(-hazard),
        survival_at_X0_5_GruppoB = exp(-hazard * exp(0.5 * est[["X"]] + est[["GruppoB"]])))
  }
  for (transform in c("km", "rank", "identity")) {
    result <- cox.zph(fit, transform = transform, terms = TRUE, singledf = FALSE, global = TRUE)$table
    tests[[paste(tie, transform)]] <- data.frame(ties = tie, transform = transform, term = rownames(result),
        chisq = result[, "chisq"], df = result[, "df"], p = result[, "p"])
  }
}
write.csv(do.call(rbind, fits), "atteso-modelli.csv", row.names = FALSE)
write.csv(do.call(rbind, coefficients), "atteso-coefficienti.csv", row.names = FALSE)
write.csv(do.call(rbind, baselines), "atteso-sopravvivenza.csv", row.names = FALSE)
write.csv(do.call(rbind, tests), "atteso-rischi-proporzionali.csv", row.names = FALSE)
cat("R", as.character(getRversion()), "survival", as.character(packageVersion("survival")), nrow(d), "righe valide\n")
