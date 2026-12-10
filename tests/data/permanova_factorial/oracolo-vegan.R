# R/vegan. Verifica le quantità osservate. Eseguire da questa cartella.
library(vegan)
d <- read.csv("dati/fattoriale.csv")
y <- dist(d[, c("Y1", "Y2")])
cat("Modello additivo, omnibus\n")
print(adonis2(y ~ A + B, data=d, permutations=0))
cat("Modello additivo, contributi marginali\n")
set.seed(91)
print(adonis2(y ~ A + B, data=d, permutations=99, by="margin"))
cat("Modello con interazione, contributi osservati\n")
print(adonis2(y ~ A * B, data=d, permutations=99, by="terms"))
# Le code ottenute qui usano il metodo di vegan e non sono l'oracolo
# per la permutazione dei residui per termine definita nel pacchetto.

