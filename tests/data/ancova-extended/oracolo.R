args <- commandArgs(trailingOnly=TRUE)
write_mode <- "--genera" %in% args
options(digits=16)

report <- function(case, key, value) {
    names <- sprintf("attesi/%s-%s.tsv", case, key)
    if (write_mode) {
        write.table(value, names, row.names=FALSE, quote=FALSE, sep="\t", na="")
    } else {
        ref <- read.delim(names, check.names=FALSE, stringsAsFactors=FALSE)
        value[] <- lapply(value, function(x) if(is.factor(x)) as.character(x) else x)
        stopifnot(isTRUE(all.equal(value, ref, tolerance=1e-10, check.attributes=FALSE)))
    }
}

read_data <- function(case) {
    d <- read.csv(sprintf("casi/%s.csv", case))
    d$Y[d$Usa != 1] <- NA_real_
    d <- d[complete.cases(d[c("A","B","X","Z","Y")]), ]
    d$cell <- factor(paste(d$A, d$B, sep="/"), levels=c("A0/B0","A0/B1","A1/B0","A1/B1"))
    d
}

design <- function(fit, rows) {
    model.matrix(delete.response(terms(fit)), rows, contrasts.arg=fit$contrasts, xlev=fit$xlevels)
}

infer <- function(fit, l) {
    est <- as.vector(l %*% coef(fit))
    se <- sqrt(rowSums((l %*% vcov(fit)) * l))
    df <- df.residual(fit)
    plus <- qt(.975, df) * se
    data.frame(estimate=est, SE=se, df=df, t=est/se, p=2*pt(-abs(est/se),df), lower=est-plus, upper=est+plus)
}

for (case in c("bilanciato","sbilanciato")) {
    d <- read_data(case)
    f <- lm(Y ~ 0 + cell + cell:X + cell:Z + X:Z, data=d)
    stopifnot(f$rank == 13L)
    meta <- data.frame(n=nobs(f), rank=f$rank, df=df.residual(f), SSE=sum(resid(f)^2))
    if (case == "bilanciato") stopifnot(meta$SSE == 72 || abs(meta$SSE - 72) < 1e-12, meta$df == 23)
    report(case,"fit",meta)
    g <- expand.grid(cell=levels(d$cell), Z=c(-.5,.5), X=c(-1,0,1))
    m <- predict(f, g, interval="confidence")
    p <- predict(f, g, interval="prediction")
    report(case,"profili",cbind(g,fit=m[,1],mean_low=m[,2],mean_high=m[,3],prediction_low=p[,2],prediction_high=p[,3]))
    s <- expand.grid(cell=levels(d$cell), Z=c(-.5,.5))
    slopes <- design(f, transform(s, X=.5)) - design(f, transform(s, X=-.5))
    report(case,"pendenze",cbind(s,infer(f,slopes)))
    pairs <- expand.grid(B=c("B0","B1"), Z=c(-.5,.5))
    a0 <- paste("A0",pairs$B,sep="/")
    a1 <- paste("A1",pairs$B,sep="/")
    left <- match(paste(a0,pairs$Z),paste(s$cell,s$Z))
    right <- match(paste(a1,pairs$Z),paste(s$cell,s$Z))
    differences <- infer(f,slopes[right,]-slopes[left,])
    differences$Holm <- ave(differences$p,pairs$Z,FUN=function(x) p.adjust(x,method="holm"))
    report(case,"differenze",cbind(pairs,differences))
    center <- data.frame(cell=levels(d$cell),Z=0)
    at_zero <- design(f, transform(center,X=.5)) - design(f, transform(center,X=-.5))
    per_term <- rbind(
        "A by X" = c(-.5,-.5,.5,.5) %*% at_zero,
        "B by X" = c(-.5,.5,-.5,.5) %*% at_zero,
        "A by B by X" = c(1,-1,-1,1) %*% at_zero,
        "X by Z" = colMeans(slopes[5:8,]-slopes[1:4,])
    )
    term_stats <- infer(f,per_term)
    report(case,"termini",data.frame(term=rownames(per_term),df_num=1L,df_den=term_stats$df,
                                      F=term_stats$t^2,p=term_stats$p))
    x <- expand.grid(A=c("A0","A1"),Z=c(-.5,.5))
    first <- design(f,data.frame(cell=paste(x$A,"B0",sep="/"),X=0,Z=x$Z))
    second <- design(f,data.frame(cell=paste(x$A,"B1",sep="/"),X=0,Z=x$Z))
    report(case,"medie",cbind(x,infer(f,(first+second)/2)))
}

f <- lm(Y ~ 0 + cell + cell:X + cell:Z + X:Z, data=read_data("singolare"))
stopifnot(f$rank < length(coef(f)))
report("singolare","fit",data.frame(rank=f$rank,expected_columns=length(coef(f)),result="rank-deficient"))
cat("PASS: 13 reports against an independent base-R fit\n")
