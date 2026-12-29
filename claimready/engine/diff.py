"""Compare two ClaimReady RCM assessment runs to track Clean Claim Rate and recovery progress."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def _finding_key(item: Dict[str, Any]) -> str:
    return f"{item.get('claim_id', '')}::{item.get('rule_id', '')}"


def _denial_key(item: Dict[str, Any]) -> str:
    return f"{item.get('claim_id', '')}::{item.get('carc_code', '')}"


def diff_assessments(baseline: Dict[str, Any], current: Dict[str, Any]) -> Dict[str, Any]:
    """Compute structured deltas between a baseline and current ClaimReady assessment JSON."""
    base_summary = baseline.get("summary", {})
    curr_summary = current.get("summary", {})

    base_findings = {_finding_key(f): f for f in baseline.get("scrub_findings", []) if not f.get("suppressed_by_exception")}
    curr_findings = {_finding_key(f): f for f in current.get("scrub_findings", []) if not f.get("suppressed_by_exception")}

    new_findings = [curr_findings[k] for k in sorted(curr_findings.keys() - base_findings.keys())]
    resolved_findings = [base_findings[k] for k in sorted(base_findings.keys() - curr_findings.keys())]
    persistent_findings = [curr_findings[k] for k in sorted(curr_findings.keys() & base_findings.keys())]

    base_denials = {_denial_key(d): d for d in baseline.get("denial_recovery_queue", [])}
    curr_denials = {_denial_key(d): d for d in current.get("denial_recovery_queue", [])}

    new_denials = [curr_denials[k] for k in sorted(curr_denials.keys() - base_denials.keys())]
    resolved_denials = [base_denials[k] for k in sorted(base_denials.keys() - curr_denials.keys())]

    ccr_delta = round(
        float(curr_summary.get("clean_claim_rate_pct", 0.0)) - float(base_summary.get("clean_claim_rate_pct", 0.0)),
        2,
    )
    at_risk_delta = round(
        float(curr_summary.get("at_risk_pre_submission_amount", 0.0))
        - float(base_summary.get("at_risk_pre_submission_amount", 0.0)),
        2,
    )
    recoverable_delta = round(
        float(curr_summary.get("expected_recoverable_amount", 0.0))
        - float(base_summary.get("expected_recoverable_amount", 0.0)),
        2,
    )

    trend = "IMPROVED" if (ccr_delta >= 0 and len(new_findings) <= len(resolved_findings)) else "REGRESSED"

    return {
        "baseline_assessment_id": baseline.get("assessment_id", "unknown"),
        "current_assessment_id": current.get("assessment_id", "unknown"),
        "baseline_generated_at": baseline.get("generated_at", ""),
        "current_generated_at": current.get("generated_at", ""),
        "trend": trend,
        "kpi_deltas": {
            "clean_claim_rate_pct_delta": ccr_delta,
            "at_risk_pre_submission_amount_delta": at_risk_delta,
            "expected_recoverable_amount_delta": recoverable_delta,
            "new_scrub_findings_count": len(new_findings),
            "resolved_scrub_findings_count": len(resolved_findings),
            "persistent_scrub_findings_count": len(persistent_findings),
            "new_denials_count": len(new_denials),
            "resolved_denials_count": len(resolved_denials),
        },
        "new_scrub_findings": new_findings,
        "resolved_scrub_findings": resolved_findings,
        "new_denials": new_denials,
        "resolved_denials": resolved_denials,
    }


def diff_assessment_files(baseline_path: Path, current_path: Path) -> Dict[str, Any]:
    base_data = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    curr_data = json.loads(Path(current_path).read_text(encoding="utf-8"))
    return diff_assessments(base_data, curr_data)
