# Extended vegan oracle of PERMANOVA: Rscript oracolo-esteso.R (after python oracolo_esteso.py), from this folder.
# Every case gets the permutation matrix of all its distinct non-identity assignments: p is then the exact p.
suppressPackageStartupMessages(library(vegan))
cases <- list(
  list("blocchi-euclidea-blocchi", "blocchi", "euclidean", FALSE, "permutazioni-non-identita.csv", "dati/"),
  list("blocchi-bray-blocchi", "blocchi", "bray", FALSE, "permutazioni-non-identita.csv", "dati/"),
  list("blocchi-euclidea-libero", "blocchi", "euclidean", FALSE, "blocchi-libero.csv", "permutazioni/"),
  list("tre-gruppi-euclidea-blocchi", "tre-gruppi", "euclidean", FALSE, "tre-gruppi-blocchi.csv", "permutazioni/"),
  list("tre-gruppi-standardizzata-libero", "tre-gruppi", "euclidean", TRUE, "tre-gruppi-libero.csv", "permutazioni/"),
  list("tre-gruppi-bray-blocchi", "tre-gruppi", "bray", FALSE, "tre-gruppi-blocchi.csv", "permutazioni/"))
out <- data.frame()
for (case in cases) {
  d <- read.csv(file.path("dati", paste0(case[[2]], ".csv")))
  y <- d[, setdiff(names(d), c("ID", "Gruppo", "Blocco"))]
  keep <- complete.cases(y)
  d <- d[keep, ]
  y <- as.matrix(y[keep, ])
  if (case[[4]]) y <- scale(y)
  p <- as.matrix(read.csv(file.path(case[[6]], case[[5]])))
  fit <- adonis2(vegdist(y, method = case[[3]]) ~ Gruppo, data = d, permutations = p)
  out <- rbind(out, data.frame(caso = case[[1]], assegnazioni = nrow(p) + 1, ss_gruppo = fit$SumOfSqs[1],
                               ss_residuo = fit$SumOfSqs[2], ss_totale = fit$SumOfSqs[3], R2 = fit$R2[1],
                               pseudo_F = fit$F[1], p = fit[["Pr(>F)"]][1]))
}
write.table(format(out, digits = 17), "riferimento-vegan.tsv", sep = "\t", quote = FALSE, row.names = FALSE)
cat(sprintf("vegan %s\n", packageVersion("vegan")))
