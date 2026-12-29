"""ClaimReady CLI: scan, demo, diff, doctor, remediate, catalog verify."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import List, Optional

from claimready import __version__
from claimready.engine.analyzer import analyze_claims, load_claims_file
from claimready.engine.demo import run_demo_assessment
from claimready.engine.diff import diff_assessment_files
from claimready.engine.exporters import export_all_artifacts
from claimready.engine.remediation import generate_remediation, rollback_remediation
from claimready.knowledge import RcmKnowledgeBase


def _cmd_scan(args: argparse.Namespace) -> int:
    kb = RcmKnowledgeBase.load(Path(args.kb)) if args.kb else RcmKnowledgeBase.load()
    claims = load_claims_file(
        input_path=Path(args.input),
        phi_safe=not args.no_phi_safe,
        phi_salt=args.phi_salt,
        reference_date=args.reference_date,
    )
    assessment = analyze_claims(
        claims=claims,
        kb=kb,
        practice_name=args.practice,
        input_source=str(args.input),
        reference_date=args.reference_date,
        phi_safe_mode=not args.no_phi_safe,
        exceptions_path=Path(args.exceptions) if args.exceptions else None,
    )
    artifacts = export_all_artifacts(assessment, Path(args.out_dir))
    payload = {
        "status": "OK",
        "assessment_id": assessment.assessment_id,
        "summary": assessment.summary.to_dict(),
        "artifacts": artifacts,
    }
    print(json.dumps(payload, indent=2))
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    kb = RcmKnowledgeBase.load(Path(args.kb)) if args.kb else RcmKnowledgeBase.load()
    assessment = run_demo_assessment(
        practice_name=args.practice,
        reference_date=args.reference_date,
        kb=kb,
    )
    artifacts = export_all_artifacts(assessment, Path(args.out_dir))
    payload = {
        "status": "OK",
        "mode": "DEMO",
        "assessment_id": assessment.assessment_id,
        "summary": assessment.summary.to_dict(),
        "artifacts": artifacts,
    }
    print(json.dumps(payload, indent=2))
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    result = diff_assessment_files(Path(args.baseline), Path(args.current))
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    kb = RcmKnowledgeBase.load(Path(args.kb)) if args.kb else RcmKnowledgeBase.load()
    ok, errors = kb.verify()
    report = {
        "claimready_version": __version__,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "knowledge_base_path": str(kb.source_path),
        "knowledge_base_sha256": kb.sha256_hex,
        "catalog_id": kb.catalog_id,
        "catalog_valid": ok,
        "catalog_errors": errors,
        "carc_rules_loaded": len(kb.carc_codes),
        "ncci_edits_loaded": len(kb.ncci_ptp_edits),
        "medical_necessity_rules_loaded": len(kb.medical_necessity_rules),
        "appeal_templates_loaded": len(kb.appeal_templates),
        "status": "HEALTHY" if ok else "UNHEALTHY",
    }
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


def _cmd_remediate(args: argparse.Namespace) -> int:
    if args.rollback:
        res = rollback_remediation(Path(args.rollback))
        print(json.dumps(res, indent=2))
        return 0

    if not args.assessment:
        print(json.dumps({"error": "--assessment is required unless --rollback is specified"}), file=sys.stderr)
        return 2

    assessment_data = json.loads(Path(args.assessment).read_text(encoding="utf-8"))
    kb = RcmKnowledgeBase.load(Path(args.kb)) if args.kb else RcmKnowledgeBase.load()
    try:
        res = generate_remediation(
            assessment_data=assessment_data,
            output_dir=Path(args.out_dir),
            backup_dir=Path(args.backup_dir),
            apply=args.apply,
            approver=args.approver or "",
            ticket=args.ticket or "",
            kb=kb,
        )
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2))
    return 0


def _cmd_catalog_verify(args: argparse.Namespace) -> int:
    kb = RcmKnowledgeBase.load(Path(args.kb)) if args.kb else RcmKnowledgeBase.load()
    ok, errors = kb.verify()
    print(
        json.dumps(
            {
                "catalog_id": kb.catalog_id,
                "path": str(kb.source_path),
                "sha256": kb.sha256_hex,
                "valid": ok,
                "errors": errors,
            },
            indent=2,
        )
    )
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claimready",
        description="ClaimReady - Enterprise Healthcare Claim Scrubber & Denial Recovery Engine",
    )
    parser.add_argument("--version", action="version", version=f"claimready {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scrub a real claim batch (CSV, JSON, or EDI 837/835)")
    p_scan.add_argument("--input", required=True, help="Path to CSV, JSON, or EDI 837/835 file")
    p_scan.add_argument("--practice", default="Independent Clinic", help="Practice or group name")
    p_scan.add_argument("--out-dir", default="reports", help="Output directory for timestamped reports")
    p_scan.add_argument("--exceptions", default=None, help="Optional YAML/JSON payer-contract exceptions register")
    p_scan.add_argument("--reference-date", default=None, help="ISO date YYYY-MM-DD for deadline math")
    p_scan.add_argument("--no-phi-safe", action="store_true", help="Disable SHA-256 PHI de-identification")
    p_scan.add_argument("--phi-salt", default="claimready-local-phi-boundary", help="Local salt for PHI hashing")
    p_scan.add_argument("--kb", default=None, help="Optional path to custom rcm_knowledge_base.json")
    p_scan.set_defaults(func=_cmd_scan)

    p_demo = sub.add_parser("demo", help="Run a deterministic audit on synthetic de-identified clinic data")
    p_demo.add_argument("--practice", default="Summit Multi-Specialty & Dental Group (Demo)")
    p_demo.add_argument("--out-dir", default="reports")
    p_demo.add_argument("--reference-date", default=None)
    p_demo.add_argument("--kb", default=None)
    p_demo.set_defaults(func=_cmd_demo)

    p_diff = sub.add_parser("diff", help="Compare two ClaimReady assessment JSON reports")
    p_diff.add_argument("--baseline", required=True, help="Path to baseline assessment JSON")
    p_diff.add_argument("--current", required=True, help="Path to current assessment JSON")
    p_diff.add_argument("--out", default=None, help="Optional output path for diff JSON")
    p_diff.set_defaults(func=_cmd_diff)

    p_doc = sub.add_parser("doctor", help="Verify environment, Python runtime, and RCM knowledge base integrity")
    p_doc.add_argument("--kb", default=None)
    p_doc.set_defaults(func=_cmd_doctor)

    p_rem = sub.add_parser("remediate", help="Generate claim corrections and appeal packets (dry-run by default)")
    p_rem.add_argument("--assessment", default=None, help="Path to ClaimReady assessment JSON")
    p_rem.add_argument("--out-dir", default="reports/remediations")
    p_rem.add_argument("--backup-dir", default="backups")
    p_rem.add_argument("--apply", action="store_true", help="Write remediation packets (requires --approver & --ticket)")
    p_rem.add_argument("--approver", default="", help="Approver identity (mandatory for --apply)")
    p_rem.add_argument("--ticket", default="", help="Change/billing ticket ID (mandatory for --apply)")
    p_rem.add_argument("--rollback", default=None, help="Path to rollback_manifest.json to undo an applied remediation")
    p_rem.add_argument("--kb", default=None)
    p_rem.set_defaults(func=_cmd_remediate)

    p_cat = sub.add_parser("catalog", help="Manage and verify RCM knowledge base catalog")
    cat_sub = p_cat.add_subparsers(dest="catalog_cmd", required=True)
    p_cat_ver = cat_sub.add_parser("verify", help="Verify RCM knowledge base schema and integrity")
    p_cat_ver.add_argument("--kb", default=None)
    p_cat_ver.set_defaults(func=_cmd_catalog_verify)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
