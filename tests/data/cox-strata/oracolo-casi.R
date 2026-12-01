# Casi aggiuntivi del Cox stratificato: R survival, stesso `dati.csv` del pacchetto. Esegui dalla cartella: Rscript oracolo-casi.R
suppressPackageStartupMessages(library(survival))
options(digits = 17)
d <- read.csv("dati.csv", na.strings = "", stringsAsFactors = FALSE)
d <- d[complete.cases(d[c("Tempo", "Evento", "X", "Gruppo", "Centro")]), ]
# A: uno strato "Est" con sole censure (nessun evento); B: tre strati numerici (1, 2, 3, per terzi del foglio) con pari tempo fra strati;
# C: filtro che toglie ogni riga del gruppo C (il fattore ha due livelli).
a <- rbind(d, data.frame(Riga = 901:906, Tempo = c(2, 3, 5, 7, 9, 11), Evento = 0, X = c(.1, -.2, .3, 0, .5, -.4),
                         Gruppo = c("A", "B", "C", "A", "B", "C"), Centro = "Est"))
b <- d; b$Centro <- as.character(ceiling(b$Riga / 28))
c_ <- d[d$Gruppo != "C", ]
write.csv(a, "dati-casi-a.csv", row.names = FALSE); write.csv(b, "dati-casi-b.csv", row.names = FALSE)
write.csv(c_, "dati-casi-c.csv", row.names = FALSE)
cases <- list(A = a, B = b, C = c_)
out <- list()
for (name in names(cases)) {
  x <- cases[[name]]; x$Gruppo <- factor(x$Gruppo)
  for (tie in c("breslow", "efron")) {
    fit <- coxph(Surv(Tempo, Evento) ~ X + Gruppo + strata(Centro), data = x, ties = tie)
    est <- coef(fit); se <- sqrt(diag(vcov(fit)))
    out[[paste(name, tie, "coef")]] <- data.frame(case = name, ties = tie, kind = "coef", term = names(est), v1 = est, v2 = se, v3 = NA)
    out[[paste(name, tie, "ll")]] <- data.frame(case = name, ties = tie, kind = "loglik", term = "", v1 = as.numeric(logLik(fit)), v2 = fit$n, v3 = fit$nevent)
    z <- cox.zph(fit, transform = "km", terms = TRUE, singledf = FALSE, global = TRUE)$table
    out[[paste(name, tie, "zph")]] <- data.frame(case = name, ties = tie, kind = "zph", term = rownames(z), v1 = z[, "chisq"], v2 = z[, "df"], v3 = z[, "p"])
    m <- residuals(fit, type = "martingale")
    out[[paste(name, tie, "mart")]] <- data.frame(case = name, ties = tie, kind = "martingale", term = as.character(seq_along(m)), v1 = unname(m), v2 = NA, v3 = NA)
    s <- residuals(fit, type = "schoenfeld")
    out[[paste(name, tie, "sch")]] <- data.frame(case = name, ties = tie, kind = "schoenfeld", term = paste(rep(rownames(s), ncol(s)), rep(colnames(s), each = nrow(s))), v1 = as.vector(s), v2 = NA, v3 = NA)
  }
}
write.csv(do.call(rbind, out), "atteso-casi.csv", row.names = FALSE)
