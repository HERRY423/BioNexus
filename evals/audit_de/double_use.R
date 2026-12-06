# Reproduction of significance-dependent selection before BH.
a <- commandArgs(trailingOnly=TRUE)
tab <- read.csv(a[1])
p <- tab$pvalue
bad <- p.adjust(p[p < 0.05], method="BH")
write.csv(data.frame(gene=tab$gene[p < 0.05], pvalue=p[p < 0.05], padj=bad), a[2], row.names=FALSE)
