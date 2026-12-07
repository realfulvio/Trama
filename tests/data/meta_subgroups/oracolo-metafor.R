# Independent check of the subgroup meta-analysis with metafor (unequal variances, a singleton subgroup, tau² at the
# boundary). Run from this folder:  Rscript oracolo-metafor.R
# Convergence threshold 1e-13 on tau² (metafor default 1e-5) so that the comparison measures the methods, not the
# stopping rule. Writes metafor-<dataset>.csv (one row per subgroup and model) and metafor-pairs-<dataset>.csv.
# Correction of the delivered oracolo.R: the separate fits split the subset by its own factor (the delivered script
# splits the subset by the factor of the whole data and stops with "k = 0").
suppressPackageStartupMessages(library(metafor))
cat("R", R.version$major, R.version$minor, "metafor", as.character(packageVersion("metafor")), "\n")
d <- read.csv(file.path("dati", "varianze-diverse.csv"), stringsAsFactors = FALSE)
for (name in unique(d$dataset)) {
  z <- d[d$dataset == name, ]
  z$gruppo <- factor(z$gruppo, levels = unique(z$gruppo))
  x <- model.matrix(~gruppo - 1, z)
  rows <- list()
  for (method in c("FE", "REML")) {
    fit <- rma.uni(yi = z$y, vi = z$v, mods = x, intercept = FALSE, method = method, test = "z",
                   control = list(threshold = 1e-13, maxiter = 2000))
    w <- 1 / (z$v + fit$tau2)
    W <- as.vector(tapply(w, z$gruppo, sum))
    mu <- as.vector(coef(fit))
    q <- sum(W * (mu - weighted.mean(mu, W))^2)
    stopifnot(isTRUE(all.equal(unname(sqrt(diag(vcov(fit)))), 1 / sqrt(W), tolerance = 1e-10)))
    m <- as.vector(table(z$gruppo))
    pi_half <- ifelse(m >= 3, qt(0.975, pmax(m - 2, 1)) * sqrt(fit$tau2 + 1 / W), NA)
    rows[[method]] <- data.frame(dataset = name, modello = ifelse(method == "FE", "comune", "condiviso"),
                                 gruppo = levels(z$gruppo), n = m, stima = mu, se = 1 / sqrt(W),
                                 ic_inf = fit$ci.lb, ic_sup = fit$ci.ub, tau2 = fit$tau2, Q_M = q,
                                 gdl = length(W) - 1, p = pchisq(q, length(W) - 1, lower.tail = FALSE),
                                 QE = fit$QE, QE_gdl = fit$k - fit$p, QE_p = fit$QEp,
                                 pi_inf = mu - pi_half, pi_sup = mu + pi_half)
    if (method == "REML") {
      pairs <- list()
      lv <- levels(z$gruppo)
      for (a in seq_along(lv)) for (b in seq_along(lv)) if (a < b) {
        contrast <- rep(0, length(lv)); contrast[a] <- 1; contrast[b] <- -1
        h <- anova(fit, X = contrast)
        pairs[[length(pairs) + 1]] <- data.frame(gruppo1 = lv[a], gruppo2 = lv[b], stima = as.numeric(h$Xb),
                                                  se = as.numeric(h$se), z = as.numeric(h$zval),
                                                  p = as.numeric(h$pval))
      }
      pairs <- do.call(rbind, pairs)
      pairs$holm <- p.adjust(pairs$p, "holm")
      write.csv(pairs, sprintf("metafor-pairs-%s.csv", name), row.names = FALSE)
    }
  }
  # separate tau² per subgroup: one REML fit per subgroup with at least 2 studies
  big <- names(which(table(z$gruppo) >= 2))
  sep <- do.call(rbind, lapply(split(z[z$gruppo %in% big, ], droplevels(z$gruppo[z$gruppo %in% big])), function(s) {
    f <- rma.uni(yi = s$y, vi = s$v, method = "REML", test = "z", control = list(threshold = 1e-13, maxiter = 2000))
    data.frame(dataset = name, modello = "separato", gruppo = as.character(s$gruppo[1]), n = nrow(s),
               stima = as.numeric(coef(f)), se = f$se, ic_inf = f$ci.lb, ic_sup = f$ci.ub, tau2 = f$tau2)
  }))
  W <- 1 / sep$se^2
  q <- sum(W * (sep$stima - weighted.mean(sep$stima, W))^2)
  sep$Q_M <- q; sep$gdl <- nrow(sep) - 1; sep$p <- pchisq(q, nrow(sep) - 1, lower.tail = FALSE)
  out <- rbind(rows[["FE"]][, names(sep)], rows[["REML"]][, names(sep)], sep)
  full <- merge(out, rbind(rows[["FE"]], rows[["REML"]])[, c("modello", "gruppo", "QE", "QE_gdl", "QE_p", "pi_inf",
                                                             "pi_sup")], all.x = TRUE, sort = FALSE)
  write.csv(full, sprintf("metafor-%s.csv", name), row.names = FALSE)
}
