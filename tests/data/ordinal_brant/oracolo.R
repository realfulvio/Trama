options(digits = 17)
number <- function(x) if (is.na(x)) "null" else sprintf("%.17g", x)
obj <- function(x) paste0("{", paste(x, collapse = ","), "}")
arr <- function(x) paste0("[", paste(x, collapse = ","), "]")
quoted <- function(x) encodeString(x, quote = '"')
pair <- function(name, value) paste0(quoted(name), ":", value)
vec <- function(x) arr(vapply(x, number, ""))
mat <- function(x) arr(vapply(seq_len(nrow(x)), function(i) vec(x[i, ]), ""))
emit <- function(results) cat(obj(results), "\n", sep = "")

read_data <- function(name) read.csv(file.path("dati", paste0(name, ".csv")), na.strings = "")
run <- function(name, labels, mixed = FALSE) {
  d <- na.omit(read_data(name))
  y <- match(d$Stage, labels)
  stopifnot(!anyNA(y))
  w <- if (mixed) model.matrix(~ X + factor(Group, levels = c("A", "B", "C")), d)
       else model.matrix(~ Treatment, d)
  colnames(w) <- if (mixed) c("Intercept", "X", "Group[B]", "Group[C]")
                 else c("Intercept", "Treatment")
  m <- length(labels)-1
  q <- ncol(w)-1
  fit <- lapply(seq_len(m), function(j) {
    glm.fit(w, as.integer(y > j), family = binomial(), control = glm.control(epsilon = 1e-12))
  })
  stopifnot(all(vapply(fit, function(f) f$converged && !f$boundary, FALSE)))
  prob <- vapply(fit, function(f) f$fitted.values, numeric(nrow(w)))
  inverse <- lapply(seq_len(m), function(j) solve(crossprod(w, w * (prob[, j] * (1-prob[, j])))))
  v <- matrix(0, q*m, q*m)
  for (j in seq_len(m)) for (l in j:m) {
    block <- inverse[[j]] %*% crossprod(w, w * (prob[, l] * (1-prob[, j]))) %*% inverse[[l]]
    jj <- (j-1)*q + seq_len(q)
    ll <- (l-1)*q + seq_len(q)
    v[jj, ll] <- block[-1, -1, drop = FALSE]
    v[ll, jj] <- t(block[-1, -1, drop = FALSE])
  }
  slopes <- t(vapply(fit, function(f) f$coefficients[-1], numeric(q)))
  contrast <- kronecker(cbind(-1, diag(m-1)), diag(q))
  delta <- drop(contrast %*% as.vector(t(slopes)))
  cv <- contrast %*% v %*% t(contrast)
  report <- function(ix) {
    df <- length(ix)
    chi <- drop(crossprod(delta[ix], solve(cv[ix, ix, drop = FALSE], delta[ix])))
    obj(c(pair("chi2", number(chi)), pair("df", number(df)),
          pair("p", number(pchisq(chi, df, lower.tail = FALSE)))))
  }
  grouping <- if (mixed) list(X = 1, Group = 2:3) else list(Treatment = 1)
  terms <- vapply(names(grouping), function(term) {
    ix <- as.vector(outer(grouping[[term]], (0:(m-2))*q, "+"))
    pair(term, report(ix))
  }, "")
  obj(c(pair("stato", quoted("ok")), pair("n", number(nrow(w))),
        pair("soglie_dopo", arr(vapply(labels[seq_len(m)], quoted, ""))),
        pair("colonne", arr(vapply(colnames(w)[-1], quoted, ""))), pair("pendenze", mat(slopes)),
        pair("globale", report(seq_along(delta))), pair("termini", obj(terms))))
}
stages <- c("Low", "Medium", "High")
sep <- read_data("separazione")
tab <- table(sep$Treatment, sep$Stage == "High")
stopifnot(tab[1, 2] == 0, all(tab[2, ] > 0), tab[1, 1] > 0)
emit(c(pair("proporzionale", run("proporzionale", stages)),
       pair("non-proporzionale", run("non-proporzionale", stages)),
       pair("ordine-invertito", run("non-proporzionale", rev(stages))),
       pair("misto", run("misto", c(stages, "Very high"), TRUE)),
       pair("separazione", obj(c(pair("stato", quoted("separazione")),
                                 pair("n", number(nrow(sep))), pair("p", "null"))))))
