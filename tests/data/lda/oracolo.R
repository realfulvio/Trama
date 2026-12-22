suppressPackageStartupMessages(library(MASS))
options(digits=17)
d <- read.csv("stima.csv",stringsAsFactors=FALSE,na.strings=c("", "NA"))
d <- d[complete.cases(d) & d$Escludi==0,]
v <- read.csv("nuovi.csv",stringsAsFactors=FALSE); v <- v[1:5,]
x <- as.matrix(d[,c("X","Y","Z")])
y <- factor(d$Classe,levels=unique(d$Classe))
e <- as.matrix(v[,c("AltX","AltY","AltZ")]); colnames(e) <- colnames(x)
for (rule in c("empiriche","uniformi")) {
  fit <- function(i) {
    pr <- if (rule=="empiriche") prop.table(table(y[i])) else rep(1/3,3)
    MASS::lda(x[i,,drop=FALSE],y[i],prior=as.numeric(pr),method="moment")
  }
  all <- fit(rep(TRUE,nrow(d)))
  cv <- matrix(0,nrow(d),3)
  for(k in unique(d$Fold)){
    test <- d$Fold==k
    cv[test,] <- predict(fit(!test),x[test,,drop=FALSE],method="plug-in")$posterior
  }
  z <- x-all$means[as.character(y),,drop=FALSE]
  report <- function(field,m) {
    for(j in seq_len(nrow(m))) {
      cat(rule,field,j,m[j,],sep="\t");cat("\n")
    }
  }
  report("prior",matrix(all$prior,nrow=1))
  report("medie",all$means)
  report("covarianza",crossprod(z)/(nrow(x)-3))
  report("stima",predict(all,x)$posterior)
  report("cv",cv)
  report("esterne",predict(all,e)$posterior)
}
