# Extra cases of the comparison of two linear models, evaluated by R on the common sample.
# Run from this folder: Rscript oracolo-esteso.R  (writes atteso-esteso-modelli.csv and atteso-esteso-confronti.csv)
options(digits = 16)
data <- read.csv("dati.csv", na.strings = c("", "NA"))
data$Gruppo <- factor(data$Gruppo)
data$A2 <- 2 * data$A
# A numeric column that is a categorical one in the second design: B rounded to a whole number.
data$Livello <- as.character(round(data$B))
rows <- function(fit, case, role) {
  ll <- logLik(fit); n <- nobs(fit); k <- attr(ll, "df")
  data.frame(case = case, role = role, n = n, rank = fit$rank, residual_df = df.residual(fit),
             SSE = deviance(fit), logLik = as.numeric(ll),
             AICc = if (n - k - 1 > 0) AIC(fit) + 2*k*(k+1)/(n-k-1) else NA, BIC = BIC(fit))
}
cases <- list(
  factor_nested      = list(c("Y","A","Gruppo"), "Y ~ A + Gruppo", "Y ~ A"),
  interaction_nested = list(c("Y","A","B"), "Y ~ A + B", "Y ~ A + B + A:B"),
  factor_interaction = list(c("Y","A","Gruppo"), "Y ~ A + Gruppo", "Y ~ A + Gruppo + A:Gruppo"),
  factor_not_nested  = list(c("Y","A","B","Gruppo"), "Y ~ A + B", "Y ~ A + Gruppo"),
  identical          = list(c("Y","A","B"), "Y ~ A + B", "Y ~ B + A"),
  aliased_second     = list(c("Y","A","A2"), "Y ~ A", "Y ~ A + A2"),
  intercept_only     = list(c("Y","A"), "Y ~ A", "Y ~ 1"),
  numeric_vs_factor  = list(c("Y","B","Livello"), "Y ~ B", "Y ~ Livello")
)
models <- list(); tests <- list()
for (name in names(cases)) {
  spec <- cases[[name]]
  d <- data[complete.cases(data[spec[[1]]]), ]
  first <- lm(as.formula(spec[[2]]), data = d)
  second <- lm(as.formula(spec[[3]]), data = d)
  models[[length(models) + 1L]] <- rows(first, name, "first")
  models[[length(models) + 1L]] <- rows(second, name, "second")
  big <- if (first$rank >= second$rank) first else second
  small <- if (first$rank >= second$rank) second else first
  nested <- first$rank != second$rank &&
    max(abs(resid(lm(fitted(small) ~ model.matrix(big) - 1)))) < 1e-8
  if (nested) {
    a <- anova(small, big)
    tests[[length(tests) + 1L]] <- data.frame(case = name, df1 = a$Df[2], df2 = df.residual(big),
                                              F = a$F[2], p = a$`Pr(>F)`[2])
  } else {
    tests[[length(tests) + 1L]] <- data.frame(case = name, df1 = NA, df2 = NA, F = NA, p = NA)
  }
}
write.csv(do.call(rbind, models), "atteso-esteso-modelli.csv", row.names = FALSE, na = "")
write.csv(do.call(rbind, tests), "atteso-esteso-confronti.csv", row.names = FALSE, na = "")
cat("cases:", length(cases), "R:", as.character(getRversion()), "\n")
