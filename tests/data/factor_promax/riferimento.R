# Reference values of R for the Promax tests: Rscript riferimento.R fattori-correlati.csv riferimento-r.json
# Fit as oracolo.R (factanal, rotation "none", nstart = 5), then stats::promax on the same initial loadings for
# every power 2-6, and the one-factor fit. Numbers are written with 17 significant digits (no package needed).
args <- commandArgs(trailingOnly = TRUE)
observations <- read.csv(args[[1]], check.names = FALSE)
X <- na.omit(observations[, -1])
num <- function(x) paste0("[", paste(sprintf("%.17g", as.vector(x)), collapse = ", "), "]")
mat <- function(x) paste0("[", paste(apply(as.matrix(x), 1, num), collapse = ", "), "]")
set.seed(144056)
model <- factanal(X, factors = 2, rotation = "none", control = list(nstart = 5))
initial <- unclass(model$loadings)
parts <- c(sprintf('"used": %d', nrow(X)), sprintf('"omitted": ["%s"]', paste(observations[[1]][!complete.cases(observations[, -1])], collapse = '", "')),
           sprintf('"initial": %s', mat(initial)), sprintf('"uniqueness": %s', num(model$uniquenesses)))
for (m in 2:6) {
  rotation <- promax(initial, m = m)
  pattern <- unclass(rotation$loadings)
  phi <- tcrossprod(solve(rotation$rotmat))
  structure <- pattern %*% phi
  reproduced <- pattern %*% phi %*% t(pattern) + diag(model$uniquenesses)
  parts <- c(parts, sprintf('"m%d": {"pattern": %s, "phi": %s, "structure": %s, "rotmat": %s, "reproduced": %s}', m,
                            mat(pattern), mat(phi), mat(structure), mat(rotation$rotmat), mat(reproduced)))
}
set.seed(144056)
one <- factanal(X, factors = 1, rotation = "none", control = list(nstart = 5))
parts <- c(parts, sprintf('"one": {"loadings": %s, "uniqueness": %s}', mat(unclass(one$loadings)), num(one$uniquenesses)))
writeLines(paste0("{", paste(parts, collapse = ",\n "), "}"), args[[2]])
