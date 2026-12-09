# R base. Avviare dalla cartella del pacchetto.
input <- read.csv('dati/fattoriale.csv', na.strings = c('', 'NA'))
columns <- c('R1', 'R2', 'R3')
dati <- input[complete.cases(input), ]
dati$Gruppo <- factor(dati$Gruppo)
dati$Regime <- factor(dati$Regime)
dati$Dose <- dati$Dose - mean(dati$Dose)
Y <- as.matrix(dati[columns])
methods <- c('Pillai', 'Wilks', 'Hotelling-Lawley', 'Roy')
Case <- character(); Term <- character(); Statistic <- character()
Df <- Value <- F <- NumDf <- DenDf <- P <- numeric()
add <- function(case, term, method, values) {
  Case <<- c(Case, case); Term <<- c(Term, term); Statistic <<- c(Statistic, method)
  Df <<- c(Df, values[1]); Value <<- c(Value, values[2]); F <<- c(F, values[3])
  NumDf <<- c(NumDf, values[4]); DenDf <<- c(DenDf, values[5]); P <<- c(P, values[6])
}
for (method in methods) {
  tab <- summary(manova(Y ~ Gruppo, data = dati), test = method)$stats
  add('un-fattore', 'Gruppo', method, unname(tab['Gruppo', ]))
}
terms <- terms(~ Gruppo * Regime + Dose)
D <- model.matrix(terms, dati, contrasts.arg = list(Gruppo = 'contr.sum', Regime = 'contr.sum'))
full <- lm(Y ~ D - 1)
term_names <- attr(terms, 'term.labels')
for (index in seq_along(term_names)) {
  Z <- D[, attr(D,'assign') != index, drop = FALSE]
  reduced <- lm(Y ~ Z - 1)
  for (method in methods) {
    tab <- anova(reduced, full, test = method)
    values <- as.numeric(tab[2, c('Df', method, 'approx F', 'num Df', 'den Df', 'Pr(>F)')])
    add('due-fattori-dose', term_names[index], method, values)
  }
}
options(digits=17)
write.csv(data.frame(Case,Term,Statistic,Df,Value,F,NumDf,DenDf,P), row.names = FALSE)
