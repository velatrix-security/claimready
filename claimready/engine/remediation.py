"""Approval-based claim correction & appeal-packet generator with dry-run default, backup, and rollback."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from claimready.knowledge import RcmKnowledgeBase


def generate_remediation(
    assessment_data: Dict[str, Any],
    output_dir: Path,
    backup_dir: Path,
    apply: bool = False,
    approver: str = "",
    ticket: str = "",
    kb: Optional[RcmKnowledgeBase] = None,
) -> Dict[str, Any]:
    """Generate claim correction payloads and appeal letter packets.

    - Dry-run is the default (apply=False) and makes zero filesystem mutations.
    - Applying changes (apply=True) requires non-empty approver and ticket, writes a
      timestamped backup snapshot for rollback, and generates corrected claim JSON +
      appeal packets.
    """
    knowledge = kb or RcmKnowledgeBase.load()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    remediation_id = f"REM-{timestamp}"

    scrub_findings = [
        f for f in assessment_data.get("scrub_findings", []) if not f.get("suppressed_by_exception")
    ]
    recoverable_denials = [
        d
        for d in assessment_data.get("denial_recovery_queue", [])
        if d.get("bucket") in ("RECOVERABLE", "PARTIALLY_RECOVERABLE") and d.get("urgency") != "EXPIRED"
    ]

    planned_corrections: List[Dict[str, Any]] = []
    for f in scrub_findings:
        action_type = "MANUAL_REVIEW"
        suggested_patch: Dict[str, Any] = {}
        if f.get("rule_id") == "MOD-25-001":
            action_type = "APPEND_MODIFIER"
            suggested_patch = {"append_modifier": "25"}
        elif f.get("category") == "NCCI_BUNDLING":
            action_type = "NCCI_MODIFIER_OR_UNBUNDLE"
            suggested_patch = {"ncci_edit_id": f.get("rule_id"), "review_distinct_modifier": ["XS", "XE", "59"]}
        elif f.get("category") == "PRIOR_AUTHORIZATION":
            action_type = "ATTACH_PRIOR_AUTH"
            suggested_patch = {"required_field": "prior_auth_number"}
        elif f.get("category") == "DUPLICATE_SUBMISSION":
            action_type = "HOLD_DUPLICATE"
            suggested_patch = {"hold_from_clearinghouse": True}
        elif f.get("category") == "FRONT_END_SCRUB":
            action_type = "CORRECT_NPI_OR_CODES"
            suggested_patch = {"validate_npi": True}

        planned_corrections.append(
            {
                "finding_id": f.get("finding_id"),
                "claim_id": f.get("claim_id"),
                "rule_id": f.get("rule_id"),
                "action_type": action_type,
                "predicted_carc": f.get("predicted_carc"),
                "at_risk_amount": f.get("at_risk_amount", 0.0),
                "recommended_fix": f.get("recommended_fix", ""),
                "suggested_patch": suggested_patch,
            }
        )

    planned_appeals: List[Dict[str, Any]] = []
    for d in recoverable_denials:
        rendered = knowledge.render_appeal_letter(
            template_id=str(d.get("appeal_template_id", "APPEAL-MEDICAL-NECESSITY")),
            context=d,
        )
        planned_appeals.append(
            {
                "recovery_id": d.get("recovery_id"),
                "claim_id": d.get("claim_id"),
                "payer_name": d.get("payer_name"),
                "carc_code": d.get("carc_code"),
                "appeal_deadline": d.get("appeal_deadline"),
                "expected_recoverable_amount": d.get("expected_recoverable_amount", 0.0),
                "template_id": rendered["template_id"],
                "title": rendered["title"],
                "regulatory_citations": rendered["regulatory_citations"],
                "required_attachments": rendered["required_attachments"],
                "letter_body": rendered["letter_body"],
            }
        )

    if not apply:
        return {
            "remediation_id": remediation_id,
            "mode": "DRY_RUN",
            "applied": False,
            "approver": approver or "NOT_REQUIRED_FOR_DRY_RUN",
            "ticket": ticket or "NOT_REQUIRED_FOR_DRY_RUN",
            "planned_corrections_count": len(planned_corrections),
            "planned_appeals_count": len(planned_appeals),
            "total_appeal_recovery_usd": round(
                sum(float(a["expected_recoverable_amount"]) for a in planned_appeals), 2
            ),
            "planned_corrections": planned_corrections,
            "planned_appeals": planned_appeals,
            "generated_files": [],
            "backup_manifest": None,
        }

    # Strict governance gate for --apply
    if not approver.strip() or not ticket.strip():
        raise ValueError(
            "Remediation --apply requires both --approver and --ticket for audit governance."
        )

    out_root = Path(output_dir) / remediation_id
    out_root.mkdir(parents=True, exist_ok=True)
    bkp_root = Path(backup_dir) / remediation_id
    bkp_root.mkdir(parents=True, exist_ok=True)

    # Save pre-remediation backup snapshot
    backup_snapshot_path = bkp_root / "pre_remediation_assessment_backup.json"
    backup_snapshot_path.write_text(json.dumps(assessment_data, indent=2), encoding="utf-8")

    generated_files: List[str] = []

    # Write corrected claim queue JSON
    corrections_path = out_root / "claim_corrections_queue.json"
    corrections_payload = {
        "remediation_id": remediation_id,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "approver": approver.strip(),
        "ticket": ticket.strip(),
        "corrections": planned_corrections,
    }
    corrections_path.write_text(json.dumps(corrections_payload, indent=2), encoding="utf-8")
    generated_files.append(str(corrections_path))

    # Write individual appeal packet Markdown files
    appeals_dir = out_root / "appeal_packets"
    appeals_dir.mkdir(parents=True, exist_ok=True)
    for appeal in planned_appeals:
        safe_claim = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(appeal["claim_id"]))
        pkt_path = appeals_dir / f"{safe_claim}_{appeal['carc_code']}_appeal.md"
        attachments_md = "\n".join(f"- [ ] {item}" for item in appeal["required_attachments"])
        citations_md = "\n".join(f"- {c}" for c in appeal["regulatory_citations"])
        pkt_content = (
            f"# {appeal['title']}\n\n"
            f"- **Remediation ID:** `{remediation_id}`\n"
            f"- **Approver:** `{approver.strip()}`\n"
            f"- **Change Ticket:** `{ticket.strip()}`\n"
            f"- **Claim ID:** `{appeal['claim_id']}`\n"
            f"- **Payer:** {appeal['payer_name']}\n"
            f"- **CARC:** `{appeal['carc_code']}`\n"
            f"- **Appeal Deadline:** `{appeal['appeal_deadline']}`\n"
            f"- **Expected Recoverable Amount:** ${float(appeal['expected_recoverable_amount']):,.2f}\n\n"
            f"## Regulatory Citations\n{citations_md}\n\n"
            f"## Required Attachments Checklist\n{attachments_md}\n\n"
            f"## Appeal Letter Body\n\n{appeal['letter_body']}\n"
        )
        pkt_path.write_text(pkt_content, encoding="utf-8")
        generated_files.append(str(pkt_path))

    # Write rollback manifest in backup directory
    rollback_manifest = {
        "remediation_id": remediation_id,
        "approver": approver.strip(),
        "ticket": ticket.strip(),
        "applied_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "output_directory": str(out_root),
        "backup_snapshot": str(backup_snapshot_path),
        "generated_files": generated_files,
        "rolled_back": False,
    }
    manifest_path = bkp_root / "rollback_manifest.json"
    manifest_path.write_text(json.dumps(rollback_manifest, indent=2), encoding="utf-8")

    return {
        "remediation_id": remediation_id,
        "mode": "APPLIED",
        "applied": True,
        "approver": approver.strip(),
        "ticket": ticket.strip(),
        "planned_corrections_count": len(planned_corrections),
        "planned_appeals_count": len(planned_appeals),
        "total_appeal_recovery_usd": round(
            sum(float(a["expected_recoverable_amount"]) for a in planned_appeals), 2
        ),
        "generated_files": generated_files,
        "backup_manifest": str(manifest_path),
    }


def rollback_remediation(manifest_path: Path) -> Dict[str, Any]:
    """Rollback a previously applied remediation by removing generated packets and marking manifest rolled back."""
    m_path = Path(manifest_path)
    if not m_path.exists():
        raise FileNotFoundError(f"Rollback manifest not found: {m_path}")

    manifest = json.loads(m_path.read_text(encoding="utf-8"))
    out_dir = Path(manifest["output_directory"])
    removed_dir = False
    if out_dir.exists() and out_dir.is_dir():
        shutil.rmtree(out_dir)
        removed_dir = True

    manifest["rolled_back"] = True
    manifest["rolled_back_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    m_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return {
        "remediation_id": manifest.get("remediation_id"),
        "rolled_back": True,
        "removed_output_directory": removed_dir,
        "backup_snapshot_preserved": manifest.get("backup_snapshot"),
    }
