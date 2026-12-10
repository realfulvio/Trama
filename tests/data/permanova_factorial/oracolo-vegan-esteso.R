# R/vegan 2.6 o successivo. Confronto completo con adonis2: SS, pseudo-F e code sulle stesse 216 permutazioni
# entro blocco (identità compresa) passate come matrice. Eseguire da questa cartella: Rscript oracolo-vegan-esteso.R
suppressPackageStartupMessages(library(vegan))
d <- read.csv("dati/fattoriale.csv")
y <- dist(d[, c("Y1", "Y2")])
blocks <- split(seq_len(nrow(d)), d$Blocco)
order3 <- function(indices) {
  grid <- expand.grid(indices, indices, indices)
  as.matrix(grid[apply(grid, 1, function(row) length(unique(row)) == 3), ])
}
orders <- lapply(blocks, order3)
combinations <- expand.grid(rep(list(1:6), length(orders)))
perms <- t(apply(combinations, 1, function(index) {
  output <- seq_len(nrow(d))
  for (j in seq_along(blocks)) output[blocks[[j]]] <- orders[[j]][index[j], ]
  output
}))
stopifnot(nrow(perms) == 216L, nrow(unique(perms)) == 216L, any(apply(perms, 1, function(r) all(r == seq_len(nrow(d))))))
row <- function(tab, term) {
  i <- match(term, rownames(tab))
  # vegan: p = (estremi + 1) / (permutazioni + 1); con l'identità fra le 216 righe gli estremi la contano già
  extreme <- round(tab[i, "Pr(>F)"] * (nrow(perms) + 1) - 1)
  c(df_term = tab[i, "Df"], df_residual = tab["Residual", "Df"], ss_term = tab[i, "SumOfSqs"],
    ss_residual = tab["Residual", "SumOfSqs"], pseudo_f = tab[i, "F"], r2 = tab[i, "R2"], extreme = extreme)
}
out <- rbind(
  additivo_omnibus = row(adonis2(y ~ A + B, data = d, permutations = perms, by = NULL), "Model"),
  additivo_A = row(adonis2(y ~ A + B, data = d, permutations = perms, by = "margin"), "A"),
  additivo_B = row(adonis2(y ~ A + B, data = d, permutations = perms, by = "margin"), "B"),
  interazione_omnibus = row(adonis2(y ~ A * B, data = d, permutations = perms, by = NULL), "Model"),
  interazione_AB = row(adonis2(y ~ A * B, data = d, permutations = perms, by = "terms"), "A:B"))
cat("vegan", as.character(packageVersion("vegan")), "\n")
shown <- apply(out, c(1, 2), function(value) sprintf("%.17g", value))
write.table(shown, sep = "\t", quote = FALSE, col.names = NA)
# SS, pseudo-F e R2 coincidono in ogni confronto. Gli estremi coincidono per gli omnibus (modello ridotto = sola
# intercetta). Per A, B e A:B adonis2 permuta i residui del modello parziale con la propria strategia (modello
# "reduced" di anova.cca), che non e' quella di Freedman-Lane del pacchetto: le code possono differire.
