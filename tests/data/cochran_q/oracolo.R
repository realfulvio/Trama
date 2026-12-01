# Da questa cartella: Rscript oracolo.R [--scrivi]
read.visits <- function(file) {
  data <- read.csv(file, na.strings="")
  as.matrix(data[-1])
}
statistic <- function(x) {
  k <- ncol(x)
  r <- rowSums(x)
  successes <- colSums(x)
  denominator <- k*sum(r) - sum(r^2)
  if (denominator == 0) return(NA_real_)
  (k-1)*(k*sum(successes^2)-sum(r)^2)/denominator
}
raw <- read.visits("risposte.csv")
x <- raw[complete.cases(raw),]
k <- ncol(x)
q <- statistic(x)
p <- pchisq(q,k-1,lower.tail=FALSE)
reference <- friedman.test(x)
stopifnot(abs(q-as.numeric(reference$statistic)) < 1e-12,
          abs(p-reference$p.value) < 1e-12,
          is.na(statistic(read.visits("costante.csv"))),
          statistic(read.visits("bilanciato.csv")) == 0)
pair.results <- combn(k,2,function(pair) {
  left <- x[,pair[1]]
  right <- x[,pair[2]]
  b <- sum(right==1 & left==0)
  c <- sum(right==0 & left==1)
  data.frame(prima=colnames(x)[pair[1]], seconda=colnames(x)[pair[2]],
             b=b,c=c,p=if(b+c) binom.test(b,b+c,p=.5)$p.value else 1)
},simplify=FALSE)
pairs <- do.call(rbind,pair.results)
pairs$p_holm <- p.adjust(pairs$p,method="holm")
outputs <- list(globale=data.frame(N=nrow(x),omessi=nrow(raw)-nrow(x),Q=q,gdl=k-1,p=p),
                visite=data.frame(visita=colnames(x),successi=unname(colSums(x)),N=nrow(x),
                                  proporzione=unname(colMeans(x))),coppie=pairs)
for (key in names(outputs)) {
  file <- paste0("atteso-",key,".csv")
  if ("--scrivi" %in% commandArgs(TRUE)) write.csv(outputs[[key]],file,row.names=FALSE) else {
    stopifnot(isTRUE(all.equal(read.csv(file),outputs[[key]],tolerance=1e-12,check.attributes=FALSE)))
  }
}
cat("OK: Q globale, quattro frequenze, sei coppie con Holm e due casi limite.\n")
