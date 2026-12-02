# Run inside the extracted packet. R survival is required only to regenerate the reference.
library(survival)
d <- read.csv("dati.csv")
d$stato <- factor(d$stato, levels=c("censura","ricaduta","altra"))
d$trattato <- as.integer(d$gruppo=="B")
results <- list()
for (event in c("ricaduta","altra")) {
  ex <- finegray(Surv(tempo,stato) ~ x + trattato + id, data=d, etype=event, id=id)
  fit <- coxph(Surv(fgstart,fgstop,fgstatus)~x+trattato, data=ex,weights=fgwt,
               cluster=id, ties="breslow", robust=TRUE)
  b <- coef(fit); se <- sqrt(diag(vcov(fit)))
  base <- basehaz(fit,centered=FALSE)
  out <- c(beta_x=b[[1]],beta_B=b[[2]],se_x=se[[1]],se_B=se[[2]],shr_x=exp(b[[1]]),shr_B=exp(b[[2]]))
  for (t in c(3,8,14)) {
    h <- tail(c(0,base$hazard[base$time<=t]),1)
    out[paste0("cif_A0_t",t)] <- -expm1(-h)
    out[paste0("cif_B1_t",t)] <- -expm1(-h*exp(sum(b)))
  }
  results[[event]] <- out
}
options(digits=17)
tab <- data.frame(metrica=names(results[[1]]),do.call(cbind,results),check.names=FALSE)
write.csv(tab,"r-risultati.csv",row.names=FALSE)
cat("R",as.character(getRversion()),"survival",as.character(packageVersion("survival")),"\n")
