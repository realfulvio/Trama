# Ratio reference of Krippendorff's alpha with irr::kripp.alpha (R), written to riferimento-R.json.
# Rscript oracolo.R   (needs the irr package; run from this folder). irr has no circular metric: the circular
# values are checked against the delivered oracolo.py and the Python krippendorff package with a custom distance.
library(irr)
ratio <- function(file, columns) {
  d <- read.csv(file, stringsAsFactors = FALSE, na.strings = "")
  m <- t(apply(as.matrix(d[, columns]), 2, as.numeric))
  kripp.alpha(m, "ratio")$value
}
cases <- c(
  "rapporto_circolare/dati.csv R1-R3" = ratio("dati.csv", c("R1", "R2", "R3")),
  "dati.csv V1-V4" = ratio("../dati.csv", c("V1", "V2", "V3", "V4")),
  "krippendorff-2011.csv A-D" = ratio("../krippendorff-2011.csv", c("A", "B", "C", "D")),
  "disaccordo.csv R1-R3" = ratio("../disaccordo.csv", c("R1", "R2", "R3"))
)
lines <- sprintf('  "%s": %.17g', names(cases), cases)
writeLines(c("{", paste(lines, collapse = ",\n"), "}"), "riferimento-R.json")
cat(sprintf("R %s, irr %s\n", getRversion(), packageVersion("irr")))
