options(digits = 16)
suppressPackageStartupMessages(library(survival))
data <- read.csv("dati.csv", stringsAsFactors = FALSE)
data$Gruppo <- factor(data$Gruppo, levels = c("A", "B", "C"))
cases <- list()
for (tie_method in c("breslow", "efron")) {
  model <- coxph(Surv(Tempo, Evento) ~ X + Gruppo, data = data,
                 ties = tie_method, x = TRUE, y = TRUE)
  stopifnot(all(is.finite(coef(model))))
  for (transform in c("km", "rank", "identity")) {
    result <- cox.zph(model, transform = transform, terms = TRUE,
                      singledf = FALSE, global = TRUE)$table
    stopifnot(all(is.finite(result)), toupper(rownames(result)[3]) == "GLOBAL",
              all(result[, "df"] == c(1, 2, 3)))
    cases[[length(cases) + 1L]] <- data.frame(
      ties = tie_method, transform = transform, term = rownames(result),
      chisq = result[, "chisq"], df = result[, "df"], p = result[, "p"])
  }
}
write.csv(do.call(rbind, cases), "atteso.csv", row.names = FALSE)
cat("Cox score oracle case count:", length(cases), "R:", as.character(getRversion()),
    "survival:", as.character(packageVersion("survival")), "\n")
