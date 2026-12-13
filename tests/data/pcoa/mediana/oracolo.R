file_arg <- grep("^--file=", commandArgs(), value=TRUE)
folder <- dirname(normalizePath(sub("^--file=", "", file_arg[1])))
if (!requireNamespace("vegan",quietly=TRUE))
  stop("Serve vegan per questo confronto; oracolo.py e atteso.json sono indipendenti.")
for (kind in c("mediana","lingoes")) {
  d <- na.omit(read.csv(file.path(folder,paste0(kind,".csv"))))
  cols <- if(kind=="mediana") c("X","Y") else c("X","Y","Z")
  dis <- if(kind=="mediana") dist(d[cols]) else vegan::vegdist(d[cols], "bray")
  bd <- vegan::betadisper(dis, factor(d$Gruppo), type="median",
                         add=if(kind=="mediana") FALSE else "lingoes")
  cat(kind,"\n")
  write.table(data.frame(ID=d$ID, distance=bd$distances),row.names=FALSE,quote=FALSE)
  print(anova(bd))
}
