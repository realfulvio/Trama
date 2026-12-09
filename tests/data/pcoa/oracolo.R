# R base. If installed, vegan gives a second independent check.
options(digits=17)
args <- commandArgs(trailingOnly=TRUE)
target <- if (length(args)) args[1] else "riferimento-r.tsv"
records <- list()
emit <- function(case, values) {
  records[[length(records) + 1L]] <<- data.frame(caso=case, chiave=names(values), valore=unname(values))
}
anova_distance <- function(d, groups) {
  fit <- lm(d ~ groups)
  ss <- anova(fit)$'Sum Sq'
  df <- c(nlevels(groups)-1L, length(d)-nlevels(groups))
  ms <- ss / df
  f <- if (ms[2] > 0) ms[1]/ms[2] else NA_real_
  list(values=c(ss_groups=ss[1], ss_error=ss[2], df_groups=df[1], df_error=df[2], F=f),
       residuals=residuals(fit))
}
gram <- function(distance) {
  n <- nrow(distance)
  J <- diag(n) - matrix(1/n,n,n)
  -0.5 * (J %*% distance^2 %*% J)
}
analyse <- function(file,case,kind="euclidean",bias=FALSE,scaled=FALSE) {
  data <- read.csv(file.path("dati",paste0(file,".csv")),stringsAsFactors=FALSE)
  covariates <- as.matrix(data[c("X","Y","Z")])
  valid <- complete.cases(covariates)
  x <- covariates[valid,,drop=FALSE]
  if (scaled) x <- scale(x)
  labels <- factor(data$Gruppo[valid])
  ids <- data$ID[valid]
  n <- nrow(x)
  raw <- if (kind=="euclidean") as.matrix(dist(x)) else {
    outer(seq_len(n),seq_len(n),Vectorize(function(i,j) {
      sum(abs(x[i,]-x[j,]))/sum(x[i,]+x[j,])
    }))
  }
  spec <- eigen(gram(raw),symmetric=TRUE)
  minimum <- min(spec$values)
  constant <- if (kind=="bray") max(0,-minimum) else 0
  corrected <- sqrt(raw^2+2*constant)
  diag(corrected) <- 0
  fit <- eigen(gram(corrected),symmetric=TRUE)
  keep <- fit$values > 1e-10 * max(1,max(fit$values))
  eigenvalues <- fit$values[keep]
  coord <- sweep(fit$vectors[,keep,drop=FALSE],2,sqrt(eigenvalues),"*")
  center <- rowsum(coord,labels) / as.numeric(table(labels))
  d <- sqrt(rowSums((coord - center[as.integer(labels),,drop=FALSE])^2))
  if (bias) {
    counts <- table(labels)
    d <- d * sqrt(counts[labels]/(counts[labels]-1))
  }
  perm <- as.matrix(read.csv(file.path("dati",paste0("permutazioni-",file,".csv"))))
  a <- anova_distance(d,labels)
  examples <- apply(perm,1,function(ix) anova_distance(a$residuals[ix],labels)$values["F"])
  tail <- sum(examples >= a$values["F"]-sqrt(.Machine$double.eps))
  p <- (tail+1)/(nrow(perm)+1)
  frac <- eigenvalues/sum(eigenvalues)
  upper_triangle <- which(upper.tri(corrected),arr.ind=TRUE)
  pair_labels <- apply(upper_triangle,1,function(ij) paste0("distanza.",ids[ij[1]],".",ids[ij[2]]))
  group_means <- tapply(d,labels,mean)
  sample_sd <- tapply(d,labels,sd)
  emit(case,c(n=n,omesse=sum(!valid),assi=sum(keep),autovalore_minimo_originale=minimum,lingoes=constant,
              setNames(eigenvalues,paste0("autovalore.",seq_along(eigenvalues))),
              setNames(frac,paste0("quota.",seq_along(frac))),
              setNames(corrected[upper_triangle],pair_labels),
              setNames(d,paste0("centro.",ids)),
              setNames(as.numeric(table(labels)),paste0("gruppo.n.",levels(labels))),
              setNames(as.numeric(group_means),paste0("gruppo.media.",levels(labels))),
              setNames(as.numeric(sample_sd),paste0("gruppo.sd.",levels(labels))),
              a$values,permutazioni=nrow(perm),estreme=tail,p_permutato=p,
              setNames(examples,paste0("F_perm.",seq_along(examples)))))
  if(requireNamespace("vegan",quietly=TRUE)) {
    mod <- vegan::betadisper(as.dist(raw),labels,type="centroid",bias.adjust=bias,
                             add=if(kind=="bray") "lingoes" else FALSE)
    vegan_p <- vegan::permutest(mod,permutations=perm)$tab[1,"Pr(>F)"]
    stopifnot(isTRUE(all.equal(as.numeric(mod$distances),as.numeric(d),tolerance=1e-8)),
              isTRUE(all.equal(as.numeric(vegan_p),as.numeric(p),tolerance=1e-12)))
  }
}
analyse("euclidea","euclidea")
analyse("euclidea","euclidea_standardizzata",scaled=TRUE)
analyse("euclidea","euclidea_corretta_n",bias=TRUE)
analyse("bray","bray_lingoes",kind="bray")
analyse("rango-uno","rango_uno")
write.table(do.call(rbind,records),target,sep="\t",row.names=FALSE,quote=FALSE,na="NA")
