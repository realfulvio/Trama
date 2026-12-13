file_arg <- grep("^--file=", commandArgs(), value=TRUE)
folder <- dirname(normalizePath(sub("^--file=", "", file_arg[1])))
d <- read.csv(file.path(folder,"sbilanciata.csv"))
m <- lm(Y ~ A*B, d, contrasts=list(A="contr.sum", B="contr.sum"))
X <- model.matrix(m)
Q <- qr.Q(qr(X))
B <- solve(crossprod(X), t(X))
V <- tcrossprod(sweep(B, 2, residuals(m) / (1 - rowSums(Q*Q)), "*"))
for (i in seq_len(3)) {
  sel <- which(attr(X,"assign") == i)
  b <- coef(m)[sel]
  f <- as.numeric(crossprod(b, solve(V[sel,sel,drop=FALSE], b))) / length(sel)
  cat(attr(terms(m),"term.labels")[i], sprintf("%.16g %.16g",f,pf(f,length(sel),df.residual(m),lower.tail=FALSE)), "\n")
}
L <- X[1,] - X[nrow(X),]
se <- sqrt(as.numeric(L %*% V %*% L))
cat("Contrast SE", sprintf("%.16g",se), "\n")
if (requireNamespace("car",quietly=TRUE)) print(car::Anova(m,type=3,white.adjust="hc3"))
