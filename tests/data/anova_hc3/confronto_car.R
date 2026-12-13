# car::Anova(type = 3, white.adjust = "hc3") on the unbalanced example, with every digit.
# Run: Rscript tests/data/anova_hc3/confronto_car.R
# The (Intercept) row is car's; Trama's Wald sheet lists only the model terms.
file_arg <- grep("^--file=", commandArgs(), value=TRUE)
folder <- dirname(normalizePath(sub("^--file=", "", file_arg[1])))
d <- read.csv(file.path(folder, "sbilanciata.csv"))
m <- lm(Y ~ A*B, d, contrasts=list(A="contr.sum", B="contr.sum"))
a <- car::Anova(m, type=3, white.adjust="hc3")
for (term in rownames(a)) {
  if (term == "Residuals") next
  cat(sprintf("%s\t%d\t%d\t%.17g\t%.17g\n", term, a[term, "Df"], a["Residuals", "Df"], a[term, "F"], a[term, "Pr(>F)"]))
}
cat(sprintf("car %s, R %s\n", packageVersion("car"), getRversion()))
