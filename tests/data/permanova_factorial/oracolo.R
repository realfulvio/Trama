# R base. Controllo indipendente della scomposizione e delle 216 code.
d <- read.csv("dati/fattoriale.csv")
y <- as.matrix(d[, c("Y1", "Y2")])
frames <- lapply(list(~1, ~A, ~B, ~A+B, ~A*B), model.matrix, data=d)
blocks <- split(seq_len(nrow(d)), d$Blocco)
order3 <- function(indices) {
  grid <- expand.grid(indices, indices, indices)
  as.matrix(grid[apply(grid,1,function(row) length(unique(row)) == 3),])
}
orders <- lapply(blocks, order3)
combinations <- expand.grid(rep(list(1:6), length(orders)))
all_perms <- t(apply(combinations, 1, function(index) {
  output <- seq_len(nrow(d))
  for (j in seq_along(blocks)) output[blocks[[j]]] <- orders[[j]][index[j],]
  output
}))
stopifnot(nrow(all_perms) == 216L, nrow(unique(all_perms)) == 216L)

eval_term <- function(full, reduced) {
  q_full <- qr(frames[[full]])
  q_reduced <- qr(frames[[reduced]])
  e <- qr.resid(q_reduced, y)
  predicted <- y - e
  statistic <- function(response) {
    ss_res <- sum(qr.resid(q_full, response)^2)
    ss_term <- sum(qr.resid(q_reduced, response)^2) - ss_res
    df_term <- q_full$rank - q_reduced$rank
    df_res <- nrow(response) - q_full$rank
    c(ss_term, ss_res, (ss_term / df_term)/(ss_res/df_res))
  }
  observed <- statistic(y)
  simulated <- apply(all_perms,1,function(indices) statistic(predicted+e[indices,])[3])
  c(observed, sum(simulated >= observed[3] - 1e-10*max(1,abs(observed[3]))))
}
values <- rbind(
  add_omnibus=eval_term(4,1),
  add_a=eval_term(4,3),
  add_b=eval_term(4,2),
  int_omnibus=eval_term(5,1),
  int_ab=eval_term(5,4)
)
expected <- rbind(
  c(115.59595959595961,40.18181818181818,8.630467571644044,5),
  c(112.81818181818181,40.18181818181818,16.846153846153847,7),
  c(4.018181818181823,40.18181818181818,0.6,119),
  c(134.2777777777778,21.5,10.409130060292853,1),
  c(18.68181818181818,21.5,4.3446088794926006,22)
)
stopifnot(max(abs(values - expected)) < 1e-9)
colnames(values) <- c("SS effetto", "SS residua", "Pseudo-F", "Estremi")
print(values)
cat("PASS: cinque confronti e 216 permutazioni per confronto\n")

