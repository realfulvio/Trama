# Casi di invarianza e di filtro per il test dei rischi proporzionali di Trama.
# Esegui dalla cartella dei dati: Rscript oracolo-casi.R  ->  atteso-casi.csv
options(digits = 16)
suppressPackageStartupMessages(library(survival))
base <- read.csv("dati.csv", stringsAsFactors = FALSE)
filtered <- read.csv("dati-filtro.csv", na.strings = c("", "NA"), stringsAsFactors = FALSE)
shifted <- base; shifted$X <- shifted$X + 1000
recoded <- base; recoded$Gruppo <- c(A = "Z", B = "Y", C = "X")[recoded$Gruppo]
variants <- list(
  filtro = filtered[complete.cases(filtered[c("Tempo", "Evento", "X", "Gruppo")]), ],
  traslazione = shifted,
  ricodifica = recoded,
  riordino = base[rev(seq_len(nrow(base))), ])
cases <- list()
for (name in names(variants)) {
  data <- variants[[name]]
  data$Gruppo <- factor(data$Gruppo)
  for (tie_method in c("breslow", "efron")) {
    model <- coxph(Surv(Tempo, Evento) ~ X + Gruppo, data = data, ties = tie_method, x = TRUE, y = TRUE)
    for (transform in c("km", "rank", "identity")) {
      result <- cox.zph(model, transform = transform, terms = TRUE, singledf = FALSE, global = TRUE)$table
      cases[[length(cases) + 1L]] <- data.frame(
        case = name, ties = tie_method, transform = transform, term = rownames(result),
        chisq = result[, "chisq"], df = result[, "df"], p = result[, "p"])
    }
  }
}
write.csv(do.call(rbind, cases), "atteso-casi.csv", row.names = FALSE)
cat("Cox score oracle cases:", length(cases), "R:", as.character(getRversion()),
    "survival:", as.character(packageVersion("survival")), "\n")
