# Eigenvalues and type 7 quantiles of R on the null matrices exported by Trama (nulle/nulla-*.csv):
# Rscript nulle.R nulle nulle-r.json. The same matrices go through Trama in tests/test_factor_promax.py.
args <- commandArgs(trailingOnly = TRUE)
files <- sort(list.files(args[[1]], pattern = "^nulla-[0-9]+\\.csv$", full.names = TRUE))
num <- function(x) paste0("[", paste(sprintf("%.17g", as.vector(x)), collapse = ", "), "]")
values <- t(sapply(files, function(path) eigen(cor(as.matrix(read.csv(path, header = FALSE))), symmetric = TRUE,
                                                only.values = TRUE)$values))
parts <- c(sprintf('"files": ["%s"]', paste(basename(files), collapse = '", "')),
           sprintf('"eigenvalues": [%s]', paste(apply(values, 1, num), collapse = ", ")))
for (q in c(90, 95, 99)) parts <- c(parts, sprintf('"q%d": %s', q, num(apply(values, 2, quantile, probs = q / 100, type = 7))))
writeLines(paste0("{", paste(parts, collapse = ",\n "), "}"), args[[2]])
