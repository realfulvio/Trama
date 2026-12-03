# Eseguire dalla cartella del pacchetto con quantreg installato.
if (!requireNamespace("quantreg", quietly=TRUE)) stop("Serve il pacchetto R quantreg")
options(digits=17)
numeric <- read.csv("numerica.csv")
category <- read.csv("categorica.csv", check.names=FALSE)
category[["Dose $"]] <- factor(category[["Dose $"]], levels=c("A","B"))
for (case in c("numerica", "categorica", "sola_intercetta")) {
    formula <- switch(case, numerica=Y ~ X, categorica=Y ~ X + `Dose $`, sola_intercetta=Y ~ 1)
    data <- if (case == "categorica") category else numeric
    levels <- switch(case, numerica=c(.2,.5,.8), categorica=c(.35,.65), sola_intercetta=.5)
    for (tau in levels) {
        fit <- quantreg::rq(formula, data=data, tau=tau, method="br")
        r <- residuals(fit)
        loss <- sum(ifelse(r >= 0, tau*r, (tau-1)*r))
        cat(case, tau, coef(fit), loss, sep="\t")
        cat("\n")
    }
}
