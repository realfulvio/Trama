# R base. Riferimento indipendente per SS e gdl. Eseguire da questa cartella.
for (name in c("annidato", "operatore-zero")) {
  x <- read.csv(sprintf("dati/%s.csv", name))
  x$Operatore <- factor(x$Operatore)
  x$Pezzo <- factor(x$Pezzo)
  tab <- anova(lm(Misura ~ Operatore/Pezzo, data=x))
  stopifnot(identical(as.integer(tab$Df), c(1L,4L,6L)))
  expect <- c(if (name == "annidato") 1200 else 0,128,12)
  stopifnot(max(abs(tab[["Sum Sq"]] - expect)) < 1e-9)
  f.op <- tab[["Mean Sq"]][1] / tab[["Mean Sq"]][2]
  f.part <- tab[["Mean Sq"]][2] / tab[["Mean Sq"]][3]
  print(data.frame(caso=name,sorgente=c("Operatore","Pezzo(Operatore)"),
                   F=c(f.op,f.part), p=c(pf(f.op,1,4,lower.tail=FALSE),pf(f.part,4,6,lower.tail=FALSE))))
}
cat("PASS: disegno annidato bilanciato\n")

