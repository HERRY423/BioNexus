"""
DE Audit Engine orchestrator and top-level execution interface.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Union

from bionexus.de.adapters import export_format, resolve_roles, result_columns
from bionexus.de.binding import (
    _audit_claim_vs_table_facts,
    _collect_execution_record,
    _execution_json_object,
    _verify_execution_binding,
)
from bionexus.de.guidance import guidance
from bionexus.de.models import (
    CheckRecord,
    CheckStatus,
    ClaimScopeBoundary,
    DEAuditResult,
    DEFinding,
    ExecutionRecord,
    FindingCategory,
    FindingSeverity,
    PIDecisionItem,
)
from bionexus.de.parsers import (
    _extract_de_from_anndata_uns,
    _has_unique_cell_ids,
    _load_anndata,
    _load_dataframe,
)
from bionexus.de.policy import (
    _compute_overall_status,
    _determine_claim_boundary,
    _set_check_status,
)
from bionexus.de.rules import (
    _audit_code,
    _audit_de_table,
    _audit_expression_matrix,
    _audit_metadata,
    _record_metadata_checks,
)
from bionexus.de_audit_extract import extract_rank_genes_groups

if TYPE_CHECKING:
    import pandas as pd
else:
    try:
        import pandas as pd
    except ImportError:
        pd = None

logger = logging.getLogger(__name__)


class DEAuditEngine:
    """Multi-Donor Single-Cell Differential Expression Evidence Auditor."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config = config or {}
        self.min_donors_required = self.config.get("min_donors_required", 3)
        self.min_cells_per_donor = self.config.get("min_cells_per_donor", 20)
        self.dominance_threshold = self.config.get("dominance_threshold", 0.70)
        self.fdr_threshold = self.config.get("fdr_threshold", 0.05)
        self.power_parameters = self.config.get("power_parameters", {})
        allowed = {"n_tests", "n_true_effects", "target_power", "mean_count_per_cell", "dispersion", "sequencing_depth_factor"}
        if not isinstance(self.power_parameters, dict) or set(self.power_parameters) - allowed:
            raise ValueError(f"power_parameters must be a mapping with keys from {sorted(allowed)}")
        if "metadata_rows_are_cells" in self.config and type(self.config["metadata_rows_are_cells"]) is not bool:
            raise ValueError("metadata_rows_are_cells must be a boolean")

    def audit(
        self,
        *,
        adata: Any = None,
        adata_path: Optional[Union[str, Path]] = None,
        de_table: Optional[Union[pd.DataFrame, str, Path]] = None,
        sample_metadata: Optional[Union[pd.DataFrame, str, Path]] = None,
        code_path: Optional[Union[str, Path]] = None,
        claim_text: Optional[str] = None,
        donor_col: Optional[str] = None,
        condition_col: Optional[str] = None,
        cell_type_col: Optional[str] = None,
        batch_col: Optional[str] = None,
        execution_record: Optional[Union[Dict[str, Any], ExecutionRecord, str, Path]] = None,
        claim_contract: Optional[Union[str, Path]] = None,
        alternative_plan: Optional[Union[str, Path]] = None,
        alternative_runs: Optional[Union[str, Path]] = None,
        selection_history: Optional[Union[str, Path]] = None,
        selection_expected_head: Optional[str] = None,
        case: Optional[str] = None,
        reference: Optional[str] = None,
        cell_type: Optional[str] = None,
        declared_factors: Sequence[str] = (),
    ) -> DEAuditResult:
        """Run the 5-pillar differential expression evidence audit."""
        findings: List[DEFinding] = []
        checks: List[CheckRecord] = []
        pi_decisions: List[PIDecisionItem] = []
        cohort_summary: Dict[str, Any] = {}
        cols_used: Dict[str, str] = {}
        rgg_params: Dict[str, Any] = {}
        supplied = any(
            x is not None
            for x in (adata, adata_path, de_table, sample_metadata, code_path, claim_text, execution_record,
                      claim_contract, alternative_plan, alternative_runs, selection_history, selection_expected_head)
        )

        # 1. Resolve AnnData object if provided
        if adata is None and adata_path is not None:
            adata = self._load_anndata(adata_path)

        # 2. Extract or resolve sample/cell metadata
        obs_df: Optional[pd.DataFrame] = None
        if adata is not None and hasattr(adata, "obs"):
            obs_df = adata.obs
            if obs_df is not None:
                cohort_summary["n_cells"] = len(obs_df)
        elif sample_metadata is not None:
            obs_df = _load_dataframe(sample_metadata, metadata=True)
            cohort_summary["n_metadata_rows"] = len(obs_df)
            if _has_unique_cell_ids(obs_df):
                cohort_summary["n_cells"] = len(obs_df)

        # 3. Resolve DE results table. Parse failure is a check outcome, not an empty pass.
        de_df: Optional[pd.DataFrame] = None
        de_parse_error: Optional[str] = None
        de_source = "none"
        if de_table is not None:
            de_df = self._load_dataframe(de_table)
            de_source = "de_table"
            if de_df is None or (pd is not None and de_df.empty):
                de_df = None
                de_source = "none"
        elif adata is not None and hasattr(adata, "uns") and "rank_genes_groups" in adata.uns:
            extracted = extract_rank_genes_groups(adata)
            rgg_params = dict(extracted.params or {})
            de_source = extracted.source or "rank_genes_groups"
            if extracted.error:
                de_parse_error = extracted.error
                de_df = None
                findings.append(
                    DEFinding(
                        rule_id="BFA-PARSE",
                        severity=FindingSeverity.HIGH_IMPACT,
                        category=FindingCategory.FDR_AND_TESTING,
                        title="差异表达结果解析失败 (rank_genes_groups parse failure)",
                        impact_on_conclusion=(
                            "adata.uns['rank_genes_groups'] 存在但未能按 Scanpy 官方结构读取基因标识与统计量。"
                            "不得将空表当作已检查的阴性结果。"
                        ),
                        step_or_location="adata.uns['rank_genes_groups']",
                        minimal_fix="使用 scanpy.get.rank_genes_groups_df(adata) 导出完整基因名、pvals、pvals_adj、logfoldchanges 后再审计。",
                        evidence_data={"parse_error": extracted.error, "source": extracted.source},
                    )
                )
            else:
                de_df = extracted.frame

        condition_report = None
        if claim_contract is not None:
            from bionexus.de.conditions import CONFLICT, SAT, UNKNOWN, verify_de_claim_conditions

            try:
                condition_report = verify_de_claim_conditions(
                    claim_contract, de_table=de_table,
                    sample_metadata=obs_df if adata is not None else sample_metadata,
                )
                for claim in condition_report["claims"]:
                    status = claim["status"]
                    checks.append(CheckRecord(
                        check_id=f"claim_conditions:{claim['claim']['claim_id']}",
                        title="声明成立条件的可执行验证",
                        status=(CheckStatus.ASSESSED if status == SAT else
                                CheckStatus.MISSING_EVIDENCE if status == UNKNOWN else CheckStatus.ISSUE_FOUND),
                        summary=f"{claim['canonical_statement']} [{status}]", required_for_pass=True,
                    ))
                    if status not in (SAT, UNKNOWN):
                        findings.append(DEFinding(
                            rule_id="BFA-009", severity=FindingSeverity.HIGH_IMPACT,
                            category=FindingCategory.CLAIM_BOUNDARY,
                            title="声明前提冲突" if status == CONFLICT else "声明必要前提不满足",
                            impact_on_conclusion=claim["canonical_statement"],
                            claim_affected=claim["claim"]["claim_id"],
                            minimal_fix="查看逐项条件及修复要求；仍可保留已验证的较窄表述。",
                            evidence_data=claim,
                        ))
            except (OSError, ValueError, TypeError) as exc:
                checks.append(CheckRecord(
                    check_id="claim_conditions", title="声明成立条件的可执行验证",
                    status=CheckStatus.PARSE_FAILED, required_for_pass=True,
                    summary=f"无法读取或验证声明合同：{exc}",
                ))

        analysis = condition_report["analysis"] if condition_report else {}
        for requested, key in ((case, "numerator"), (reference, "denominator"), (cell_type, "cell_type")):
            if requested is not None and key in analysis and requested != analysis[key]:
                raise ValueError(f"Explicit {key} differs from the claim contract")
        case = analysis.get("numerator", case)
        reference = analysis.get("denominator", reference)
        cell_type = analysis.get("cell_type", cell_type)
        if (case is None) != (reference is None) or (case is not None and case == reference):
            raise ValueError("Supply both case and reference as distinct condition levels")


        if case is not None or cell_type is not None:
            cohort_summary["replicate_scope"] = {"case": case, "reference": reference, "cell_type": cell_type}

        # 4. Infer metadata column mappings
        d_col = c_col = ct_col = b_col = None
        if obs_df is not None:
            cols = list(obs_df.columns)
            contract_columns = condition_report["metadata_columns"] if condition_report else {}
            for requested, key in ((donor_col, "donor"), (condition_col, "condition")):
                if requested and key in contract_columns and requested != contract_columns[key]:
                    raise ValueError(f"Explicit {key} column differs from the claim contract")
            roles, notes = resolve_roles(obs_df, {"donor": donor_col or (contract_columns.get("donor") if contract_columns.get("donor") in cols else None),
                "condition": condition_col or (contract_columns.get("condition") if contract_columns.get("condition") in cols else None),
                "cell_type": cell_type_col, "batch": batch_col}, self.config.get("confirm_metadata"))
            d_col, c_col, ct_col, b_col = (roles[r] for r in ("donor", "condition", "cell_type", "batch"))
            for note in notes:
                checks.append(CheckRecord(check_id="column_" + note.split(":")[0], title="元数据列映射",
                    status=CheckStatus.MISSING_EVIDENCE, summary=note, required_for_pass=note.startswith(("donor:", "condition:"))))

            for requested in (donor_col, condition_col, cell_type_col, batch_col):
                if requested is not None and requested not in cols:
                    raise ValueError(f"Metadata column {requested!r} is absent from the audit input")
            # A contract can describe a different file. Preserve its binding conflict
            # in the report and leave absent metadata columns unmeasured.
            d_col = d_col if d_col in cols else None
            c_col = c_col if c_col in cols else None
            if d_col:
                cols_used["donor"] = d_col
            if c_col:
                cols_used["condition"] = c_col
                cohort_summary["condition_key"] = c_col
            if ct_col:
                cols_used["cell_type"] = ct_col
            if b_col:
                cols_used["batch"] = b_col
                cohort_summary["batch_key"] = b_col

            row_unit = self.config.get("metadata_rows_are_cells")
            if adata is not None or "n_cells" in cohort_summary:
                row_unit = True
            elif row_unit is None and isinstance(sample_metadata, (str, Path)):
                row_unit = False
            self._audit_metadata(
                obs_df=obs_df,
                d_col=d_col,
                c_col=c_col,
                ct_col=ct_col,
                b_col=b_col,
                findings=findings,
                pi_decisions=pi_decisions,
                cohort_summary=cohort_summary,
                checks=checks,
                case=case, reference=reference, cell_type=cell_type,
                rows_are_cells=row_unit,
            )
        else:
            checks.append(
                CheckRecord(
                    check_id="donor_replicates",
                    title="供体/生物学重复设计",
                    status=CheckStatus.MISSING_EVIDENCE,
                    summary="未提供样本表或 adata.obs，无法检查供体重复。",
                    required_for_pass=True,
                )
            )
            checks.append(
                CheckRecord(
                    check_id="batch_confounding",
                    title="批次与组别混杂",
                    status=CheckStatus.MISSING_EVIDENCE,
                    summary="未提供样本设计，批次混杂未评估。",
                    required_for_pass=False,
                )
            )
            checks.append(
                CheckRecord(
                    check_id="donor_imbalance",
                    title="供体细胞贡献失衡",
                    status=CheckStatus.MISSING_EVIDENCE,
                    summary="未提供细胞级元数据，供体失衡未评估。",
                    required_for_pass=False,
                )
            )

        # 5. Matrix-level audits
        if adata is not None:
            self._audit_expression_matrix(adata, findings, checks)
        else:
            checks.append(
                CheckRecord(
                    check_id="input_count_type",
                    title="原始整数计数层",
                    status=CheckStatus.MISSING_EVIDENCE,
                    summary="未提供表达矩阵，计数层未评估。",
                    required_for_pass=False,
                )
            )

        # Collect method facts before interpreting the probability columns.
        if code_path is not None:
            self._audit_code(code_path, findings, checks)
        else:
            checks.append(
                CheckRecord(
                    check_id="analysis_code",
                    title="分析脚本/笔记本",
                    status=CheckStatus.MISSING_EVIDENCE,
                    summary="未提供分析脚本，静态方法学调用未评估。",
                    required_for_pass=False,
                )
            )

        execution = self._collect_execution_record(
            de_df=de_df,
            de_source=de_source,
            rgg_params=rgg_params,
            code_path=code_path,
            findings=findings,
            supplied_execution=execution_record, condition_key=c_col,
        )

        # 6. DE table audits
        detected = ""
        if de_parse_error and de_source != "none":
            checks.append(
                CheckRecord(
                    check_id="de_results",
                    title="差异表达结果表",
                    status=CheckStatus.PARSE_FAILED,
                    summary=de_parse_error,
                    required_for_pass=True,
                )
            )
            checks.append(
                CheckRecord(
                    check_id="fdr_and_testing",
                    title="FDR / 多重检验",
                    status=CheckStatus.PARSE_FAILED,
                    summary="结果表解析失败，FDR 未评估。",
                    required_for_pass=True,
                )
            )
        elif de_df is not None and not (pd is not None and de_df.empty):
            checks.append(
                CheckRecord(
                    check_id="de_results",
                    title="差异表达结果表",
                    status=CheckStatus.ASSESSED,
                    summary=f"已读取 {len(de_df)} 行差异表达结果（来源: {de_source}）。",
                    required_for_pass=True,
                )
            )
            detected = "Scanpy rank_genes_groups" if de_source != "de_table" else export_format(de_df)
            fields = result_columns(de_df)
            checks.append(CheckRecord(check_id="input_adapter", title="DE 输入格式与列映射", status=CheckStatus.ASSESSED,
                summary=f"{detected} | {fields}", required_for_pass=False))
            if not fields.get("pvalue"):
                checks.append(CheckRecord(check_id="raw_p_column", title="原始 P 值列", status=CheckStatus.MISSING_EVIDENCE,
                    summary=f"找不到原始 P 值列。请导出 p_val、pvals、PValue 或 pvalue。实际列 {list(de_df.columns)}",
                    required_for_pass=True))
            self._audit_de_table(
                de_df, findings, pi_decisions, checks, claim_text=claim_text,
                structured_claims=[item["claim"] for item in condition_report["claims"]] if condition_report else None,
                adjustment_method=execution.fdr_method,
            )
            if adata is not None:
                from bionexus.de.rules.matrix_rules import _audit_lfc_concordance

                cohort_summary["lfc_concordance"] = _audit_lfc_concordance(
                    adata, de_df, findings, checks, d_col=d_col, c_col=c_col, ct_col=ct_col,
                    cell_type=cell_type, case=case, ref=reference, min_cells_per_donor=self.min_cells_per_donor,
                    rgg_params=rgg_params if de_source != "de_table" else None,
                )
        else:
            checks.append(
                CheckRecord(
                    check_id="de_results",
                    title="差异表达结果表",
                    status=CheckStatus.MISSING_EVIDENCE,
                    summary=de_parse_error or "未提供 DE 表或可解析的 rank_genes_groups。",
                    required_for_pass=True,
                )
            )
            checks.append(
                CheckRecord(
                    check_id="fdr_and_testing",
                    title="FDR / 多重检验",
                    status=CheckStatus.MISSING_EVIDENCE,
                    summary="无差异表达结果，FDR 未评估。",
                    required_for_pass=True,
                )
            )

        if execution.cell_level_condition_test and not any(f.rule_id == "BFA-001" and f.category == FindingCategory.PSEUDOREPLICATION for f in findings):
            findings.append(
                DEFinding(
                    rule_id="BFA-001",
                    severity=FindingSeverity.BLOCKER,
                    category=FindingCategory.PSEUDOREPLICATION,
                    title="执行记录显示细胞级条件差异检验 (Cell-level condition DE)",
                    impact_on_conclusion=(
                        f"执行记录显示 method={execution.method}，"
                        "该检验将细胞视为独立重复。"
                    ),
                    step_or_location="adata.uns['rank_genes_groups']['params']" if rgg_params else "execution_record",
                    minimal_fix="按 (donor, cell_type, condition) 聚合原始计数后使用 DESeq2 / edgeR / limma-voom，或使用含供体随机效应的 dream / NEBULA 混合模型。",
                    evidence_data={"method": execution.method, "params": rgg_params},
                )
            )
            self._set_check_status(
                checks,
                "de_results",
                CheckStatus.ISSUE_FOUND,
                f"执行记录为细胞级方法 {execution.method}，不能支持群体推断。",
            )

        # 8. Check Analysis Execution & Artifact Binding (Format Recognized -> Analysis Fact Verified)
        is_donor_execution_verified = self._verify_execution_binding(
            execution=execution,
            supplied_execution=execution_record,
            de_table=de_table,
            de_df=de_df,
            obs_df=obs_df,
            cohort_summary=cohort_summary,
            findings=findings,
            checks=checks,
            sample_metadata_source=sample_metadata,
        )

        # Decouple BFA-001c when donor execution binding is verified and p > 0
        if is_donor_execution_verified:
            for f in findings:
                if f.rule_id == "BFA-001c":
                    min_p_val = f.evidence_data.get("min_p", 0.0) if f.evidence_data else 0.0
                    if min_p_val > 0.0:
                        f.severity = FindingSeverity.ADVISORY
                        f.impact_on_conclusion = (
                            f"有 {f.evidence_data.get('tiny_p_count', 0)} 条结果的 P 值低于 1e-100（最小值 {min_p_val:.2e}）。"
                            "本次核对到与结果匹配的供体级执行记录，这条发现已降为审阅提示。判断差异有多大，还需查看效应量。"
                        )

        # 9. Targeted User Scientific Claim Audit (Analysis Fact Verified -> Specific Claim Supported)
        if claim_text and str(claim_text).strip():
            self._audit_claim_vs_table_facts(
                claim_text=str(claim_text).strip(),
                de_df=de_df,
                findings=findings,
                checks=checks,
            )
            try:
                from bionexus.claim_semantics import (
                    DeterministicClaimParser,
                    DeterministicWarrantEngine,
                    EvidenceProfile,
                )
                claim_ir = DeterministicClaimParser.parse(str(claim_text).strip(), claim_id="CLAIM-USER-DE")
                reps_count = min(cohort_summary.get("conditions", {}).values(), default=0)
                has_observational = bool(de_df is not None and not de_df.empty)

                ev_profile = EvidenceProfile(
                    observational_data=has_observational,
                    biological_replicates_count=reps_count,
                    pseudobulk_aggregated=is_donor_execution_verified,
                    confound_controls=[],
                    perturbation=False,
                    clinical_ground_truth=False,
                    regulatory_certification=False,
                    causal_identification_status="UNASSESSED",
                )

                warrant_res = DeterministicWarrantEngine.evaluate(claim_ir, ev_profile)
                if claim_ir.generalization_scope.value == "population_general":
                    checks.append(CheckRecord(
                        check_id="claim_population_transport", title="总体外推证据",
                        status=CheckStatus.MISSING_EVIDENCE, required_for_pass=True,
                        summary="供体数与 DE 结果不能证明目标总体代表性；总体外推需要独立的抽样与适用域审阅。",
                    ))
                if warrant_res.is_fully_warranted:
                    checks.append(
                        CheckRecord(
                            check_id="claim_targeted_warrant",
                            title="科学声明定向审计",
                            status=CheckStatus.ASSESSED,
                            summary=f"声明符合当前证据支持边界：{warrant_res.epistemic_summary}",
                            required_for_pass=False,
                        )
                    )
                else:
                    gap_str = ", ".join(warrant_res.evidence_gaps) if warrant_res.evidence_gaps else "缺乏因果扰动或临床实证"
                    findings.append(
                        DEFinding(
                            rule_id="BFA-008",
                            severity=FindingSeverity.HIGH_IMPACT,
                            category=FindingCategory.CLAIM_BOUNDARY,
                            title="科学声明超出证据边界 (Claim Exceeds Evidence Ceiling)",
                            impact_on_conclusion=(
                                f"用户提交的具体声明 '{claim_text}' 断言了超出当前证据上限的结论 "
                                f"（请求类别: {warrant_res.requested_claim_class}，证据上限: {warrant_res.evidence_ceiling}）。"
                                f"缺失关键证据: {gap_str}。"
                            ),
                            step_or_location="User Claim Text Audit",
                            claim_affected=str(claim_text),
                            minimal_fix="修改文稿声明，仅陈述为已观察到的转录组差异表达关联，不得在无扰动实验或临床金标准时断言因果靶点。",
                            evidence_data=warrant_res.to_dict(),
                        )
                    )
                    checks.append(
                        CheckRecord(
                            check_id="claim_targeted_warrant",
                            title="科学声明定向审计",
                            status=CheckStatus.ISSUE_FOUND,
                            summary=f"声明超出证据边界：{warrant_res.epistemic_summary} (缺失: {gap_str})",
                            required_for_pass=True,
                        )
                    )
            except Exception as exc:
                logger.warning("Targeted claim audit encountered exception: %s", exc)
                checks.append(CheckRecord(
                    check_id="claim_targeted_warrant", title="科学声明定向审计",
                    status=CheckStatus.PARSE_FAILED, required_for_pass=True,
                    summary="声明审阅失败，无法判定证据是否支持该声明；必须复核，不能按通过处理。",
                ))

        alternative_report = None
        if alternative_plan is not None or alternative_runs is not None:
            from bionexus.de.alternatives import evaluate_alternative_plan

            try:
                if alternative_plan is None:
                    raise ValueError("Alternative results require a frozen plan")
                alternative_report = evaluate_alternative_plan(
                    alternative_plan, alternative_runs, claim_contract=claim_contract, de_table=de_table,
                    sample_metadata=obs_df if adata is not None else sample_metadata,
                )
                checks.append(CheckRecord(
                    check_id="alternative_analysis_coverage", title="合理替代分析覆盖",
                    status=CheckStatus.ASSESSED if alternative_report["complete"] else CheckStatus.MISSING_EVIDENCE,
                    summary="所有分支均完成可比检查；稳健性请看逐项变化。" if alternative_report["complete"]
                    else "部分计划分支缺失、无效或不可估计；不可宣称完整稳健性。", required_for_pass=True,
                ))
                for item in alternative_report["claims"]:
                    if item["dependencies"]:
                        findings.append(DEFinding(
                            rule_id="BFA-010", severity=FindingSeverity.ADVISORY,
                            category=FindingCategory.CLAIM_BOUNDARY, title="结论对替代分析的依赖",
                            impact_on_conclusion=f"{item['claim_id']}: {item['status']}。原始结果与稳健性分别保留。",
                            claim_affected=item["claim_id"], evidence_data=item,
                            minimal_fix="按具体供体或分析选择报告变化；失去显著性不等于效应不存在。",
                        ))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                checks.append(CheckRecord(
                    check_id="alternative_analysis_coverage", title="合理替代分析覆盖",
                    status=CheckStatus.PARSE_FAILED, required_for_pass=True, summary=str(exc),
                ))

        from bionexus.de.selection import evaluate_selection_history
        selection_report = evaluate_selection_history()
        if selection_history is not None or selection_expected_head is not None:
            try:
                selection_report = evaluate_selection_history(
                    selection_history, expected_head=selection_expected_head, claim_contract=claim_contract,
                    alternative_plan=alternative_plan, de_table=de_table,
                    sample_metadata=obs_df if adata is not None else sample_metadata,
                )
                checks.append(CheckRecord(
                    check_id="selection_history", title="分析选择历史",
                    status=CheckStatus.ISSUE_FOUND if selection_report["status"] == "SELECTION_DEPENDENCE_RECORDED"
                    else CheckStatus.ASSESSED if selection_report["status"] == "PRE_RESULT_PLAN_RECORDED"
                    else CheckStatus.MISSING_EVIDENCE,
                    summary=f"{selection_report['status']}；确认性用途：{selection_report['confirmatory_use']}。",
                    required_for_pass=True,
                ))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                selection_report.update(status="INVALID_HISTORY", error=str(exc))
                checks.append(CheckRecord(
                    check_id="selection_history", title="分析选择历史", status=CheckStatus.PARSE_FAILED,
                    required_for_pass=True, summary=str(exc),
                ))

        from bionexus.de.measurements import assess_de_measurements
        evidence_assessment, design_warrants = assess_de_measurements(
            cohort=cohort_summary, execution=execution, bound=is_donor_execution_verified,
            declared=[*execution.declared_factors, *declared_factors], findings=findings, checks=checks,
            min_donors=self.min_donors_required, fdr=self.fdr_threshold,
            alternatives=alternative_report, selection_dependent=selection_report["status"] == "SELECTION_DEPENDENCE_RECORDED",
            claim_report=condition_report, table=de_df, power_parameters=self.power_parameters,
        )
        claim_boundary = self._determine_claim_boundary(
            findings, cohort_summary, claim_text, [c for c in checks if c.check_id != "selection_history"], execution
        )
        if selection_history is not None or selection_expected_head is not None:
            claim_boundary.prohibited_scope += " 不得把选择历史一致性写成已证实的预注册或确认性验证。"
            if selection_report["status"] == "SELECTION_DEPENDENCE_RECORDED":
                claim_boundary.allowed_scope += " 选择历史显示结果依赖的选择；在原有证据范围内按探索性结果披露，证据上限为 FRAGILE。"
                if claim_boundary.overall_maturity not in ("NOT_ASSESSED", "UNWARRANTED"):
                    claim_boundary.overall_maturity = "FRAGILE"
            else:
                claim_boundary.allowed_scope += " 确认性用途尚未由选择历史建立。"
        overall_status = self._compute_overall_status(findings, checks, execution, supplied)

        observed_types = obs_df[ct_col].dropna().unique() if ct_col and obs_df is not None else []
        cell_label = str(observed_types[0]) if len(observed_types) == 1 else "CELL_TYPE"
        levels = set(cohort_summary.get("conditions", {}))
        repair_reference = (rgg_params or {}).get("reference")
        test_levels = levels - {repair_reference}
        recorded_contrast = repair_reference in levels and len(test_levels) == 1
        for finding in findings:
            finding.guidance = guidance(finding, cohort_summary, cols_used, adata_path, de_table, sample_metadata,
                detected, cell_label,
                str(repair_reference) if recorded_contrast else "REFERENCE", str(next(iter(test_levels))) if recorded_contrast else "TEST")

        return DEAuditResult(
            overall_status=overall_status,
            findings=findings,
            checks=checks,
            execution_record=execution,
            claim_boundary=claim_boundary,
            pi_decisions=pi_decisions,
            cohort_summary=cohort_summary,
            metadata_columns_used=cols_used,
            evidence_assessment=evidence_assessment,
            design_warrants=design_warrants,
            claim_conditions=condition_report,
            alternative_analysis=alternative_report,
            selection_history=selection_report,
        )

    # --------------------------------------------------------------------------
    # Backward compatibility delegate methods
    # --------------------------------------------------------------------------

    def _audit_metadata(
        self,
        obs_df: pd.DataFrame,
        d_col: Optional[str],
        c_col: Optional[str],
        ct_col: Optional[str],
        b_col: Optional[str],
        findings: List[DEFinding],
        pi_decisions: List[PIDecisionItem],
        cohort_summary: Dict[str, Any],
        checks: List[CheckRecord],
        *,
        case: Optional[str] = None,
        reference: Optional[str] = None,
        cell_type: Optional[str] = None,
        rows_are_cells: Optional[bool] = None,
    ) -> None:
        _audit_metadata(
            obs_df=obs_df,
            d_col=d_col,
            c_col=c_col,
            ct_col=ct_col,
            b_col=b_col,
            findings=findings,
            pi_decisions=pi_decisions,
            cohort_summary=cohort_summary,
            checks=checks,
            case=case, reference=reference, cell_type=cell_type, rows_are_cells=rows_are_cells,
            dominance_threshold=self.dominance_threshold,
            min_donors_required=self.min_donors_required,
            min_cells_per_donor=self.min_cells_per_donor,
        )

    def _record_metadata_checks(
        self,
        checks: List[CheckRecord],
        findings: List[DEFinding],
        d_col: Optional[str],
        c_col: Optional[str],
        ct_col: Optional[str],
        b_col: Optional[str],
        cond_donor_counts: Dict[str, int],
    ) -> None:
        _record_metadata_checks(
            checks=checks,
            findings=findings,
            d_col=d_col,
            c_col=c_col,
            ct_col=ct_col,
            b_col=b_col,
            cond_donor_counts=cond_donor_counts,
        )

    def _audit_expression_matrix(
        self,
        adata: Any,
        findings: List[DEFinding],
        checks: List[CheckRecord],
    ) -> None:
        _audit_expression_matrix(adata, findings, checks)

    def _audit_de_table(
        self,
        de_df: pd.DataFrame,
        findings: List[DEFinding],
        pi_decisions: List[PIDecisionItem],
        checks: List[CheckRecord],
        claim_text: Optional[str] = None,
        structured_claims: Optional[List[Dict[str, Any]]] = None,
        adjustment_method: Optional[str] = None,
    ) -> None:
        _audit_de_table(
            de_df=de_df,
            findings=findings,
            pi_decisions=pi_decisions,
            checks=checks,
            fdr_threshold=self.fdr_threshold,
            claim_text=claim_text, structured_claims=structured_claims, adjustment_method=adjustment_method,
        )

    def _audit_code(
        self,
        code_path: Union[str, Path],
        findings: List[DEFinding],
        checks: List[CheckRecord],
    ) -> None:
        _audit_code(code_path, findings, checks)

    @staticmethod
    def _set_check_status(
        checks: List[CheckRecord],
        check_id: str,
        status: CheckStatus,
        summary: str,
    ) -> None:
        _set_check_status(checks, check_id, status, summary)

    def _collect_execution_record(
        self,
        de_df: Optional[pd.DataFrame],
        de_source: str,
        rgg_params: Dict[str, Any],
        code_path: Optional[Union[str, Path]],
        findings: List[DEFinding],
        supplied_execution: Optional[Union[Dict[str, Any], ExecutionRecord, str, Path]] = None,
        condition_key: Optional[str] = None,
    ) -> ExecutionRecord:
        return _collect_execution_record(
            de_df=de_df,
            de_source=de_source,
            rgg_params=rgg_params,
            code_path=code_path,
            findings=findings,
            supplied_execution=supplied_execution, condition_key=condition_key,
        )

    @staticmethod
    def _execution_json_object(pairs: List[tuple[str, Any]]) -> Dict[str, Any]:
        return _execution_json_object(pairs)

    def _verify_execution_binding(
        self,
        execution: ExecutionRecord,
        supplied_execution: Optional[Union[Dict[str, Any], ExecutionRecord, str, Path]],
        de_table: Optional[Union[pd.DataFrame, str, Path]],
        de_df: Optional[pd.DataFrame],
        obs_df: Optional[pd.DataFrame],
        cohort_summary: Dict[str, Any],
        findings: List[DEFinding],
        checks: List[CheckRecord],
        sample_metadata_source: Optional[Union[pd.DataFrame, str, Path]] = None,
    ) -> bool:
        return _verify_execution_binding(
            execution=execution,
            supplied_execution=supplied_execution,
            de_table=de_table,
            de_df=de_df,
            obs_df=obs_df,
            cohort_summary=cohort_summary,
            findings=findings,
            checks=checks,
            sample_metadata_source=sample_metadata_source,
        )

    def _audit_claim_vs_table_facts(
        self,
        claim_text: str,
        de_df: Optional[pd.DataFrame],
        findings: List[DEFinding],
        checks: List[CheckRecord],
    ) -> bool:
        return _audit_claim_vs_table_facts(
            claim_text=claim_text,
            de_df=de_df,
            findings=findings,
            checks=checks,
            fdr_threshold=self.fdr_threshold,
        )

    def _compute_overall_status(
        self,
        findings: List[DEFinding],
        checks: List[CheckRecord],
        execution: ExecutionRecord,
        supplied: bool,
    ) -> str:
        return _compute_overall_status(findings, checks, execution, supplied)

    def _determine_claim_boundary(
        self,
        findings: List[DEFinding],
        cohort_summary: Dict[str, Any],
        claim_text: Optional[str],
        checks: List[CheckRecord],
        execution: ExecutionRecord,
    ) -> ClaimScopeBoundary:
        return _determine_claim_boundary(
            findings=findings,
            cohort_summary=cohort_summary,
            claim_text=claim_text,
            checks=checks,
            execution=execution,
            fdr_threshold=self.fdr_threshold,
        )

    def _load_anndata(self, path: Union[str, Path]) -> Any:
        return _load_anndata(path)

    def _load_dataframe(self, obj: Union[pd.DataFrame, str, Path]) -> pd.DataFrame:
        return _load_dataframe(obj)

    def _extract_de_from_anndata_uns(self, adata: Any) -> pd.DataFrame:
        return _extract_de_from_anndata_uns(adata)


def audit_differential_expression(
    adata: Any = None,
    adata_path: Optional[Union[str, Path]] = None,
    de_table: Optional[Union[pd.DataFrame, str, Path]] = None,
    sample_metadata: Optional[Union[pd.DataFrame, str, Path]] = None,
    code_path: Optional[Union[str, Path]] = None,
    execution_record: Optional[Union[Dict[str, Any], ExecutionRecord, str, Path]] = None,
    claim_text: Optional[str] = None,
    donor_col: Optional[str] = None,
    condition_col: Optional[str] = None,
    cell_type_col: Optional[str] = None,
    batch_col: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
    claim_contract: Optional[Union[str, Path]] = None,
    alternative_plan: Optional[Union[str, Path]] = None,
    alternative_runs: Optional[Union[str, Path]] = None,
    selection_history: Optional[Union[str, Path]] = None,
    selection_expected_head: Optional[str] = None,
    case: Optional[str] = None,
    reference: Optional[str] = None,
    cell_type: Optional[str] = None,
    declared_factors: Sequence[str] = (),
) -> DEAuditResult:
    """
    Audit multi-donor single-cell differential expression for lab meeting, submission, or sharing.

    Parameters:
        adata: AnnData object in memory.
        adata_path: Path to .h5ad file.
        de_table: DataFrame or path to CSV/TSV containing DEG results.
        sample_metadata: DataFrame or path to sample sheet CSV/TSV.
        code_path: Path to analysis script (.py/.R) or Jupyter notebook (.ipynb).
        execution_record: Optional execution record dict, ExecutionRecord, or JSON path.
        claim_text: Free-text scientific claim statement to verify.
        donor_col: Column name identifying biological donors.
        condition_col: Column name identifying experimental conditions.
        cell_type_col: Column name identifying cell types / clusters.
        batch_col: Column name identifying technical batches.
        config: Custom audit parameters.
        claim_contract: Optional artifact-bound structured DE claim contract JSON.
        alternative_plan: Frozen alternative analysis plan.
        alternative_runs: Result-slot manifest bound to that plan.
        selection_history: Scoped host export of analysis choices and exposures.
        selection_expected_head: Optional independently retained history head.
        case, reference: Ordered contrast levels. Both must agree with any claim contract.
        cell_type: Target cell type for donor eligibility and count-direction checks.
        declared_factors: Evidence declarations to compare with measurements from the supplied artifacts.

    Returns:
        DEAuditResult with the 5 essential pillars for laboratory adoption.
    """
    engine = DEAuditEngine(config=config)
    return engine.audit(
        adata=adata,
        adata_path=adata_path,
        de_table=de_table,
        sample_metadata=sample_metadata,
        code_path=code_path,
        execution_record=execution_record,
        claim_text=claim_text,
        donor_col=donor_col,
        condition_col=condition_col,
        cell_type_col=cell_type_col,
        batch_col=batch_col,
        claim_contract=claim_contract,
        alternative_plan=alternative_plan,
        alternative_runs=alternative_runs,
        selection_history=selection_history,
        selection_expected_head=selection_expected_head,
        case=case, reference=reference, cell_type=cell_type, declared_factors=declared_factors,
    )


# Alias
audit_de = audit_differential_expression
