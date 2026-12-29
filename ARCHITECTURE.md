# ClaimReady System Architecture

## 1. Design Principles

1. **Deterministic Rule Evaluation:** All scrubbing edits (NCCI PTP, Modifier 25/59/X{E,S,P,U}, CPT-to-ICD-10 medical necessity, prior authorization, timely filing, duplicates, and CARC/RARC recovery classification) are backed by a versioned, SHA-256-verified JSON catalog (`knowledge/rcm_knowledge_base.json`).
2. **HIPAA Zero-PHI-Egress by Default:** Patient identifiers are hashed locally with SHA-256 (`PHI-HASH-<12HEX>`) before analysis, export, or portal ingestion. No claim data is sent to third-party APIs or external LLMs.
3. **Non-Destructive Governance:** Remediation runs in dry-run mode by default. Writing appeal packets or correction queues requires explicit `--apply`, `--approver`, and `--ticket`, and automatically captures a pre-remediation backup and `rollback_manifest.json`.
4. **Tamper-Evident Multi-Format Reporting:** Every run produces timestamped JSON, formula-safe CSV, zero-dependency 4-sheet `.xlsx`, offline HTML, Markdown Practice Board Brief, OASIS SARIF 2.1.0, and a SHA-256 manifest.

## 2. Component Architecture

```mermaid
flowchart TB
    subgraph Local["Customer HIPAA Boundary (Local / Private VPC)"]
        CLI["claimready CLI"]
        PS["PowerShell 5.1 Module"]
        MCP["MCP stdio Server (6 Tools)"]
        ENG["Deterministic RCM Engine<br/>(analyzer.py, risk_and_roi.py, diff.py, exceptions.py, remediation.py)"]
        KB["RCM Knowledge Base<br/>(rcm_knowledge_base.json)"]
        EXP["Exporters & SHA-256 Manifest"]
        CLI --> ENG
        PS --> CLI
        MCP --> ENG
        KB --> ENG
        ENG --> EXP
    end

    subgraph Cloud["Optional AWS HIPAA-Aligned Portal (CloudFormation)"]
        CF["CloudFront + OAC"] --> S3["Private S3 Bucket (KMS)"]
        COG["Amazon Cognito User Pool<br/>(RCMAdmins / RCMViewers, PKCE)"] --> CF
        COG --> APIGW["API Gateway HTTP API (JWT)"]
        APIGW --> DDB["DynamoDB Trends Table (KMS)"]
        APIGW --> CWL["CloudWatch Logs (KMS, Configurable Group)"]
        EB["EventBridge Daily Schedule"] --> DDB
    end

    EXP -. "De-Identified Assessment JSON" .-> CF
```

## 3. Core Module Responsibilities

| Module | Responsibility |
| --- | --- |
| `claimready/models.py` | Typed dataclasses for claims, scrub findings, denial recovery items, exceptions, ROI summary, and 4-wave roadmap. |
| `claimready/knowledge.py` | Loads and verifies `knowledge/rcm_knowledge_base.json` (schema, CARC coverage, NCCI edits, LCD/NCD rules, appeal templates). |
| `claimready/engine/analyzer.py` | Ingests CSV, JSON, and simplified X12 EDI 837/835; hashes PHI; executes pre-submission scrubbing and CARC denial classification. |
| `claimready/engine/risk_and_roi.py` | Computes Clean Claim Rate, at-risk revenue, expected recovery, Days-in-A/R reduction, rework cost saved, and 4-wave roadmap. |
| `claimready/engine/exceptions.py` | Evaluates audited YAML/JSON payer-contract exceptions with automatic expiry enforcement. |
| `claimready/engine/diff.py` | Computes KPI deltas, new/resolved scrub findings, and denial queue changes across two runs. |
| `claimready/engine/remediation.py` | Approval-gated claim correction queue and appeal packet generator with dry-run default, backup, and rollback. |
| `claimready/engine/exporters.py` | Generates timestamped JSON, formula-safe CSV, zero-dependency 4-sheet `.xlsx`, offline HTML, Markdown, SARIF 2.1.0, and SHA-256 manifest. |
