# R base. L'output TSV è letto da oracolo.py.
options(digits = 16)
emit <- function(...) {
  fields <- vapply(list(...), function(x) as.character(unname(x)), character(1))
  cat(paste(fields, collapse = "\t"), "\n", sep = "")
}
log1pexp <- function(x) pmax(x, 0) + log1p(exp(-abs(x)))

fit <- function(x, y) {
  parts <- function(b) {
    eta <- drop(x %*% b)
    p <- plogis(eta)
    w <- plogis(eta) * plogis(-eta)
    wx <- sqrt(w) * x
    list(eta = eta, p = p, wx = wx, r = tryCatch(chol(crossprod(wx)), error = function(e) NULL))
  }
  objective <- function(b) {
    s <- parts(b)
    if (is.null(s$r)) return(.Machine$double.xmax / 1e4)
    sum(log1pexp(s$eta) - y * s$eta) - sum(log(diag(s$r)))
  }
  gradient <- function(b) {
    s <- parts(b)
    if (is.null(s$r)) stop("Deterioramento dell'informazione")
    h <- rowSums((s$wx %*% backsolve(s$r, diag(ncol(x)))) ^ 2)
    -drop(crossprod(x, y - s$p + h * (0.5 - s$p)))
  }
  optimize_fit <- function(init, obj, grad) {
    result <- optim(init, obj, grad, method = "BFGS",
                    control = list(reltol = 1e-14, maxit = 2000))
    stopifnot(result$convergence == 0)
    result
  }
  full <- optimize_fit(rep(0, ncol(x)), objective, gradient)
  b <- full$par
  stopifnot(max(abs(gradient(b))) < 1e-5)
  se <- sqrt(diag(chol2inv(parts(b)$r)))
  profile <- function(j, fixed) {
    replace_j <- function(theta) { value <- b; value[j] <- fixed; value[-j] <- theta; value }
    f <- function(theta) objective(replace_j(theta))
    g <- function(theta) gradient(replace_j(theta))[-j]
    optimize_fit(b[-j], f, g)$value
  }
  limits <- lapply(seq_along(b), function(j) {
    deviance <- function(value) max(0, 2 * (profile(j, value) - full$value))
    target <- function(value) deviance(value) - qchisq(.95, 1)
    bound <- function(direction) {
      step <- 2 * max(se[j], .125)
      while (target(b[j] + direction * step) < 0 && step < 1e4) step <- step * 2
      uniroot(target, sort(c(b[j], b[j] + direction * step)), tol = 1e-10)$root
    }
    c(lower = bound(-1), upper = bound(1), p = pchisq(deviance(0), 1, lower.tail = FALSE))
  })
  list(b = b, se = se, limits = limits)
}

for (name in c("separazione", "quasi", "fattore")) {
  raw <- read.csv(paste0(name, ".csv"), check.names = FALSE, na.strings = "")
  data <- raw[complete.cases(raw), ]
  with_factor <- "Gruppo" %in% names(data)
  if (with_factor) data$Gruppo <- factor(data$Gruppo, levels = c("Base", "Dose $"))
  design <- model.matrix(if (with_factor) ~ X + Gruppo else ~ X, data)
  params <- c("Intercept", "X", if (with_factor) "Gruppo=Dose $")
  model <- fit(design, data$Y)
  if (name == "separazione") {
    stopifnot(max(abs(model$b - c(-log(13), log(221)))) < 1e-6)
  }
  emit("case", name, nrow(data), nrow(raw) - nrow(data))
  for (j in seq_along(params)) {
    v <- model$limits[[j]]
    emit("coefficient", params[j], model$b[j], model$se[j], exp(model$b[j]),
         v["lower"], v["upper"], v["p"])
  }
  if (with_factor) {
    pred <- read.csv("previsione.csv", check.names = FALSE, na.strings = "")
    for (i in seq_len(nrow(pred))) {
      dose <- pred$Dose[i]
      level <- pred$Sede[i]
      if (is.na(dose)) {
        emit("prediction", i, "predittore_mancante", "NA")
      } else if (!(level %in% levels(data$Gruppo))) {
        emit("prediction", i, "livello_sconosciuto", "NA")
      } else {
        eta <- sum(c(1, dose, level != "Base") * model$b)
        emit("prediction", i, "ok", plogis(eta))
      }
    }
  }
}
