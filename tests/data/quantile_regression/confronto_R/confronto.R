# Second oracle: quantreg::rq (Barrodale-Roberts) on two synthetic sets with a categorical predictor.
# Run from this folder: Rscript confronto.R > rq_br.tsv   (R 4.3.3, quantreg 5.97 when the file was written).
# Columns: set, tau, Intercept, x1, x2, g[b], g[c], loss. d0: 60 rows; d3: 300 rows with rounded y (ties).
# rq warns "Solution may be nonunique" for d0 at tau 0.5 (60 * 0.5 is an integer): only the loss is compared there.
library(quantreg); options(digits = 17)
for (k in c(0, 3)) {
    d <- read.csv(sprintf("d%d.csv", k)); d$g <- factor(d$g, levels = c("a", "b", "c"))
    for (tau in c(.1, .25, .5, .75, .9)) {
        f <- rq(y ~ x1 + x2 + g, data = d, tau = tau, method = "br"); r <- residuals(f)
        cat(k, tau, sprintf("%.17g", c(coef(f), sum(ifelse(r >= 0, tau * r, (tau - 1) * r)))), sep = "\t"); cat("\n")
    }
}
