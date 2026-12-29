# ClaimReady Security & HIPAA Alignment Policy

## 1. Zero-PHI-Egress Architecture

- ClaimReady runs locally on customer-controlled infrastructure (workstation, private server, or isolated AWS VPC).
- PHI-safe de-identification (`phi_safe=True`) is enabled by default on all CLI scans, MCP tool calls, and batch loaders. Patient identifiers are irreversibly transformed into `PHI-HASH-<12HEX>` tokens using a configurable local salt before analysis or report export.
- Offline HTML reports contain zero external JavaScript, CSS, or CDN references.

## 2. Spreadsheet & Report Integrity Controls

- **Formula Injection Defense:** All CSV and `.xlsx` string cells beginning with `=`, `+`, `-`, `@`, tab, or carriage return are neutralized with a leading apostrophe (`'`).
- **Tamper-Evident Manifests:** Every export bundle includes a `.manifest.sha256.json` file containing SHA-256 cryptographic hashes and byte sizes for all generated artifacts.

## 3. Governance & Change Control

- **Dry-Run Default:** `claimready remediate` performs zero filesystem mutations unless `--apply` is explicitly provided.
- **Mandatory Approval Gate:** `--apply` fails closed unless both `--approver` and `--ticket` are supplied.
- **Backup & Rollback:** Every applied remediation writes a pre-remediation snapshot and `rollback_manifest.json` under `backups/`.

## 4. Cloud Portal Hardening

- Amazon Cognito OAuth 2.0 Authorization Code + PKCE (S256) with public SPA client (no embedded client secret) and `sessionStorage` token storage.
- Role-based access control via `RCMAdmins` and `RCMViewers` Cognito groups.
- Private S3 origin with CloudFront OAC, TLS-only bucket policy, KMS CMK encryption for S3, DynamoDB, and CloudWatch Logs.

## 5. Reporting Security Issues

Do not open public issues for security vulnerabilities or suspected PHI exposure. Report security concerns privately to the repository maintainers with reproduction steps and affected component paths.
