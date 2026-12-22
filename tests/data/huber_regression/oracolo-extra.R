# Further cases for tests/test_huber_regression.py: Rscript oracolo-extra.R (from this folder, needs MASS).
# stackloss (R datasets, 21 rows, 3 predictors) and a synthetic sheet with two gross errors, several k.
suppressPackageStartupMessages(library(MASS))
write.csv(data.frame(Y=stackloss$stack.loss, stackloss[,1:3]), "stackloss.csv", row.names=FALSE, quote=FALSE)
n <- 60
i <- 1:n
d <- data.frame(a=round(sin(i)*10,3), b=round(cos(2*i)*0.05,5), c=1000+7*i, e=round(sin(i*i)*3,3))
d$Y <- round(4 + 0.5*d$a - 20*d$b + 0.01*d$c + 0*d$e + sin(i*3.7)*1.5, 4)
d$Y[c(7,31)] <- d$Y[c(7,31)] + c(80,-45)
write.csv(d[,c("Y","a","b","c","e")], "sintetico.csv", row.names=FALSE, quote=FALSE)
rows <- NULL
for (nm in c("stackloss","sintetico")) {
  m <- read.csv(paste0(nm,".csv"))
  for (k in c(0.7,1.345,2.5)) {
    f <- rlm(Y~.,data=m,method="M",init="ls",psi=psi.huber,k=k,scale.est="MAD",test.vec="resid",maxit=300,acc=1e-10)
    stopifnot(f$converged)
    rows <- c(rows, paste(c(nm, k, length(f$conv), sprintf("%.17g", c(f$s, coef(f)))), collapse=";"))
  }
}
writeLines(c("sheet;k;iterations;scale;intercept;coefficients", rows), "extra-R.csv")
