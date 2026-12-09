# R base. Avviare dalla cartella tests/data/manova: Rscript --vanilla oracolo_casi.R
# Casi aggiuntivi rispetto a oracolo.R (stesso file dati, stessa regola: righe complete, M015 omessa):
#   senza-covariate   R1,R2,R3 ~ Gruppo * Regime
#   additivo          R1,R2,R3 ~ Gruppo + Regime + Dose
#   ordine-invertito  R3,R2,R1 ~ Gruppo * Regime + Dose
#   unita-riscalate   R1 * 1e6, R2 * 1e-6, R3 ~ Gruppo * Regime + Dose * 1000
#   un-fattore-dose   R1,R2,R3 ~ Gruppo + Dose
# Scrive atteso_casi.csv (test) e atteso_matrici.csv (E e H del caso fattoriale con Dose, scala SSCP).
input <- read.csv('dati/fattoriale.csv', na.strings = c('', 'NA'))
dati <- input[complete.cases(input), ]
dati$Gruppo <- factor(dati$Gruppo)
dati$Regime <- factor(dati$Regime)
methods <- c('Pillai', 'Wilks', 'Hotelling-Lawley', 'Roy')
out <- NULL
partial <- function(case, Y, formula, data) {
  terms <- terms(formula)
  D <- model.matrix(terms, data, contrasts.arg = list(Gruppo = 'contr.sum', Regime = 'contr.sum'))
  full <- lm(Y ~ D - 1)
  labels <- attr(terms, 'term.labels')
  rows <- NULL
  for (index in seq_along(labels)) {
    Z <- D[, attr(D, 'assign') != index, drop = FALSE]
    reduced <- lm(Y ~ Z - 1)
    for (method in methods) {
      tab <- anova(reduced, full, test = method)
      values <- as.numeric(tab[2, c('Df', method, 'approx F', 'num Df', 'den Df', 'Pr(>F)')])
      rows <- rbind(rows, data.frame(Case = case, Term = labels[index], Statistic = method, Df = -values[1],
                                     Value = values[2], F = values[3], NumDf = values[4], DenDf = values[5],
                                     P = values[6]))
    }
  }
  list(rows = rows, D = D, full = full, labels = labels)
}
centred <- dati
centred$Dose <- centred$Dose - mean(centred$Dose)
Y <- as.matrix(dati[c('R1', 'R2', 'R3')])
out <- rbind(out, partial('senza-covariate', Y, ~ Gruppo * Regime, centred)$rows)
out <- rbind(out, partial('additivo', Y, ~ Gruppo + Regime + Dose, centred)$rows)
out <- rbind(out, partial('ordine-invertito', as.matrix(dati[c('R3', 'R2', 'R1')]), ~ Gruppo * Regime + Dose,
                          centred)$rows)
scaled <- centred
scaled$Dose <- scaled$Dose * 1000
Ys <- cbind(R1 = dati$R1 * 1e6, R2 = dati$R2 * 1e-6, R3 = dati$R3)
out <- rbind(out, partial('unita-riscalate', Ys, ~ Gruppo * Regime + Dose, scaled)$rows)
out <- rbind(out, partial('un-fattore-dose', Y, ~ Gruppo + Dose, centred)$rows)
options(digits = 17)
write.csv(out, 'atteso_casi.csv', row.names = FALSE)

model <- partial('matrici', Y, ~ Gruppo * Regime + Dose, centred)
E <- crossprod(residuals(model$full))
mat <- data.frame(Matrix = 'E (residual)', Response = colnames(Y), E, check.names = FALSE)
for (index in seq_along(model$labels)) {
  Z <- model$D[, attr(model$D, 'assign') != index, drop = FALSE]
  H <- crossprod(residuals(lm(Y ~ Z - 1))) - E
  mat <- rbind(mat, data.frame(Matrix = paste0('H: ', model$labels[index]), Response = colnames(Y), H,
                               check.names = FALSE))
}
write.csv(mat, 'atteso_matrici.csv', row.names = FALSE)
