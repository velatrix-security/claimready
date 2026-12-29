---
name: claim-pre-submission-scrub
description: Run deterministic pre-submission healthcare claim scrubbing (NCCI PTP bundling, Modifier 25/59/X{E,S,P,U}, CPT-to-ICD-10 medical necessity, prior authorization, timely filing, and duplicate detection) using ClaimReady with zero PHI egress.
---

# Claim Pre-Submission Scrub Skill

Use this skill when auditing a pre-submission CSV, JSON, or EDI 837 claim batch for an independent clinic, dental group, or specialty practice before clearinghouse transmission.

## Pre-Flight Verification
1. Confirm the ClaimReady RCM knowledge base integrity:
   ```bash
   claimready catalog verify
   claimready doctor
   ```
2. Confirm PHI-safe mode is enabled (default). Never disable `--phi-safe` when sharing reports outside the clinic's HIPAA boundary.

## Execution Workflow
1. Run ClaimReady against the claim batch (or `--demo` for validation):
   ```bash
   claimready scan --input path/to/claims.csv --practice "Clinic Name" --out-dir reports
   ```
2. Review critical and high-severity findings in order:
   - **FRONT_END_SCRUB (`CO-16`)**: Missing/invalid 10-digit NPI or missing CPT/ICD-10 pointers.
   - **NCCI_BUNDLING (`CO-97`)**: Indicator `0` mutually exclusive edits vs Indicator `1` distinct-modifier (`XS`/`XE`/`XP`/`XU`/`59`) requirements.
   - **CODING_MODIFIER (`CO-4`)**: E/M (`99202-99215`) billed with same-day minor procedure without Modifier `25`.
   - **PRIOR_AUTHORIZATION (`CO-50`)**: Missing prior authorization numbers on high-cost imaging, infusions, surgeries, or dental crowns/implants.
   - **MEDICAL_NECESSITY (`CO-11`)**: ICD-10-CM diagnosis codes outside CMS LCD/NCD covered prefixes.
   - **TIMELY_FILING (`CO-29`)**: Claims approaching or exceeding payer-class limits (Commercial 90d, Medicaid 180d, Medicare 365d).
3. Apply audited payer-contract exceptions via `--exceptions exceptions.yaml` only when documented with an approver, ticket, and non-expired date.
4. Distribute the timestamped HTML dashboard, formula-safe `.xlsx` workbook, and SHA-256 manifest to billing leads.
