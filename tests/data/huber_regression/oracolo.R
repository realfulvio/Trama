# Eseguire da questa cartella con Rscript oracolo.R. Nessuna installazione automatica.
suppressPackageStartupMessages(library(MASS))
d <- read.csv("misure.csv")
e <- read.csv("esterno.csv")
num <- function(x) ifelse(is.na(x),"",sprintf("%.17g",x))
for (nm in c("standard","stretto","senza_R08")) {
  k <- if(nm=="stretto") 1.1 else 1.345
  m <- d[complete.cases(d) & !(nm=="senza_R08" & d$id=="R08"),]
  mod <- rlm(y~x+z,data=m,method="M",init="ls",psi=psi.huber,k=k,scale.est="MAD",test.vec="resid",maxit=300,acc=1e-10)
  stopifnot(mod$converged)
  w <- psi.huber(resid(mod)/mod$s,k=k)
  pr <- cbind(1,e$x,e$z) %*% coef(mod)
  out <- data.frame(id=c("intercetta","x","z","scala",m$id,e$id),
                    valore=num(c(coef(mod),mod$s,fitted(mod),pr)),
                    residuo=num(c(rep(NA,4),resid(mod),rep(NA,nrow(e)))),
                    peso=num(c(rep(NA,4),w,rep(NA,nrow(e)))))
  write.csv(out,paste0(nm,"-R.csv"),row.names=FALSE,quote=FALSE)
  cat(nm,as.vector(coef(mod)),mod$s,"\n")
}
