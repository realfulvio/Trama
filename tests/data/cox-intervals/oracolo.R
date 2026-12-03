args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2)
root <- args[1]
output <- args[2]
suppressPackageStartupMessages(library(survival))
options(digits = 17)

calc <- function(case, file, ties, use_robust) {
    d <- read.csv(file.path(root, paste0(file, ".csv")), stringsAsFactors = FALSE)
    d$Arm <- factor(d$Arm, levels = c("A", "B"))
    d$Sito <- factor(d$Sito, levels = c("Nord", "Sud"))
    form <- Surv(Inizio, Fine, Evento == 1) ~ X + Arm + strata(Sito)
    control <- coxph.control(eps = 1e-11, toler.chol = 1e-14, timefix = FALSE)
    fit <- if (use_robust) {
        coxph(form, data = d, ties = ties, cluster = ID, robust = TRUE, control = control)
    } else {
        coxph(form, data = d, ties = ties, robust = FALSE, control = control)
    }
    stopifnot(all(is.finite(coef(fit))), all(is.finite(vcov(fit))))
    beta <- coef(fit)
    se <- sqrt(diag(vcov(fit)))
    z <- qnorm(.975)
    coefficients <- data.frame(termine = names(beta), beta = unname(beta), se = unname(se),
                               hr = unname(exp(beta)), ci_low = unname(exp(beta - z * se)),
                               ci_high = unname(exp(beta + z * se)))
    history <- basehaz(fit, centered = FALSE)
    summary <- data.frame(soggetti = length(unique(d$ID)), intervalli = nrow(d), eventi = sum(d$Evento),
                          loglik0 = fit$loglik[1], loglik = fit$loglik[2])
    risk <- do.call(rbind, lapply(levels(d$Sito), function(site) {
        event_times <- sort(unique(d$Fine[d$Sito == site & d$Evento == 1]))
        do.call(rbind, lapply(event_times, function(t) {
            at_risk <- d$Sito == site & d$Inizio < t & t <= d$Fine
            cumulative <- history$hazard[history$time == t & sub("^Sito=", "", history$strata) == site]
            stopifnot(length(cumulative) == 1L)
            data.frame(strato = site, tempo = t, a_rischio = sum(at_risk),
                       eventi = sum(at_risk & d$Fine == t & d$Evento == 1), H0 = cumulative)
        }))
    }))
    for (name in c("coefficients", "summary", "risk")) {
        write.csv(get(name), file.path(output, paste0(case, "-", name, ".csv")), row.names = FALSE)
    }
}

calc("intervalli_breslow", "intervalli", "breslow", FALSE)
calc("intervalli_efron", "intervalli", "efron", FALSE)
calc("intervalli_robusto", "intervalli", "efron", TRUE)
calc("singoli_efron", "singoli", "efron", FALSE)
calc("spezzati_efron", "spezzati", "efron", FALSE)
cat(paste(R.version.string, "survival", as.character(packageVersion("survival"))), sep = "\n")
