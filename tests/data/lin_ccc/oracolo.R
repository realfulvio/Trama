# Independent reference for Lin's CCC: DescTools::CCC and epiR::epi.ccc on the six comparisons of dati.csv.
# Rscript oracolo.R > riferimento-R.json   (from this folder; needs DescTools, epiR and jsonlite)
suppressPackageStartupMessages({library(DescTools); library(epiR); library(jsonlite)})
data <- read.csv("dati.csv")
num <- function(value) if (length(value) == 0 || !is.finite(value)) NA else value
out <- list(R = R.version.string, DescTools = as.character(packageVersion("DescTools")),
            epiR = as.character(packageVersion("epiR")), comparisons = list())
for (column in c("Y", "affine", "opposta", "identica", "costante", "incompleta")) {
  keep <- !is.na(data$X) & !is.na(data[[column]])
  x <- data$X[keep]; y <- data[[column]][keep]
  d <- suppressWarnings(DescTools::CCC(x, y, ci = "z-transform", conf.level = 0.95))
  e <- suppressWarnings(epiR::epi.ccc(x, y, ci = "z-transform", conf.level = 0.95))
  out$comparisons[[column]] <- list(
    N = length(x),
    DescTools = list(CCC = num(d$rho.c$est), lower = num(d$rho.c$lwr.ci), upper = num(d$rho.c$upr.ci),
                     s.shift = num(d$s.shift), l.shift = num(d$l.shift), C.b = num(d$C.b)),
    epiR = list(CCC = num(e$rho.c$est), lower = num(e$rho.c$lower), upper = num(e$rho.c$upper),
                s.shift = num(e$s.shift), l.shift = num(e$l.shift), C.b = num(e$C.b)))
}
cat(toJSON(out, auto_unbox = TRUE, digits = I(17), na = "null", pretty = TRUE), "\n")
