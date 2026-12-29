# ClaimReady - Enterprise Healthcare Claim Scrubber & Denial Recovery Engine

ClaimReady is a deterministic, zero-PHI-egress Healthcare Revenue Cycle Management (RCM) claim scrubbing and denial recovery platform built for independent clinics, dental groups, and specialty practices.

It validates pre-submission claim batches (CSV, JSON, and simplified X12 EDI 837/835) against verified NCCI Procedure-to-Procedure (PTP) edits, Modifier 25/59/X{E,S,P,U} rules, CPT-to-ICD-10 medical necessity policies, prior-authorization triggers, and payer-class timely filing limits, while classifying historical denied claims by CARC/RARC into actionable appeal queues with statutory deadlines and regulatory citations.

> **HIPAA Zero-PHI-Egress Architecture:** ClaimReady executes deterministically inside the customer's local workstation, private VPC, or clearinghouse staging boundary. By default (`phi_safe=True`), all patient identifiers (`patient_id`, `patient_name`, `member_id`) are hashed locally into deterministic `PHI-HASH-<12HEX>` tokens using SHA-256 so zero Protected Health Information (PHI) ever leaves the practice boundary or enters exported reports.

## 1. Architecture Overview

```mermaid
flowchart LR
    A["Clinic / Dental EHR & Billing Exports<br/>(CSV / JSON / EDI 837 & 835)"] --> B["PHI-Safe De-Identification Layer<br/>(Local SHA-256 Tokenization)"]
    B --> C["ClaimReady Deterministic Engine<br/>(NCCI PTP, Modifiers, LCD/NCD, PA, Timely Filing, CARC)"]
    K["Verified RCM Knowledge Base<br/>(knowledge/rcm_knowledge_base.json)"] --> C
    E["Audited Payer-Contract Exceptions<br/>(YAML / JSON with Expiry)"] --> C
    C --> D["Tamper-Evident Exporters<br/>(JSON, Formula-Safe CSV, 4-Sheet XLSX, Offline HTML, MD, SARIF, SHA-256)"]
    C --> R["Approval-Gated Remediation<br/>(Dry-Run Default, Approver + Ticket, Backup & Rollback)"]
    C --> M["JSON-RPC 2.0 MCP Server<br/>(6 RCM Tools)"]
    D --> P["Amplify React 18 Portal<br/>(S3 + CloudFront OAC + Cognito PKCE + API Gateway JWT)"]
```

## 2. Minimum Requirements & Prerequisites

- **Python:** 3.10 or higher (`PyYAML>=6.0.1`, `pytest>=8.0.0` for tests)
- **Node.js (optional, for Web Portal):** Node.js 18+ and npm 9+
- **Windows PowerShell (optional):** PowerShell 5.1+ for `powershell/ClaimReady`
- **AWS CLI (optional, for Cloud Portal deployment):** AWS CLI v2 with IAM permissions for CloudFormation, S3, CloudFront, Cognito, KMS, DynamoDB, API Gateway, and CloudWatch Logs

## 3. Pre-Flight Verification

Run pre-flight checks before scanning any claim batch or deploying infrastructure:

```powershell
# 1. Verify Python runtime
python --version

# 2. Install ClaimReady in editable mode
pip install -e ".[dev]"

# 3. Verify RCM Knowledge Base integrity and SHA-256 digest
claimready catalog verify
claimready doctor

# 4. Run full automated test suite
python -m pytest
```

If deploying the optional AWS HIPAA-aligned portal, verify AWS credentials first:

```bash
aws sts get-caller-identity --output table
```

## 4. Quickstart

### 4.1 Run the Synthetic De-Identified Demo Audit

```powershell
claimready demo --out-dir reports
```

This generates timestamped reports in `reports/`:
- `claimready_<practice>_<timestamp>.json` (full structured assessment)
- `claimready_<practice>_<timestamp>.csv` (formula-injection safe)
- `claimready_<practice>_<timestamp>.xlsx` (zero-dependency 4-sheet workbook: Executive RCM Summary, Scrubbed Claims, Recoverable Denials, Appeal Queue)
- `claimready_<practice>_<timestamp>.html` (self-contained offline executive dashboard)
- `claimready_<practice>_<timestamp>.brief.md` (Practice Board Brief)
- `claimready_<practice>_<timestamp>.sarif.json` (OASIS SARIF 2.1.0)
- `claimready_<practice>_<timestamp>.manifest.sha256.json` (tamper-evident SHA-256 manifest)

### 4.2 Scrub a Real Claim Batch (CSV, JSON, or EDI 837/835)

```powershell
claimready scan --input path/to/claims.csv --practice "Valley Orthopedics" --out-dir reports
```

With audited payer-contract exceptions:

```powershell
claimready scan --input path/to/claims.csv --exceptions exceptions.yaml --out-dir reports
```

### 4.3 Compare Runs (Diff) & Approval-Gated Remediation

```powershell
# Compare baseline vs current run
claimready diff --baseline reports/prior.json --current reports/latest.json

# Dry-run appeal packet & correction preview (default, zero mutations)
claimready remediate --assessment reports/latest.json

# Apply remediation with mandatory audit governance (writes backup + rollback manifest)
claimready remediate --assessment reports/latest.json --apply --approver "rcm.director@clinic.org" --ticket "RCM-2026-104"

# Rollback if needed
claimready remediate --rollback backups/REM-<timestamp>/rollback_manifest.json
```

## 5. Integrations

- **MCP Server (JSON-RPC 2.0 stdio):** `python mcp-server/server.py` exposes 6 tools (`scrub_claims_batch`, `run_demo_rcm_audit`, `get_denial_recovery_summary`, `get_appeal_playbook`, `compare_rcm_runs`, `verify_knowledge_base`).
- **Windows PowerShell 5.1 Module:** `Import-Module .\powershell\ClaimReady\ClaimReady.psd1`
- **GitHub Action:** Reference `action.yml` in CI workflows for automated RCM rule-pack verification and batch scrubbing with SARIF upload.
- **Portable Agent Skills:** `skills/claim-pre-submission-scrub/SKILL.md`, `skills/denial-root-cause-analysis/SKILL.md`, `skills/payer-appeal-generation/SKILL.md`.
- **Authenticated Web Portal:** React 18 + TypeScript + Vite 6 + Amazon Cognito OAuth 2.0 PKCE in `amplify-app/`. See `DEPLOYMENT.md` for full setup.

## 6. Custom Domain (`claim.velatrix.io`)

The AWS CloudFormation stack (`infrastructure/cloudformation/platform-stack.yaml`) and `scripts/deploy-authenticated-app.sh` support attaching `claim.velatrix.io` to the CloudFront distribution with a `*.velatrix.io` ACM certificate in `us-east-1` (fully compatible with HIPAA AWS account isolation when the cert is issued in the dedicated HIPAA account):

- **Cloudflare DNS CNAME:** Pass `CUSTOM_DOMAIN_NAME="claim.velatrix.io"` and `ACM_CERTIFICATE_ARN` (leaving `ROUTE53_HOSTED_ZONE_ID=""`), then add `CNAME claim -> <CloudFrontCnameTarget>` in Cloudflare DNS.
- **Route 53 Alias:** Pass `ROUTE53_HOSTED_ZONE_ID` alongside `CUSTOM_DOMAIN_NAME` and `ACM_CERTIFICATE_ARN` to provision the Route 53 `A` Alias record automatically.

See [DEPLOYMENT.md](DEPLOYMENT.md) for complete instructions.

## 7. Cleanup & Teardown

Remove local generated reports/backups and (optionally) tear down the AWS CloudFormation stack:

```bash
bash scripts/teardown.sh
```

Or on Windows PowerShell:

```powershell
Remove-Item -Recurse -Force reports, backups -ErrorAction SilentlyContinue
```

## 8. License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
