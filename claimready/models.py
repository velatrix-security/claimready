"""Typed data models for ClaimReady RCM scrubbing, denial recovery, and reporting."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ClaimRecord:
    claim_id: str
    patient_token: str
    payer_name: str
    payer_class: str  # Medicare, Commercial, Medicaid, Medicare Advantage, TRICARE
    provider_npi: str
    service_date: str  # YYYY-MM-DD
    submission_date: str  # YYYY-MM-DD
    cpt_codes: List[str] = field(default_factory=list)
    modifiers: List[str] = field(default_factory=list)
    icd10_codes: List[str] = field(default_factory=list)
    billed_amount: float = 0.0
    paid_amount: float = 0.0
    claim_status: str = "PRE_SUBMISSION"  # PRE_SUBMISSION, PAID, DENIED, REJECTED
    carc_code: str = ""
    rarc_code: str = ""
    denial_date: str = ""
    prior_auth_number: str = ""
    place_of_service: str = "11"
    specialty: str = "General Practice"
    phi_deidentified: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ScrubFinding:
    finding_id: str
    claim_id: str
    patient_token: str
    payer_name: str
    payer_class: str
    rule_id: str
    category: str
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    predicted_carc: str
    title: str
    description: str
    recommended_fix: str
    at_risk_amount: float
    cpt_codes: List[str] = field(default_factory=list)
    icd10_codes: List[str] = field(default_factory=list)
    modifiers: List[str] = field(default_factory=list)
    suppressed_by_exception: Optional[str] = None
    exception_note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DenialRecoveryItem:
    recovery_id: str
    claim_id: str
    patient_token: str
    payer_name: str
    payer_class: str
    service_date: str
    denial_date: str
    carc_code: str
    rarc_code: str
    category: str
    bucket: str  # RECOVERABLE, PARTIALLY_RECOVERABLE, NON_RECOVERABLE
    billed_amount: float
    denied_amount: float
    recovery_probability: float
    expected_recoverable_amount: float
    appeal_deadline: str
    days_remaining_to_appeal: int
    urgency: str  # IMMEDIATE, HIGH, STANDARD, EXPIRED, NON_APPEALABLE
    root_cause: str
    recommended_action: str
    appeal_template_id: str
    regulatory_citations: List[str] = field(default_factory=list)
    cpt_codes: List[str] = field(default_factory=list)
    icd10_codes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExceptionRecord:
    exception_id: str
    payer_name: str
    rule_id: str
    cpt_code: str = ""
    reason: str = ""
    approver: str = ""
    ticket: str = ""
    expires_on: str = ""  # YYYY-MM-DD
    status: str = "ACTIVE"  # ACTIVE, EXPIRED

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RoadmapWave:
    wave: int
    name: str
    focus: str
    target_categories: List[str]
    claim_count: int
    revenue_impact_usd: float
    estimated_effort: str
    actions: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RcmSummary:
    total_claims: int
    pre_submission_claims: int
    clean_pre_submission_claims: int
    flagged_pre_submission_claims: int
    clean_claim_rate_pct: float
    denied_claims: int
    recoverable_denials: int
    non_recoverable_denials: int
    total_billed_amount: float
    at_risk_pre_submission_amount: float
    total_denied_amount: float
    expected_recoverable_amount: float
    non_recoverable_writeoff_amount: float
    estimated_days_in_ar_reduction: float
    rework_cost_saved_usd: float
    projected_annual_net_benefit_usd: float
    phi_safe_mode: bool
    active_exceptions_applied: int
    expired_exceptions_count: int
    severity_counts: Dict[str, int] = field(default_factory=dict)
    carc_breakdown: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    payer_breakdown: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RcmAssessment:
    assessment_id: str
    practice_name: str
    generated_at: str
    reference_date: str
    catalog_id: str
    input_source: str
    phi_safe_mode: bool
    summary: RcmSummary
    claims: List[ClaimRecord] = field(default_factory=list)
    scrub_findings: List[ScrubFinding] = field(default_factory=list)
    denial_recovery_queue: List[DenialRecoveryItem] = field(default_factory=list)
    roadmap: List[RoadmapWave] = field(default_factory=list)
    exceptions_evaluated: List[ExceptionRecord] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "assessment_id": self.assessment_id,
            "practice_name": self.practice_name,
            "generated_at": self.generated_at,
            "reference_date": self.reference_date,
            "catalog_id": self.catalog_id,
            "input_source": self.input_source,
            "phi_safe_mode": self.phi_safe_mode,
            "summary": self.summary.to_dict(),
            "claims": [c.to_dict() for c in self.claims],
            "scrub_findings": [f.to_dict() for f in self.scrub_findings],
            "denial_recovery_queue": [d.to_dict() for d in self.denial_recovery_queue],
            "roadmap": [w.to_dict() for w in self.roadmap],
            "exceptions_evaluated": [e.to_dict() for e in self.exceptions_evaluated],
        }
