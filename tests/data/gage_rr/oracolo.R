# R base. ANOVA from independent least-squares projections.
options(digits=17)
args <- commandArgs(trailingOnly=TRUE)
target <- if(length(args)) args[1] else "riferimento-r.tsv"
records <- list()
emit <- function(case, values) {
  records[[length(records) + 1L]] <<- data.frame(caso=case, chiave=names(values), valore=unname(values))
}
analyse <- function(file, case, interaction=TRUE, k=6, tolerance=40) {
  d <- read.csv(file.path("dati",paste0(file,".csv")),stringsAsFactors=TRUE)
  pieces <- nlevels(d$Pezzo)
  operators <- nlevels(d$Operatore)
  trials <- unique(as.numeric(table(d$Pezzo,d$Operatore)))
  stopifnot(length(trials)==1,trials>=2)
  form <- if(interaction) Valore ~ Pezzo * Operatore else Valore ~ Pezzo + Operatore
  result <- suppressWarnings(anova(lm(form,d)))
  # Only remove the projection noise around exact zeros in these integer fixtures.
  ss <- result$'Sum Sq'
  ss[ss < 1e4 * .Machine$double.eps^2 * max(1,sum(ss))] <- 0
  result$'Sum Sq' <- ss
  result$'Mean Sq' <- ss/result$Df
  rows <- if(interaction) c("pezzo","operatore","interazione","residuo") else c("pezzo","operatore","residuo")
  ms <- setNames(result$'Mean Sq', rows)
  residual <- ms[["residuo"]]
  between <- if(interaction) ms[["interazione"]] else residual
  component <- c(ripetibilita=residual,
                 operatore=(ms[["operatore"]]-between)/(pieces*trials),
                 interazione=if(interaction) (between-residual)/trials else NA_real_,
                 pezzo=(ms[["pezzo"]]-between)/(operators*trials))
  if (!any(d$Valore != d$Valore[1])) {
    component[!is.na(component)] <- 0
    ms[] <- 0
    result$'Sum Sq'[] <- 0
    residual <- 0
    between <- 0
  }
  fitted <- pmax(component,0)
  reproducibility <- sum(fitted[c("operatore","interazione")],na.rm=TRUE)
  grr <- fitted[["ripetibilita"]]+reproducibility
  total <- grr+fitted[["pezzo"]]
  comp <- c(fitted,riproducibilita=reproducibility,grr=grr,totale=total)
  sd <- sqrt(comp)
  df <- setNames(result$Df,rows)
  tests <- if(interaction) c("pezzo","operatore","interazione") else c("pezzo","operatore")
  denominators <- if(interaction) c("interazione","interazione","residuo") else rep("residuo",2)
  f <- ifelse(ms[denominators]>0,ms[tests]/ms[denominators],NA_real_)
  p <- pf(f,df[tests],df[denominators],lower.tail=FALSE)
  numeric <- c(N=nrow(d),pezzi=pieces,operatori=operators,repliche=trials,
               ss_totale=sum(result$'Sum Sq'),df_totale=nrow(d)-1L,
               setNames(result$'Sum Sq',paste0("SS.",rows)),setNames(df,paste0("df.",rows)),
               setNames(ms,paste0("MS.",rows)),setNames(f,paste0("F.",tests)),setNames(p,paste0("p.",tests)),
               setNames(component,paste0("grezza.",names(component))),setNames(comp,paste0("var.",names(comp))),
               setNames(sd,paste0("DS.",names(sd))),setNames(k*sd,paste0("studio.",names(sd))),
               setNames(if(total>0) 100*comp/total else comp*NA_real_,paste0("quota.",names(sd))),
               setNames(if(total>0) 100*sd/sqrt(total) else sd*NA_real_,paste0("percento_studio.",names(sd))),
               setNames(if(is.finite(tolerance)) 100*k*sd/tolerance else sd*NA_real_,paste0("percento_tolleranza.",names(sd))),
               ndc=if(grr>0) max(1,floor(1.41*sqrt(fitted[["pezzo"]]/grr))) else NA_real_)
  emit(case,numeric)
}
analyse("incrociato","incrociato")
analyse("incrociato","senza_interazione",interaction=FALSE,k=5.15,tolerance=NA_real_)
analyse("componenti-negative","componenti_negative")
analyse("errore-nullo","errore_nullo")
analyse("piatto","piatto")
write.table(do.call(rbind,records),target,sep="\t",row.names=FALSE,quote=FALSE,na="NA")
