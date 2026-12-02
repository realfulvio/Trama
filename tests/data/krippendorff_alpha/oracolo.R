# Reference values of Krippendorff's alpha with irr::kripp.alpha (R), written to riferimento-R.json.
# Rscript oracolo.R   (needs the irr package; run from this folder)
library(irr)
one <- function(file, columns, coding = NULL) {
  d <- read.csv(file, stringsAsFactors = FALSE, na.strings = "")
  m <- as.matrix(d[, columns])
  if (!is.null(coding)) m <- matrix(coding[m], nrow = nrow(m))
  m <- t(apply(m, 2, as.numeric))
  out <- c()
  for (k in c("nominal", "ordinal", "interval")) out[k] <- kripp.alpha(m, k)$value
  out
}
cases <- list(
  "dati.csv" = one("dati.csv", c("V1", "V2", "V3", "V4")),
  "krippendorff-2011.csv" = one("krippendorff-2011.csv", c("A", "B", "C", "D")),
  "disaccordo.csv" = one("disaccordo.csv", c("R1", "R2", "R3")),
  "ordinale-testo.csv" = one("ordinale-testo.csv", c("R1", "R2", "R3"), c(basso = 1, medio = 2, alto = 3))
)
lines <- sapply(names(cases), function(name) {
  v <- cases[[name]]
  sprintf('  "%s": {"nominal": %.17g, "ordinal": %.17g, "interval": %.17g}', name, v[["nominal"]], v[["ordinal"]], v[["interval"]])
})
writeLines(c("{", paste(lines, collapse = ",\n"), "}"), "riferimento-R.json")
cat(sprintf("R %s, irr %s\n", getRversion(), packageVersion("irr")))
