# Run inside tests/data/fine_gray: Rscript --vanilla oracolo-indipendente.R
# Independent dataset: 300 subjects, three causes (numeric codes 1, 2, 3; censor 0), a three-level text factor,
# two numeric predictors, times rounded to 1 decimal (ties) and a second set with distinct times.
library(survival)
set.seed(20261202)
n <- 300
z1 <- round(rnorm(n), 3); z2 <- round(runif(n, 0, 5), 2)
sede <- sample(c("Nord", "Centro", "Sud"), n, replace = TRUE, prob = c(.4, .35, .25))
lp <- 0.5 * z1 - 0.2 * z2 + ifelse(sede == "Sud", .6, ifelse(sede == "Centro", -.3, 0))
t1 <- rexp(n, .08 * exp(lp)); t2 <- rexp(n, .05); t3 <- rexp(n, .03 * exp(-.4 * z1)); cc <- runif(n, 2, 25)
tt <- pmin(t1, t2, t3, cc)
st <- ifelse(tt == cc, 0, ifelse(tt == t1, 1, ifelse(tt == t2, 2, 3)))
d <- data.frame(id = 1:n, tempo = round(tt, 1), esito = st, z1 = z1, z2 = z2, sede = sede)
d$tempo[d$tempo == 0] <- 0.1
write.csv(d, "indipendente.csv", row.names = FALSE)
dd <- d; dd$tempo <- round(tt, 6) + (1:n) * 1e-7; write.csv(dd, "indipendente-distinti.csv", row.names = FALSE)
res <- list()
fitone <- function(data, cause, tag) {
  data$s <- factor(data$esito, levels = c(0, 1, 2, 3))
  data$sede <- relevel(factor(data$sede), ref = "Nord")
  ex <- finegray(Surv(tempo, s) ~ z1 + z2 + sede + id, data = data, etype = as.character(cause), id = id)
  fit <- coxph(Surv(fgstart, fgstop, fgstatus) ~ z1 + z2 + sede, data = ex, weights = fgwt, cluster = id,
               ties = "breslow", robust = TRUE)
  b <- coef(fit); se <- sqrt(diag(vcov(fit)))
  base <- basehaz(fit, centered = FALSE)
  out <- c(b, se, fit$loglik[2])
  names(out) <- c(paste0("beta_", names(b)), paste0("se_", names(b)), "loglik")
  for (t in c(1, 5, 10, 20)) {
    h <- tail(c(0, base$hazard[base$time <= t]), 1)
    out[paste0("H0_t", t)] <- h
    out[paste0("cif_P_t", t)] <- -expm1(-h * exp(sum(b * c(1, 2, 0, 1))))   # z1=1, z2=2, sede=Sud
  }
  data.frame(caso = tag, metrica = names(out), valore = unname(out))
}
rows <- rbind(fitone(d, 1, "pari-causa1"), fitone(d, 3, "pari-causa3"), fitone(dd, 2, "distinti-causa2"))
# No competing events: Fine-Gray equals Cox (Breslow, robust) on the event of interest.
nc <- d; nc$esito[nc$esito %in% c(2, 3)] <- 0
nc$s <- factor(nc$esito, levels = c(0, 1)); nc$sede <- relevel(factor(nc$sede), ref = "Nord")
cox <- coxph(Surv(tempo, esito == 1) ~ z1 + z2 + sede, data = nc, ties = "breslow", robust = TRUE, cluster = id)
out <- c(coef(cox), sqrt(diag(vcov(cox))), cox$loglik[2])
names(out) <- c(paste0("beta_", names(coef(cox))), paste0("se_", names(coef(cox))), "loglik")
rows <- rbind(rows, data.frame(caso = "senza-competitivi-cox", metrica = names(out), valore = unname(out)))
options(digits = 17)
write.csv(rows, "r-indipendente.csv", row.names = FALSE)
cat("R", as.character(getRversion()), "survival", as.character(packageVersion("survival")), "\n")
