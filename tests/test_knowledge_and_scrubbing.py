"""Tests for RCM knowledge base verification, deterministic scrubbing rules, PHI hashing, EDI parsing, and CARC recovery."""

from __future__ import annotations

import json
from pathlib import Path

from claimready.engine.analyzer import analyze_claims, hash_phi_value, load_claims_file
from claimready.engine.demo import run_demo_assessment
from claimready.knowledge import RcmKnowledgeBase
from claimready.models import ClaimRecord


def test_knowledge_base_verification() -> None:
    kb = RcmKnowledgeBase.load()
    ok, errors = kb.verify()
    assert ok is True, f"KB verification failed: {errors}"
    assert errors == []
    for code in ("CO-4", "CO-11", "CO-16", "CO-18", "CO-29", "CO-50", "CO-97", "PR-1", "OA-23"):
        assert kb.get_carc(code) is not None
    assert kb.get_timely_filing("Medicare")["initial_filing_days"] == 365
    assert kb.get_timely_filing("Commercial")["initial_filing_days"] == 90
    assert kb.get_timely_filing("Medicaid")["initial_filing_days"] == 180


def test_ncci_modifier_mednec_prior_auth_timely_filing_and_duplicates() -> None:
    claims = [
        # Indicator 0 NCCI (29881 + 29877) + Missing PA on 29881 Commercial
        ClaimRecord(
            claim_id="T-NCCI-0",
            patient_token=hash_phi_value("PAT-1"),
            payer_name="UHC Commercial",
            payer_class="Commercial",
            provider_npi="1245319599",
            service_date="2026-01-10",
            submission_date="2026-01-15",
            cpt_codes=["29881", "29877"],
            modifiers=[],
            icd10_codes=["M23.211"],
            billed_amount=4000.0,
        ),
        # Indicator 1 NCCI (45385 + 45380) WITH XS modifier -> clean!
        ClaimRecord(
            claim_id="T-NCCI-1-CLEAN",
            patient_token=hash_phi_value("PAT-2"),
            payer_name="BCBS Commercial",
            payer_class="Commercial",
            provider_npi="1245319599",
            service_date="2026-01-10",
            submission_date="2026-01-15",
            cpt_codes=["45385", "45380"],
            modifiers=["XS"],
            icd10_codes=["K63.5"],
            billed_amount=1500.0,
        ),
        # Missing Modifier 25 on E/M + minor proc
        ClaimRecord(
            claim_id="T-MOD25",
            patient_token=hash_phi_value("PAT-3"),
            payer_name="Aetna Commercial",
            payer_class="Commercial",
            provider_npi="1245319599",
            service_date="2026-01-12",
            submission_date="2026-01-15",
            cpt_codes=["99214", "20610"],
            modifiers=[],
            icd10_codes=["M17.11"],
            billed_amount=450.0,
        ),
        # Exact duplicate of T-MOD25
        ClaimRecord(
            claim_id="T-DUP",
            patient_token=hash_phi_value("PAT-3"),
            payer_name="Aetna Commercial",
            payer_class="Commercial",
            provider_npi="1245319599",
            service_date="2026-01-12",
            submission_date="2026-01-15",
            cpt_codes=["99214", "20610"],
            modifiers=[],
            icd10_codes=["M17.11"],
            billed_amount=450.0,
        ),
        # Medical necessity mismatch (82306 with Z00.00)
        ClaimRecord(
            claim_id="T-MEDNEC",
            patient_token=hash_phi_value("PAT-4"),
            payer_name="Medicare Part B",
            payer_class="Medicare",
            provider_npi="1245319599",
            service_date="2026-01-10",
            submission_date="2026-01-15",
            cpt_codes=["82306"],
            modifiers=[],
            icd10_codes=["Z00.00"],
            billed_amount=120.0,
        ),
        # Timely filing expired for Commercial (100 days > 90 days) + invalid NPI
        ClaimRecord(
            claim_id="T-TF-NPI",
            patient_token=hash_phi_value("PAT-5"),
            payer_name="Cigna Commercial",
            payer_class="Commercial",
            provider_npi="12345",
            service_date="2025-10-01",
            submission_date="2026-01-15",
            cpt_codes=["99213"],
            modifiers=[],
            icd10_codes=["I10"],
            billed_amount=200.0,
        ),
    ]

    assessment = analyze_claims(claims, reference_date="2026-01-15")
    by_claim = {}
    for f in assessment.scrub_findings:
        by_claim.setdefault(f.claim_id, set()).add(f.rule_id)

    assert "NCCI-001" in by_claim["T-NCCI-0"]
    assert "PA-29881" in by_claim["T-NCCI-0"]
    assert "T-NCCI-1-CLEAN" not in by_claim
    assert "MOD-25-001" in by_claim["T-MOD25"]
    assert "SCRUB-DUP-001" in by_claim["T-DUP"]
    assert "MEDNEC-003" in by_claim["T-MEDNEC"]
    assert "TF-EXPIRED-001" in by_claim["T-TF-NPI"]
    assert "SCRUB-NPI-001" in by_claim["T-TF-NPI"]


def test_carc_denial_recovery_and_appeal_deadlines() -> None:
    claims = [
        # Recoverable CO-50 within Medicare 120-day appeal window
        ClaimRecord(
            claim_id="D-REC",
            patient_token=hash_phi_value("PAT-10"),
            payer_name="Medicare Part B",
            payer_class="Medicare",
            provider_npi="1245319599",
            service_date="2025-11-01",
            submission_date="2025-11-10",
            cpt_codes=["93306"],
            icd10_codes=["I50.9"],
            billed_amount=1000.0,
            paid_amount=0.0,
            claim_status="DENIED",
            carc_code="CO-50",
            denial_date="2025-12-01",
        ),
        # Non-recoverable PR-1 deductible
        ClaimRecord(
            claim_id="D-PR1",
            patient_token=hash_phi_value("PAT-11"),
            payer_name="Aetna Commercial",
            payer_class="Commercial",
            provider_npi="1245319599",
            service_date="2025-12-01",
            submission_date="2025-12-05",
            cpt_codes=["99213"],
            icd10_codes=["J06.9"],
            billed_amount=250.0,
            paid_amount=0.0,
            claim_status="DENIED",
            carc_code="PR-1",
            denial_date="2025-12-20",
        ),
        # Expired Medicaid appeal (> 90 days since denial)
        ClaimRecord(
            claim_id="D-EXP",
            patient_token=hash_phi_value("PAT-12"),
            payer_name="Medicaid Managed Care",
            payer_class="Medicaid",
            provider_npi="1245319599",
            service_date="2025-07-01",
            submission_date="2025-07-10",
            cpt_codes=["99214"],
            icd10_codes=["E11.9"],
            billed_amount=300.0,
            paid_amount=0.0,
            claim_status="DENIED",
            carc_code="CO-4",
            denial_date="2025-08-01",
        ),
    ]
    assessment = analyze_claims(claims, reference_date="2026-01-15")
    q = {d.claim_id: d for d in assessment.denial_recovery_queue}

    assert q["D-REC"].bucket == "RECOVERABLE"
    assert q["D-REC"].expected_recoverable_amount == 720.0
    assert q["D-REC"].appeal_deadline == "2026-03-31"
    assert q["D-REC"].days_remaining_to_appeal == 75

    assert q["D-PR1"].bucket == "NON_RECOVERABLE"
    assert q["D-PR1"].urgency == "NON_APPEALABLE"
    assert q["D-PR1"].expected_recoverable_amount == 0.0

    assert q["D-EXP"].bucket == "NON_RECOVERABLE"
    assert q["D-EXP"].urgency == "EXPIRED"
    assert q["D-EXP"].expected_recoverable_amount == 0.0


def test_phi_safe_hashing_and_edi_837_835_parsing(tmp_path: Path) -> None:
    csv_file = tmp_path / "real_batch.csv"
    csv_file.write_text(
        "claim_id,patient_name,payer_name,payer_class,provider_npi,service_date,submission_date,cpt_codes,modifiers,icd10_codes,billed_amount,claim_status\n"
        "C-PHI-1,Jane Doe SSN 123-45-6789,Medicare Part B,Medicare,1245319599,2026-01-10,2026-01-15,99214,,I10,190.00,PRE_SUBMISSION\n",
        encoding="utf-8",
    )
    loaded = load_claims_file(csv_file, phi_safe=True, reference_date="2026-01-15")
    assert len(loaded) == 1
    assert loaded[0].patient_token.startswith("PHI-HASH-")
    assert "Jane Doe" not in loaded[0].patient_token
    assert "123-45-6789" not in json.dumps(loaded[0].to_dict())

    edi_file = tmp_path / "sample_835.edi"
    edi_file.write_text(
        "N1*PR*Medicare Part B~"
        "NM1*85*1*SMITH*JANE****XX*1245319599~"
        "NM1*QC*1*PATIENT*JOHN****MI*MEM998877~"
        "CLP*EDI-CLM-01*4*850.00*0.00~"
        "SVC*HC:93306*850.00*0.00~"
        "DTP*472*D8*20251201~"
        "CAS*CO*50*850.00~"
        "LQ*HE*N386~",
        encoding="utf-8",
    )
    edi_claims = load_claims_file(edi_file, phi_safe=True, reference_date="2026-01-15")
    assert len(edi_claims) == 1
    assert edi_claims[0].claim_id == "EDI-CLM-01"
    assert edi_claims[0].carc_code == "CO-50"
    assert edi_claims[0].rarc_code == "N386"
    assert edi_claims[0].patient_token.startswith("PHI-HASH-")


def test_demo_assessment_end_to_end() -> None:
    assessment = run_demo_assessment(reference_date="2026-01-15")
    assert assessment.summary.total_claims == 20
    assert assessment.summary.pre_submission_claims == 11
    assert assessment.summary.denied_claims == 9
    assert assessment.summary.expected_recoverable_amount > 0
    assert len(assessment.roadmap) == 4
    assert assessment.phi_safe_mode is True
