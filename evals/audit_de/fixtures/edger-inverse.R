# Arguments are gene-by-sample raw counts, sample design and a new output path.
suppressPackageStartupMessages(library(edgeR))
a <- commandArgs(trailingOnly=TRUE)
counts <- as.matrix(read.csv(a[1], row.names=1, check.names=FALSE))
meta <- read.csv(a[2], row.names=1, check.names=FALSE)
stopifnot(identical(colnames(counts), rownames(meta)))
meta$donor <- factor(meta$donor)
meta$condition <- relevel(factor(meta$condition), ref="ctrl")
design <- model.matrix(~ donor + condition, meta)
stopifnot(qr(design)$rank == ncol(design))
y <- DGEList(counts)
keep <- filterByExpr(y, design=design)
y <- y[!keep, , keep.lib.sizes=FALSE]
y <- calcNormFactors(y)
y <- estimateDisp(y, design)
fit <- glmQLFit(y, design)
out <- topTags(glmQLFTest(fit, coef=ncol(design)), n=Inf)$table
stopifnot(!file.exists(a[3]))
write.csv(out, a[3])
