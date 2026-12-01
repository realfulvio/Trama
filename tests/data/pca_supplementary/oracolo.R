# Da questa cartella: Rscript oracolo.R [--scrivi]
train <- read.csv("stima.csv", check.names=FALSE)
new <- read.csv("nuove.csv", check.names=FALSE, na.strings="")
x <- train[c("Durezza","Massa","Luce")]
z <- new[c("Hard","Weight","Light")]
names(z) <- names(x)
stopifnot(isTRUE(all.equal(unname(colMeans(x)), as.numeric(z[1,]))))
tables <- lapply(c(FALSE, TRUE), function(scale) {
  model <- prcomp(x, center=TRUE, scale.=scale)
  anchor <- apply(abs(model$rotation), 2, which.max)
  orientation <- sign(model$rotation[cbind(anchor, seq_along(anchor))])
  projected <- sweep(predict(model, newdata=z), 2, orientation, "*")
  stopifnot(max(abs(projected[1,])) < 1e-12)
  stopifnot(max(abs(projected[2,] - model$x[1,] * orientation)) < 1e-12)
  data.frame(standardizza=scale, riga=seq_len(nrow(z)), id=new$ID, projected)
})
expected <- do.call(rbind, tables)
if ("--scrivi" %in% commandArgs(TRUE)) {
  write.csv(expected,"atteso.csv",row.names=FALSE,na="")
} else {
  saved <- read.csv("atteso.csv", na.strings="")
  stopifnot(isTRUE(all.equal(saved,expected,tolerance=1e-12,check.attributes=FALSE)))
  cat("OK: 12 righe, 3 componenti, due scale, identità duplicate e dati mancanti.\n")
}
