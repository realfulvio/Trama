#!/usr/bin/env Rscript
# Covarianze marginali per soggetto con dati sintetici e disegno per medie di cella.
# Variante di oracolo.R con ottimizzazione più stretta (vedi commento nel fit).
suppressPackageStartupMessages(library(nlme))
options(digits = 17)
script <- grep("^--file=", commandArgs(), value = TRUE)
base <- dirname(normalizePath(sub("^--file=", "", script[[1]])))
args <- commandArgs(trailingOnly = TRUE)
out <- if (length(args) == 1) args[[1]] else file.path(base, "attesi-stretto.csv")
visits <- c("V1", "V2", "V10", "V11")
cells <- c(paste0("A/", visits), paste0("B/", visits))
models <- c("CSH", "ARH1", "UN")

reference <- function(scenario, method) {
    x <- read.csv(file.path(base, paste0("visite-", scenario, ".csv")), na.strings = c("", "NA"))
    x <- x[complete.cases(x), ]
    x$Indice <- match(x$Visita, visits)
    x <- x[order(x$Soggetto, x$Indice), ]
    x$Visita <- factor(x$Visita, levels = visits)
    x$Cella <- factor(paste(x$Gruppo, x$Visita, sep = "/"), levels = cells)
    corr <- switch(method,
        CSH = corCompSymm(form = ~ 1 | Soggetto),
        ARH1 = corAR1(form = ~ Indice | Soggetto),
        UN = corSymm(form = ~ Indice | Soggetto))
    # Variante stretta: nlminb (come l'oracolo) e optim con tolleranze 1e-14; tiene il fit con la
    # log-verosimiglianza ristretta più alta, anche da due valori iniziali di rho. nlminb si ferma prima
    # sui profili piatti di UN e ARH1.
    structures <- switch(method,
        CSH = lapply(c(0, .5), function(v) corCompSymm(value = v, form = ~ 1 | Soggetto)),
        ARH1 = lapply(c(0, .5), function(v) corAR1(value = v, form = ~ Indice | Soggetto)),
        UN = list(corr))
    grid <- expand.grid(start = seq_along(structures), opt = c("nlminb", "optim"), stringsAsFactors = FALSE)
    fits <- lapply(seq_len(nrow(grid)), function(k) tryCatch(
        gls(Risposta ~ 0 + Cella, data = x, correlation = structures[[grid$start[k]]],
            weights = varIdent(form = ~ 1 | Visita),
            method = "REML", control = glsControl(msMaxIter = 5000, maxIter = 500, tolerance = 1e-14,
                                                   msTol = 1e-14, opt = grid$opt[k], returnObject = TRUE)),
        error = function(e) NULL))
    fits <- Filter(Negate(is.null), fits)
    fit <- fits[[which.max(vapply(fits, function(f) as.numeric(logLik(f)), numeric(1)))]]
    beta <- unname(coef(fit))
    fixed <- vcov(fit)
    cov <- as.matrix(getVarCov(fit, individual = x$Soggetto[[1]]))
    stopifnot(all(dim(cov) == length(visits)))
    correlation <- cov2cor(cov)
    loglik <- logLik(fit)
    df <- nrow(x) - length(beta)
    rows <- list()
    add <- function(quantity, value, i = "", j = "") {
        rows[[length(rows) + 1]] <<- data.frame(caso = scenario, modello = method, quantita = quantity,
                                             riga = i, colonna = j, valore = as.numeric(value))
    }
    add("N", nrow(x))
    add("Soggetti", length(unique(x$Soggetto)))
    add("Soggetti parziali", sum(table(x$Soggetto) < length(visits)))
    add("Rango", length(beta))
    add("Gdl residui", df)
    add("Parametri logLik", attr(loglik, "df"))
    add("N effettivo BIC", attr(loglik, "nobs"))
    add("LogLik REML", loglik)
    add("AIC REML", AIC(fit))
    add("BIC REML", BIC(fit))
    if (method != "UN") add("Rho", coef(fit$modelStruct$corStruct, unconstrained = FALSE))
    for (i in seq_along(visits)) {
        for (j in seq_along(visits)) {
            add("Covarianza visita", cov[i, j], visits[i], visits[j])
            add("Correlazione visita", correlation[i, j], visits[i], visits[j])
        }
    }
    for (i in seq_along(cells)) {
        add("Media di cella", beta[i], cells[i])
        add("SE media di cella", sqrt(fixed[i, i]), cells[i])
        for (j in seq_along(cells)) {
            add("Covarianza medie", fixed[i, j], cells[i], cells[j])
        }
    }
    labels <- c(visits, "Media delle visite")
    for (label in labels) {
        contrast <- numeric(length(cells))
        idx <- if (label %in% visits) match(label, visits) else seq_along(visits)
        contrast[idx] <- -1 / length(idx)
        contrast[idx + length(visits)] <- 1 / length(idx)
        estimate <- sum(contrast * beta)
        se <- sqrt(drop(t(contrast) %*% fixed %*% contrast))
        t <- estimate / se
        critical <- qt(.975, df)
        add("Contrasto B-A", estimate, label)
        add("SE contrasto", se, label)
        add("t contrasto", t, label)
        add("p contrasto", 2 * pt(-abs(t), df), label)
        add("IC inferiore contrasto", estimate - critical * se, label)
        add("IC superiore contrasto", estimate + critical * se, label)
    }
    do.call(rbind, rows)
}

scenarios <- c("parziali", "negative", "affini")
tables <- lapply(scenarios, function(case) lapply(models, function(model) reference(case, model)))
data <- do.call(rbind, unlist(tables, recursive = FALSE))
write.csv(data, out, row.names = FALSE, na = "", fileEncoding = "UTF-8")
cat("R", as.character(getRversion()), "/ nlme", as.character(packageVersion("nlme")),
    "-", length(scenarios) * length(models), "fit,", nrow(data), "valori\n")
