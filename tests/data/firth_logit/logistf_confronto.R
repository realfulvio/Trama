# Confronto con logistf (firth=TRUE, pl=TRUE, flic=FALSE). Uscita TSV: caso, parametro, beta, se, ci_basso, ci_alto, p.
suppressMessages(library(logistf))
options(digits = 16)
cat("version\t", as.character(packageVersion("logistf")), "\n", sep = "")
ctrl <- logistf.control(maxit = 1000, gconv = 1e-12, xconv = 1e-12, lconv = 1e-14)
pctrl <- logistpl.control(maxit = 1000, xconv = 1e-12, lconv = 1e-14)
for (name in c("separazione", "quasi", "fattore")) {
  raw <- read.csv(paste0(name, ".csv"), check.names = FALSE, na.strings = "")
  data <- raw[complete.cases(raw), ]
  if ("Gruppo" %in% names(data)) {
    data$Gruppo <- factor(data$Gruppo, levels = c("Base", "Dose $"))
    model <- logistf(Y ~ X + Gruppo, data, firth = TRUE, pl = TRUE, flic = FALSE, control = ctrl, plcontrol = pctrl)
  } else {
    model <- logistf(Y ~ X, data, firth = TRUE, pl = TRUE, flic = FALSE, control = ctrl, plcontrol = pctrl)
  }
  se <- sqrt(diag(vcov(model)))
  for (j in seq_along(model$coefficients)) {
    cat(name, names(model$coefficients)[j], model$coefficients[j], se[j], model$ci.lower[j], model$ci.upper[j],
        model$prob[j], sep = "\t"); cat("\n")
  }
  cat(name, "loglik", model$loglik[1], model$loglik[2], NA, NA, NA, sep = "\t"); cat("\n")
}
