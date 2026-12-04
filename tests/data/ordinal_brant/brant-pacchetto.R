# Supplementary check with brant::brant(by.var = TRUE) on MASS::polr (needs the brant and MASS packages).
#   cd tests/data/ordinal_brant && Rscript brant-pacchetto.R > riferimento-brant.json
suppressMessages({library(MASS); library(brant)})
number <- function(x) sprintf("%.17g", x)
read_data <- function(name) read.csv(file.path("dati", paste0(name, ".csv")), na.strings = "")
row <- function(t, name) sprintf('"%s":{"chi2":%s,"df":%s,"p":%s}', name, number(t[name, "X2"]),
                                  number(t[name, "df"]), number(t[name, "probability"]))
run <- function(name, labels, formula, rows) {
  d <- na.omit(read_data(name))
  d$Stage <- factor(d$Stage, levels = labels, ordered = TRUE)
  if ("Group" %in% names(d)) d$Group <- factor(d$Group, levels = c("A", "B", "C"))
  fit <- polr(formula, data = d, Hess = TRUE)
  t <- suppressWarnings(brant(fit, by.var = TRUE))
  sprintf('"%s":{%s}', name, paste(vapply(rows, function(r) row(t, r), ""), collapse = ","))
}
stages <- c("Low", "Medium", "High")
invisible(capture.output(out <- c(
  run("proporzionale", stages, Stage ~ Treatment, c("Omnibus", "Treatment")),
  run("non-proporzionale", stages, Stage ~ Treatment, c("Omnibus", "Treatment")),
  run("misto", c(stages, "Very high"), Stage ~ X + Group, c("Omnibus", "X", "Group")))))
cat("{", paste(out, collapse = ","), "}\n", sep = "")
