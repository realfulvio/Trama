# Rscript oracolo.R, dalla radice del pacchetto. Richiede metafor.
suppressPackageStartupMessages(library(metafor))
cat("metafor", as.character(packageVersion("metafor")), "\n")
d <- data.frame(gruppo=factor(rep(c("Alpha","Beta","Gamma"), c(4,3,1))),
                y=c(-1, 0.3, 0.7, 2.1, 1, 2.4, 3.2, 1.9),
                v=c(.04,.18,.40,.26,.15,.09,.16,.25))
x <- model.matrix(~gruppo-1, d)
fit <- rma.uni(yi=d$y, vi=d$v, mods=x, intercept=FALSE, method="REML", test="z")
w <- 1/(d$v + fit$tau2)
mean_g <- as.vector(coef(fit))
W <- as.vector(tapply(w, d$gruppo, sum))
q <- sum(W*(mean_g-weighted.mean(mean_g,W))^2)
stopifnot(isTRUE(all.equal(unname(sqrt(diag(vcov(fit)))), 1/sqrt(W), tolerance=1e-10)))
write.csv(d, "oracolo-studi-varianze-diverse.csv", row.names=FALSE)
write.csv(data.frame(gruppo=levels(d$gruppo), n=as.vector(table(d$gruppo)),
                     stima=mean_g, tau2=fit$tau2, SE=1/sqrt(W), Q_M=q,
                     p=pchisq(q, df=length(W)-1, lower.tail=FALSE)),
          "oracolo-reml-condiviso.csv", row.names=FALSE)
separated <- do.call(rbind, lapply(split(d[d$gruppo != "Gamma",], d$gruppo, drop=TRUE), function(z) {
  m <- rma.uni(yi=y, vi=v, data=z, method="REML", test="z")
  data.frame(gruppo=as.character(z$gruppo[1]), stima=as.numeric(coef(m)), tau2=m$tau2, SE=m$se)
}))
write.csv(separated, "oracolo-reml-separato.csv", row.names=FALSE)
