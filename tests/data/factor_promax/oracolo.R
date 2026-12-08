args <- commandArgs(trailingOnly = TRUE)
observations <- read.csv(args[[1]], check.names = FALSE)
X <- na.omit(observations[,-1])
set.seed(144056)
model <- factanal(X, factors = 2, rotation = "none", control=list(nstart=5))
initial <- unclass(model$loadings)
rotation <- promax(initial, m = 4)
pattern <- unclass(rotation$loadings)
inverse <- solve(rotation$rotmat)
phi <- tcrossprod(inverse)
structure <- pattern %*% phi
reproduced <- pattern %*% phi %*% t(pattern) + diag(model$uniquenesses)
for (value in list(used=nrow(X), initial=initial, pattern=pattern, phi=phi,
                   structure=structure, uniqueness=model$uniquenesses,
                   reproduced=reproduced)) print(value, digits=16)
