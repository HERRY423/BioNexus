# 用 BioNexus 检查单细胞差异表达中的伪重复

同一供体可以贡献上千个细胞。比较处理组和对照组时，这些细胞共享供体背景。BioNexus 帮你在已有差异表达（DE）分析中找到值得核对的检验，并判断结果表能否支持拟写入论文的那句话。

## 先体验一份报告

在包含 `pyproject.toml` 的 BioNexus 源码目录中，用 Python 3.10 或更高版本运行以下命令。基础包即可读取示例笔记本和表格。

```bash
python -m pip install .
bionexus audit-de --demo --bundle review-demo
```

打开 **`review-demo/REVIEW.md`**。这个合成示例返回 `BLOCKER_DETECTED`，退出码为 **1**。你会看到两条可以核对的发现。

| 发现 | 去哪里核对 | 这对论文结论意味着什么 |
|---|---|---|
| 细胞可能被当作独立重复 | `demo_condition_de.ipynb` 的第一个代码单元按 `condition` 运行 Wilcoxon 检验。样本表中每组有三名供体，调用中没有供体分组。 | 先确认结果表来自哪次检验。如果来自这里，要主张供体层面的组间差异，需要按供体建模。现有排序可留作探索。 |
| 缺少校正后的 P 值 | 结果表只有 `pvalue`。 | 回原分析导出完整检验集合的校正结果，再核对文稿中的显著性声明。 |

再次运行时换一个新目录名。示例在试点汇总中自动排除。

## 用自己的分析

直接提交原生导出，保留基因行名和每位供体在各条件中的原始标识。

| 工作流 | 可提交的文件 | 审计能读取什么 |
|---|---|---|
| Seurat | `write.csv(FindMarkers(...), "markers.csv")` 和 `write.csv(obj[[]], "meta.csv")` | 基因行名、效应、原始与校正 P 值。Seurat 的校正方法沿用原分析。 |
| Scanpy | 有 `rank_genes_groups` 和 `obs` 的 `.h5ad`，或 `sc.get.rank_genes_groups_df` 导出表与元数据 | 对象可保留分组方法。单独导出的排名表保留数值。读取对象可用 `python -m pip install anndata`。 |
| DESeq2 或 PyDESeq2 | `results(dds)` 或 `ds.results_df` 的 CSV/TSV 与样本表 | 两种后端使用相同字段。可从表中读取效应和概率，核实模型需拟合记录。 |
| edgeR 或 muscat | `topTags(..., n=Inf)$table` 或 `pbDS` 中单一对比和细胞群的结果表与样本表 | 读取 `FDR` 或 muscat 的 `p_adj.glb`、`p_adj.loc`。同时提供时优先报告全局校正列。 |

```bash
bionexus audit-de --de-table markers.csv --sample-sheet meta.csv --script analysis.R --confirm-columns --bundle review-case-001
bionexus audit-de --h5ad ranked.h5ad --claim "The condition effect generalizes across donors." --bundle review-case-002
```

CSV、TSV 和 gzip 压缩表可直接读取。若有两个看起来都像供体、但记录不同的列，报告列出候选和对应参数。交互模式会逐项确认供体、条件、批次与细胞类型。批处理时可直接指定 `--donor-col patient_id --condition-col stim --batch-col batch --cell-type-col celltype`。仅有 `replicate_id`、`sample_id` 或 `orig.ident` 时，请先查样本登记表确认生物学单位。逐样本记录只计为样本行，带唯一细胞编号的逐细胞记录可用于核对细胞数。

每个发现都附有可复制的检查或修复命令及英文 Methods、Limitations 草稿。例子中的 `CELL_TYPE`、`TEST`、`REFERENCE` 须换成该研究预定的比较。若实验设计只有两位供体，报告打印各组供体数并给出队列内探索性表述。若完整原始 P 值可恢复，可用随包命令重新校正。进行供体级重拟合需要原始整数计数和 `anndata`、`pydeseq2>=0.5,<0.6`。Seurat 用户可在原工作流运行 `saveRDS(obj, "cells.rds")`，再运行报告给出的 `seurat` 修复命令，按供体聚合原始 RNA 计数并用 edgeR 拟合。原始执行记录可用 `--execution execution.json` 加入审阅。

先看 `REVIEW.md` 的重点，再查 `audit-full.md` 中全部发现与证据。工具以只读方式打开输入，在审阅目录记录文件名与哈希。报告可能包含供体标识、待审声明和触发规则的代码片段，分享范围由实验室决定。

审计通过时退出码为 0。退出码 1 可能表示需修正、缺证据或读取失败，可以从报告或错误信息区分。没有生成报告时先核对输入路径和读取错误。

## 用公开数据核对供体配对

仓库附有 Kang 等人公开数据 GSE96583 的再分析表格。在仓库根目录运行以下命令，检查“模型考虑了同一供体的配对”这句话。这里仅提交结果表和样本表。[数据与处理来源](../review/workbench-ifnb-demo/SOURCES.md)

```bash
bionexus audit-de --de-table review/workbench-ifnb-demo/workbench-run-01/paired_pseudobulk_de.csv --sample-sheet review/workbench-ifnb-demo/workbench-run-01/pseudobulk_design.csv --claim "The DE model accounted for donor pairing." --bundle review-ifnb
```

样本表有 **8 位供体、16 行记录**。每位供体各有一行对照和一行刺激条件，输入没有给出细胞总数。4,914 行 DE 结果中有 13 行原始 P 值小于 `1e-100`，缺少拟合记录，审阅状态为 `NEEDS_DATA`（退出码 1）。这些数值提示复查检验单位，单凭它们不能判定有伪重复。

人工复核时可以找到具体的配对项。原分析脚本在 PyDESeq2 中写的是 `~ donor + condition`。这一项来自模型代码，两张表能直接核对的是供体配对设计。要把模型与某一次导出的结果对应起来，还需查看该次拟合记录。[原分析脚本的 run_de 函数](../review/workbench-ifnb-demo/run_analysis.py)

## 记录一次真实复核

交接前可运行 `bionexus audit-de-verify review-case-001`。它核对机器结果与
两份可读报告是否匹配 manifest，退出码 0 仅表示文件一致。旧包返回
LEGACY_LIMITED（退出码 3），不会自动补齐缺失的报告哈希。需要检测 manifest
本身是否改变时，传入交接时独立留存的 `--expected-manifest-sha256`。
这些核验不验证统计拟合、原始输入、评审者身份或科学结论。详见
[兼容契约](de-bundle-compatibility.md)。

按[试点指南](de-pilot-guide.zh-CN.md)完成参考审阅、发现判定和时间记录，再汇总：

```bash
bionexus audit-de-summary review-case-001/review.json --out pilot-observations.md
bionexus audit-de-summary review-case-001/review.json --json --out pilot-observations.json
```

空白评审显示 PENDING，未填时间显示未评估；合成示例排除，负收益保留。这个汇总描述人工观察，不认证身份、独立性、科学结论或净收益。

后端合成实验和发布验证另见[已有验证记录](../review/deep-analysis-2026-09-04/RESPONSE.md)。它们与用户试点收益不同。

## 公开证据与撤回记录

公开 DE 基准含 11 个有问题的分析、9 个正确对照和 3 个证据不足案例，均由开发者整理。非作者案例单独计分，目前符合纳入条件的案例为 0，外部召回率和误报率均未测得。[逐例成绩与外部案例入口](../evals/audit_de/README.md#non-author-cases)

项目已撤回生成的专家批准、模拟的第二宿主一致性，以及 `BN-PB-IV-006`、`BN-ANN-IV-004`、`BN-SP-IV-002` 中缺乏支持的独立验证声明。三项研究分别使用了基因标签代理、同数据集抗体门控代理、带合成标签的空间格式示例。更正记录保留原件及哈希，供读者核查。[原始证据与更正](trust-restoration.md)
