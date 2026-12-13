# Run from a temporary directory via python -m tests.check_kmedoids_r.
# Compare the actual row of the assigned medoid, independently of label ordering.
set.seed(151247)
write_numbers <- function(x, path) {
    writeLines(apply(x, 1, function(row) paste(sprintf("%.17g", row), collapse = ",")), path)
}
for (i in seq_len(6)) {
    x <- matrix(rnorm((60 + i) * 5), ncol = 5)
    write_numbers(x, sprintf("x%d.csv", i))
    for (metric in c("euclidean", "manhattan")) {
        k <- 2 + i %% 4
        fit <- cluster::pam(x, k, metric = metric)
        medoid <- fit$id.med[fit$clustering]
        width <- cluster::silhouette(fit$clustering, dist(x, method = metric))[, 3]
        total <- tail(fit$objective, 1) * nrow(x)
        write_numbers(cbind(medoid, width, total), sprintf("pam-%d-%s.csv", i, metric))
    }
}
