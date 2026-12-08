suppressPackageStartupMessages(library(nnet))
stima <- read.csv("dati/stima.csv", stringsAsFactors=FALSE)
valida <- read.csv("dati/valida.csv", stringsAsFactors=FALSE)
stima$Classe <- factor(stima$Classe, levels=c("A","B","C"))
stima$Gruppo <- factor(stima$Gruppo)
known <- valida$Gruppo %in% levels(stima$Gruppo)
valida$Gruppo <- factor(valida$Gruppo, levels=levels(stima$Gruppo))
options(digits=17)
fit <- function(train, test) {
  model <- multinom(Classe ~ Gruppo, data=train, trace=FALSE,
                    maxit=1000, abstol=1e-15, reltol=1e-15)
  stopifnot(model$convergence == 0)
  as.matrix(predict(model, newdata=test, type="probs"))
}
cv <- do.call(rbind, lapply(sort(unique(stima$Fold)), function(fold) {
  test <- stima[stima$Fold == fold, ]
  data.frame(modalita="incrociata", id=test$ID, fit(stima[stima$Fold != fold, ], test))
}))
ext <- data.frame(modalita="esterna", id=valida$ID[known], fit(stima, valida[known, ]))
write.csv(rbind(cv, ext), stdout(), row.names=FALSE)
