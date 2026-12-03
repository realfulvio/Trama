# Independent comparison with timeROC::timeROC(weighting = "marginal", cause = 1, ROC = TRUE).
# Horizons lie strictly between observed times: timeROC counts an event at T < t as a case (strict), while Trama and
# the packet follow T <= t; between observed times the two definitions coincide. timeROC (through pec::ipcw and
# prodlim with reverse = TRUE) also takes an event out of the risk set of a censoring at the same time, while the
# packet keeps both at risk (survival::survfit on Surv(T, 1 - delta)); indipendente-distinti.csv has no such ties. Writes r-timeROC-auc.csv,
# r-timeROC-roc.csv and ambiente-R.txt. Run from this folder: Rscript confronto-timeROC.R
library(survival)  # timeROC calls Surv() without importing it
library(timeROC)
cases <- list(
  dati = list(file = "dati.csv", times = c(1.5, 3.5, 4.5, 6.5)),
  indipendente = list(file = "indipendente.csv", times = c(1.25, 2.75, 4.25, 6.25, 9.75)),
  distinti = list(file = "indipendente-distinti.csv", times = c(1.1, 2.6, 4.1, 6.1, 9.6)))
auc_rows <- list()
roc_rows <- list()
for (name in names(cases)) {
  x <- read.csv(cases[[name]]$file)
  for (direction in c("Higher", "Lower")) {
    marker <- if (direction == "Higher") x$Punteggio else -x$Punteggio
    fit <- timeROC(T = x$Tempo, delta = x$Evento, marker = marker, cause = 1, weighting = "marginal",
                   times = cases[[name]]$times, ROC = TRUE, iid = FALSE)
    for (k in seq_along(cases[[name]]$times)) {
      auc_rows[[length(auc_rows) + 1]] <- data.frame(data = name, direction = direction,
                                                     time = cases[[name]]$times[k], auc = unname(fit$AUC[k]))
      roc_rows[[length(roc_rows) + 1]] <- data.frame(data = name, direction = direction,
                                                     time = cases[[name]]$times[k], fpr = fit$FP[, k],
                                                     tpr = fit$TP[, k])
    }
  }
}
full <- function(frame) {  # every digit: write.csv alone keeps 15 significant digits
  for (column in names(frame)) if (is.double(frame[[column]])) frame[[column]] <- sprintf("%.17g", frame[[column]])
  frame
}
write.csv(full(do.call(rbind, auc_rows)), "r-timeROC-auc.csv", row.names = FALSE)
write.csv(full(do.call(rbind, roc_rows)), "r-timeROC-roc.csv", row.names = FALSE)
writeLines(c(R.version.string, paste("timeROC", as.character(packageVersion("timeROC"))),
             paste("survival", as.character(packageVersion("survival")))), "ambiente-R.txt")
cat("timeROC comparison written\n")
