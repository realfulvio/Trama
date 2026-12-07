# Rscript oracolo.R, dalla radice del pacchetto. Richiede survival.
suppressPackageStartupMessages(library(survival))
cat("survival", as.character(packageVersion("survival")), "\n")
set.seed(134)
cohort <- function(n, prefix) {
  x <- rnorm(n); z <- rbinom(n, 1, .4)
  event <- rexp(n, exp(.4*x-.2*z)/4)
  cens <- runif(n, .8, 12)
  data.frame(id=paste0(prefix, seq_len(n)), time=pmin(event,cens),
             event=as.integer(event<cens), x=x, z=z)
}
training <- cohort(120, "T")
test <- cohort(54, "V")
fit <- coxph(Surv(time,event) ~ x+z, data=training, ties="efron", x=TRUE, y=TRUE)
baseline <- basehaz(fit, centered=FALSE)
risk <- predict(fit, newdata=test, reference="zero")
times <- c(1,2,4)
ht <- c(0,baseline$hazard)[findInterval(times, baseline$time)+1L]
surv <- exp(-outer(exp(risk),ht))
cg <- survfit(Surv(time, 1-event) ~ 1, data=training)
G <- function(t, left=FALSE) c(1,cg$surv)[findInterval(t,cg$time,left.open=left)+1L]
brier <- vapply(seq_along(times), function(j) {
  t <- times[j]
  event <- test$event==1 & test$time<=t
  later <- test$time>t
  stopifnot(all(G(test$time[event], left=TRUE)>0), G(t)>0)
  (sum(surv[event,j]^2/G(test$time[event], left=TRUE)) +
   sum((1-surv[later,j])^2/G(t)))/nrow(test)
}, numeric(1))
harrell <- concordance(Surv(time,event)~risk, data=transform(test,risk=risk), reverse=TRUE)$concordance
numer <- denom <- 0
for (i in seq_len(nrow(test))) {
  if (!test$event[i] || test$time[i]>4) next
  comparable <- test$time > test$time[i]
  weight <- 1/G(test$time[i],left=TRUE)^2
  numer <- numer + weight*sum(risk[i]>risk[comparable])
  denom <- denom + weight*sum(comparable)
}
write.csv(training,"oracolo-formazione.csv",row.names=FALSE)
write.csv(test,"oracolo-validazione.csv",row.names=FALSE)
write.csv(data.frame(id=test$id,risk=risk,S_1=surv[,1],S_2=surv[,2],S_4=surv[,3]),
          "oracolo-previsioni.csv",row.names=FALSE)
write.csv(data.frame(tempo=times,Brier=brier,C_Harrell=harrell,C_Uno_tau4=numer/denom),
          "oracolo-metriche.csv",row.names=FALSE)
