# Independent check of the within-subgroup SD with R: lm(Misura ~ factor(Lotto)) after the same cleaning as Trama
# (rows with a blank Misura or Lotto left out). Prints one JSON line with every digit.
# Usage: Rscript --vanilla controllo.R dati/lotti.csv
args <- commandArgs(trailingOnly = TRUE)
d <- read.csv(args[1], na.strings = c("", "NA"), stringsAsFactors = FALSE)
d <- d[!is.na(d$Misura) & !is.na(d$Lotto), ]
fit <- lm(Misura ~ factor(Lotto), data = d)
num <- function(x) sprintf("%.17g", x)
cat(sprintf('{"n": %d, "df": %d, "sigma": %s, "deviance": %s, "sd": %s}\n', nrow(d), as.integer(df.residual(fit)),
            num(sigma(fit)), num(deviance(fit)), num(sd(d$Misura))))
