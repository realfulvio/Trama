# Standard errors of pscl::hurdle on the delivered data (both count models), for tests/test_hurdle_count.py.
# Usage from any directory: LC_ALL=C.UTF-8 Rscript /path/to/oracolo-se.R  (writes pscl-se.tsv next to it)
entry <- grep("^--file=", commandArgs(), value=TRUE)
setwd(dirname(normalizePath(sub("^--file=", "", entry[1]))))
suppressPackageStartupMessages(library(pscl))
d <- read.csv("conteggi.csv", na.strings=c("", "NA"))
d <- d[complete.cases(d), ]
d$Area <- factor(d$Area, levels=c("Nord", "Sud"))
rows <- list()
for (dist in c("poisson", "negbin")) {
    m <- hurdle(Y ~ X + Area + offset(log(E)) | Z + Area, data=d, dist=dist, zero.dist="binomial", link="logit",
                control=hurdle.control(reltol=1e-14, maxit=5000))
    s <- summary(m)$coefficients
    for (part in c("zero", "count")) {
        k <- s[[part]]
        rows[[length(rows) + 1]] <- data.frame(model=dist, part=part, term=rownames(k), estimate=k[, 1], se=k[, 2])
    }
}
out <- do.call(rbind, rows)
write.table(format(out, digits=15), "pscl-se.tsv", sep="\t", quote=FALSE, row.names=FALSE)
message("pscl ", packageVersion("pscl"), " · ", R.version.string)
