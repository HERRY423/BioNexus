"""
Analysis code and notebook static audit rules for differential expression.

Audits scripts/notebooks for cell-level DE calls, count layer misuse, and causality overclaims.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Union

from bionexus.de.models import (
    CheckRecord,
    CheckStatus,
    DEFinding,
    FindingCategory,
    FindingSeverity,
)

logger = logging.getLogger(__name__)


def _audit_code(
    code_path: Union[str, Path],
    findings: List[DEFinding],
    checks: List[CheckRecord],
) -> None:
    """Audit analysis scripts/notebooks for static scientific bugs using analysis_audit."""
    try:
        from bionexus.analysis_audit import audit_analysis
        from bionexus.de.rules.export_scripts import native_r_findings

        res = audit_analysis(code_path)
        native_hits = native_r_findings(Path(code_path))
    except Exception as exc:
        logger.info("Analysis code audit failed: %s", exc)
        checks.append(
            CheckRecord(
                check_id="analysis_code",
                title="分析脚本/笔记本",
                status=CheckStatus.PARSE_FAILED,
                summary=f"分析脚本无法审计：{exc}",
                required_for_pass=False,
            )
        )
        findings.append(
            DEFinding(
                rule_id="BFA-PARSE",
                severity=FindingSeverity.HIGH_IMPACT,
                category=FindingCategory.CLAIM_BOUNDARY,
                title="分析脚本解析失败",
                impact_on_conclusion="无法读取脚本/笔记本，不能把未检查的代码当作已通过。",
                step_or_location=str(code_path),
                minimal_fix="提供可解析的 .py / .ipynb / .R 源码后再审计。",
                evidence_data={"error": str(exc)},
            )
        )
        return

    findings.extend(native_hits)
    code_issue = bool(native_hits)
    for f in res.findings:
        if f.rule_id == "BFA-001" and not any(ef.rule_id == "BFA-001" and ef.category == FindingCategory.PSEUDOREPLICATION for ef in findings):
            code_issue = True
            findings.append(
                DEFinding(
                    rule_id=f.rule_id,
                    severity=FindingSeverity.BLOCKER,
                    category=FindingCategory.PSEUDOREPLICATION,
                    title="代码按细胞比较条件，可能造成伪重复",
                    impact_on_conclusion=(
                        "这段代码按条件比较细胞，未识别到供体级聚合。如果这张结果表来自该检验，"
                        "同一供体的细胞可能被算作独立重复，显著性就不足以支持供体层面的组间差异。"
                    ),
                    step_or_location=f"{Path(code_path).name} ({f.location})",
                    minimal_fix=(
                        "先核对生成这张表的模型。比较供体层面的差异时，可在各细胞类型内按供体和条件汇总原始计数，再拟合预定的对比，"
                        "也可使用考虑同一供体内细胞相关性的模型。细胞层面的排序可留作探索。"
                    ),
                    evidence_data={"code": f.evidence},
                )
            )
        elif f.rule_id == "BFA-002" and not any(ef.rule_id == "BFA-002" for ef in findings):
            code_issue = True
            findings.append(
                DEFinding(
                    rule_id=f.rule_id,
                    severity=FindingSeverity.BLOCKER,
                    category=FindingCategory.INPUT_COUNT_TYPE,
                    title=f.rule_name,
                    impact_on_conclusion=f.message,
                    step_or_location=f.location,
                    minimal_fix=f.remedy,
                )
            )
        elif f.rule_id == "BFA-011":
            code_issue = True
            findings.append(
                DEFinding(
                    rule_id=f.rule_id,
                    severity=FindingSeverity.HIGH_IMPACT,
                    category=FindingCategory.CLAIM_BOUNDARY,
                    title="文稿或代码注释过度声称因果机制 (Overclaimed Causality)",
                    impact_on_conclusion=f.message,
                    step_or_location=f.location,
                    minimal_fix=f.remedy,
                )
            )
    checks.append(
        CheckRecord(
            check_id="analysis_code",
            title="分析脚本/笔记本",
            status=CheckStatus.ISSUE_FOUND if code_issue else CheckStatus.ASSESSED,
            summary=(
                "静态审计发现问题。" if code_issue else "已检查分析脚本；静态规则未发现阻断性调用。"
            ),
            required_for_pass=False,
        )
    )
