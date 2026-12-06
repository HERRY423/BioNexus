"""Bounded lint rules for inspectable R export calls. Each hit carries its source."""
from __future__ import annotations

import re
from pathlib import Path

from bionexus.analysis_audit import _strip_code_comments
from bionexus.de.models import DEFinding, FindingCategory, FindingSeverity


def native_r_findings(path: Path) -> list[DEFinding]:
    if path.suffix.lower() != ".r":
        return []
    code = _strip_code_comments(path.read_text(encoding="utf-8-sig"))
    findings = []

    def record(match: re.Match, rule: str, category: FindingCategory, label: str, impact: str, remedy: str) -> None:
        line = code.count("\n", 0, match.start()) + 1
        findings.append(DEFinding(rule_id=rule, severity=FindingSeverity.HIGH_IMPACT, category=category,
            title=label, impact_on_conclusion=impact, step_or_location=f"{path.name}:{line}",
            minimal_fix=remedy, evidence_data={"code": match.group(0).strip()[:240]}))

    for call in re.finditer(r"\bFindMarkers\s*\(\s*(?:object\s*=\s*)?(\w+)\s*,([^()]*)\)", code):
        options = call.group(2)
        by_condition = bool(re.search(r"""group\.by\s*=\s*["'](?:condition|group|treatment|stim|disease)["']""", options, re.I))
        target = re.escape(call.group(1))
        earlier = code[:call.start()]
        if not by_condition and "group.by" not in options:
            identity = re.findall(rf"""Idents\(\s*{target}\s*\)\s*<-\s*["']([\w.]+)["']""", earlier)
            if identity:
                active = identity[-1]
                by_condition = bool(re.fullmatch("condition|treatment|stim|disease|group", active, re.I))
                mix = re.search(rf"""{target}[$]{re.escape(active)}\s*<-\s*paste\([^\n]*{target}[$](?:condition|stim|treatment|disease)\s*,\s*sep\s*=\s*["']([^"']+)["']""", earlier)
                levels = dict(re.findall(r"""ident\.([12])\s*=\s*["']([^"']+)["']""", options))
                if mix and len(levels) == 2:
                    left = levels["1"].rpartition(mix.group(1))
                    right = levels["2"].rpartition(mix.group(1))
                    by_condition = bool(left[1] and left[0] == right[0] and left[-1] != right[-1])
        method = re.search(r"""test\.use\s*=\s*["']([^"']+)["']""", options)
        if by_condition and (not method or method.group(1).lower() in {"wilcox", "wilcox_limma", "t"}):
            aggregated = re.search(rf"\b{target}\s*(?:<-|=)\s*(?:Seurat::)?AggregateExpression\s*\([^;]*?group\.by\s*=\s*(?:c\()?[^;\n]*donor", code[:call.start()])
            if not aggregated:
                record(call, "BFA-001", FindingCategory.PSEUDOREPLICATION, "Seurat 按细胞比较处理条件",
                       "若此调用生成结果表，同一供体的细胞被作为独立观测比较。", "按供体拟合预定的处理对比。")
    # Direct p.adjust(p[p < cutoff]) or p.adjust(table$p[table$p < cutoff]).
    for call in re.finditer(r"\bp\.adjust\s*\(\s*([\w.]+(?:\$[\w.]+)?)\s*\[\s*\1\s*<\s*(?:0?\.\d+|1e-\d+)\s*\]", code, re.I):
        record(call, "BFA-FAMILY", FindingCategory.FDR_AND_TESTING, "先按同一 P 值筛选，再对剩余结果校正",
               "校正的分母遗漏了已检验的基因，显著性筛选重复使用了同一批数据。", "按事先定义的完整检验集合校正，再筛选显著基因。")
    # Verify that the actual mask consumed by the matrix is the inverse of filterByExpr.
    for mask in re.finditer(r"(?m)^\s*(\w+)\s*<-\s*(?:edgeR::)?filterByExpr\s*\(\s*(\w+)\b[^\n]*\)\s*$", code):
        name, matrix = (re.escape(x) for x in mask.groups())
        use = re.match(rf"\s*{matrix}\s*<-\s*{matrix}\s*\[\s*!\s*{name}\s*,", code[mask.end():])
        if use:
            record(mask, "BFA-FILTER", FindingCategory.FDR_AND_TESTING, "表达过滤保留了反向基因集合",
                   "过滤掩码取反后进入模型，实际保留的是不满足表达量要求的基因。", "使用正向 filterByExpr 掩码重新拟合并报告受检基因数。")
        else:
            ignored = re.match(rf"\s*(?:\w+\s*<-\s*)?(?:edgeR::)?(?:estimateDisp|glmQLFit)\s*\(\s*{matrix}\s*,", code[mask.end():])
            if ignored:
                record(mask, "BFA-FILTER", FindingCategory.FDR_AND_TESTING, "已计算的基因过滤掩码未用于紧接的拟合",
                       "原计数矩阵直接传给拟合函数，所列过滤步骤没有作用于受检基因集合。", "在拟合前应用表达过滤掩码，并记录受检基因数。")
    return findings
