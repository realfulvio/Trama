args <- commandArgs(trailingOnly = TRUE)
d <- read.csv(args[[1]])
p <- as.matrix(read.csv(args[[2]]))
for (metric in c("euclidean", "bray")) {
  dists <- vegan::vegdist(d[,c("X","Y")], method=metric)
  cat(metric, "\n")
  print(vegan::adonis2(dists ~ Gruppo, data=d, permutations=p), digits=16)
}
