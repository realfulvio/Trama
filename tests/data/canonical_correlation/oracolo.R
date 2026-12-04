options(digits = 17)
number <- function(x) if (is.na(x)) "null" else sprintf("%.17g", x)
obj <- function(x) paste0("{", paste(x, collapse = ","), "}")
arr <- function(x) paste0("[", paste(x, collapse = ","), "]")
quoted <- function(x) encodeString(x, quote = '"')
pair <- function(name, value) paste0(quoted(name), ":", value)
vec <- function(x) arr(vapply(x, number, ""))
mat <- function(x) arr(vapply(seq_len(nrow(x)), function(i) vec(x[i, ]), ""))
emit <- function(results) cat(obj(results), "\n", sep = "")

d <- read.csv("dati/stima.csv", na.strings = "")
keep <- complete.cases(d)
xs <- scale(d[keep, c("X1", "X2", "X3")])
ys <- scale(d[keep, c("Y1", "Y2")])
fit <- cancor(xs, ys)
k <- length(fit$cor)
cols <- seq_len(k)
xf <- fit$xcoef[, cols, drop = FALSE]
yf <- fit$ycoef[, cols, drop = FALSE]
xf <- sweep(xf, 2, apply(xs %*% xf, 2, sd), "/")
yf <- sweep(yf, 2, apply(ys %*% yf, 2, sd), "/")
signs <- apply(xf, 2, function(v) sign(v[which.max(abs(v))]))
xf <- sweep(xf, 2, signs, "*")
yf <- sweep(yf, 2, signs, "*")
u <- xs %*% xf
v <- ys %*% yf
stopifnot(max(abs(diag(cor(u, v)) - fit$cor)) < 1e-12)
cx <- cor(xs, u)
cy <- cor(ys, v)
selected <- c(1:2, (nrow(xs)-1):nrow(xs))
raw_supp <- read.csv("dati/proiezione.csv", na.strings = "")
newx <- as.matrix(raw_supp[, c("A1", "A2", "A3")])
newy <- as.matrix(raw_supp[, c("B1", "B2")])
projx <- scale(newx, center = attr(xs, "scaled:center"), scale = attr(xs, "scaled:scale")) %*% xf
projy <- scale(newy, center = attr(ys, "scaled:center"), scale = attr(ys, "scaled:scale")) %*% yf
shared_keep <- complete.cases(raw_supp)
projx[!shared_keep, ] <- NA
projy[!shared_keep, ] <- NA
singular <- na.omit(read.csv("dati/singolare.csv", na.strings = ""))
xx <- singular[, c("X1", "X2", "X3", "CopiaX1")]
stopifnot(qr(as.matrix(xx))$rank < ncol(xx))
emit(c(pair("stima", obj(c(
    pair("stato", quoted("ok")), pair("n", number(sum(keep))), pair("escluse", number(sum(!keep))),
    pair("correlazioni", vec(fit$cor)), pair("r2", vec(fit$cor^2)),
    pair("wilks", vec(rev(cumprod(rev(1-fit$cor^2))))),
    pair("pesi_x", mat(xf)), pair("pesi_y", mat(yf)),
    pair("carichi_x", mat(cx)), pair("carichi_y", mat(cy)),
    pair("incrociati_x", mat(cor(xs, v))), pair("incrociati_y", mat(cor(ys, u))),
    pair("ridondanza_x", vec(colMeans(cx^2)*fit$cor^2)),
    pair("ridondanza_y", vec(colMeans(cy^2)*fit$cor^2)),
    pair("righe", arr(vapply(d$id[keep][selected], quoted, ""))),
    pair("punteggi_x", mat(u[selected, ])), pair("punteggi_y", mat(v[selected, ]))))),
  pair("proiezione", obj(c(pair("righe", arr(vapply(raw_supp$id, quoted, ""))),
    pair("punteggi_x", mat(projx)), pair("punteggi_y", mat(projy))))),
  pair("singolare", obj(pair("stato", quoted("rango_insufficiente"))))))
