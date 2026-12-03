# Reference likelihood with base R and optional independent pscl cross-check.
# Usage from any directory: Rscript /path/to/oracolo.R
entry <- grep("^--file=", commandArgs(), value=TRUE)
setwd(dirname(normalizePath(sub("^--file=", "", entry[1]))))
options(digits=17, contrasts=c("contr.treatment", "contr.poly"))
d <- read.csv("conteggi.csv", na.strings=c("", "NA"))
d <- d[complete.cases(d), ]
d$Area <- factor(d$Area, levels=c("Nord", "Sud"))
s <- read.csv("scenari.csv", na.strings=c("", "NA"))
names(s) <- c("id", "X", "Z", "Area", "E")
s <- s[complete.cases(s) & s$Area %in% levels(d$Area) & s$E > 0, ]
s$Area <- factor(s$Area, levels=levels(d$Area))
zfit <- glm(I(Y > 0) ~ Z + Area, family=binomial(), data=d)
pos <- d[d$Y > 0, ]
M <- model.matrix(~ X + Area, pos)
y <- pos$Y
B <- model.matrix(~ X + Area, s)
pi <- as.numeric(predict(zfit, s, type="response"))
stopifnot(isTRUE(zfit$converged))

fit_count <- function(family) {
    poisson <- family == "poisson"
    likelihood <- function(theta) {
        mu <- exp(as.numeric(M %*% theta[1:3]) + log(pos$E))
        if (any(!is.finite(mu) | mu <= 0)) return(1e100)
        if (poisson) {
            numerator <- dpois(y, mu, log=TRUE)
            log_p0 <- -mu
        } else {
            size <- exp(-theta[4])
            if (!is.finite(size) || size <= 0) return(1e100)
            numerator <- dnbinom(y, size=size, mu=mu, log=TRUE)
            log_p0 <- -size * log1p(mu / size)
        }
        value <- -sum(numerator - log(-expm1(log_p0)))
        if (is.finite(value)) value else 1e100
    }
    start <- coef(glm(Y ~ X + Area + offset(log(E)), family=poisson(), data=pos))
    if (!poisson) start <- c(start, log(0.5))
    fit <- optim(start, likelihood, method="BFGS", control=list(reltol=1e-13, maxit=1500))
    stopifnot(fit$convergence == 0, is.finite(fit$value))
    fit
}

rows <- list()
record <- function(model, area, key, value) {
    data.frame(model=model, section=area, key=key, value=as.numeric(value))
}
for (family in c("poisson", "nb2")) {
    m <- fit_count(family)
    cb <- unname(m$par[1:3])
    alpha <- if (family == "nb2") exp(m$par[4]) else 0
    ll_z <- as.numeric(logLik(zfit))
    ll_c <- -m$value
    ll <- ll_z + ll_c
    k <- 6 + (family == "nb2")
    if (requireNamespace("pscl", quietly=TRUE)) {
        native <- pscl::hurdle(Y ~ X + Area + offset(log(E)) | Z + Area, data=d,
                              dist=if (family == "nb2") "negbin" else "poisson",
                              zero.dist="binomial", link="logit",
                              control=pscl::hurdle.control(reltol=1e-12, maxit=1500))
        stopifnot(
            abs(as.numeric(logLik(native)) - ll) < 1e-6,
            max(abs(coef(native, model="count") - cb)) < 1e-4,
            max(abs(coef(native, model="zero") - coef(zfit))) < 1e-4,
            family == "poisson" || abs(1 / native$theta - alpha) < 1e-4
        )
        message("pscl ", packageVersion("pscl"), " PASS ", family)
    }
    rows[[length(rows) + 1]] <- record(family, "model",
        c("n", "n_positive", "alpha", "ll_positive", "ll_count", "ll", "aic", "bic"),
        c(nrow(d), nrow(pos), alpha, ll_z, ll_c, ll, -2 * ll + 2 * k, -2 * ll + log(nrow(d)) * k))
    rows[[length(rows) + 1]] <- record(family, "positive_beta", c("intercetta", "Z", "Sud"), coef(zfit))
    rows[[length(rows) + 1]] <- record(family, "count_beta", c("intercetta", "X", "Sud"), cb)
    mu <- as.numeric(s$E * exp(B %*% cb))
    for (i in seq_len(nrow(s))) {
        if (family == "poisson") {
            positive_mass <- -expm1(-mu[i])
            numerator <- dpois(1:5, mu[i])
            upper <- ppois(5, mu[i], lower.tail=FALSE)
        } else {
            size <- 1 / alpha
            positive_mass <- -expm1(-size * log1p(mu[i] / size))
            numerator <- dnbinom(1:5, size=size, mu=mu[i])
            upper <- pnbinom(5, size=size, mu=mu[i], lower.tail=FALSE)
        }
        mean_pos <- mu[i] / positive_mass
        rows[[length(rows) + 1]] <- record(family, s$id[i],
            c("p_positive", "mean_positive", "mean", paste0("p", 0:5), "tail"),
            c(pi[i], mean_pos, pi[i] * mean_pos, 1 - pi[i], pi[i] * numerator / positive_mass,
              pi[i] * upper / positive_mass))
    }
}
write.table(do.call(rbind, rows), "riferimento-r.tsv", sep="\t", quote=FALSE, row.names=FALSE)
message(R.version.string)
