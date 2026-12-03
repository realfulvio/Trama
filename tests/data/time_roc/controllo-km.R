# Confronto indipendente della curva della censura con survival::survfit.
library(survival)
x <- read.csv("dati.csv")
km <- survfit(Surv(Tempo, 1 - Evento) ~ 1, data=x)
G <- function(t, left=FALSE) {
  eligible <- if (left) km$time < t else km$time <= t
  tail(c(1, km$surv[eligible]), 1)
}
auc <- function(t, direction=1) {
  cases <- subset(x, Tempo <= t & Evento == 1)
  controls <- subset(x, Tempo > t)
  weights <- 1 / vapply(cases$Tempo, G, 0.0, left=TRUE)
  scores <- direction * outer(cases$Punteggio, controls$Punteggio, "-")
  sum(((scores > 0) + (scores == 0) / 2) * weights) / sum(weights) / nrow(controls)
}
stopifnot(isTRUE(all.equal(G(5), 35/48, tolerance=1e-12)),
          isTRUE(all.equal(auc(3.5), 149/180, tolerance=1e-12)),
          isTRUE(all.equal(auc(5), 0.7791411042944786, tolerance=1e-12)),
          isTRUE(all.equal(auc(5, -1), 0.22085889570552147, tolerance=1e-12)))
cat("PASS sulla stima Kaplan–Meier e sulla AUC delle coppie\n")
