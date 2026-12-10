# Distances and the conditional permutation of tests/data/pcoa/blocchi, plus the residual omnibus.
# Requires vegan. The conditional check does not call permutest: it recomputes the ANOVA of the observed
# distances on every index order of the three blocks (3!^3 = 216), the same enumeration as oracolo.py.
options(digits = 17)
args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[[1]] else "."
stopifnot(requireNamespace("vegan", quietly = TRUE))

data <- read.csv(file.path(root, "dati", "blocchi.csv"), stringsAsFactors = FALSE)
x <- as.matrix(data[c("X", "Y")])
groups <- factor(data$Gruppo)
blocks <- factor(data$Blocco, levels = unique(data$Blocco))
fit <- vegan::betadisper(dist(x), groups, type = "centroid", bias.adjust = FALSE)
distances <- as.numeric(fit$distances)
expected <- c(3.3333333333333335, 9, 7, 1.3333333333333333, 3, 6, 4.666666666666667, 12, 13)
stopifnot(isTRUE(all.equal(distances, expected, tolerance = 1e-8)))

anova_f <- function(values, labels) {
  model <- lm(values ~ labels)
  table <- anova(model)
  ss <- table$"Sum Sq"
  df <- table$Df
  if (ss[2] == 0) return(NA_real_)
  (ss[1] / df[1]) / (ss[2] / df[2])
}

arrangements <- function(index) {
  if (length(index) == 1L) return(list(index))
  out <- list()
  for (position in seq_along(index)) {
    for (rest in arrangements(index[-position])) out[[length(out) + 1L]] <- c(index[[position]], rest)
  }
  out
}

enumerate <- function(values, labels, block) {
  observed <- anova_f(values, labels)
  orders <- split(seq_along(values), block)
  grids <- lapply(orders, arrangements)
  total <- 0L
  extreme <- 0L
  walk <- function(slot, current) {
    if (slot > length(grids)) {
      total <<- total + 1L
      statistic <- anova_f(current, labels)
      if (statistic >= observed - sqrt(.Machine$double.eps)) extreme <<- extreme + 1L
      return()
    }
    for (order in grids[[slot]]) {
      current[orders[[slot]]] <- values[order]
      walk(slot + 1L, current)
    }
  }
  walk(1L, values)
  list(f = observed, extreme = extreme, total = total, p = extreme / total)
}

conditional <- enumerate(distances, groups, blocks)
cat("vegan::betadisper distances match the oracle within 1e-8\n")
cat(sprintf("conditional ANOVA F = %.16g, extreme = %d / %d, p = extreme/total = %.16g\n",
            conditional$f, conditional$extreme, conditional$total, conditional$p))
stopifnot(conditional$total == 216L, conditional$extreme == 18L)

# Residual omnibus, a different permutation distribution. vegan:::permutest.betadisper always
# reports (extreme + 1) / (B + 1), whether `permutations` is a count or a matrix (vegan 2.7-8:
# pval <- (sum(Fstats >= F0 - EPS) + 1) / (length(Fstats) + 1)). The matrix does not include the
# identity. Neither call shares the engine's PCG64 stream; set.seed only fixes the R draws.
set.seed(147)
drawn <- t(replicate(99, sample.int(nrow(x))))
matrix_p <- vegan::permutest(fit, permutations = drawn)$tab[1, "Pr(>F)"]
set.seed(147)
random_p <- vegan::permutest(fit, permutations = 99)$tab[1, "Pr(>F)"]
cat(sprintf("residual permutest, matrix of 99 permutations from set.seed(147), p = %s (vegan: (extreme + 1)/(B + 1); the matrix omits the identity)\n",
            format(matrix_p, digits = 17)))
cat(sprintf("residual permutest, permutations = 99 after set.seed(147), p = %s (vegan: (extreme + 1)/(B + 1))\n",
            format(random_p, digits = 17)))
cat("The matrix shuffles residuals. The enumeration above shuffles distances inside blocks.\n")
