# Riferimento esterno per "Tracciati XY per replica", scritto da zero in R base (nessun pacchetto).
#
# Per ogni sottocolonna Y, nell'ordine del foglio, un vertice c'è quando X e Y della riga sono numeri finiti e
# nessuna delle due celle è esclusa; le righe consecutive con vertice formano un tratto (rle sui vertici validi).
# Uso: Rscript oracolo.R dati.csv esclusioni.csv uscita.csv
# dati.csv: prima colonna titolo di riga, poi X, poi "<serie> <replica>"; esclusioni.csv: riga (da 1), colonna.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 3)
data <- read.csv(args[1], check.names = FALSE, colClasses = "character", na.strings = character(0))
skip <- read.csv(args[2], check.names = FALSE, colClasses = c("integer", "character"))
number <- function(text) suppressWarnings(as.numeric(ifelse(nchar(text) == 0, NA, text)))
excluded <- function(column) seq_len(nrow(data)) %in% skip$riga[skip$colonna == column]
x <- number(data$X)
x_ok <- is.finite(x) & !excluded("X")
out <- list()
for (column in names(data)[-(1:2)]) {
  parts <- regmatches(column, regexec("^(.*) ([0-9]+)$", column))[[1]]
  y <- number(data[[column]])
  ok <- x_ok & is.finite(y) & !excluded(column)
  runs <- rle(ok)
  segment <- rep(cumsum(runs$values) * runs$values, runs$lengths)
  rows <- which(ok)
  if (length(rows) == 0) next
  out[[length(out) + 1]] <- data.frame(
    Series = parts[2], Replicate = as.integer(parts[3]), Row = rows, RowTitle = data[[1]][rows],
    X = sprintf("%.17g", x[rows]), Y = sprintf("%.17g", y[rows]), Segment = segment[rows])
}
write.csv(do.call(rbind, out), args[3], row.names = FALSE)
