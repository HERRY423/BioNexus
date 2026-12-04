"""
Metadata audit rules for multi-donor single-cell differential expression.

Audits biological replicates, donor dominance/imbalance, and batch confounding.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional

from bionexus.de.models import (
    CheckRecord,
    CheckStatus,
    DEFinding,
    FindingCategory,
    FindingSeverity,
    PIDecisionItem,
)

if TYPE_CHECKING:
    import pandas as pd
else:
    try:
        import pandas as pd
    except ImportError:
        pd = None


def _record_metadata_checks(
    checks: List[CheckRecord],
    findings: List[DEFinding],
    d_col: Optional[str],
    c_col: Optional[str],
    ct_col: Optional[str],
    b_col: Optional[str],
    cond_donor_counts: Dict[str, int],
) -> None:
    """Record metadata checks for replicates, imbalance, and batch confounding."""
    replicate_ids = {"BFA-001", "BFA-001b", "BFA-005"}
    if any(f.rule_id in replicate_ids for f in findings):
        min_n = min(cond_donor_counts.values()) if cond_donor_counts else 0
        checks.append(
            CheckRecord(
                check_id="donor_replicates",
                title="供体/生物学重复设计",
                status=CheckStatus.ISSUE_FOUND,
                summary=f"已检查样本设计：每组最少 {min_n} 个供体。",
                required_for_pass=True,
            )
        )
    else:
        summary = ", ".join(f"{k} N={v}" for k, v in cond_donor_counts.items()) or "condition counts unavailable"
        checks.append(
            CheckRecord(
                check_id="donor_replicates",
                title="供体/生物学重复设计",
                status=CheckStatus.ASSESSED,
                summary=f"已检查样本设计：{summary}。",
                required_for_pass=True,
            )
        )

    if not ct_col:
        checks.append(
            CheckRecord(
                check_id="donor_imbalance",
                title="供体细胞贡献失衡",
                status=CheckStatus.MISSING_EVIDENCE,
                summary="缺少带细胞类型的逐细胞记录，无法计算各供体的细胞占比。",
                required_for_pass=False,
            )
        )
    elif any(f.rule_id == "BFA-007" for f in findings):
        checks.append(
            CheckRecord(
                check_id="donor_imbalance",
                title="供体细胞贡献失衡",
                status=CheckStatus.ISSUE_FOUND,
                summary="已检查细胞类型内供体分布：存在单一供体主导。",
                required_for_pass=False,
            )
        )
    else:
        checks.append(
            CheckRecord(
                check_id="donor_imbalance",
                title="供体细胞贡献失衡",
                status=CheckStatus.ASSESSED,
                summary="已检查细胞类型内供体分布，未见超过阈值的单一供体主导。",
                required_for_pass=False,
            )
        )

    if not b_col:
        checks.append(
            CheckRecord(
                check_id="batch_confounding",
                title="批次与组别混杂",
                status=CheckStatus.MISSING_EVIDENCE,
                summary="未提供批次列，混杂未评估。",
                required_for_pass=False,
            )
        )
    elif any(f.rule_id == "BFA-004" for f in findings):
        checks.append(
            CheckRecord(
                check_id="batch_confounding",
                title="批次与组别混杂",
                status=CheckStatus.ISSUE_FOUND,
                summary="已检查：组别与批次完全混杂。",
                required_for_pass=False,
            )
        )
    else:
        checks.append(
            CheckRecord(
                check_id="batch_confounding",
                title="批次与组别混杂",
                status=CheckStatus.ASSESSED,
                summary="已检查批次与组别交叉表，未见完全混杂。",
                required_for_pass=False,
            )
        )


def _audit_metadata(
    obs_df: pd.DataFrame,
    d_col: Optional[str],
    c_col: Optional[str],
    ct_col: Optional[str],
    b_col: Optional[str],
    findings: List[DEFinding],
    pi_decisions: List[PIDecisionItem],
    cohort_summary: Dict[str, Any],
    checks: List[CheckRecord],
    dominance_threshold: float = 0.70,
    min_donors_required: int = 3,
    min_cells_per_donor: int = 20,
) -> None:
    """Audit biological replicates, donor imbalance, and batch confounding."""
    if not d_col:
        findings.append(
            DEFinding(
                rule_id="BFA-005",
                severity=FindingSeverity.ADVISORY,
                category=FindingCategory.DONOR_REPLICATES,
                title="缺失供体/生物学重复标识 (Missing Biological Replicate Identifiers)",
                impact_on_conclusion="当前元数据未确认供体标识，无法核对独立重复数。请从原始研究设计确认样本与供体的对应关系。",
                step_or_location="sample_metadata / adata.obs",
                minimal_fix="在 adata.obs 中补充供体标识列（例如 adata.obs['donor_id'] = ...），确保每个细胞可归属至具体生物学个体。",
            )
        )
        checks.append(
            CheckRecord(
                check_id="donor_replicates",
                title="供体/生物学重复设计",
                status=CheckStatus.MISSING_EVIDENCE,
                summary="元数据中未发现供体/样本列。",
                required_for_pass=True,
            )
        )
        checks.append(
            CheckRecord(
                check_id="batch_confounding",
                title="批次与组别混杂",
                status=CheckStatus.MISSING_EVIDENCE,
                summary="无供体列，批次混杂未评估。",
                required_for_pass=False,
            )
        )
        checks.append(
            CheckRecord(
                check_id="donor_imbalance",
                title="供体细胞贡献失衡",
                status=CheckStatus.MISSING_EVIDENCE,
                summary="无供体列，供体失衡未评估。",
                required_for_pass=False,
            )
        )
        return

    needed = [d_col] + ([c_col] if c_col else [])
    incomplete = obs_df[needed].isna() | obs_df[needed].astype(str).apply(lambda col: col.str.strip().eq(""))
    if incomplete.any().any():
        affected = {str(col): int(n) for col, n in incomplete.sum().items() if n}
        checks.append(CheckRecord(check_id="incomplete_metadata", title="供体/组别标识缺失",
            status=CheckStatus.MISSING_EVIDENCE, required_for_pass=True,
            summary=f"缺失的标识及行数 {affected}。请从原始样本登记表补全。以下仅统计标识完整的行。"))
        obs_df = obs_df.loc[~incomplete.any(axis=1)]
        if obs_df.empty:
            return
    donors = obs_df[d_col].unique()
    cohort_summary["n_donors"] = len(donors)
    cohort_summary["donors"] = [str(donor) for donor in donors]

    if not c_col:
        findings.append(
            DEFinding(
                rule_id="BFA-012",
                severity=FindingSeverity.ADVISORY,
                category=FindingCategory.CLAIM_BOUNDARY,
                title="未指定实验对比组别 (Condition Column Undetermined)",
                impact_on_conclusion="元数据中未识别到组别列，无法核对两组各有多少独立供体。",
                minimal_fix="使用参数 --condition-col <列名> 指定实验对照分组（如 Disease vs Healthy）。",
            )
        )
        checks.append(
            CheckRecord(
                check_id="donor_replicates",
                title="供体/生物学重复设计",
                status=CheckStatus.MISSING_EVIDENCE,
                summary=f"已识别 {len(donors)} 个供体，但未指定 condition 列，组别重复未评估。",
                required_for_pass=True,
            )
        )
        checks.append(
            CheckRecord(
                check_id="batch_confounding",
                title="批次与组别混杂",
                status=CheckStatus.MISSING_EVIDENCE,
                summary="无组别列，批次混杂未评估。",
                required_for_pass=False,
            )
        )
        checks.append(
            CheckRecord(
                check_id="donor_imbalance",
                title="供体细胞贡献失衡",
                status=CheckStatus.MISSING_EVIDENCE,
                summary="缺少组别列，本次未评估供体细胞占比。",
                required_for_pass=False,
            )
        )
        return

    # 1. Biological replicates per condition
    cond_donor_counts: Dict[str, int] = {}
    for cond, sub in obs_df.groupby(c_col, observed=True):
        cond_donor_counts[str(cond)] = sub[d_col].nunique()
    cohort_summary["conditions"] = cond_donor_counts

    min_donors = min(cond_donor_counts.values()) if cond_donor_counts else 0

    if min_donors < 2:
        findings.append(
            DEFinding(
                rule_id="BFA-001",
                severity=FindingSeverity.BLOCKER,
                category=FindingCategory.DONOR_REPLICATES,
                title=f"生物学重复严重不足 (N={min_donors} < 2 Replicates per Condition)",
                impact_on_conclusion=f"至少有一个实验组别仅有 {min_donors} 个供体/动物。该组内无法由独立供体重复估计个体间变异。观察到的差异可能受个体背景影响。",
                sample_or_donor=", ".join([f"{k} (N={v})" for k, v in cond_donor_counts.items() if v < 2]),
                step_or_location="Experimental Design / Sample Intake",
                minimal_fix=(
                    "核实每组独立供体数与配对情况。\n"
                    "报告个体水平效应，按研究设计评估所需的额外供体数。\n"
                    "若无法增加供体，将受限的组间比较写为队列内的探索性观察。"
                ),
                evidence_data={"donors_by_condition": cond_donor_counts},
            )
        )
    elif min_donors == 2:
        findings.append(
            DEFinding(
                rule_id="BFA-001b",
                severity=FindingSeverity.HIGH_IMPACT,
                category=FindingCategory.DONOR_REPLICATES,
                title="生物学重复临界不足 (N=2 Replicates per Condition)",
                impact_on_conclusion="至少一个条件只有两位独立供体。该组的个体差异估计不稳定，单一供体就可能改变效应方向。报告逐供体效应，并将人群外推限于探索性解释。",
                sample_or_donor=", ".join([f"{k} (N={v})" for k, v in cond_donor_counts.items() if v == 2]),
                step_or_location="Experimental Design",
                minimal_fix=(
                    "核实样本登记，并报告各组实际供体数。\n"
                    "展示各供体的效应和不确定性。\n"
                    "明确队列内探索性质，有条件时用独立供体复核。"
                ),
                evidence_data={"donors_by_condition": cond_donor_counts},
            )
        )
        pi_decisions.append(
            PIDecisionItem(
                decision_id="PI-DEC-01",
                title="N=2 供体实验设计结论定性裁决",
                context=f"至少一个条件只有 2 例供体 ({cond_donor_counts})，供体间差异和估计的不确定性都难以稳定评估。",
                option_a="报告队列内的探索性候选基因，并展示逐供体效应。",
                option_b="根据效应大小和精度要求设计独立供体验证。",
                tradeoff_explanation="现有数据可以描述队列内差异。增加独立供体可以评估效应是否可重复。",
                recommended_option="A",
            )
        )

    # 2. Donor cell dominance / Imbalance per cell type
    if ct_col:
        imbalanced_clusters: list[dict[str, Any]] = []
        low_count_donors: list[dict[str, Any]] = []
        for ct_val, ct_sub in obs_df.groupby(ct_col, observed=False):
            if ct_sub.empty:
                continue
            total_cluster_cells = len(ct_sub)
            donor_counts = ct_sub[d_col].value_counts()
            max_donor = donor_counts.index[0]
            max_frac = donor_counts.iloc[0] / total_cluster_cells if total_cluster_cells > 0 else 0

            if max_frac >= dominance_threshold and total_cluster_cells >= 50:
                imbalanced_clusters.append({
                    "cell_type": str(ct_val),
                    "dominant_donor": str(max_donor),
                    "fraction": round(float(max_frac), 3),
                    "donor_cells": int(donor_counts.iloc[0]),
                    "total_cells": int(total_cluster_cells),
                })

            # Check for low count donors (< 10 cells)
            for d_id, c_count in donor_counts.items():
                if c_count < 10:
                    low_count_donors.append({
                        "cell_type": str(ct_val),
                        "donor": str(d_id),
                        "count": int(c_count),
                    })

        if imbalanced_clusters:
            top_imb = imbalanced_clusters[0]
            findings.append(
                DEFinding(
                    rule_id="BFA-007",
                    severity=FindingSeverity.HIGH_IMPACT,
                    category=FindingCategory.DONOR_IMBALANCE,
                    title=f"单一供体细胞占比极端倾斜 (Extreme Donor Imbalance: {top_imb['cell_type']})",
                    impact_on_conclusion=f"在「{top_imb['cell_type']}」细胞类型中，供体 {top_imb['dominant_donor']} 贡献了 {top_imb['fraction']*100:.1f}% 的细胞。差异表达分析得到的所谓「组间标志物」，极大可能只是该特定供体的私有基因表达特征（Donor Private Transcriptome）。",
                    sample_or_donor=f"供体 {top_imb['dominant_donor']} 在细胞群「{top_imb['cell_type']}」中",
                    step_or_location="Cell type subsetting / Pseudobulk input",
                    minimal_fix=(
                        f"# 最小修复（按供体聚合为 Pseudobulk，使各供体平权）：\n"
                        f"# 1. 严禁直接在该亚群运行单细胞 Wilcoxon 检验；\n"
                        f"# 2. 执行 Leave-One-Donor-Out 敏感性分析，验证剔除供体 {top_imb['dominant_donor']} 后 DEG 列表重合度是否 > 75%。"
                    ),
                    evidence_data={"imbalanced_clusters": imbalanced_clusters},
                )
            )
            pi_decisions.append(
                PIDecisionItem(
                    decision_id="PI-DEC-02",
                    title=f"{top_imb['cell_type']} 亚群单一供体主导处理裁决",
                    context=f"供体 {top_imb['dominant_donor']} 在该亚群占 {top_imb['fraction']*100:.1f}% 细胞，其他供体细胞数偏低。",
                    option_a=f"[推荐] 采用 Pseudobulk 求和平权，并附上剔除 {top_imb['dominant_donor']} 前后的 DEG 灵敏度对比图；",
                    option_b="若该细胞群在其他供体中极少发生，考虑在正文中明确将其归为「供体特异性扩张亚群 (Donor-Specific Expansion)」，而非通用疾病相关亚群。",
                    tradeoff_explanation="选项 A 能保全该亚群的统计检验；选项 B 能诚实规避被审稿人质疑挑选特例的风险。",
                    recommended_option="A",
                )
            )

    # 3. Batch vs Condition Confounding (100% Confounded design)
    if b_col:
        contingency = pd.crosstab(obs_df[c_col], obs_df[b_col])
        cohort_summary["batches"] = len(obs_df[b_col].unique())
        # Check if condition is completely collinear with batch
        is_perfectly_confounded = bool((contingency.gt(0).sum(axis=0) <= 1).all())

        if is_perfectly_confounded and len(contingency) > 1:
            findings.append(
                DEFinding(
                    rule_id="BFA-004",
                    severity=FindingSeverity.BLOCKER,
                    category=FindingCategory.BATCH_CONFOUNDING,
                    title="实验组别与技术批次 100% 完全混杂 (Complete Batch Confounding)",
                    impact_on_conclusion="疾病组与对照组完全在不同的技术批次/测序泳道中进行（如全部 Control 在 Batch 1，全部 Disease 在 Batch 2）。在数理上完全无法区分差异表达是由生物学疾病引起，还是由测序仪/反应批次噪声导致。",
                    sample_or_donor=", ".join([f"批次 {b}" for b in obs_df[b_col].unique()]),
                    step_or_location="Experimental Design / Batch Allocation",
                    minimal_fix=(
                        "# 完全混杂无法通过数学模型完全脱敏：\n"
                        "# 1. 严禁声称任何因果或生物学特异性差异表达；\n"
                        "# 2. 最优解：在同一批次中重新对部分样本进行平行测序；\n"
                        "# 3. 次优解：在文稿讨论中明确列为主要局限，并仅将表达方向与已有公共数据集（如 GSE 权威队列）一致的基因列为潜在候选。"
                    ),
                    evidence_data={"contingency_matrix": contingency.to_dict()},
                )
            )

    _record_metadata_checks(
        checks=checks,
        findings=findings,
        d_col=d_col,
        c_col=c_col,
        ct_col=ct_col,
        b_col=b_col,
        cond_donor_counts=cond_donor_counts,
    )
