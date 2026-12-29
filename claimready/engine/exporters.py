"""Multi-format RCM report exporters with formula-injection safety, zero-dependency XLSX, SARIF 2.1.0, and SHA-256 manifest."""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence
from xml.sax.saxutils import escape as xml_escape

from claimready.models import RcmAssessment

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (CSV/XLSX) while preserving numeric types separately."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return slug[:40] or "practice"


def _col_letter(col_idx: int) -> str:
    """Convert 1-based column index to Excel column letters (1 -> A, 27 -> AA)."""
    letters = []
    n = col_idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def _build_worksheet_xml(rows: Sequence[Sequence[Any]]) -> str:
    row_xml_parts: List[str] = []
    for r_idx, row in enumerate(rows, start=1):
        cell_parts: List[str] = []
        for c_idx, raw_val in enumerate(row, start=1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
                cell_parts.append(f'<c r="{ref}" t="n"><v>{raw_val}</v></c>')
            else:
                safe_str = xml_escape(sanitize_spreadsheet_cell(raw_val))
                cell_parts.append(f'<c r="{ref}" t="inlineStr"><is><t>{safe_str}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cell_parts)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )


def write_zero_dep_xlsx(path: Path, sheets: List[tuple[str, List[List[Any]]]]) -> None:
    """Generate a valid multi-sheet OOXML .xlsx workbook using only Python stdlib."""
    sheet_entries = []
    rel_entries = []
    override_entries = []

    for idx, (sheet_name, _) in enumerate(sheets, start=1):
        safe_name = xml_escape(sheet_name[:31])
        sheet_entries.append(f'<sheet name="{safe_name}" sheetId="{idx}" r:id="rId{idx}"/>')
        rel_entries.append(
            f'<Relationship Id="rId{idx}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{idx}.xml"/>'
        )
        override_entries.append(
            f'<Override PartName="/xl/worksheets/sheet{idx}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        f'{"".join(override_entries)}'
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{"".join(sheet_entries)}</sheets>'
        "</workbook>"
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{"".join(rel_entries)}'
        "</Relationships>"
    )

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        for idx, (_, rows) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", _build_worksheet_xml(rows))


def export_csv(assessment: RcmAssessment, path: Path) -> None:
    """Export formula-safe CSV of all scrub findings and denial recovery items."""
    headers = [
        "RecordType",
        "ItemID",
        "ClaimID",
        "PatientToken",
        "PayerName",
        "PayerClass",
        "RuleOrCARC",
        "Category",
        "SeverityOrUrgency",
        "BucketOrStatus",
        "AmountUSD",
        "ExpectedRecoverableUSD",
        "AppealDeadline",
        "DaysRemaining",
        "Summary",
        "RecommendedAction",
    ]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)

    for f in assessment.scrub_findings:
        writer.writerow(
            [
                sanitize_spreadsheet_cell(v)
                for v in [
                    "SCRUB_FINDING",
                    f.finding_id,
                    f.claim_id,
                    f.patient_token,
                    f.payer_name,
                    f.payer_class,
                    f"{f.rule_id} ({f.predicted_carc})",
                    f.category,
                    f.severity,
                    "SUPPRESSED" if f.suppressed_by_exception else "ACTIVE",
                    f"{f.at_risk_amount:.2f}",
                    "0.00",
                    "",
                    "",
                    f.title,
                    f.recommended_fix,
                ]
            ]
        )

    for d in assessment.denial_recovery_queue:
        writer.writerow(
            [
                sanitize_spreadsheet_cell(v)
                for v in [
                    "DENIAL_RECOVERY",
                    d.recovery_id,
                    d.claim_id,
                    d.patient_token,
                    d.payer_name,
                    d.payer_class,
                    d.carc_code,
                    d.category,
                    d.urgency,
                    d.bucket,
                    f"{d.denied_amount:.2f}",
                    f"{d.expected_recoverable_amount:.2f}",
                    d.appeal_deadline,
                    str(d.days_remaining_to_appeal),
                    d.root_cause,
                    d.recommended_action,
                ]
            ]
        )

    path.write_text(buf.getvalue(), encoding="utf-8", newline="")


def export_xlsx(assessment: RcmAssessment, path: Path) -> None:
    """Export 4-sheet workbook: Executive RCM Summary, Scrubbed Claims, Recoverable Denials, Appeal Queue."""
    s = assessment.summary
    exec_rows: List[List[Any]] = [
        ["ClaimReady Executive RCM Summary", assessment.practice_name],
        ["Assessment ID", assessment.assessment_id],
        ["Generated At (UTC)", assessment.generated_at],
        ["Reference Date", assessment.reference_date],
        ["Catalog ID", assessment.catalog_id],
        ["PHI-Safe Mode", "ENABLED (Zero PHI Egress)" if assessment.phi_safe_mode else "DISABLED"],
        [],
        ["KPI Metric", "Value"],
        ["Total Claims Analyzed", s.total_claims],
        ["Pre-Submission Claims", s.pre_submission_claims],
        ["Clean Pre-Submission Claims", s.clean_pre_submission_claims],
        ["Flagged Pre-Submission Claims", s.flagged_pre_submission_claims],
        ["Clean Claim Rate (%)", s.clean_claim_rate_pct],
        ["Total Billed Charges ($)", s.total_billed_amount],
        ["At-Risk Pre-Submission Revenue ($)", s.at_risk_pre_submission_amount],
        ["Historical Denied Claims", s.denied_claims],
        ["Recoverable Denials", s.recoverable_denials],
        ["Non-Recoverable Denials", s.non_recoverable_denials],
        ["Total Denied Amount ($)", s.total_denied_amount],
        ["Expected Recoverable Revenue ($)", s.expected_recoverable_amount],
        ["Non-Recoverable Write-Off Exposure ($)", s.non_recoverable_writeoff_amount],
        ["Estimated Days-in-A/R Reduction (Days)", s.estimated_days_in_ar_reduction],
        ["Rework Cost Saved ($)", s.rework_cost_saved_usd],
        ["Projected Annual Net Benefit ($)", s.projected_annual_net_benefit_usd],
    ]

    scrub_rows: List[List[Any]] = [
        [
            "FindingID",
            "ClaimID",
            "PatientToken",
            "PayerName",
            "PayerClass",
            "RuleID",
            "PredictedCARC",
            "Severity",
            "Category",
            "AtRiskUSD",
            "Title",
            "RecommendedFix",
            "ExceptionStatus",
        ]
    ]
    for f in assessment.scrub_findings:
        scrub_rows.append(
            [
                f.finding_id,
                f.claim_id,
                f.patient_token,
                f.payer_name,
                f.payer_class,
                f.rule_id,
                f.predicted_carc,
                f.severity,
                f.category,
                f.at_risk_amount,
                f.title,
                f.recommended_fix,
                f.suppressed_by_exception or "ACTIVE",
            ]
        )

    rec_rows: List[List[Any]] = [
        [
            "RecoveryID",
            "ClaimID",
            "PatientToken",
            "PayerName",
            "PayerClass",
            "CARC",
            "RARC",
            "Bucket",
            "DeniedUSD",
            "RecoveryProbability",
            "ExpectedRecoverableUSD",
            "AppealDeadline",
            "DaysRemaining",
            "Urgency",
        ]
    ]
    for d in assessment.denial_recovery_queue:
        if d.bucket in ("RECOVERABLE", "PARTIALLY_RECOVERABLE") and d.urgency != "EXPIRED":
            rec_rows.append(
                [
                    d.recovery_id,
                    d.claim_id,
                    d.patient_token,
                    d.payer_name,
                    d.payer_class,
                    d.carc_code,
                    d.rarc_code,
                    d.bucket,
                    d.denied_amount,
                    d.recovery_probability,
                    d.expected_recoverable_amount,
                    d.appeal_deadline,
                    d.days_remaining_to_appeal,
                    d.urgency,
                ]
            )

    appeal_rows: List[List[Any]] = [
        [
            "RecoveryID",
            "ClaimID",
            "PayerName",
            "CARC",
            "Urgency",
            "AppealDeadline",
            "ExpectedRecoverableUSD",
            "AppealTemplateID",
            "RecommendedAction",
            "RegulatoryCitations",
        ]
    ]
    for d in assessment.denial_recovery_queue:
        appeal_rows.append(
            [
                d.recovery_id,
                d.claim_id,
                d.payer_name,
                d.carc_code,
                d.urgency,
                d.appeal_deadline,
                d.expected_recoverable_amount,
                d.appeal_template_id,
                d.recommended_action,
                "; ".join(d.regulatory_citations),
            ]
        )

    write_zero_dep_xlsx(
        path,
        [
            ("Executive RCM Summary", exec_rows),
            ("Scrubbed Claims", scrub_rows),
            ("Recoverable Denials", rec_rows),
            ("Appeal Queue", appeal_rows),
        ],
    )


def export_markdown_brief(assessment: RcmAssessment, path: Path) -> None:
    """Export Practice Board Brief in Markdown."""
    s = assessment.summary
    lines = [
        f"# ClaimReady Practice Board Brief - {assessment.practice_name}",
        "",
        f"- **Assessment ID:** `{assessment.assessment_id}`",
        f"- **Generated (UTC):** `{assessment.generated_at}`",
        f"- **Reference Date:** `{assessment.reference_date}`",
        f"- **RCM Rule Catalog:** `{assessment.catalog_id}`",
        f"- **PHI Protection:** `{'PHI-Safe De-Identified (Zero PHI Egress)' if assessment.phi_safe_mode else 'Standard'}`",
        "",
        "## 1. Executive Revenue Cycle KPIs",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total Claims Analyzed | {s.total_claims} |",
        f"| Clean Claim Rate (Pre-Submission) | {s.clean_claim_rate_pct:.2f}% ({s.clean_pre_submission_claims}/{s.pre_submission_claims}) |",
        f"| Total Billed Charges | ${s.total_billed_amount:,.2f} |",
        f"| At-Risk Pre-Submission Revenue | ${s.at_risk_pre_submission_amount:,.2f} |",
        f"| Historical Denied Amount | ${s.total_denied_amount:,.2f} ({s.denied_claims} claims) |",
        f"| Expected Recoverable Denial Revenue | ${s.expected_recoverable_amount:,.2f} ({s.recoverable_denials} claims) |",
        f"| Non-Recoverable Write-Off Exposure | ${s.non_recoverable_writeoff_amount:,.2f} ({s.non_recoverable_denials} claims) |",
        f"| Estimated Days-in-A/R Reduction | {s.estimated_days_in_ar_reduction:.1f} days |",
        f"| Rework Cost Saved | ${s.rework_cost_saved_usd:,.2f} |",
        f"| Projected Annualized Net Benefit | ${s.projected_annual_net_benefit_usd:,.2f} |",
        "",
        "## 2. Top Pre-Submission Scrubbing Findings",
        "",
        "| Finding ID | Claim ID | Payer | Rule | Predicted CARC | Severity | At-Risk ($) | Title |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for f in assessment.scrub_findings[:25]:
        lines.append(
            f"| {f.finding_id} | {f.claim_id} | {f.payer_name} | {f.rule_id} | {f.predicted_carc} | {f.severity} | ${f.at_risk_amount:,.2f} | {f.title} |"
        )

    lines.extend(
        [
            "",
            "## 3. Prioritized Denial Recovery Queue",
            "",
            "| Recovery ID | Claim ID | Payer | CARC | Bucket | Urgency | Appeal Deadline | Expected Recovery ($) |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for d in assessment.denial_recovery_queue[:25]:
        lines.append(
            f"| {d.recovery_id} | {d.claim_id} | {d.payer_name} | {d.carc_code} | {d.bucket} | {d.urgency} | {d.appeal_deadline} ({d.days_remaining_to_appeal}d) | ${d.expected_recoverable_amount:,.2f} |"
        )

    lines.extend(["", "## 4. 4-Wave RCM Optimization Roadmap", ""])
    for wave in assessment.roadmap:
        lines.append(f"### {wave.name}")
        lines.append(f"- **Focus:** {wave.focus}")
        lines.append(f"- **Claims Impacted:** {wave.claim_count} | **Revenue Impact:** ${wave.revenue_impact_usd:,.2f}")
        lines.append(f"- **Effort:** {wave.estimated_effort}")
        for act in wave.actions:
            lines.append(f"  - {act}")
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def export_sarif(assessment: RcmAssessment, path: Path) -> None:
    """Export OASIS SARIF 2.1.0 for CI/CD and security/compliance tooling integration."""
    rules_map: Dict[str, Dict[str, Any]] = {}
    results: List[Dict[str, Any]] = []

    sev_to_level = {"CRITICAL": "error", "HIGH": "error", "MEDIUM": "warning", "LOW": "note"}

    for f in assessment.scrub_findings:
        if f.suppressed_by_exception:
            continue
        if f.rule_id not in rules_map:
            rules_map[f.rule_id] = {
                "id": f.rule_id,
                "name": f.category,
                "shortDescription": {"text": f.title},
                "help": {"text": f.recommended_fix},
            }
        results.append(
            {
                "ruleId": f.rule_id,
                "level": sev_to_level.get(f.severity.upper(), "warning"),
                "message": {
                    "text": f"[{f.claim_id} | {f.payer_name} | Predicted {f.predicted_carc} | ${f.at_risk_amount:,.2f}] {f.description}"
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": assessment.input_source},
                        }
                    }
                ],
                "properties": {
                    "claim_id": f.claim_id,
                    "predicted_carc": f.predicted_carc,
                    "at_risk_amount": f.at_risk_amount,
                    "severity": f.severity,
                },
            }
        )

    sarif_doc = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "ClaimReady",
                        "version": "1.0.0",
                        "informationUri": "https://github.com/claimready/claimready",
                        "rules": list(rules_map.values()),
                    }
                },
                "results": results,
            }
        ],
    }
    path.write_text(json.dumps(sarif_doc, indent=2), encoding="utf-8")


def export_html_dashboard(assessment: RcmAssessment, path: Path) -> None:
    """Export self-contained offline HTML executive dashboard (zero external CDN requests)."""
    s = assessment.summary
    esc = html.escape

    scrub_rows_html = "\n".join(
        f"<tr><td><code>{esc(f.claim_id)}</code></td><td>{esc(f.payer_name)}</td>"
        f"<td><code>{esc(f.rule_id)}</code></td><td><span class='badge sev-{esc(f.severity.lower())}'>{esc(f.severity)}</span></td>"
        f"<td><code>{esc(f.predicted_carc)}</code></td><td>${f.at_risk_amount:,.2f}</td>"
        f"<td>{esc(f.title)}</td><td>{esc(f.recommended_fix)}</td></tr>"
        for f in assessment.scrub_findings
    )

    denial_rows_html = "\n".join(
        f"<tr><td><code>{esc(d.claim_id)}</code></td><td>{esc(d.payer_name)}</td>"
        f"<td><code>{esc(d.carc_code)}</code></td><td><span class='badge bucket-{esc(d.bucket.lower())}'>{esc(d.bucket)}</span></td>"
        f"<td>{esc(d.urgency)}</td><td>{esc(d.appeal_deadline)} ({d.days_remaining_to_appeal}d)</td>"
        f"<td>${d.denied_amount:,.2f}</td><td><strong>${d.expected_recoverable_amount:,.2f}</strong></td></tr>"
        for d in assessment.denial_recovery_queue
    )

    roadmap_html = "\n".join(
        f"<div class='wave-card'><h3>{esc(w.name)}</h3>"
        f"<p>{esc(w.focus)}</p>"
        f"<p class='meta'>Claims: <strong>{w.claim_count}</strong> | Revenue Impact: <strong>${w.revenue_impact_usd:,.2f}</strong> | Effort: {esc(w.estimated_effort)}</p>"
        f"<ul>{''.join(f'<li>{esc(a)}</li>' for a in w.actions)}</ul></div>"
        for w in assessment.roadmap
    )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ClaimReady Executive RCM Dashboard - {esc(assessment.practice_name)}</title>
<style>
  :root {{ --bg: #0b1220; --card: #121c30; --border: #24324d; --text: #e6edf7; --muted: #93a4c3; --accent: #38bdf8; --ok: #22c55e; --warn: #f59e0b; --crit: #ef4444; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 24px; line-height: 1.5; }}
  .container {{ max-width: 1320px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 24px; }}
  h1 {{ margin: 0 0 6px 0; font-size: 24px; }}
  .sub {{ color: var(--muted); font-size: 13px; }}
  .pill {{ background: #143529; color: #4ade80; border: 1px solid #166534; padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 26px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; }}
  .kpi .label {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .val {{ font-size: 26px; font-weight: 700; margin-top: 6px; }}
  .section {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-bottom: 22px; overflow-x: auto; }}
  h2 {{ margin-top: 0; font-size: 18px; color: var(--accent); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }}
  th {{ color: var(--muted); font-weight: 600; }}
  .badge {{ padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; display: inline-block; }}
  .sev-critical, .bucket-non_recoverable {{ background: rgba(239,68,68,0.18); color: #fca5a5; }}
  .sev-high, .bucket-partially_recoverable {{ background: rgba(245,158,11,0.2); color: #fcd34d; }}
  .sev-medium {{ background: rgba(56,189,248,0.18); color: #7dd3fc; }}
  .bucket-recoverable {{ background: rgba(34,197,94,0.18); color: #86efac; }}
  .wave-card {{ border: 1px solid var(--border); border-radius: 8px; padding: 14px; margin-bottom: 12px; background: rgba(255,255,255,0.02); }}
  .wave-card h3 {{ margin: 0 0 6px 0; font-size: 15px; }}
  .meta {{ color: var(--muted); font-size: 13px; }}
</style>
</head>
<body>
<div class="container">
  <header>
    <div>
      <h1>ClaimReady Executive RCM Dashboard</h1>
      <div class="sub">{esc(assessment.practice_name)} | Assessment: {esc(assessment.assessment_id)} | Generated: {esc(assessment.generated_at)} | Catalog: {esc(assessment.catalog_id)}</div>
    </div>
    <div class="pill">{'HIPAA PHI-Safe De-Identified (Zero PHI Egress)' if assessment.phi_safe_mode else 'Local Mode'}</div>
  </header>

  <div class="grid">
    <div class="kpi"><div class="label">Clean Claim Rate</div><div class="val">{s.clean_claim_rate_pct:.1f}%</div></div>
    <div class="kpi"><div class="label">At-Risk Pre-Sub Revenue</div><div class="val">${s.at_risk_pre_submission_amount:,.2f}</div></div>
    <div class="kpi"><div class="label">Recoverable Denials</div><div class="val">${s.expected_recoverable_amount:,.2f}</div></div>
    <div class="kpi"><div class="label">Days-in-A/R Reduction</div><div class="val">-{s.estimated_days_in_ar_reduction:.1f}d</div></div>
    <div class="kpi"><div class="label">Rework Cost Saved</div><div class="val">${s.rework_cost_saved_usd:,.2f}</div></div>
    <div class="kpi"><div class="label">Annualized Net Benefit</div><div class="val">${s.projected_annual_net_benefit_usd:,.2f}</div></div>
  </div>

  <div class="section">
    <h2>Pre-Submission Claim Scrubbing Findings ({len(assessment.scrub_findings)})</h2>
    <table>
      <thead><tr><th>Claim</th><th>Payer</th><th>Rule</th><th>Severity</th><th>Pred. CARC</th><th>At-Risk</th><th>Finding</th><th>Recommended Fix</th></tr></thead>
      <tbody>{scrub_rows_html}</tbody>
    </table>
  </div>

  <div class="section">
    <h2>Historical Denial Recovery & Appeal Queue ({len(assessment.denial_recovery_queue)})</h2>
    <table>
      <thead><tr><th>Claim</th><th>Payer</th><th>CARC</th><th>Bucket</th><th>Urgency</th><th>Appeal Deadline</th><th>Denied</th><th>Expected Recovery</th></tr></thead>
      <tbody>{denial_rows_html}</tbody>
    </table>
  </div>

  <div class="section">
    <h2>4-Wave RCM Optimization Roadmap</h2>
    {roadmap_html}
  </div>
</div>
</body>
</html>
"""
    path.write_text(doc, encoding="utf-8")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def export_all_artifacts(assessment: RcmAssessment, output_dir: Path) -> Dict[str, str]:
    """Export all timestamped ClaimReady report formats plus a tamper-evident SHA-256 manifest."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    stem = f"claimready_{_slugify(assessment.practice_name)}_{ts}"

    json_path = out_dir / f"{stem}.json"
    csv_path = out_dir / f"{stem}.csv"
    xlsx_path = out_dir / f"{stem}.xlsx"
    html_path = out_dir / f"{stem}.html"
    md_path = out_dir / f"{stem}.brief.md"
    sarif_path = out_dir / f"{stem}.sarif.json"
    manifest_path = out_dir / f"{stem}.manifest.sha256.json"

    json_path.write_text(json.dumps(assessment.to_dict(), indent=2), encoding="utf-8")
    export_csv(assessment, csv_path)
    export_xlsx(assessment, xlsx_path)
    export_html_dashboard(assessment, html_path)
    export_markdown_brief(assessment, md_path)
    export_sarif(assessment, sarif_path)

    artifact_paths = {
        "json": json_path,
        "csv": csv_path,
        "xlsx": xlsx_path,
        "html": html_path,
        "markdown_brief": md_path,
        "sarif": sarif_path,
    }

    manifest_entries = []
    for kind, fpath in artifact_paths.items():
        manifest_entries.append(
            {
                "artifact_type": kind,
                "filename": fpath.name,
                "size_bytes": fpath.stat().st_size,
                "sha256": _sha256_file(fpath),
            }
        )

    manifest_doc = {
        "manifest_version": "1.0",
        "assessment_id": assessment.assessment_id,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "algorithm": "SHA-256",
        "artifacts": manifest_entries,
    }
    manifest_path.write_text(json.dumps(manifest_doc, indent=2), encoding="utf-8")

    result = {k: str(v) for k, v in artifact_paths.items()}
    result["manifest"] = str(manifest_path)
    return result
