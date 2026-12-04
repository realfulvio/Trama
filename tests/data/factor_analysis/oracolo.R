options(digits = 17)
number <- function(x) if (is.na(x)) "null" else sprintf("%.17g", x)
obj <- function(x) paste0("{", paste(x, collapse = ","), "}")
arr <- function(x) paste0("[", paste(x, collapse = ","), "]")
quoted <- function(x) encodeString(x, quote = '"')
pair <- function(name, value) paste0(quoted(name), ":", value)
vec <- function(x) arr(vapply(x, number, ""))
mat <- function(x) arr(vapply(seq_len(nrow(x)), function(i) vec(x[i, ]), ""))
emit <- function(results) cat(obj(results), "\n", sep = "")

read_data <- function(name) read.csv(file.path(paste0(name, ".csv")), na.strings = "")
run <- function(name, factors, rotation) {
  raw <- read_data(name)
  keep <- complete.cases(raw)
  x <- as.matrix(raw[keep, -1])
  n <- nrow(x)
  p <- ncol(x)
  set.seed(1607)
  fit <- factanal(x, factors, rotation = rotation, scores = "regression",
                   control = list(lower = 0.005, nstart = 12))
  stopifnot(fit$converged)
  load <- unclass(fit$loadings)
  ord <- order(colSums(load^2), decreasing = TRUE)
  load <- load[, ord, drop = FALSE]
  sign_fix <- apply(load, 2, function(v) sign(v[which.max(abs(v))]))
  load <- sweep(load, 2, sign_fix, "*")
  scores <- sweep(fit$scores[, ord, drop = FALSE], 2, sign_fix, "*")
  ids <- c(1:3, (n-2):n)
  r <- cor(x)
  inv <- solve(r)
  part <- cov2cor(inv)
  diag(part) <- 0
  off <- r
  diag(off) <- 0
  reproduced <- tcrossprod(load) + diag(fit$uniquenesses)
  kmo <- rowSums(off^2)/(rowSums(off^2) + rowSums(part^2))
  bartlett <- -(n-1-(2*p+5)/6)*as.numeric(determinant(r, logarithm = TRUE)$modulus)
  bartlett_df <- p*(p-1)/2
  obj(c(pair("stato", quoted("ok")), pair("n", number(n)),
        pair("escluse", number(sum(!keep))), pair("carichi", mat(load)),
        pair("unicita", vec(fit$uniquenesses)), pair("comunalita", vec(rowSums(load^2))),
        pair("correlazione_riprodotta", mat(reproduced)),
        pair("autovalori", vec(eigen(r, symmetric = TRUE, only.values = TRUE)$values)),
        pair("chi2", number(fit$STATISTIC)), pair("df", number(fit$dof)),
        pair("p", number(fit$PVAL)), pair("kmo", number(sum(off^2)/sum(off^2 + part^2))),
        pair("kmo_per_variabile", vec(kmo)), pair("bartlett", number(bartlett)),
        pair("bartlett_df", number(bartlett_df)),
        pair("bartlett_p", number(pchisq(bartlett, bartlett_df, lower.tail = FALSE))),
        pair("score_rows", arr(vapply(raw$id[keep][ids], quoted, ""))),
        pair("punteggi", mat(scores[ids, , drop = FALSE]))))
}
degenerate <- read_data("singolare")
z <- as.matrix(na.omit(degenerate)[, -1])
stopifnot(qr(z)$rank < ncol(z))
emit(c(pair("due-fattori-varimax", run("due-fattori", 2, "varimax")),
       pair("due-fattori-nessuna", run("due-fattori", 2, "none")),
       pair("un-fattore", run("un-fattore", 1, "none")),
       pair("singolare", obj(pair("stato", quoted("rango_insufficiente"))))))
