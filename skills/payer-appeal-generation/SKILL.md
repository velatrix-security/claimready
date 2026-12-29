---
name: payer-appeal-generation
description: Generate governance-controlled payer appeal letter packets and claim correction queues with regulatory citations (42 CFR 405.940, ERISA 29 CFR 2560.503-1, CMS NCCI), dry-run preview, mandatory approver/ticket gates, and automatic backup/rollback.
---

# Payer Appeal Generation Skill

Use this skill to generate standardized Level 1 appeal packets and corrected claim queues for recoverable denials identified by ClaimReady.

## Governance Rules
- Always execute **dry-run mode first** (default, zero mutations).
- Applying remediation (`--apply`) requires both `--approver` and `--ticket`.
- Every `--apply` run creates a pre-remediation backup snapshot and `rollback_manifest.json` under `backups/`.

## Step-by-Step Workflow
1. Preview planned claim corrections and appeal letters in dry-run mode:
   ```bash
   claimready remediate --assessment reports/claimready_practice_YYYYMMDD_HHMMSS.json
   ```
2. Inspect the dry-run JSON summary (planned corrections count, appeal packets count, expected recovery USD).
3. Once approved by the RCM manager, generate the appeal packets and corrected claim queue:
   ```bash
   claimready remediate \
     --assessment reports/claimready_practice_YYYYMMDD_HHMMSS.json \
     --apply \
     --approver "rcm.director@clinic.org" \
     --ticket "RCM-2026-0412"
   ```
4. Verify each generated Markdown appeal packet includes required clinical attachments (signed progress note, operative report, 835 ERA, or 277CA proof) before transmitting to the payer.
5. If an error is discovered, execute rollback immediately:
   ```bash
   claimready remediate --rollback backups/REM-<timestamp>/rollback_manifest.json
   ```
