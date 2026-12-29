"""RCM financial risk scoring, ROI modeling, and 4-wave optimization roadmap."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from claimready.models import (
    ClaimRecord,
    DenialRecoveryItem,
    RcmSummary,
    RoadmapWave,
    ScrubFinding,
)

# Industry benchmark rework cost per denied claim (MGMA / CAQH Index)
REWORK_COST_PER_CLAIM_USD = 29.0


def build_summary_and_roadmap(
    claims: List[ClaimRecord],
    scrub_findings: List[ScrubFinding],
    denial_queue: List[DenialRecoveryItem],
    phi_safe_mode: bool,
    active_exceptions_applied: int,
    expired_exceptions_count: int,
) -> tuple[RcmSummary, List[RoadmapWave]]:
    """Compute deterministic RCM KPIs, ROI metrics, and 4-wave optimization roadmap."""
    total_claims = len(claims)
    pre_sub_claims = [c for c in claims if c.claim_status.upper() == "PRE_SUBMISSION"]
    denied_claims = [c for c in claims if c.claim_status.upper() in ("DENIED", "REJECTED") or c.carc_code]

    active_findings = [f for f in scrub_findings if not f.suppressed_by_exception]
    flagged_claim_ids = {f.claim_id for f in active_findings}
    flagged_pre_sub_count = sum(1 for c in pre_sub_claims if c.claim_id in flagged_claim_ids)
    clean_pre_sub_count = max(0, len(pre_sub_claims) - flagged_pre_sub_count)

    if pre_sub_claims:
        clean_claim_rate_pct = round((clean_pre_sub_count / len(pre_sub_claims)) * 100.0, 2)
    else:
        clean_claim_rate_pct = 100.0 if not active_findings else 0.0

    total_billed = round(sum(c.billed_amount for c in claims), 2)
    # Deduplicate at-risk pre-submission revenue at the claim level so multi-finding claims are not double counted
    claim_amount_map = {c.claim_id: c.billed_amount for c in claims}
    at_risk_pre_sub = round(sum(claim_amount_map.get(cid, 0.0) for cid in flagged_claim_ids), 2)

    recoverable_items = [
        d for d in denial_queue if d.bucket in ("RECOVERABLE", "PARTIALLY_RECOVERABLE") and d.urgency != "EXPIRED"
    ]
    non_recoverable_items = [
        d for d in denial_queue if d.bucket == "NON_RECOVERABLE" or d.urgency == "EXPIRED"
    ]

    total_denied_amount = round(sum(d.denied_amount for d in denial_queue), 2)
    expected_recoverable = round(sum(d.expected_recoverable_amount for d in recoverable_items), 2)
    non_recoverable_writeoff = round(sum(d.denied_amount for d in non_recoverable_items), 2)

    # Days-in-A/R reduction estimate:
    # Preventing front-end denials + accelerating appeal turnaround reduces A/R lag proportionally
    preventable_ratio = (flagged_pre_sub_count + len(recoverable_items)) / max(total_claims, 1)
    days_in_ar_reduction = round(min(18.0, max(1.5, preventable_ratio * 22.0)), 1) if (flagged_pre_sub_count or recoverable_items) else 0.0

    rework_cost_saved = round((flagged_pre_sub_count + len(recoverable_items)) * REWORK_COST_PER_CLAIM_USD, 2)
    # Annualized net benefit assuming monthly batch cadence (12x) conservative 65% capture on pre-sub prevention + recovery
    projected_annual_net_benefit = round(
        ((at_risk_pre_sub * 0.65) + expected_recoverable + rework_cost_saved) * 12.0,
        2,
    )

    severity_counts: Dict[str, int] = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for f in active_findings:
        sev = f.severity.upper()
        severity_counts[sev] = severity_counts.get(sev, 0) + 1

    carc_breakdown: Dict[str, Dict[str, Any]] = {}
    carc_groups: Dict[str, List[DenialRecoveryItem]] = defaultdict(list)
    for d in denial_queue:
        carc_groups[d.carc_code or "UNKNOWN"].append(d)
    for code, items in sorted(carc_groups.items()):
        carc_breakdown[code] = {
            "count": len(items),
            "denied_amount": round(sum(i.denied_amount for i in items), 2),
            "expected_recoverable": round(sum(i.expected_recoverable_amount for i in items), 2),
            "category": items[0].category,
        }

    payer_breakdown: Dict[str, Dict[str, Any]] = {}
    payer_claims: Dict[str, List[ClaimRecord]] = defaultdict(list)
    for c in claims:
        payer_claims[c.payer_name].append(c)
    for payer, p_claims in sorted(payer_claims.items()):
        p_ids = {c.claim_id for c in p_claims}
        p_flagged = sum(1 for cid in p_ids if cid in flagged_claim_ids)
        p_denials = [d for d in denial_queue if d.payer_name == payer]
        payer_breakdown[payer] = {
            "total_claims": len(p_claims),
            "billed_amount": round(sum(c.billed_amount for c in p_claims), 2),
            "pre_sub_flagged": p_flagged,
            "denied_claims": len(p_denials),
            "expected_recoverable": round(sum(d.expected_recoverable_amount for d in p_denials), 2),
        }

    summary = RcmSummary(
        total_claims=total_claims,
        pre_submission_claims=len(pre_sub_claims),
        clean_pre_submission_claims=clean_pre_sub_count,
        flagged_pre_submission_claims=flagged_pre_sub_count,
        clean_claim_rate_pct=clean_claim_rate_pct,
        denied_claims=len(denied_claims),
        recoverable_denials=len(recoverable_items),
        non_recoverable_denials=len(non_recoverable_items),
        total_billed_amount=total_billed,
        at_risk_pre_submission_amount=at_risk_pre_sub,
        total_denied_amount=total_denied_amount,
        expected_recoverable_amount=expected_recoverable,
        non_recoverable_writeoff_amount=non_recoverable_writeoff,
        estimated_days_in_ar_reduction=days_in_ar_reduction,
        rework_cost_saved_usd=rework_cost_saved,
        projected_annual_net_benefit_usd=projected_annual_net_benefit,
        phi_safe_mode=phi_safe_mode,
        active_exceptions_applied=active_exceptions_applied,
        expired_exceptions_count=expired_exceptions_count,
        severity_counts=severity_counts,
        carc_breakdown=carc_breakdown,
        payer_breakdown=payer_breakdown,
    )

    # 4-Wave RCM Optimization Roadmap
    urgent_appeals = [d for d in recoverable_items if d.urgency in ("IMMEDIATE", "HIGH")]
    front_end_findings = [
        f for f in active_findings if f.category in ("FRONT_END_SCRUB", "DUPLICATE_SUBMISSION", "TIMELY_FILING")
    ]
    coding_findings = [
        f for f in active_findings if f.category in ("NCCI_BUNDLING", "CODING_MODIFIER")
    ]
    clinical_findings = [
        f for f in active_findings if f.category in ("MEDICAL_NECESSITY", "PRIOR_AUTHORIZATION")
    ]
    standard_appeals = [d for d in recoverable_items if d.urgency == "STANDARD"]

    roadmap = [
        RoadmapWave(
            wave=1,
            name="Wave 1: Immediate Revenue Recovery & Timely-Filing Triage",
            focus="Submit expiring high-dollar appeals and correct timely-filing / front-end rejects before statutory cutoff.",
            target_categories=["TIMELY_FILING", "FRONT_END_SCRUB", "IMMEDIATE_APPEALS"],
            claim_count=len(urgent_appeals) + len(front_end_findings),
            revenue_impact_usd=round(
                sum(d.expected_recoverable_amount for d in urgent_appeals)
                + sum(claim_amount_map.get(f.claim_id, 0.0) for f in front_end_findings),
                2,
            ),
            estimated_effort="Low (Zero EHR downtime; immediate billing queue action)",
            actions=[
                "Generate and transmit appeal packets for denials with <= 30 days remaining to appeal deadline.",
                "Resolve missing NPI, incomplete demographics, and duplicate claims prior to clearinghouse batch upload.",
                "Enforce pre-submission timely filing checks for 90-day Commercial payer contracts.",
            ],
        ),
        RoadmapWave(
            wave=2,
            name="Wave 2: NCCI Bundling & Modifier Automation (CO-4 / CO-97)",
            focus="Eliminate preventable coding rejections through automated NCCI PTP and Modifier 25/59/X{E,S,P,U} rules.",
            target_categories=["NCCI_BUNDLING", "CODING_MODIFIER"],
            claim_count=len(coding_findings) + sum(1 for d in standard_appeals if d.carc_code in ("CO-4", "CO-97")),
            revenue_impact_usd=round(
                sum(claim_amount_map.get(f.claim_id, 0.0) for f in coding_findings)
                + sum(d.expected_recoverable_amount for d in standard_appeals if d.carc_code in ("CO-4", "CO-97")),
                2,
            ),
            estimated_effort="Medium (Coder workflow alignment & EHR charge-capture edits)",
            actions=[
                "Deploy NCCI PTP column-1/column-2 edits with modifier indicator 0 vs 1 enforcement.",
                "Configure automated Modifier 25 prompts when E/M visits (99202-99215) pair with minor procedures.",
                "Standardize X{E,S,P,U} distinct-service modifier usage over generic Modifier 59.",
            ],
        ),
        RoadmapWave(
            wave=3,
            name="Wave 3: Medical Necessity & Prior Authorization Gatekeeping (CO-11 / CO-50)",
            focus="Embed CPT-to-ICD-10 LCD/NCD checks and prior-authorization verification at scheduling and order entry.",
            target_categories=["MEDICAL_NECESSITY", "PRIOR_AUTHORIZATION"],
            claim_count=len(clinical_findings) + sum(1 for d in standard_appeals if d.carc_code in ("CO-11", "CO-50")),
            revenue_impact_usd=round(
                sum(claim_amount_map.get(f.claim_id, 0.0) for f in clinical_findings)
                + sum(d.expected_recoverable_amount for d in standard_appeals if d.carc_code in ("CO-11", "CO-50")),
                2,
            ),
            estimated_effort="Medium-High (Provider documentation templates & front-desk PA verification)",
            actions=[
                "Require verified prior authorization numbers on high-cost imaging, infusions, surgeries, and dental crowns/implants.",
                "Align ICD-10 diagnosis pointers with CMS LCD/NCD covered diagnoses before claim lock.",
                "Automate clinical documentation attachment checklists for Level 1 medical necessity appeals.",
            ],
        ),
        RoadmapWave(
            wave=4,
            name="Wave 4: Continuous Payer Intelligence & Contract Exception Governance",
            focus="Track payer-specific denial trends, audit payer-contract exceptions, and sustain > 95% Clean Claim Rate.",
            target_categories=["COORDINATION_OF_BENEFITS", "GOVERNANCE", "TREND_MONITORING"],
            claim_count=sum(1 for d in denial_queue if d.carc_code in ("OA-23", "PR-1")),
            revenue_impact_usd=round(
                sum(d.expected_recoverable_amount for d in denial_queue if d.carc_code == "OA-23"),
                2,
            ),
            estimated_effort="Ongoing (Monthly diff tracking & payer contract review)",
            actions=[
                "Run automated ClaimReady diff comparisons across weekly clearinghouse batches.",
                "Audit expiring payer-contract exceptions quarterly and renegotiate chronic CO-50/CO-97 payer policies.",
                "Route PR-1 deductible balances immediately to secondary COB or patient statements instead of payer appeals.",
            ],
        ),
    ]

    return summary, roadmap
