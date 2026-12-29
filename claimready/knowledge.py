"""Knowledge base loader and verifier for ClaimReady RCM rules."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REQUIRED_TOP_LEVEL_KEYS = [
    "schema_version",
    "catalog_id",
    "last_updated",
    "regulatory_sources",
    "carc_codes",
    "rarc_codes",
    "ncci_ptp_edits",
    "modifier_rules",
    "medical_necessity_rules",
    "timely_filing_limits",
    "prior_auth_triggers",
    "appeal_templates",
]

REQUIRED_CARC_CODES = [
    "CO-4",
    "CO-11",
    "CO-16",
    "CO-18",
    "CO-29",
    "CO-50",
    "CO-97",
    "PR-1",
    "OA-23",
]


def default_knowledge_path() -> Path:
    return Path(__file__).resolve().parent.parent / "knowledge" / "rcm_knowledge_base.json"


class RcmKnowledgeBase:
    """Verified, deterministic RCM rules catalog."""

    def __init__(self, data: Dict[str, Any], source_path: Path, sha256_hex: str) -> None:
        self.data = data
        self.source_path = source_path
        self.sha256_hex = sha256_hex

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "RcmKnowledgeBase":
        kb_path = Path(path) if path else default_knowledge_path()
        raw_bytes = kb_path.read_bytes()
        sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
        data = json.loads(raw_bytes.decode("utf-8"))
        return cls(data=data, source_path=kb_path, sha256_hex=sha256_hex)

    @property
    def catalog_id(self) -> str:
        return str(self.data.get("catalog_id", "unknown"))

    @property
    def carc_codes(self) -> Dict[str, Dict[str, Any]]:
        return self.data.get("carc_codes", {})

    @property
    def rarc_codes(self) -> Dict[str, str]:
        return self.data.get("rarc_codes", {})

    @property
    def ncci_ptp_edits(self) -> List[Dict[str, Any]]:
        return self.data.get("ncci_ptp_edits", [])

    @property
    def modifier_rules(self) -> Dict[str, Dict[str, Any]]:
        return self.data.get("modifier_rules", {})

    @property
    def medical_necessity_rules(self) -> List[Dict[str, Any]]:
        return self.data.get("medical_necessity_rules", [])

    @property
    def timely_filing_limits(self) -> Dict[str, Dict[str, Any]]:
        return self.data.get("timely_filing_limits", {})

    @property
    def prior_auth_triggers(self) -> Dict[str, Dict[str, Any]]:
        return self.data.get("prior_auth_triggers", {})

    @property
    def appeal_templates(self) -> Dict[str, Dict[str, Any]]:
        return self.data.get("appeal_templates", {})

    def get_carc(self, code: str) -> Optional[Dict[str, Any]]:
        normalized = code.strip().upper()
        return self.carc_codes.get(normalized)

    def get_timely_filing(self, payer_class: str) -> Dict[str, Any]:
        limits = self.timely_filing_limits
        if payer_class in limits:
            return limits[payer_class]
        for key, val in limits.items():
            if key.lower() == payer_class.strip().lower():
                return val
        return limits.get("Commercial", {"initial_filing_days": 90, "appeal_filing_days": 180})

    def get_appeal_template(self, template_id: str) -> Dict[str, Any]:
        return self.appeal_templates.get(
            template_id,
            self.appeal_templates.get("APPEAL-MEDICAL-NECESSITY", {}),
        )

    def render_appeal_letter(
        self,
        template_id: str,
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        tpl = self.get_appeal_template(template_id)
        citations = tpl.get("regulatory_citations", [])
        safe_ctx = {
            "claim_id": context.get("claim_id", "N/A"),
            "payer_name": context.get("payer_name", "Unknown Payer"),
            "dos": context.get("service_date", "N/A"),
            "cpt_codes": ", ".join(context.get("cpt_codes", [])) or "N/A",
            "icd10_codes": ", ".join(context.get("icd10_codes", [])) or "N/A",
            "carc_code": context.get("carc_code", "N/A"),
            "billed_amount": float(context.get("billed_amount", 0.0)),
            "recoverable_amount": float(context.get("expected_recoverable_amount", 0.0)),
            "recommended_action": context.get("recommended_action", "See attached documentation"),
            "citations": "; ".join(citations),
        }
        body = str(tpl.get("body_template", "")).format(**safe_ctx)
        return {
            "template_id": tpl.get("template_id", template_id),
            "title": tpl.get("title", "Payer Appeal Packet"),
            "regulatory_citations": citations,
            "required_attachments": tpl.get("required_attachments", []),
            "letter_body": body,
        }

    def verify(self) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        for key in REQUIRED_TOP_LEVEL_KEYS:
            if key not in self.data:
                errors.append(f"Missing top-level key: {key}")

        for code in REQUIRED_CARC_CODES:
            if code not in self.carc_codes:
                errors.append(f"Missing required CARC code: {code}")

        for code, entry in self.carc_codes.items():
            tpl_id = entry.get("appeal_template_id")
            if not tpl_id or tpl_id not in self.appeal_templates:
                errors.append(f"CARC {code} references missing appeal_template_id: {tpl_id}")
            prob = entry.get("recovery_probability", -1)
            if not isinstance(prob, (int, float)) or not (0.0 <= float(prob) <= 1.0):
                errors.append(f"CARC {code} has invalid recovery_probability: {prob}")

        if len(self.ncci_ptp_edits) < 4:
            errors.append("Expected at least 4 NCCI PTP edit rules.")
        if len(self.medical_necessity_rules) < 4:
            errors.append("Expected at least 4 CPT-to-ICD-10 medical necessity rules.")
        for payer_cls in ("Medicare", "Commercial", "Medicaid"):
            if payer_cls not in self.timely_filing_limits:
                errors.append(f"Missing timely_filing_limits entry for {payer_cls}")

        return (len(errors) == 0, errors)
