"""Deterministic Healthcare Claim Scrubber & Denial Recovery Analyzer.

Supports CSV, JSON, and simplified X12 EDI 837/835 structured inputs.
Built-in PHI-safe deterministic hashing ensures zero PHI leaves the customer boundary.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from claimready.engine.exceptions import apply_exceptions, load_exceptions
from claimready.engine.risk_and_roi import build_summary_and_roadmap
from claimready.knowledge import RcmKnowledgeBase
from claimready.models import (
    ClaimRecord,
    DenialRecoveryItem,
    RcmAssessment,
    ScrubFinding,
)


def hash_phi_value(raw_value: str, salt: str = "claimready-local-phi-boundary") -> str:
    """Deterministically hash a patient identifier so zero raw PHI appears in reports."""
    cleaned = str(raw_value or "").strip()
    if not cleaned:
        return "PHI-HASH-UNKNOWN"
    if cleaned.startswith("PHI-HASH-"):
        return cleaned
    digest = hashlib.sha256(f"{salt}:{cleaned}".encode("utf-8")).hexdigest()[:12].upper()
    return f"PHI-HASH-{digest}"


def _split_codes(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip().upper() for v in value if str(v).strip()]
    text = str(value).strip()
    if not text:
        return []
    return [part.strip().upper() for part in re.split(r"[;|,\s]+", text) if part.strip()]


def _parse_date(value: str, fallback: date) -> date:
    if not value:
        return fallback
    cleaned = str(value).strip()
    # Support YYYY-MM-DD and YYYYMMDD (EDI DTP format)
    if re.fullmatch(r"\d{8}", cleaned):
        cleaned = f"{cleaned[0:4]}-{cleaned[4:6]}-{cleaned[6:8]}"
    try:
        return date.fromisoformat(cleaned[:10])
    except ValueError:
        return fallback


def _is_valid_npi(npi: str) -> bool:
    """Validate 10-digit numeric NPI format."""
    cleaned = re.sub(r"\D", "", str(npi or ""))
    return len(cleaned) == 10 and cleaned != "0000000000"


def _parse_edi_837_835(raw_text: str, phi_safe: bool, salt: str, ref_date: str) -> List[ClaimRecord]:
    """Parse simplified X12 EDI 837 (claim) / 835 (remittance) segments into ClaimRecord objects."""
    segments = [seg.strip() for seg in raw_text.replace("\n", "").split("~") if seg.strip()]
    records: List[ClaimRecord] = []
    current: Optional[Dict[str, Any]] = None
    payer_name = "EDI Payer"
    payer_class = "Commercial"
    provider_npi = "1234567893"
    patient_raw = "EDI-PAT-001"

    def flush_current() -> None:
        nonlocal current
        if not current:
            return
        pt_token = hash_phi_value(current["patient_raw"], salt) if phi_safe else current["patient_raw"]
        records.append(
            ClaimRecord(
                claim_id=current["claim_id"],
                patient_token=pt_token,
                payer_name=current["payer_name"],
                payer_class=current["payer_class"],
                provider_npi=current["provider_npi"],
                service_date=current["service_date"],
                submission_date=current["submission_date"],
                cpt_codes=current["cpt_codes"],
                modifiers=current["modifiers"],
                icd10_codes=current["icd10_codes"],
                billed_amount=current["billed_amount"],
                paid_amount=current["paid_amount"],
                claim_status=current["claim_status"],
                carc_code=current["carc_code"],
                rarc_code=current["rarc_code"],
                denial_date=current["denial_date"],
                prior_auth_number=current["prior_auth_number"],
                specialty="EDI Imported",
                phi_deidentified=phi_safe,
            )
        )
        current = None

    for seg in segments:
        parts = seg.split("*")
        tag = parts[0].upper()
        if tag == "N1" and len(parts) >= 3 and parts[1] in ("PR", "PE"):
            payer_name = parts[2].strip() or payer_name
            lower_p = payer_name.lower()
            if "medicare advantage" in lower_p:
                payer_class = "Medicare Advantage"
            elif "medicare" in lower_p:
                payer_class = "Medicare"
            elif "medicaid" in lower_p:
                payer_class = "Medicaid"
            else:
                payer_class = "Commercial"
        elif tag == "NM1" and len(parts) >= 10:
            if parts[1] in ("85", "82"):
                provider_npi = parts[9].strip()
            elif parts[1] in ("IL", "QC"):
                patient_raw = parts[9].strip() or parts[3].strip()
        elif tag == "CLM" and len(parts) >= 3:
            flush_current()
            current = {
                "claim_id": parts[1].strip(),
                "patient_raw": patient_raw,
                "payer_name": payer_name,
                "payer_class": payer_class,
                "provider_npi": provider_npi,
                "service_date": ref_date,
                "submission_date": ref_date,
                "cpt_codes": [],
                "modifiers": [],
                "icd10_codes": [],
                "billed_amount": float(parts[2] or 0.0),
                "paid_amount": 0.0,
                "claim_status": "PRE_SUBMISSION",
                "carc_code": "",
                "rarc_code": "",
                "denial_date": "",
                "prior_auth_number": "",
            }
        elif tag == "CLP" and len(parts) >= 5:
            flush_current()
            status_code = parts[2].strip()
            billed = float(parts[3] or 0.0)
            paid = float(parts[4] or 0.0)
            current = {
                "claim_id": parts[1].strip(),
                "patient_raw": patient_raw,
                "payer_name": payer_name,
                "payer_class": payer_class,
                "provider_npi": provider_npi,
                "service_date": ref_date,
                "submission_date": ref_date,
                "cpt_codes": [],
                "modifiers": [],
                "icd10_codes": [],
                "billed_amount": billed,
                "paid_amount": paid,
                "claim_status": "DENIED" if (status_code in ("4", "22") or paid == 0.0) else "PAID",
                "carc_code": "",
                "rarc_code": "",
                "denial_date": ref_date if (status_code in ("4", "22") or paid == 0.0) else "",
                "prior_auth_number": "",
            }
        elif current is not None:
            if tag == "SV1" and len(parts) >= 2:
                comp = parts[1].split(":")
                if len(comp) >= 2:
                    current["cpt_codes"].append(comp[1].strip().upper())
                    for mod in comp[2:]:
                        if mod.strip():
                            current["modifiers"].append(mod.strip().upper())
            elif tag == "SVC" and len(parts) >= 2:
                comp = parts[1].split(":")
                if len(comp) >= 2:
                    current["cpt_codes"].append(comp[1].strip().upper())
                    for mod in comp[2:]:
                        if mod.strip():
                            current["modifiers"].append(mod.strip().upper())
            elif tag == "HI":
                for elem in parts[1:]:
                    comp = elem.split(":")
                    if len(comp) >= 2 and comp[1].strip():
                        current["icd10_codes"].append(comp[1].strip().upper())
            elif tag == "DTP" and len(parts) >= 4:
                dt_raw = parts[3].strip().split("-")[0]
                dt_iso = _parse_date(dt_raw, date.fromisoformat(ref_date)).isoformat()
                if parts[1] in ("472", "232"):
                    current["service_date"] = dt_iso
                elif parts[1] in ("050", "405"):
                    current["denial_date"] = dt_iso
            elif tag == "REF" and len(parts) >= 3 and parts[1] == "G1":
                current["prior_auth_number"] = parts[2].strip()
            elif tag == "CAS" and len(parts) >= 3:
                grp = parts[1].strip().upper()
                rsn = parts[2].strip().upper()
                current["carc_code"] = f"{grp}-{rsn}"
                current["claim_status"] = "DENIED"
                if not current["denial_date"]:
                    current["denial_date"] = ref_date
            elif tag == "LQ" and len(parts) >= 3 and parts[1] == "HE":
                current["rarc_code"] = parts[2].strip().upper()

    flush_current()
    return records


def load_claims_file(
    input_path: Path,
    phi_safe: bool = True,
    phi_salt: str = "claimready-local-phi-boundary",
    reference_date: Optional[str] = None,
) -> List[ClaimRecord]:
    """Load real claim batch from CSV, JSON, or simplified EDI 837/835 file."""
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"Claims input file not found: {path}")

    ref_str = reference_date or date.today().isoformat()
    suffix = path.suffix.lower()
    raw_text = path.read_text(encoding="utf-8-sig")

    if suffix in (".edi", ".837", ".835", ".x12", ".txt") and ("CLM*" in raw_text or "CLP*" in raw_text):
        return _parse_edi_837_835(raw_text, phi_safe=phi_safe, salt=phi_salt, ref_date=ref_str)

    raw_rows: List[Dict[str, Any]] = []
    if suffix == ".json":
        parsed = json.loads(raw_text)
        raw_rows = parsed.get("claims", parsed) if isinstance(parsed, dict) else parsed
    elif suffix == ".csv":
        reader = csv.DictReader(raw_text.splitlines())
        raw_rows = list(reader)
    else:
        raise ValueError(f"Unsupported claim batch format: {suffix}. Use .csv, .json, .edi, .837, or .835")

    records: List[ClaimRecord] = []
    for idx, row in enumerate(raw_rows, start=1):
        claim_id = str(row.get("claim_id") or f"CLM-{idx:05d}").strip()
        raw_patient = str(
            row.get("patient_token")
            or row.get("patient_id")
            or row.get("member_id")
            or row.get("patient_name")
            or f"PAT-{idx:05d}"
        ).strip()
        patient_token = hash_phi_value(raw_patient, salt=phi_salt) if phi_safe else raw_patient

        payer_name = str(row.get("payer_name") or "Unknown Payer").strip()
        payer_class = str(row.get("payer_class") or "Commercial").strip()
        provider_npi = str(row.get("provider_npi") or "").strip()
        service_date = str(row.get("service_date") or ref_str).strip()
        submission_date = str(row.get("submission_date") or ref_str).strip()
        cpt_codes = _split_codes(row.get("cpt_codes") or row.get("cpt_code"))
        modifiers = _split_codes(row.get("modifiers") or row.get("modifier"))
        icd10_codes = _split_codes(row.get("icd10_codes") or row.get("icd10_code") or row.get("diagnosis_codes"))
        billed_amount = float(row.get("billed_amount") or 0.0)
        paid_amount = float(row.get("paid_amount") or 0.0)
        carc_code = str(row.get("carc_code") or "").strip().upper()
        rarc_code = str(row.get("rarc_code") or "").strip().upper()
        claim_status = str(row.get("claim_status") or ("DENIED" if carc_code else "PRE_SUBMISSION")).strip().upper()
        denial_date = str(row.get("denial_date") or (ref_str if claim_status in ("DENIED", "REJECTED") else "")).strip()
        prior_auth_number = str(row.get("prior_auth_number") or "").strip()
        place_of_service = str(row.get("place_of_service") or "11").strip()
        specialty = str(row.get("specialty") or "General Practice").strip()

        records.append(
            ClaimRecord(
                claim_id=claim_id,
                patient_token=patient_token,
                payer_name=payer_name,
                payer_class=payer_class,
                provider_npi=provider_npi,
                service_date=service_date,
                submission_date=submission_date,
                cpt_codes=cpt_codes,
                modifiers=modifiers,
                icd10_codes=icd10_codes,
                billed_amount=billed_amount,
                paid_amount=paid_amount,
                claim_status=claim_status,
                carc_code=carc_code,
                rarc_code=rarc_code,
                denial_date=denial_date,
                prior_auth_number=prior_auth_number,
                place_of_service=place_of_service,
                specialty=specialty,
                phi_deidentified=phi_safe,
            )
        )
    return records


def analyze_claims(
    claims: List[ClaimRecord],
    kb: Optional[RcmKnowledgeBase] = None,
    practice_name: str = "Independent Practice",
    input_source: str = "batch",
    reference_date: Optional[str] = None,
    phi_safe_mode: bool = True,
    exceptions_path: Optional[Path] = None,
) -> RcmAssessment:
    """Run deterministic pre-submission claim scrubbing and historical denial recovery classification."""
    knowledge = kb or RcmKnowledgeBase.load()
    ref_dt = _parse_date(reference_date or date.today().isoformat(), date.today())
    ref_str = ref_dt.isoformat()

    scrub_findings: List[ScrubFinding] = []
    denial_queue: List[DenialRecoveryItem] = []

    finding_seq = 0
    recovery_seq = 0

    def add_finding(
        claim: ClaimRecord,
        rule_id: str,
        category: str,
        severity: str,
        predicted_carc: str,
        title: str,
        description: str,
        recommended_fix: str,
    ) -> None:
        nonlocal finding_seq
        finding_seq += 1
        scrub_findings.append(
            ScrubFinding(
                finding_id=f"SCRUB-{finding_seq:04d}",
                claim_id=claim.claim_id,
                patient_token=claim.patient_token,
                payer_name=claim.payer_name,
                payer_class=claim.payer_class,
                rule_id=rule_id,
                category=category,
                severity=severity,
                predicted_carc=predicted_carc,
                title=title,
                description=description,
                recommended_fix=recommended_fix,
                at_risk_amount=round(claim.billed_amount, 2),
                cpt_codes=list(claim.cpt_codes),
                icd10_codes=list(claim.icd10_codes),
                modifiers=list(claim.modifiers),
            )
        )

    # Track duplicate signature across pre-submission claims
    seen_signatures: Dict[Tuple[str, str, Tuple[str, ...], str], str] = {}

    em_cpts = set(knowledge.modifier_rules.get("25", {}).get("em_cpt_prefixes", []))
    minor_proc_cpts = set(knowledge.modifier_rules.get("25", {}).get("minor_procedure_cpts", []))
    med_nec_by_cpt = {r["cpt_code"]: r for r in knowledge.medical_necessity_rules}

    for claim in claims:
        status = claim.claim_status.upper()
        cpt_set = set(claim.cpt_codes)
        mod_set = set(claim.modifiers)

        if status == "PRE_SUBMISSION":
            # 1. Front-end NPI / missing codes check (CO-16 prevention)
            if not _is_valid_npi(claim.provider_npi):
                add_finding(
                    claim=claim,
                    rule_id="SCRUB-NPI-001",
                    category="FRONT_END_SCRUB",
                    severity="CRITICAL",
                    predicted_carc="CO-16",
                    title="Missing or invalid 10-digit rendering Provider NPI",
                    description=f"Provider NPI '{claim.provider_npi or 'EMPTY'}' fails 10-digit validation; clearinghouse/payer will reject under CO-16/MA130.",
                    recommended_fix="Populate valid 10-digit Type 1/Type 2 NPI from NPPES registry before claim transmission.",
                )

            if not claim.cpt_codes or not claim.icd10_codes:
                add_finding(
                    claim=claim,
                    rule_id="SCRUB-DATA-002",
                    category="FRONT_END_SCRUB",
                    severity="CRITICAL",
                    predicted_carc="CO-16",
                    title="Missing CPT/HCPCS procedure or ICD-10 diagnosis code",
                    description="Claim is missing required procedure or diagnosis pointers needed for adjudication.",
                    recommended_fix="Populate valid CPT/HCPCS and linked ICD-10-CM codes from the signed encounter note.",
                )

            # 2. Duplicate claim detection (CO-18 prevention)
            sig = (claim.patient_token, claim.service_date, tuple(sorted(claim.cpt_codes)), claim.provider_npi)
            if sig in seen_signatures:
                orig_id = seen_signatures[sig]
                add_finding(
                    claim=claim,
                    rule_id="SCRUB-DUP-001",
                    category="DUPLICATE_SUBMISSION",
                    severity="HIGH",
                    predicted_carc="CO-18",
                    title="Potential duplicate claim detected in submission batch",
                    description=f"Claim {claim.claim_id} matches earlier claim {orig_id} for the same patient token, DOS ({claim.service_date}), CPTs, and provider.",
                    recommended_fix="Hold claim from transmission. Void if duplicate, or append modifier 76/77/XE if clinically distinct repeat session.",
                )
            else:
                seen_signatures[sig] = claim.claim_id

            # 3. NCCI Procedure-to-Procedure (PTP) bundling edits (CO-97 prevention)
            for edit in knowledge.ncci_ptp_edits:
                col1 = edit["column1_cpt"]
                col2 = edit["column2_cpt"]
                if col1 in cpt_set and col2 in cpt_set:
                    indicator = str(edit.get("modifier_indicator", "0"))
                    allowed_mods = set(edit.get("allowed_modifiers", []))
                    if indicator == "0":
                        add_finding(
                            claim=claim,
                            rule_id=edit["edit_id"],
                            category="NCCI_BUNDLING",
                            severity="CRITICAL",
                            predicted_carc="CO-97",
                            title=f"NCCI PTP Mutually Exclusive Edit ({col1} + {col2}, Indicator 0)",
                            description=edit["description"],
                            recommended_fix=f"Remove bundled Column 2 code {col2} (or substitute combined CPT if applicable); modifier override is not permitted.",
                        )
                    elif not (mod_set & allowed_mods):
                        add_finding(
                            claim=claim,
                            rule_id=edit["edit_id"],
                            category="NCCI_BUNDLING",
                            severity="HIGH",
                            predicted_carc="CO-97",
                            title=f"NCCI PTP Bundling Edit ({col1} + {col2}) Missing Distinct Modifier",
                            description=edit["description"],
                            recommended_fix=f"Verify distinct anatomical site/encounter in chart and append one of {', '.join(sorted(allowed_mods))} to {col2}.",
                        )

            # 4. Modifier 25 validation (E/M + minor procedure on same DOS) (CO-4 prevention)
            has_em = bool(cpt_set & em_cpts)
            has_minor_proc = bool(cpt_set & minor_proc_cpts)
            if has_em and has_minor_proc and "25" not in mod_set:
                add_finding(
                    claim=claim,
                    rule_id="MOD-25-001",
                    category="CODING_MODIFIER",
                    severity="HIGH",
                    predicted_carc="CO-4",
                    title="Missing Modifier 25 on E/M billed with same-day minor procedure",
                    description=f"E/M code billed alongside minor procedure ({', '.join(sorted(cpt_set))}) without Modifier 25.",
                    recommended_fix="Confirm chart documents a significant, separately identifiable E/M service and append Modifier 25 to the E/M line.",
                )

            # 5. CPT-to-ICD-10 medical necessity rules (CO-11 / CO-50 prevention)
            for cpt in claim.cpt_codes:
                rule = med_nec_by_cpt.get(cpt)
                if not rule:
                    continue
                allowed_prefixes = rule.get("allowed_icd10_prefixes", [])
                matched = any(
                    any(icd.startswith(pref.upper()) for pref in allowed_prefixes)
                    for icd in claim.icd10_codes
                )
                if not matched:
                    add_finding(
                        claim=claim,
                        rule_id=rule["rule_id"],
                        category="MEDICAL_NECESSITY",
                        severity="HIGH",
                        predicted_carc="CO-11",
                        title=f"CPT {cpt} lacks LCD/NCD-supported ICD-10 diagnosis",
                        description=(
                            f"Submitted ICD-10 codes ({', '.join(claim.icd10_codes) or 'NONE'}) do not match covered prefixes "
                            f"({', '.join(allowed_prefixes)}) under {rule.get('policy_reference', 'payer policy')}."
                        ),
                        recommended_fix="Query provider documentation for clinically supported diagnosis code or obtain signed ABN if non-covered.",
                    )

            # 6. Prior authorization triggers
            for cpt in claim.cpt_codes:
                pa_rule = knowledge.prior_auth_triggers.get(cpt)
                if not pa_rule:
                    continue
                req_classes = {c.lower() for c in pa_rule.get("payer_classes", [])}
                if claim.payer_class.lower() in req_classes and not claim.prior_auth_number:
                    add_finding(
                        claim=claim,
                        rule_id=f"PA-{cpt}",
                        category="PRIOR_AUTHORIZATION",
                        severity="CRITICAL",
                        predicted_carc="CO-50",
                        title=f"Missing Prior Authorization number for CPT {cpt} ({claim.payer_class})",
                        description=f"CPT {cpt} ({pa_rule.get('description', '')}) requires prior authorization for {claim.payer_class} plans.",
                        recommended_fix="Obtain and enter approved prior authorization number in Loop 2300 REF*G1 before submission.",
                    )

            # 7. Timely filing check (CO-29 prevention)
            tf_rule = knowledge.get_timely_filing(claim.payer_class)
            limit_days = int(tf_rule.get("initial_filing_days", 90))
            dos_dt = _parse_date(claim.service_date, ref_dt)
            sub_dt = _parse_date(claim.submission_date, ref_dt)
            age_days = (sub_dt - dos_dt).days
            if age_days > limit_days:
                add_finding(
                    claim=claim,
                    rule_id="TF-EXPIRED-001",
                    category="TIMELY_FILING",
                    severity="CRITICAL",
                    predicted_carc="CO-29",
                    title=f"Timely filing window exceeded ({age_days} days vs {limit_days}-day {claim.payer_class} limit)",
                    description=f"DOS {claim.service_date} to submission {claim.submission_date} exceeds {claim.payer_class} contractual limit ({tf_rule.get('regulatory_citation', '')}).",
                    recommended_fix="Attach proof of prior timely submission (277CA) or retroactive eligibility; otherwise flag for timely-filing write-off review.",
                )
            elif age_days >= int(limit_days * 0.8):
                days_left = limit_days - age_days
                add_finding(
                    claim=claim,
                    rule_id="TF-WARN-002",
                    category="TIMELY_FILING",
                    severity="MEDIUM",
                    predicted_carc="CO-29",
                    title=f"Timely filing deadline approaching ({days_left} days remaining)",
                    description=f"Claim is {age_days} days past DOS against a {limit_days}-day {claim.payer_class} timely filing limit.",
                    recommended_fix="Prioritize immediate clearinghouse transmission to avoid CO-29 timely filing denial.",
                )

        elif status in ("DENIED", "REJECTED") or claim.carc_code:
            # Historical denial classification & recovery calculation
            recovery_seq += 1
            carc = claim.carc_code or "CO-16"
            carc_meta = knowledge.get_carc(carc) or {
                "category": "UNCLASSIFIED_DENIAL",
                "recoverable": True,
                "recovery_probability": 0.50,
                "root_cause": f"Unclassified denial code {carc}.",
                "remediation_action": "Review 835 ERA remark codes and payer policy to determine appeal eligibility.",
                "appeal_template_id": "APPEAL-MEDICAL-NECESSITY",
            }
            denied_amount = round(max(0.0, claim.billed_amount - claim.paid_amount), 2)
            tf_rule = knowledge.get_timely_filing(claim.payer_class)
            appeal_window = int(tf_rule.get("appeal_filing_days", 120))
            denial_dt = _parse_date(claim.denial_date or claim.submission_date, ref_dt)
            deadline_dt = denial_dt + timedelta(days=appeal_window)
            days_remaining = (deadline_dt - ref_dt).days

            prob = float(carc_meta.get("recovery_probability", 0.0))
            is_recoverable_code = bool(carc_meta.get("recoverable", False))

            if not is_recoverable_code and prob == 0.0:
                bucket = "NON_RECOVERABLE"
                urgency = "NON_APPEALABLE"
                expected_rec = 0.0
            elif days_remaining < 0:
                bucket = "NON_RECOVERABLE"
                urgency = "EXPIRED"
                expected_rec = 0.0
            elif not is_recoverable_code and prob > 0.0:
                # e.g., CO-18 or CO-29 only partially recoverable with proof
                bucket = "PARTIALLY_RECOVERABLE"
                urgency = "IMMEDIATE" if days_remaining <= 15 else ("HIGH" if days_remaining <= 30 else "STANDARD")
                expected_rec = round(denied_amount * prob, 2)
            else:
                bucket = "RECOVERABLE"
                urgency = "IMMEDIATE" if days_remaining <= 15 else ("HIGH" if days_remaining <= 30 else "STANDARD")
                expected_rec = round(denied_amount * prob, 2)

            tpl_id = str(carc_meta.get("appeal_template_id", "APPEAL-MEDICAL-NECESSITY"))
            tpl = knowledge.get_appeal_template(tpl_id)
            citations = list(tpl.get("regulatory_citations", []))

            denial_queue.append(
                DenialRecoveryItem(
                    recovery_id=f"DEN-{recovery_seq:04d}",
                    claim_id=claim.claim_id,
                    patient_token=claim.patient_token,
                    payer_name=claim.payer_name,
                    payer_class=claim.payer_class,
                    service_date=claim.service_date,
                    denial_date=denial_dt.isoformat(),
                    carc_code=carc,
                    rarc_code=claim.rarc_code,
                    category=str(carc_meta.get("category", "OTHER")),
                    bucket=bucket,
                    billed_amount=round(claim.billed_amount, 2),
                    denied_amount=denied_amount,
                    recovery_probability=prob,
                    expected_recoverable_amount=expected_rec,
                    appeal_deadline=deadline_dt.isoformat(),
                    days_remaining_to_appeal=days_remaining,
                    urgency=urgency,
                    root_cause=str(carc_meta.get("root_cause", "")),
                    recommended_action=str(carc_meta.get("remediation_action", "")),
                    appeal_template_id=tpl_id,
                    regulatory_citations=citations,
                    cpt_codes=list(claim.cpt_codes),
                    icd10_codes=list(claim.icd10_codes),
                )
            )

    # Evaluate and apply payer-contract exceptions
    exceptions = load_exceptions(exceptions_path, reference_date=ref_str) if exceptions_path else []
    scrub_findings, active_exc_applied, expired_exc_count = apply_exceptions(scrub_findings, exceptions)

    # Sort appeal queue by urgency & expected recoverable dollars descending
    urgency_rank = {"IMMEDIATE": 0, "HIGH": 1, "STANDARD": 2, "EXPIRED": 3, "NON_APPEALABLE": 4}
    denial_queue.sort(key=lambda d: (urgency_rank.get(d.urgency, 9), -d.expected_recoverable_amount))

    summary, roadmap = build_summary_and_roadmap(
        claims=claims,
        scrub_findings=scrub_findings,
        denial_queue=denial_queue,
        phi_safe_mode=phi_safe_mode,
        active_exceptions_applied=active_exc_applied,
        expired_exceptions_count=expired_exc_count,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assessment_id = f"CR-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"

    return RcmAssessment(
        assessment_id=assessment_id,
        practice_name=practice_name,
        generated_at=now_iso,
        reference_date=ref_str,
        catalog_id=knowledge.catalog_id,
        input_source=input_source,
        phi_safe_mode=phi_safe_mode,
        summary=summary,
        claims=claims,
        scrub_findings=scrub_findings,
        denial_recovery_queue=denial_queue,
        roadmap=roadmap,
        exceptions_evaluated=exceptions,
    )
