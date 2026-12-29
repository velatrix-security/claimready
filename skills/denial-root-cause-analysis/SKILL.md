---
name: denial-root-cause-analysis
description: Analyze historical denied healthcare claims (EDI 835 / ERA, CSV, JSON) by CARC/RARC code to separate recoverable revenue from non-recoverable write-offs, calculate appeal deadlines, and prioritize billing team queues.
---

# Denial Root-Cause Analysis Skill

Use this skill when reviewing historical payer denials (`CO-4`, `CO-11`, `CO-16`, `CO-18`, `CO-29`, `CO-50`, `CO-97`, `PR-1`, `OA-23`) to quantify recoverable revenue and prioritize appeals before statutory cutoff dates.

## Analysis Procedure
1. Execute a ClaimReady scan or inspect an existing assessment JSON via CLI or MCP (`get_denial_recovery_summary`):
   ```bash
   claimready scan --input path/to/era_835.edi --practice "Clinic Name" --out-dir reports
   ```
2. Separate denials into actionable buckets:
   - **RECOVERABLE**: `CO-4`, `CO-11`, `CO-16`, `CO-50`, `CO-97`, `OA-23` within payer appeal window.
   - **PARTIALLY_RECOVERABLE**: `CO-29` (only with 277CA timely-filing proof) and `CO-18` (only if distinct repeat session documented).
   - **NON_RECOVERABLE**: `PR-1` (patient deductible - route to secondary COB or patient statement, never appeal to payer) and expired appeal deadlines.
3. Sort by urgency (`IMMEDIATE` <= 15 days remaining, `HIGH` <= 30 days remaining) and expected recoverable dollars.
4. Run `claimready diff --baseline prior.json --current latest.json` monthly to track Clean Claim Rate improvement and payer-specific denial trends.
