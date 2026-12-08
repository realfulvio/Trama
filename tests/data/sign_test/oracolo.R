single <- read.csv("dati/segni.csv")$Valore
pairs <- read.csv("dati/coppie.csv")
small <- read.csv("dati/piccoli.csv")
difference <- pairs$Dopo - pairs$Prima
cases <- list(
  un_campione = list(z = single, threshold = 0),
  appaiato = list(z = difference, threshold = 0),
  appaiato_soglia_2 = list(z = difference, threshold = 2),
  appaiato_inverso = list(z = -difference, threshold = 0),
  tutti_pari = list(z = small$Pari, threshold = 0),
  campione_piccolo = list(z = small$Piccolo, threshold = 0)
)
cat("caso,n,positivi,negativi,pari,scartate,mediana,p_bilaterale,p_maggiore,p_minore,rango_limite,ic_inferiore,ic_superiore,copertura_binomiale\n")
for (name in names(cases)) {
  z <- sort(cases[[name]]$z[is.finite(cases[[name]]$z)])
  n <- length(z)
  pos <- sum(z > cases[[name]]$threshold)
  neg <- sum(z < cases[[name]]$threshold)
  p <- if (pos + neg == 0) rep(NA_real_, 3) else sapply(
    c("two.sided", "greater", "less"), function(alt)
      binom.test(pos, pos + neg, p = .5, alternative = alt)$p.value
  )
  ranks <- seq.int(0, floor(n / 2))
  k <- max(ranks[2 * pbinom(ranks - 1, n, .5) <= .05])
  limits <- if (k == 0) c(NA_real_, NA_real_) else z[c(k, n-k+1)]
  values <- c(n, pos, neg, n-pos-neg, length(cases[[name]]$z)-n, median(z),
              p, k, limits, 1-2*pbinom(k-1, n, .5))
  cat(name, paste(sprintf("%.17g", values), collapse=","), sep=",")
  cat("\n")
}
