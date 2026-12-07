"""Claims command handlers, extracted without changing command semantics."""


from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from bionexus.intent_router import RoutingStatus, route_scientific_intent


def handle_failures(args: argparse.Namespace) -> int:
    """Handle the 'failures' command (BNS-011): scientific failure taxonomy."""
    from bionexus.failures import (
        failure_modes_matrix,
        failure_to_dict,
        get_failure_mode,
        get_taxonomy_v1,
        list_failure_modes,
        taxonomy_summary,
    )

    action = getattr(args, "failures_action", "list")
    if action == "list":
        if args.json:
            print(json.dumps([failure_to_dict(m) for m in list_failure_modes()], indent=2))
            return 0
        summary = taxonomy_summary()
        print(f"\n=== BioNexus Scientific Failure Taxonomy (BNS-011): {summary['total_modes']} modes ===\n")
        print("| ID | Failure Mode | Category | Severity | Required Behavior | Benchmark Cases | Open Gap |")
        print("|---|---|---|---|---|---|---|")
        for m in list_failure_modes():
            gap = "**OPEN**" if m.open_gap else ""
            print(f"| `{m.failure_id}` | {m.name} | `{m.category}` | `{m.severity}` | {m.required_behavior.split(';')[0]} | {len(m.benchmark_cases)} | {gap} |")
        print(f"\nOpen gaps (no benchmark coverage yet): {', '.join(summary['open_gaps'])}\n")
        return 0

    elif action == "matrix":
        mat = failure_modes_matrix()
        if getattr(args, "json", False):
            print(json.dumps(mat, indent=2))
            return 0
        print("\n=== BioNexus Failure Taxonomy v1: Capability Mapping Matrix ===\n")
        print("| Capability | Total Modes | Critical Modes | Associated Failure Modes |")
        print("|---|---|---|---|")
        for cid, info in sorted(mat.items()):
            modes_str = ", ".join(f"`{fid}`" for fid in info["failure_mode_ids"])
            print(f"| `{cid}` | {info['failure_mode_count']} | {info['critical_count']} | {modes_str} |")
        print()
        return 0

    elif action == "taxonomy":
        tax = get_taxonomy_v1()
        if getattr(args, "json", False):
            print(json.dumps(tax, indent=2))
            return 0
        print(f"\n=== BioNexus Scientific Failure Taxonomy v1 ({tax['schema_version']}) ===\n")
        print(f"Total Modes: {tax['total_modes']}")
        for cat, fids in tax["categories"].items():
            print(f"  * Category `{cat}`: {', '.join(fids)}")
        print()
        return 0

    elif action == "show":
        try:
            mode = get_failure_mode(args.id)
        except KeyError as e:
            print(f"[ERROR] {e}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(failure_to_dict(mode), indent=2))
            return 0
        print(f"\n### {mode.failure_id}: {mode.name}\n")
        print(f"**Category**: `{mode.category}` | **Severity**: `{mode.severity}`\n")
        print(f"**Definition**: {mode.definition}\n")
        print(f"**Example**: {mode.example}\n")
        print(f"**Affected capabilities**: {', '.join(f'`{c}`' for c in mode.affected_capabilities)}\n")
        print(f"**Detection rule**: {mode.detection_rule}\n")
        print(f"**Required behavior**: {mode.required_behavior}\n")
        print(f"**Acceptable degradation**: {mode.acceptable_degradation}\n")
        print(f"**Benchmark cases**: {', '.join(f'`{c}`' for c in mode.benchmark_cases) or '*none (open gap)*'}\n")
        return 0
    return 0


def handle_ledger(args: argparse.Namespace) -> int:
    """Handle the 'ledger' command (BNS-012): claim-evidence ledger inspection."""
    from bionexus.ledger import ClaimLedger

    action = getattr(args, "ledger_action", "show")
    ledger = ClaimLedger.load(args.path)
    if action == "show":
        if args.json:
            print(json.dumps(ledger.to_dict(), indent=2))
            return 0
        print(f"\n=== Claim–Evidence Ledger: {args.path} ===\n")
        print(f"**Evidence refs**: {len(ledger.evidence)} | **Claims**: {len(ledger.claims)}\n")
        for cid, claim in ledger.claims.items():
            print(f"- **`{cid}`** [{claim.evidence_status}] {claim.statement}")
            if claim.supported_by:
                print(f"  - supported_by: {', '.join(claim.supported_by)}")
            if claim.contradicted_by:
                print(f"  - contradicted_by: {', '.join(claim.contradicted_by)}")
            if claim.depends_on:
                print(f"  - depends_on: {', '.join(claim.depends_on)}")
        print()
        return 0
    elif action == "jsonld":
        print(json.dumps(ledger.to_jsonld(), indent=2))
        return 0
    return 0


def handle_route(args: argparse.Namespace) -> int:
    """Handle the 'route' command for scientific intent routing."""
    meta = {}
    if getattr(args, "min_replicates", None) is not None:
        meta["min_replicates_per_condition"] = args.min_replicates
    if getattr(args, "is_normalized", False):
        meta["is_normalized"] = True
        meta["is_integer_like"] = False

    raw_factors = getattr(args, "factors", None)
    factors_list = [f.strip() for f in raw_factors.split(",") if f.strip()] if raw_factors else None

    raw_extras = getattr(args, "documented_extras", None)
    extras_list = [e.strip() for e in raw_extras.split(",") if e.strip()] if raw_extras else None

    decision = route_scientific_intent(
        query=args.query,
        data_path=args.data,
        data_metadata=meta,
        allow_degraded=args.allow_degraded,
        allow_frontier=getattr(args, "allow_frontier", False),
        research_purpose=getattr(args, "purpose", None),
        override_justification=getattr(args, "override_justification", ""),
        lab_policy=getattr(args, "lab_policy", None),
        evidence_factors=factors_list,
        claim_context=getattr(args, "claim_class", None),
        documented_extras=extras_list,
    )

    if args.json:
        print(json.dumps(decision.to_dict(), indent=2))
        return 0 if decision.status == RoutingStatus.PERMITTED else 1

    print("\n=== BioNexus Scientific Intent Routing Decision ===")
    from bionexus.evidence_contract import contract_text
    print(contract_text(decision.to_dict()["evidence_contract"]))
    print(f'**Query**: "{args.query}"')
    print(f"**Routing Status**: `{decision.status.value}`")
    if decision.matched_capability:
        print(
            f"**Matched Capability**: `{decision.matched_capability.id}` ({decision.matched_capability.display_name})"
        )
        print(f"**Target Skill**: `{decision.target_skill}`")
    print(f"**Rationale**: {decision.rationale}\n")

    if decision.status == RoutingStatus.PERMITTED:
        print("[PERMITTED] Preflight conditions satisfied under supplied metadata; scientific validity is not established.")
        if decision.recommended_script:
            print(f"  - Recommended Script: `{decision.recommended_script}`")
        if decision.recommended_command:
            print(f"  - Recommended Command: `{decision.recommended_command}`")
        return 0

    elif decision.status == RoutingStatus.NEEDS_DATA:
        print("[NEEDS DATA] Additional scientific metadata or inputs required:")
        for req in decision.missing_data_requests:
            print(f"  * {req}")
        return 2

    elif decision.status == RoutingStatus.ABSTAIN:
        print("[ABSTAIN / REFUSED] Analysis is scientifically invalid or prohibited:")
        for v in decision.violations:
            print(f"  - {v}")
        print("\nActionable Scientific Remedies:")
        for r in decision.remedies:
            print(f"  * {r}")
        return 1

    elif decision.status == RoutingStatus.EXPERIMENTAL_CAPABILITY_REQUIRES_OPT_IN:
        print("[FRONTIER] Frontier capability detected — execution requires explicit opt-in:")
        for v in decision.violations:
            print(f"  - {v}")
        print("\nRemedy:")
        for r in decision.remedies:
            print(f"  * {r}")
        return 1

    elif decision.status == RoutingStatus.DEGRADED_ADVISORY:
        print("[DEGRADED ADVISORY] Execution permitted via Grade C heuristic fallback:")
        for v in decision.violations:
            print(f"  - {v}")
        return 0

    return 0


def handle_audit_claims(args: argparse.Namespace) -> int:
    """Audit text or report artifact for prohibited scientific claims."""
    from bionexus.claim_checker import audit_prohibited_claims

    target = args.target
    p = Path(target)
    if p.exists() and p.is_file():
        content = p.read_text(encoding="utf-8")
    else:
        content = target

    res = audit_prohibited_claims(
        content,
        capability_id=getattr(args, "capability", None),
    )

    if getattr(args, "json", False):
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.passed else 1

    print("\n=== BioNexus Prohibited Claims Audit ===")
    if res.passed:
        print("[PASS] Zero prohibited scientific claims detected.")
        return 0
    else:
        print(f"[FAIL] Detected {res.violation_count} prohibited claim violation(s):")
        for i, v in enumerate(res.violations, start=1):
            print(f'  {i}. [{v.violation_type.value}] Matched: "{v.matched_text}"')
            print(f"     Rule: {v.rule_description}")
            print(f"     Remedy: {v.remedy}")
        return 1


def handle_parse_claim(args: argparse.Namespace) -> int:
    """Parse natural language scientific claim into canonical ScientificClaimIR (BNS-017)."""
    from bionexus.claim_semantics import DeterministicClaimParser

    target = args.claim
    p = Path(target)
    if p.exists() and p.is_file():
        content = p.read_text(encoding="utf-8")
    else:
        content = target

    sentences = [s.strip() for s in re.split(r"[.\n\r]+", content) if len(s.strip()) > 3]
    parsed_claims = [DeterministicClaimParser.parse(s).to_dict() for s in sentences]

    if getattr(args, "json", False) or len(parsed_claims) > 1:
        print(json.dumps(parsed_claims if len(parsed_claims) > 1 else parsed_claims[0], indent=2))
        return 0

    ir = parsed_claims[0]
    print("\n=== BioNexus Scientific Claim IR (BNS-017) ===")
    print(f"Claim ID:          {ir['claim_id']}")
    print(f"Source Text:       \"{ir['source_text']}\"")
    print(f"Subject Entity:    {ir['subject_entity']['name']} (Features: {ir['subject_entity']['features']})")
    print(f"Object Entity:     {ir['object_entity']['name'] if ir['object_entity'] else 'None'}")
    print(f"Relationship:      {ir['relationship']}")
    print(f"Directionality:    {ir['direction']}")
    print(f"Population Scope:  {ir['population_scope'] or 'unspecified'} ({ir['generalization_scope']})")
    print(f"Association Type:  {ir['association_type']}")
    print(f"Causal Strength:   {ir['causal_strength']}")
    print(f"Mechanism Depth:   {ir['mechanism_depth']}")
    print(f"Claim Class:       {ir['claim_class']}")
    print(f"Qualifiers:        {ir['qualifiers'] or 'none'}")
    print(f"Negated:           {ir['negated']}")
    return 0


def handle_warrant_claim(args: argparse.Namespace) -> int:
    """Evaluate scientific claim against EvidenceProfile using Deterministic Warrant Engine (BNS-017)."""
    from bionexus.claim_semantics import DeterministicClaimParser, DeterministicWarrantEngine, EvidenceProfile

    target = args.claim
    p = Path(target)
    if p.exists() and p.is_file():
        content = p.read_text(encoding="utf-8")
    else:
        content = target

    ev_profile = EvidenceProfile()
    if getattr(args, "evidence_json", None):
        ep = Path(args.evidence_json)
        if ep.exists():
            data = json.loads(ep.read_text(encoding="utf-8"))
            ev_profile = EvidenceProfile(**data)

    if getattr(args, "spatial", False):
        ev_profile.spatial_colocalization = True
    if getattr(args, "ligand_receptor", False):
        ev_profile.ligand_receptor_inference = True
    if getattr(args, "perturbation", False):
        ev_profile.perturbation = True
    if getattr(args, "replicates", 0) > 0:
        ev_profile.biological_replicates_count = args.replicates
        ev_profile.pseudobulk_aggregated = True

    claim_ir = DeterministicClaimParser.parse(content)
    res = DeterministicWarrantEngine.evaluate(claim_ir, ev_profile)

    if getattr(args, "json", False):
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.is_fully_warranted else 1

    print("\n=== BioNexus Deterministic Warrant Engine (BNS-017) ===")
    from bionexus.evidence_contract import contract_text
    print(contract_text(res.evidence_contract))
    print(f"Claim:             \"{claim_ir.source_text}\"")
    print(f"Requested Class:   {res.requested_claim_class}")
    print(f"Warranted Class:   {res.warranted_claim_class}")
    print(f"Evidence Ceiling:  {res.evidence_ceiling}")
    print(f"Overall Status:    {'[CONDITIONALLY WARRANTED]' if res.is_fully_warranted else '[NOT FULLY WARRANTED: CONDITIONS NOT SATISFIED]'}")
    print("\nTier-by-Tier Evaluation:")
    for tier_name, tier_verdict in res.tier_verdicts.items():
        status_tag = f"[{tier_verdict.status.value}]"
        print(f"  - {tier_name:<22} {status_tag:<20} {tier_verdict.rationale}")

    if res.evidence_gaps:
        print("\nMissing Evidence Gaps:")
        for gap in res.evidence_gaps:
            print(f"  [!] {gap}")

    if res.remedies:
        print("\nActionable Remedies:")
        for rem in res.remedies:
            print(f"  -> {rem}")

    return 0 if res.is_fully_warranted else 1


def _metric(value: float | None, spec: str) -> str:
    return format(value, spec) if value is not None else "NOT_ESTIMABLE"


def handle_rule(args: argparse.Namespace) -> int:
    """Handle 'rule' subcommands (show, list, challenge, list-challenges) for BNS-018."""
    from bionexus.rule_calibration import ChallengeNetwork

    network = ChallengeNetwork()
    action = getattr(args, "rule_action", None)

    if action == "list":
        if getattr(args, "json", False):
            print(json.dumps([r.to_dict() for r in network.rules.values()], indent=2))
            return 0

        print("\n=== BioNexus Development Rule Registry (BNS-018) ===")
        print(f"Registry Status: {network.registry_metadata.get('registry_status', 'NOT_ASSESSED')}")
        print(f"Rule Propositions: {len(network.rules)}\n")
        print(f"{'Rule ID':<35} {'Epistemic Kind':<24} {'Consensus':<14} {'Platforms / Regimes'}")
        print("-" * 90)
        for rid, listed_rule in network.rules.items():
            platforms = []
            for reg in listed_rule.applicable_regimes:
                platforms.extend(reg.target_platforms)
            plat_str = ", ".join(platforms[:3]) or "universal"
            print(f"{rid:<35} {listed_rule.epistemic_kind.value:<24} {listed_rule.consensus.value:<14} {plat_str}")
        print("\nNo packaged rule carries verified external calibration or endorsement.\n")
        return 0

    elif action == "show":
        rule = network.get_rule(args.rule_id)
        if not rule:
            print(f"[ERROR] Rule '{args.rule_id}' not found in registry.")
            return 1

        if getattr(args, "json", False):
            print(json.dumps(rule.to_dict(), indent=2))
            return 0

        print("\n============================================================")
        print(f"=== BioNexus Rule Proposition: {rule.rule_id} ===")
        print("============================================================")
        print(f"* Epistemic Kind:       {rule.epistemic_kind.value}")
        print(f"* Category:             {rule.category.value} ({rule.enforcement_level.value})")
        print(f"* Consensus State:      {rule.consensus.value}")
        print(f"* Source Citation:      {rule.source_citation}")
        print(f"* Evidence Status:      {rule.metadata.get('evidence_status', 'NOT_ASSESSED')}")
        print(f"* Review Status:        {rule.metadata.get('review_status', 'NOT_ASSESSED')}")

        if rule.proposition.statement:
            print("\n[Scientific Proposition]")
            print(f"  Statement:  {rule.proposition.statement}")
            if rule.proposition.formal_predicate:
                print(f"  Predicate:  {rule.proposition.formal_predicate}")
            if rule.proposition.underlying_assumptions:
                print(f"  Assumptions: {'; '.join(rule.proposition.underlying_assumptions)}")

        if rule.applicable_regimes:
            print(f"\n[Applicable Regimes] ({len(rule.applicable_regimes)}):")
            for reg in rule.applicable_regimes:
                print(f"  - [{reg.regime_id}] {reg.description}")
                print(f"    Platforms: {', '.join(reg.target_platforms)}, Min Samples: {reg.min_samples}")

        if rule.platform_calibrations:
            print(f"\n[Platform Calibrations] ({len(rule.platform_calibrations)}):")
            for pcal in rule.platform_calibrations:
                print(f"  - {pcal.platform_name}: recommended threshold = {pcal.recommended_threshold}, safe range = {pcal.safe_operating_range}")
                if pcal.calibration_notes:
                    print(f"    Notes: {pcal.calibration_notes}")

        if rule.dataset_calibrations:
            print(f"\n[Benchmark Dataset Calibrations] ({len(rule.dataset_calibrations)}):")
            for dcal in rule.dataset_calibrations:
                print(f"  - {dcal.dataset_name} (n={dcal.sample_size}): {dcal.empirical_metric_name} = {dcal.empirical_metric_value} (95% CI: {dcal.confidence_interval})")

        if rule.sensitivity_analysis:
            print("\n[Sensitivity Analysis]")
            for sens in rule.sensitivity_analysis:
                cliff = " [!] CLIFF-EDGE RISK" if sens.cliff_edge_risk else ""
                print(f"  - Parameter '{sens.parameter_name}' (nominal={sens.nominal_value}){cliff}: Elasticity={sens.elasticity_score}")
                print(f"    Summary: {sens.risk_summary}")

        if rule.known_counterexamples:
            print(f"\n[Known Counterexamples] ({len(rule.known_counterexamples)}):")
            for ce in rule.known_counterexamples:
                print(f"  - [{ce.counterexample_id}] {ce.description}")
                print(f"    Mitigation: {ce.mitigation_strategy}")

        if rule.reviewers:
            print(f"\n[Peer Reviewer Attestations] ({len(rule.reviewers)}):")
            for rev in rule.reviewers:
                print(f"  - {rev.reviewer_name} ({rev.institution}) [{rev.verdict}]: \"{rev.review_comments}\" ({rev.attestation_date})")
        else:
            print("\n[Verified External Attestations] 0 — NOT_ASSESSED")

        print()
        return 0

    elif action == "challenge":
        try:
            ch = network.submit_challenge(
                target_rule_id=args.rule_id,
                challenger_identity=args.challenger,
                challenge_type=args.type,
                title=args.title,
                description=args.description,
                empirical_evidence_refs=[args.dataset] if getattr(args, "dataset", None) else [],
            )
            network.save()
            print("\n[OK] Formal Challenge submitted successfully!")
            print(f"Challenge ID: {ch.challenge_id}")
            print(f"Target Rule:  {ch.target_rule_id}")
            print(f"Type:         {ch.challenge_type.value}")
            print(f"Status:       {ch.status.value}")
            print("The challenge is recorded as PROPOSED. It cannot change consensus without verified signed review attestations.\n")
            return 0
        except Exception as e:
            print(f"[ERROR] Failed to submit challenge: {e}")
            return 1

    elif action == "list-challenges":
        if getattr(args, "json", False):
            print(json.dumps([c.to_dict() for c in network.challenges.values()], indent=2))
            return 0

        print("\n=== BioNexus Scientific Challenge Network Ledger ===")
        print(f"Total Challenges: {len(network.challenges)}\n")
        print(f"{'Challenge ID':<35} {'Target Rule':<25} {'Type':<25} {'Status'}")
        print("-" * 95)
        for cid, ch in network.challenges.items():
            print(f"{cid:<35} {ch.target_rule_id:<25} {ch.challenge_type.value:<25} {ch.status.value}")
        print()
        return 0

    elif action == "research-objects":
        from bionexus.rules.definitions import get_canonical_rule_objects, get_rule_object

        rule_id = getattr(args, "rule_id", None)
        if rule_id:
            ro = get_rule_object(rule_id)
            if not ro:
                print(f"[ERROR] Research object for rule '{rule_id}' not found.")
                return 1
            if getattr(args, "card", False):
                print(ro.to_markdown_card())
                return 0
            if getattr(args, "json", False):
                print(json.dumps(ro.to_dict(), indent=2, ensure_ascii=False))
                return 0
            print(f"\n=== Scientific Rule Research Object: {ro.rule_id} ===")
            print(f"Name:        {ro.name}")
            print(f"Version:     {ro.version}")
            print(f"Kind:        {ro.epistemic_kind.value}")
            print(f"Consensus:   {ro.consensus.value}")
            print(f"Benefit:     {ro.expected_benefit}")
            print(f"Risk:        {ro.false_rejection_risk}")
            print(f"Citations:   {len(ro.literature_citations)} authoritative papers")
            return 0

        rules = get_canonical_rule_objects()
        if getattr(args, "json", False):
            print(json.dumps([r.to_dict() for r in rules.values()], indent=2, ensure_ascii=False))
            return 0

        print("\n=== BioNexus Canonical Scientific Rule Research Objects (BNS-019) ===")
        print(f"Total Research Objects: {len(rules)}\n")
        print(f"{'Rule ID':<12} {'Version':<10} {'Kind':<26} {'Name'}")
        print("-" * 80)
        for rid, ro in rules.items():
            print(f"{rid:<12} {ro.version:<10} {ro.epistemic_kind.value:<26} {ro.name}")
        print("\nUse 'bionexus rule research-objects --rule-id <ID> --card' to view full Markdown specification card.\n")
        return 0

    elif action == "eval-holdout":
        from bionexus.rules.holdout_evaluator import RuleHoldoutEvaluator

        benchmark = getattr(args, "benchmark", None)
        evaluator = RuleHoldoutEvaluator(benchmark)
        res = evaluator.run_evaluation()

        if getattr(args, "json", False):
            print(json.dumps(res.to_dict(), indent=2, ensure_ascii=False))
            return 0

        om = res.overall_metrics
        print("Rule rehearsal on developer fixtures")
        print(f"Input SHA-256: {res.holdout_sha256}")
        print(f"Reference labels: {om.n_labeled_cases}/{res.total_cases} cases")
        print("Independent validation: NOT_ESTABLISHED. Scientific authorization: NONE.")
        for label, value, spec in (
            ("False positive rate", om.false_positive_rate, ".2%"),
            ("False negative rate", om.false_negative_rate, ".2%"),
            ("Expected calibration error", om.expected_calibration_error, ".4f"),
            ("Agreement with supplied labels", om.expert_concordance, ".2%"),
            ("Cohen's kappa", om.cohens_kappa, ".4f"),
        ):
            print(f"{label}: {_metric(value, spec)}")
        return 0

    elif action == "ladder-compare":
        from bionexus.rules.ladder_comparison import run_ladder_vs_static_comparison

        benchmark = getattr(args, "benchmark", None)
        comp = run_ladder_vs_static_comparison(benchmark)

        if getattr(args, "json", False):
            print(json.dumps(comp.to_dict(), indent=2, ensure_ascii=False))
            return 0

        print(f"Illustrative policy comparison on {comp.sample_size} developer cases")
        print("Production audit executed: False. Superiority established: False. Scientific authorization: NONE.")
        print(f"{'Metric':<32} {'N-only policy':>16} {'Ladder policy':>16}")
        for label, static, ladder, spec in (
            ("False positive rate", comp.static_fpr, comp.ladder_fpr, ".2%"),
            ("False negative rate", comp.static_fnr, comp.ladder_fnr, ".2%"),
            ("Agreement with supplied labels", comp.static_accuracy, comp.ladder_accuracy, ".2%"),
            ("F1", comp.static_f1, comp.ladder_f1, ".4f"),
        ):
            print(f"{label:<32} {_metric(static, spec):>16} {_metric(ladder, spec):>16}")
        print(f"Relative FPR reduction: {_metric(comp.fpr_reduction_relative, '+.1%')}")
        print(f"Relative FNR reduction: {_metric(comp.fnr_reduction_relative, '+.1%')}")
        return 0

    return 0


def register_failures_arguments(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    # 6.7 failures (BNS-011)
    p_fail = subparsers.add_parser(
        "failures", help="BioNexus Scientific Failure Taxonomy (BN-Fxxx) (BNS-011)"
    )
    fail_subs = p_fail.add_subparsers(dest="failures_action", help="Failure taxonomy actions")

    p_fail_list = fail_subs.add_parser("list", help="List all failure modes")
    p_fail_list.add_argument("--json", action="store_true", help="Output as JSON")

    p_fail_matrix = fail_subs.add_parser("matrix", help="Show Capability x Failure Mode mapping matrix")
    p_fail_matrix.add_argument("--json", action="store_true", help="Output as JSON")

    p_fail_tax = fail_subs.add_parser("taxonomy", help="Dump complete Failure Taxonomy v1 specification")
    p_fail_tax.add_argument("--json", action="store_true", help="Output as JSON")

    p_fail_show = fail_subs.add_parser("show", help="Show one failure mode record")
    p_fail_show.add_argument("id", help="Failure mode ID (e.g. BN-F002)")
    p_fail_show.add_argument("--json", action="store_true", help="Output as JSON")
    return p_fail


def register_ledger_arguments(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    # 6.9 ledger (BNS-012)
    p_ledger = subparsers.add_parser(
        "ledger", help="Inspect a Claim–Evidence Ledger JSON artifact (BNS-012)"
    )
    ledger_subs = p_ledger.add_subparsers(dest="ledger_action", help="Ledger actions")

    p_ledger_show = ledger_subs.add_parser("show", help="Render ledger claims and evidence status")
    p_ledger_show.add_argument("path", help="Path to ledger JSON file")
    p_ledger_show.add_argument("--json", action="store_true", help="Output raw ledger as JSON")

    p_ledger_ld = ledger_subs.add_parser("jsonld", help="Project the ledger as PROV-O JSON-LD")
    p_ledger_ld.add_argument("path", help="Path to ledger JSON file")
    return p_ledger


def register_route_arguments(subparsers: argparse._SubParsersAction) -> None:
    # 7. route (Validated Scientific Intent Router)
    p_route = subparsers.add_parser(
        "route", help="Route scientific queries to validated capabilities with invariant checks"
    )
    p_route.add_argument("query", help="User scientific query / intent string")
    p_route.add_argument("--data", default=None, help="Optional path to dataset file (.h5ad, .csv)")
    p_route.add_argument(
        "--min-replicates", type=int, default=None, help="Number of biological replicates per condition"
    )
    p_route.add_argument(
        "--is-normalized", action="store_true", help="Flag if input matrix is normalized continuous floats"
    )
    p_route.add_argument("--allow-degraded", action="store_true", help="Allow fallback to Grade C heuristics")
    p_route.add_argument(
        "--allow-frontier", action="store_true", help="Explicit opt-in to execute experimental frontier capabilities"
    )
    p_route.add_argument("--purpose", "--research-purpose", dest="purpose", default=None, help="Explicit research purpose (exploratory / screening / confirmatory / causal / clinical)")
    p_route.add_argument("--factors", "--evidence-factors", dest="factors", default=None, help="Comma-separated declared evidence factors")
    p_route.add_argument("--claim-class", dest="claim_class", default=None, help="Claim class under evaluation")
    p_route.add_argument("--documented-extras", dest="documented_extras", default=None, help="Comma-separated documentable extra conditions")
    p_route.add_argument("--override-justification", default="", help="Justification string for researcher override")
    p_route.add_argument("--lab-policy", default=None, help="Lab policy profile name")
    p_route.add_argument("--json", action="store_true", help="Output routing decision as JSON")


def register_audit_claims_arguments(subparsers: argparse._SubParsersAction) -> None:
    # 9. audit-claims (Prohibited Claims & Hallucination Auditor)
    p_claim = subparsers.add_parser(
        "audit-claims", help="Audit text response or report artifact for prohibited scientific claims"
    )
    p_claim.add_argument("target", help="Response text or file path to evaluate")
    p_claim.add_argument("--capability", default=None, help="Optional capability context ID")
    p_claim.add_argument("--json", action="store_true", help="Output claim audit result as JSON")


def register_parse_claim_arguments(subparsers: argparse._SubParsersAction) -> None:
    # 9.1 parse-claim (Scientific Claim IR Parser, BNS-017)
    p_parse = subparsers.add_parser(
        "parse-claim", help="Parse natural-language claim into structured ScientificClaimIR (BNS-017)"
    )
    p_parse.add_argument("claim", help="Natural-language claim statement or file path")
    p_parse.add_argument("--json", action="store_true", help="Output structured claim IR as JSON")


def register_warrant_claim_arguments(subparsers: argparse._SubParsersAction) -> None:
    # 9.2 warrant-claim (Deterministic Warrant Engine, BNS-017)
    p_warrant = subparsers.add_parser(
        "warrant-claim", help="Evaluate claim against EvidenceProfile using Deterministic Warrant Engine (BNS-017)"
    )
    p_warrant.add_argument("claim", help="Natural-language claim statement or file path")
    p_warrant.add_argument("--evidence-json", default=None, help="Path to JSON file containing EvidenceProfile")
    p_warrant.add_argument("--spatial", action="store_true", help="Flag: spatial colocalization evidence present")
    p_warrant.add_argument("--ligand-receptor", action="store_true", help="Flag: ligand-receptor inference present")
    p_warrant.add_argument("--perturbation", action="store_true", help="Flag: experimental perturbation present")
    p_warrant.add_argument("--replicates", type=int, default=0, help="Number of biological replicates")
    p_warrant.add_argument("--json", action="store_true", help="Output warrant evaluation result as JSON")


def register_rule_arguments(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    # 9.3 rule (Rule Calibration & Challenge Network, BNS-018)
    p_rule = subparsers.add_parser(
        "rule", help="Inspect and challenge rules in the Scientific Reliability Knowledge Base (BNS-018)"
    )
    rule_subs = p_rule.add_subparsers(dest="rule_action", help="Rule actions")

    # rule list
    p_r_list = rule_subs.add_parser("list", help="List all calibrated rules in the reliability knowledge base")
    p_r_list.add_argument("--json", action="store_true", help="Output rules as JSON")

    # rule show <rule_id>
    p_r_show = rule_subs.add_parser("show", help="Show detailed calibration, sensitivity, and peer reviews for a rule")
    p_r_show.add_argument("rule_id", help="Canonical rule ID or alias")
    p_r_show.add_argument("--json", action="store_true", help="Output calibrated rule as JSON")

    # rule challenge <rule_id>
    p_r_chal = rule_subs.add_parser("challenge", help="Submit a formal challenge to a rule in the network")
    p_r_chal.add_argument("rule_id", help="Canonical rule ID to challenge")
    p_r_chal.add_argument("--challenger", required=True, help="Challenger identity (ORCID, name, or institution)")
    p_r_chal.add_argument(
        "--type",
        default="EMPIRICAL_COUNTEREXAMPLE",
        choices=[
            "EMPIRICAL_COUNTEREXAMPLE",
            "BENCHMARK_DISSENT",
            "REGIME_BOUNDARY_VIOLATION",
            "PARAMETER_DRIFT",
            "MATHEMATICAL_FLAW",
            "PLATFORM_INCOMPATIBILITY",
        ],
        help="Category of scientific challenge",
    )
    p_r_chal.add_argument("--title", required=True, help="Short title of the challenge")
    p_r_chal.add_argument("--description", required=True, help="Detailed scientific rationale and empirical proof")
    p_r_chal.add_argument("--dataset", default=None, help="Supporting dataset DOI, URL, or accession")

    # rule list-challenges
    p_r_lchal = rule_subs.add_parser("list-challenges", help="List all recorded scientific challenges and statuses")
    p_r_lchal.add_argument("--json", action="store_true", help="Output challenges as JSON")

    # rule research-objects
    p_r_ro = rule_subs.add_parser(
        "research-objects", help="List or inspect paper-grade scientific rule research objects (BNS-019)"
    )
    p_r_ro.add_argument("--rule-id", default=None, help="Specific canonical rule ID (e.g. BFA-001)")
    p_r_ro.add_argument("--card", action="store_true", help="Output publication-ready Markdown Specification Card")
    p_r_ro.add_argument("--json", action="store_true", help="Output research objects as JSON")

    # rule eval-holdout
    p_r_eh = rule_subs.add_parser(
        "eval-holdout", help="Describe rule agreement with supplied case labels (BNS-019)"
    )
    p_r_eh.add_argument("--benchmark", default=None, help="Path to frozen holdout benchmark JSON")
    p_r_eh.add_argument("--json", action="store_true", help="Output holdout evaluation metrics as JSON")

    # rule ladder-compare
    p_r_lc = rule_subs.add_parser(
        "ladder-compare", help="Compare two illustrative policies on supplied case labels (BNS-019)"
    )
    p_r_lc.add_argument("--benchmark", default=None, help="Path to frozen holdout benchmark JSON")
    p_r_lc.add_argument("--json", action="store_true", help="Output comparison summary as JSON")

    return p_rule
