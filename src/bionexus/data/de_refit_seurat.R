# Refit one planned condition contrast on raw Seurat RNA counts using donor pseudobulk.
suppressPackageStartupMessages(library(SeuratObject))
suppressPackageStartupMessages(library(edgeR))
a <- commandArgs(trailingOnly=TRUE)
obj <- readRDS(a[1])
raw <- LayerData(obj, assay="RNA", layer="counts")
meta <- obj[[]][colnames(raw), , drop=FALSE]
roles <- c(donor=a[2], condition=a[3], cell_type=a[4])
if (nzchar(a[8])) roles <- c(roles, batch=a[8])
stopifnot(!anyDuplicated(roles), all(roles %in% names(meta)), a[6] != a[7])
m <- as.data.frame(lapply(meta[unname(roles)], as.character))
names(m) <- names(roles)
stopifnot(!anyNA(m), all(vapply(m, function(x) all(nzchar(trimws(x))), logical(1))))
take <- m$cell_type == a[5] & m$condition %in% a[6:7]
m <- m[take, , drop=FALSE]
x <- as(raw[, take, drop=FALSE], "dgCMatrix")
stopifnot(ncol(x) > 0, all(is.finite(x@x)), all(x@x >= 0), all(x@x == floor(x@x)),
          !anyDuplicated(rownames(x)), length(unique(m$condition)) == 2)
by_condition <- split(m$donor, m$condition)
stopifnot(all(vapply(by_condition, function(x) length(unique(x)) >= 2, logical(1))))
paired <- setequal(by_condition[[1]], by_condition[[2]])
if (!paired && length(intersect(by_condition[[1]], by_condition[[2]]))) stop("Partially paired design requires a study-specific model.")
group <- interaction(m$donor, m$condition, drop=TRUE)
samples <- m[match(levels(group), group), , drop=FALSE]
rownames(samples) <- as.character(seq_len(nrow(samples)))
pb <- x %*% Matrix::sparse.model.matrix(~ 0 + group)
colnames(pb) <- rownames(samples)
stopifnot(all(Matrix::colSums(pb) > 0))
samples$condition <- factor(samples$condition, levels=a[6:7])
terms <- if (paired) "donor" else character()
if ("batch" %in% names(m)) {
    if (any(tapply(m$batch, group, function(x) length(unique(x))) > 1)) stop("Mixed batches within a donor-condition library.")
    if (length(unique(samples$batch)) > 1) terms <- c(terms, "batch")
}
design <- model.matrix(reformulate(c(terms, "condition")), samples)
if (qr(design)$rank < ncol(design) || nrow(design) <= ncol(design)) stop("Design or residual variance is not estimable.")
y <- DGEList(counts=as.matrix(pb))
keep <- filterByExpr(y, design=design)
stopifnot(any(keep))
y <- calcNormFactors(y[keep, , keep.lib.sizes=FALSE])
y <- estimateDisp(y, design)
fit <- glmQLFit(y, design)
result <- glmQLFTest(fit, coef=ncol(design))
write.csv(topTags(result, n=Inf)$table, a[9])
