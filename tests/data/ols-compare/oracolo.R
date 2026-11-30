options(digits = 16)
data <- read.csv("dati.csv", na.strings = c("", "NA"))
model_rows <- function(fit, comparison, role) {
  ll <- logLik(fit)
  n <- nobs(fit)
  k <- attr(ll, "df")
  stopifnot(k == fit$rank + 1, n > k + 1)
  data.frame(comparison = comparison, role = role, n = n, rank = fit$rank,
             residual_df = df.residual(fit), SSE = deviance(fit),
             logLik = as.numeric(ll), AICc = AIC(fit) + 2*k*(k+1)/(n-k-1),
             BIC = BIC(fit))
}
nested_data <- data[complete.cases(data[c("Y","A","B")]), ]
full <- lm(Y ~ A + B, data = nested_data)
reduced <- lm(Y ~ A, data = nested_data)
nonnested_data <- data[complete.cases(data[c("Y","A","B","C")]), ]
first <- lm(Y ~ A + B, data = nonnested_data)
second <- lm(Y ~ A + C, data = nonnested_data)
reports <- rbind(model_rows(full, "nested", "first"),
                 model_rows(reduced, "nested", "second"),
                 model_rows(first, "nonnested", "first"),
                 model_rows(second, "nonnested", "second"))
test <- anova(reduced, full)
stopifnot(reports$n[1] == (nrow(data) - 1), reports$n[3] == (nrow(data) - 2),
          is.finite(test$F[2]))
write.csv(reports, "atteso-modelli.csv", row.names = FALSE)
write.csv(data.frame(comparison = c("nested", "nonnested"),
                     df1 = c(test$Df[2], NA),
                     df2 = c(df.residual(full), NA),
                     F = c(test$F[2], NA),
                     p = c(test$`Pr(>F)`[2], NA)),
          "atteso-confronti.csv", row.names = FALSE, na = "")
cat("OLS oracle models:", nrow(reports), "R:", as.character(getRversion()), "\n")
