file_arg <- grep("^--file=", commandArgs(), value=TRUE)
folder <- dirname(normalizePath(sub("^--file=", "", file_arg[1])))
d <- read.csv(file.path(folder,"swap.csv"))
for (metric in c("euclidean","manhattan")) {
  result <- cluster::pam(d[c("X","Y")], 3, metric=metric)
  ids <- d$ID[result$id.med]
  obj <- tail(result$objective,1)*nrow(d)
  cat(metric, paste(sort(ids),collapse=","), sprintf("%.16g",obj), "\n")
}
