a <- commandArgs(trailingOnly=TRUE)
tab <- read.csv(a[1])
tab$padj <- p.adjust(tab$pvalue, method="BH")
write.csv(tab, a[2], row.names=FALSE)
