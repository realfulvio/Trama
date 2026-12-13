# Cumulative meta-analysis with metafor::cumul on dati/varianze-diverse.csv (order: year ascending, ties in sheet order).
#   Rscript tests/data/meta_cumulative/oracolo-metafor.R tests/data/meta_cumulative/dati/varianze-diverse.csv OUT.csv
# Models: FE (common effect), PM with the normal interval, PM with test = "adhoc" (modified Knapp-Hartung, max(1, q)).
# Ratios: the model runs on ln(ratio) with the SE of the logarithm; estimate and limits are exponentiated once.
# Every double is written with 17 significant digits.
suppressMessages(library(metafor))
args <- commandArgs(trailingOnly = TRUE)
data <- read.csv(args[1], colClasses = c("character", "character", "integer", "numeric", "numeric"))
out <- list()
for (name in unique(data$dataset)) {
  d <- data[data$dataset == name, ]
  d$riga <- seq_len(nrow(d))
  ratio <- name == "rapporti"
  yi <- if (ratio) log(d$y) else d$y
  vi <- d$se^2
  ord <- order(d$anno, d$riga)  # stable: equal years keep the sheet order
  for (model in c("FE", "PM", "PM-adhoc")) {
    fit <- if (model == "FE") rma(yi, vi, method = "FE") else
      rma(yi, vi, method = "PM", test = if (model == "PM-adhoc") "adhoc" else "z",
          control = list(tol = 1e-15, maxiter = 10000))
    cu <- cumul(fit, order = d$anno)  # metafor sorts by these values (stable for ties)
    back <- if (ratio) exp else identity
    out[[length(out) + 1]] <- data.frame(dataset = name, model = model, passo = seq_along(ord), riga = d$riga[ord],
      stima = back(cu$estimate), se = cu$se, inferiore = back(cu$ci.lb), superiore = back(cu$ci.ub), Q = cu$Q,
      I2 = cu$I2, tau2 = if (is.null(cu$tau2)) NA_real_ else cu$tau2)
  }
}
res <- do.call(rbind, out)
num <- sapply(res, is.double)
res[num] <- lapply(res[num], function(x) sprintf("%.17g", x))
write.csv(res, args[2], row.names = FALSE, quote = FALSE)
cat(sprintf("metafor %s, R %s\n", packageVersion("metafor"), getRversion()))
