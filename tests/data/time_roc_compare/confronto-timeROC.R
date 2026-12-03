# Independent comparison of the point estimates with timeROC::timeROC(weighting = "marginal", cause = 1).
# coorte.csv has distinct times (no event and censoring at the same time) and the horizons lie strictly between
# observed times, so the strict case definition of timeROC (T < t) and the one of Trama (T <= t) coincide, and so do the
# censoring curves. AUC(A), AUC(B) and their difference B - A are written for each direction of B; timeROC::compare
# (IID inference, a different method from the percentile bootstrap of Trama) is run only to show that it accepts the
# same pair and to record its p-values. Writes r-timeROC-confronto.csv and ambiente-R.txt.
# Run from this folder: Rscript confronto-timeROC.R
library(survival)  # timeROC calls Surv() without importing it
library(timeROC)
x <- read.csv("coorte.csv")
times <- c(1.05, 2.55, 5.05, 8.05)
rows <- list()
for (direction in c("Higher", "Lower")) {
  a <- timeROC(T = x$Tempo, delta = x$Evento, marker = x$A, cause = 1, weighting = "marginal", times = times,
               iid = TRUE)
  marker_b <- if (direction == "Higher") x$B else -x$B
  b <- timeROC(T = x$Tempo, delta = x$Evento, marker = marker_b, cause = 1, weighting = "marginal", times = times,
               iid = TRUE)
  p <- compare(a, b)$p_values_AUC
  rows[[direction]] <- data.frame(direction_b = direction, time = times, auc_a = unname(a$AUC),
                                  auc_b = unname(b$AUC), difference = unname(b$AUC - a$AUC),
                                  iid_p_value = unname(p))
}
out <- do.call(rbind, rows)
for (column in names(out)) if (is.double(out[[column]])) out[[column]] <- sprintf("%.17g", out[[column]])
write.csv(out, "r-timeROC-confronto.csv", row.names = FALSE)
writeLines(c(R.version.string, paste("timeROC", as.character(packageVersion("timeROC"))),
             paste("survival", as.character(packageVersion("survival")))), "ambiente-R.txt")
cat("timeROC comparison written\n")
