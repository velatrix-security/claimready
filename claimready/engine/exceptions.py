"""Audited payer-contract exception register with automatic expiry evaluation."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from claimready.models import ExceptionRecord, ScrubFinding


def _parse_iso_date(value: str) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def load_exceptions(
    path: Optional[Path],
    reference_date: str,
) -> List[ExceptionRecord]:
    """Load audited payer-contract exceptions from YAML or JSON and evaluate expiry."""
    if not path:
        return []
    exc_path = Path(path)
    if not exc_path.exists():
        raise FileNotFoundError(f"Exceptions register not found: {exc_path}")

    raw_text = exc_path.read_text(encoding="utf-8")
    if exc_path.suffix.lower() in (".yaml", ".yml"):
        parsed = yaml.safe_load(raw_text) or {}
    else:
        parsed = json.loads(raw_text)

    items = parsed.get("exceptions", parsed) if isinstance(parsed, dict) else parsed
    ref_dt = _parse_iso_date(reference_date) or date.today()

    records: List[ExceptionRecord] = []
    for idx, item in enumerate(items or [], start=1):
        if not isinstance(item, dict):
            continue
        expires_on = str(item.get("expires_on", "")).strip()
        exp_dt = _parse_iso_date(expires_on)
        status = "ACTIVE"
        if exp_dt is not None and exp_dt < ref_dt:
            status = "EXPIRED"
        records.append(
            ExceptionRecord(
                exception_id=str(item.get("exception_id", f"EXC-{idx:03d}")),
                payer_name=str(item.get("payer_name", "*")).strip(),
                rule_id=str(item.get("rule_id", "*")).strip(),
                cpt_code=str(item.get("cpt_code", "")).strip(),
                reason=str(item.get("reason", "")).strip(),
                approver=str(item.get("approver", "")).strip(),
                ticket=str(item.get("ticket", "")).strip(),
                expires_on=expires_on,
                status=status,
            )
        )
    return records


def apply_exceptions(
    findings: List[ScrubFinding],
    exceptions: List[ExceptionRecord],
) -> Tuple[List[ScrubFinding], int, int]:
    """Annotate/suppress findings matching active, non-expired payer-contract exceptions."""
    active_applied = 0
    expired_count = sum(1 for e in exceptions if e.status == "EXPIRED")
    active_exceptions = [e for e in exceptions if e.status == "ACTIVE"]

    for finding in findings:
        for exc in active_exceptions:
            payer_match = exc.payer_name == "*" or exc.payer_name.lower() == finding.payer_name.lower()
            rule_match = exc.rule_id == "*" or exc.rule_id.upper() == finding.rule_id.upper()
            cpt_match = (not exc.cpt_code) or (exc.cpt_code in finding.cpt_codes)
            if payer_match and rule_match and cpt_match:
                finding.suppressed_by_exception = exc.exception_id
                finding.exception_note = (
                    f"Suppressed by active payer-contract exception {exc.exception_id} "
                    f"(Approver: {exc.approver or 'N/A'}, Ticket: {exc.ticket or 'N/A'}, "
                    f"Expires: {exc.expires_on or 'N/A'}): {exc.reason}"
                )
                active_applied += 1
                break

    return findings, active_applied, expired_count
