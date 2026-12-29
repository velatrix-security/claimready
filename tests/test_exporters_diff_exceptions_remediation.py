"""Tests for exporters (CSV/XLSX formula safety, SHA-256 manifest, SARIF), diff, exceptions, remediation, and CLI."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from claimready.cli import main as cli_main
from claimready.engine.analyzer import analyze_claims
from claimready.engine.demo import run_demo_assessment
from claimready.engine.diff import diff_assessments
from claimready.engine.exporters import export_all_artifacts, sanitize_spreadsheet_cell
from claimready.engine.remediation import generate_remediation, rollback_remediation
from claimready.models import ClaimRecord


def test_formula_injection_safety_and_all_exporters(tmp_path: Path) -> None:
    assert sanitize_spreadsheet_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_spreadsheet_cell("+SUM(A1:A2)").startswith("'")
    assert sanitize_spreadsheet_cell("-100").startswith("'")
    assert sanitize_spreadsheet_cell("@evil").startswith("'")
    assert sanitize_spreadsheet_cell("Normal Payer") == "Normal Payer"

    # Inject formula payload into payer_name to confirm CSV and XLSX neutralize it
    claims = [
        ClaimRecord(
            claim_id="CLM-INJ-1",
            patient_token="PHI-HASH-AABBCCDD1122",
            payer_name="=HYPERLINK(\"http://evil\",\"Click\")",
            payer_class="Commercial",
            provider_npi="BADNPI",
            service_date="2026-01-10",
            submission_date="2026-01-15",
            cpt_codes=["99214"],
            icd10_codes=["I10"],
            billed_amount=250.0,
        )
    ]
    assessment = analyze_claims(claims, practice_name="Formula Test Clinic", reference_date="2026-01-15")
    artifacts = export_all_artifacts(assessment, tmp_path)

    for key in ("json", "csv", "xlsx", "html", "markdown_brief", "sarif", "manifest"):
        assert Path(artifacts[key]).exists(), f"Missing artifact: {key}"

    # Verify CSV neutralizes formula
    csv_text = Path(artifacts["csv"]).read_text(encoding="utf-8")
    assert "'=HYPERLINK" in csv_text

    # Verify XLSX is a valid 4-sheet OOXML zip and neutralizes formula
    with zipfile.ZipFile(artifacts["xlsx"], "r") as zf:
        names = set(zf.namelist())
        assert "xl/workbook.xml" in names
        assert "xl/worksheets/sheet1.xml" in names
        assert "xl/worksheets/sheet4.xml" in names
        wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
        assert "Executive RCM Summary" in wb_xml
        assert "Scrubbed Claims" in wb_xml
        assert "Recoverable Denials" in wb_xml
        assert "Appeal Queue" in wb_xml
        sheet2_xml = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
        assert "'=HYPERLINK" in sheet2_xml

    # Verify SARIF 2.1.0 structure
    sarif = json.loads(Path(artifacts["sarif"]).read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    assert len(sarif["runs"][0]["results"]) == 1

    # Verify SHA-256 manifest matches actual bytes on disk
    manifest = json.loads(Path(artifacts["manifest"]).read_text(encoding="utf-8"))
    assert manifest["algorithm"] == "SHA-256"
    for entry in manifest["artifacts"]:
        fpath = tmp_path / entry["filename"]
        actual_hash = hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert entry["sha256"] == actual_hash


def test_exceptions_active_vs_expired_and_diff(tmp_path: Path) -> None:
    exc_file = tmp_path / "exceptions.yaml"
    exc_file.write_text(
        "exceptions:\n"
        "  - exception_id: EXC-ACTIVE-1\n"
        "    payer_name: Aetna Commercial\n"
        "    rule_id: MOD-25-001\n"
        "    reason: Payer contract waives Modifier 25 on routine joint injection\n"
        "    approver: rcm.director@clinic.org\n"
        "    ticket: RCM-101\n"
        "    expires_on: '2026-12-31'\n"
        "  - exception_id: EXC-EXPIRED-2\n"
        "    payer_name: Medicare Part B\n"
        "    rule_id: MEDNEC-003\n"
        "    reason: Legacy expired waiver\n"
        "    approver: rcm.director@clinic.org\n"
        "    ticket: RCM-002\n"
        "    expires_on: '2025-01-01'\n",
        encoding="utf-8",
    )

    claims = [
        ClaimRecord(
            claim_id="C1",
            patient_token="PHI-HASH-111",
            payer_name="Aetna Commercial",
            payer_class="Commercial",
            provider_npi="1245319599",
            service_date="2026-01-10",
            submission_date="2026-01-15",
            cpt_codes=["99214", "20610"],
            icd10_codes=["M17.11"],
            billed_amount=400.0,
        ),
        ClaimRecord(
            claim_id="C2",
            patient_token="PHI-HASH-222",
            payer_name="Medicare Part B",
            payer_class="Medicare",
            provider_npi="1245319599",
            service_date="2026-01-10",
            submission_date="2026-01-15",
            cpt_codes=["82306"],
            icd10_codes=["Z00.00"],
            billed_amount=150.0,
        ),
    ]

    baseline = analyze_claims(claims, reference_date="2026-01-15")
    with_exc = analyze_claims(claims, reference_date="2026-01-15", exceptions_path=exc_file)

    assert with_exc.summary.active_exceptions_applied == 1
    assert with_exc.summary.expired_exceptions_count == 1
    assert with_exc.summary.clean_claim_rate_pct == 50.0

    delta = diff_assessments(baseline.to_dict(), with_exc.to_dict())
    assert delta["trend"] == "IMPROVED"
    assert delta["kpi_deltas"]["clean_claim_rate_pct_delta"] == 50.0
    assert delta["kpi_deltas"]["resolved_scrub_findings_count"] == 1


def test_remediation_dry_run_approval_gate_and_rollback(tmp_path: Path) -> None:
    assessment = run_demo_assessment(reference_date="2026-01-15")
    data = assessment.to_dict()
    out_dir = tmp_path / "rem_out"
    bkp_dir = tmp_path / "backups"

    # 1. Dry-run default writes zero files
    dry = generate_remediation(data, output_dir=out_dir, backup_dir=bkp_dir, apply=False)
    assert dry["mode"] == "DRY_RUN"
    assert dry["applied"] is False
    assert dry["planned_corrections_count"] > 0
    assert dry["planned_appeals_count"] > 0
    assert not out_dir.exists()

    # 2. Apply without approver/ticket fails closed
    with pytest.raises(ValueError, match="approver"):
        generate_remediation(data, output_dir=out_dir, backup_dir=bkp_dir, apply=True, approver="", ticket="")

    # 3. Apply with approver & ticket writes packets + backup manifest
    applied = generate_remediation(
        data,
        output_dir=out_dir,
        backup_dir=bkp_dir,
        apply=True,
        approver="billing.lead@clinic.org",
        ticket="RCM-2026-99",
    )
    assert applied["applied"] is True
    assert len(applied["generated_files"]) >= 2
    manifest_path = Path(applied["backup_manifest"])
    assert manifest_path.exists()
    rem_out_dir = Path(json.loads(manifest_path.read_text(encoding="utf-8"))["output_directory"])
    assert rem_out_dir.exists()

    # 4. Rollback removes generated packets and preserves backup snapshot
    rb = rollback_remediation(manifest_path)
    assert rb["rolled_back"] is True
    assert rb["removed_output_directory"] is True
    assert not rem_out_dir.exists()
    assert Path(rb["backup_snapshot_preserved"]).exists()


def test_cli_commands(tmp_path: Path) -> None:
    assert cli_main(["doctor"]) == 0
    assert cli_main(["catalog", "verify"]) == 0
    assert cli_main(["demo", "--out-dir", str(tmp_path / "demo_reports"), "--reference-date", "2026-01-15"]) == 0
    json_files = list((tmp_path / "demo_reports").glob("*.json"))
    assessment_json = [p for p in json_files if not p.name.endswith(".sarif.json") and not p.name.endswith(".manifest.sha256.json")][0]
    assert cli_main(["diff", "--baseline", str(assessment_json), "--current", str(assessment_json)]) == 0
    assert cli_main(["remediate", "--assessment", str(assessment_json)]) == 0
