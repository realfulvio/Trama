# Axes, scores and posteriors of MASS::lda, beyond the delivered oracle:
#   Rscript --vanilla oracolo-assi.R > assi-R.tsv
suppressPackageStartupMessages(library(MASS))
options(digits=17)
rows <- function(...) {
  m <- list(...); key <- unlist(m[-length(m)]); m <- m[[length(m)]]
  for (i in seq_len(nrow(m))) { cat(key,i,m[i,],sep="\t"); cat("\n") }
}
study <- function(name,x,y,e=NULL,fold=NULL) {
  for (rule in c("Empirical","Uniform")) {
    g <- nlevels(y)
    fit <- function(i) lda(x[i,,drop=FALSE],y[i],method="moment",
      prior=if (rule=="Empirical") as.numeric(prop.table(table(y[i]))) else rep(1/g,g))
    all <- fit(rep(TRUE,nrow(x))); own <- predict(all,x,method="plug-in")
    rows(name,rule,"scaling",all$scaling)
    rows(name,rule,"share",matrix(all$svd^2/sum(all$svd^2),1))
    rows(name,rule,"training",own$x)
    rows(name,rule,"posterior",own$posterior)
    if (!is.null(e)) rows(name,rule,"new",predict(all,e,method="plug-in")$x)
    if (!is.null(fold)) {
      cv <- matrix(0,nrow(x),g)
      for (k in unique(fold)) cv[fold==k,] <- predict(fit(fold!=k),x[fold==k,,drop=FALSE],method="plug-in")$posterior
      rows(name,rule,"folds",cv)
    }
  }
}
d <- read.csv("stima.csv",stringsAsFactors=FALSE,na.strings=c("","NA"))
d <- d[complete.cases(d) & d$Escludi==0,]
v <- read.csv("nuovi.csv")[1:5,]
e <- as.matrix(v[,c("AltX","AltY","AltZ")]); colnames(e) <- c("X","Y","Z")
study("stima",as.matrix(d[,c("X","Y","Z")]),factor(d$Classe,levels=unique(d$Classe)),e)
two <- d$Classe!="Alfa"
study("due",as.matrix(d[two,c("X","Y","Z")]),factor(d$Classe[two],levels=unique(d$Classe[two])),e)
s <- read.csv("sintetico.csv",stringsAsFactors=FALSE)
# The within-class spread of C is about 0.01: the default tolerance of MASS is on absolute variances.
study("sintetico",as.matrix(s[,c("A","B","C","D")]),factor(s$Gruppo,levels=unique(s$Gruppo)),fold=s$Parte)
