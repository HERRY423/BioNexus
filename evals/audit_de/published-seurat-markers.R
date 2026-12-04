# Seurat DE vignette, 680b3bb, vignettes/de_vignette.Rmd
Idents(ifnb) <- "seurat_annotations"
monocyte.de.markers <- FindMarkers(ifnb, ident.1 = "CD16 Mono", ident.2 = "CD14 Mono")
