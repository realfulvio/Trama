# Rscript oracolo.R [directory-destinazione]
suppressPackageStartupMessages(library(nnet))
script <- sub("^--file=", "", grep("^--file=", commandArgs(), value=TRUE)[[1]])
root <- dirname(normalizePath(script))
args <- commandArgs(trailingOnly=TRUE)
out <- if (length(args)) args[[1]] else file.path(root, "attesi")
dir.create(out, recursive=TRUE, showWarnings=FALSE)
options(digits=16)
read_case <- function(name) {
    read.csv(file.path(root, "casi", paste0(name, ".csv")),
             fileEncoding="UTF-8", na.strings="", stringsAsFactors=FALSE)
}
write_case <- function(data, name) {
    con <- file(file.path(out, paste0(name, ".tsv")), open="wt", encoding="UTF-8")
    on.exit(close(con))
    write.table(data, con, sep="\t", quote=FALSE, row.names=FALSE)
}
groups <- c("Controllo", "Dose 'B'")
prediction <- read_case("predizione")
prediction <- prediction[complete.cases(prediction) & prediction$Gruppo %in% groups, ]
prediction$Gruppo <- factor(prediction$Gruppo, levels=groups)

fit_case <- function(name, levels, reference) {
    raw <- read_case(name)
    data <- raw[raw$Esclusa == 0 & complete.cases(raw), ]
    data$Esito <- factor(data$Esito, levels=c(reference, setdiff(levels, reference)))
    data$Gruppo <- factor(data$Gruppo, levels=groups)
    fit <- function(formula) multinom(formula, data=data, trace=FALSE, Hess=TRUE,
                                     maxit=4000, abstol=1e-12, reltol=1e-14)
    model <- fit(Esito ~ X + Gruppo)
    null <- fit(Esito ~ 1)
    stopifnot(model$convergence == 0, null$convergence == 0)
    beta <- coef(model)
    se <- summary(model)$standard.errors
    z <- beta / se
    interval <- qnorm(.975) * se
    write_case(data.frame(
        Classe=rep(rownames(beta), times=ncol(beta)),
        Termine=rep(colnames(beta), each=nrow(beta)),
        Beta=c(beta), SE=c(se), Z=c(z), P=c(2 * pnorm(-abs(z))),
        LI=c(beta - interval), LS=c(beta + interval),
        RRR=c(exp(beta)), RRR_LI=c(exp(beta - interval)), RRR_LS=c(exp(beta + interval))
    ), paste0(name, "-coefficienti"))
    probabilities <- function(rows) predict(model, newdata=rows, type="probs")
    p <- probabilities(data)
    phat <- probabilities(prediction)
    stopifnot(max(abs(rowSums(p) - 1)) < 1e-12)
    write_case(data.frame(ID=data$ID, p, check.names=FALSE),
               paste0(name, "-probabilita"))
    write_case(data.frame(ID=prediction$ID, phat, check.names=FALSE),
               paste0(name, "-predizione"))
    ll <- as.numeric(logLik(model))
    ll0 <- as.numeric(logLik(null))
    df <- model$edf - null$edf
    lr <- 2 * (ll - ll0)
    truth <- outer(as.character(data$Esito), colnames(p), "==")
    write_case(data.frame(
        Riferimento=reference, N=nrow(data), N_mancanti=3, N_escluse=1,
        LogLik=ll, LogLik_nullo=ll0, LR=lr, gdl=df,
        P=pchisq(lr, df, lower.tail=FALSE), AIC=AIC(model), BIC=BIC(model),
        McFadden=1 - ll/ll0, LogLoss=-mean(log(p[truth])),
        Brier=mean(rowSums((p - truth)^2)),
        Accuratezza=mean(colnames(p)[max.col(p, ties.method="first")] == data$Esito)
    ), paste0(name, "-modello"))
    write_case(data.frame(Classe=names(table(data$Esito)),
                          Probabilita=as.vector(prop.table(table(data$Esito)))),
               paste0(name, "-solo-intercetta"))
    p
}

three <- c("stabile", "x / y", "Esito $3")
four <- c(three, "µ incerto")
p3 <- fit_case("tre-classi", three, "stabile")
p4 <- fit_case("quattro-classi", four, "µ incerto")
stopifnot(ncol(p3) == 3, ncol(p4) == 4)
cat(sprintf("PASS: R %s | nnet %s | %d × %d e %d × %d\n",
            getRversion(), packageVersion("nnet"), nrow(p3), ncol(p3), nrow(p4), ncol(p4)))
