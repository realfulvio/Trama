# Riferimento indipendente: pacchetto R energy (dcov, dcor, dcovU, bcdcor).
# Uso (dalla cartella tests/data/distance_correlation):  Rscript oracolo-energy.R > riferimento-energy.tsv
suppressMessages(library(energy))
casi <- list(
  list("non-lineare", "non-lineare", FALSE), list("multivariata-originale", "multivariata", FALSE),
  list("multivariata-standardizzata", "multivariata", TRUE), list("negativa", "negativa", FALSE),
  list("costante", "costante", FALSE), list("casuale-originale", "casuale", FALSE),
  list("casuale-standardizzata", "casuale", TRUE))
cat("caso\tn\tdcov2\tdvar_x2\tdvar_y2\tdcor\tdcovU\tbcdcor\n")
for (caso in casi) {
  d <- read.csv(file.path("dati", paste0(caso[[2]], ".csv")))
  d <- d[complete.cases(d), ]
  x <- as.matrix(d[, startsWith(names(d), "X"), drop = FALSE])
  y <- as.matrix(d[, startsWith(names(d), "Y"), drop = FALSE])
  if (caso[[3]]) { x <- scale(x); y <- scale(y) }
  s <- list(dCov = dcov(x, y), dVarX = dcov(x, x), dVarY = dcov(y, y), dCor = dcor(x, y))
  u <- if (nrow(x) >= 4) dcovU(x, y) else NA
  b <- if (nrow(x) >= 4) suppressWarnings(bcdcor(x, y)) else NA
  cat(sprintf("%s\t%d\t%.17g\t%.17g\t%.17g\t%.17g\t%.17g\t%.17g\n", caso[[1]], nrow(x), s[["dCov"]]^2,
              s[["dVarX"]]^2, s[["dVarY"]]^2, s[["dCor"]], u, b))
}
