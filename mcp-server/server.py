#!/usr/bin/env python3
"""ClaimReady JSON-RPC 2.0 stdio MCP Server.

Exposes 6 deterministic Healthcare RCM tools:
  1. scrub_claims_batch
  2. run_demo_rcm_audit
  3. get_denial_recovery_summary
  4. get_appeal_playbook
  5. compare_rcm_runs
  6. verify_knowledge_base
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

# Ensure repo root is on sys.path when launched directly
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from claimready import __version__
from claimready.engine.analyzer import analyze_claims, load_claims_file
from claimready.engine.demo import run_demo_assessment
from claimready.engine.diff import diff_assessment_files
from claimready.engine.exporters import export_all_artifacts
from claimready.knowledge import RcmKnowledgeBase

SERVER_INFO = {
    "name": "claimready-mcp",
    "version": __version__,
}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "scrub_claims_batch",
        "description": "Scrub a local CSV, JSON, or EDI 837/835 claim batch with PHI-safe de-identification and optional report export.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string", "description": "Absolute or relative path to CSV/JSON/EDI claims file"},
                "practice_name": {"type": "string", "default": "Independent Practice"},
                "out_dir": {"type": "string", "description": "Optional directory to export JSON/CSV/XLSX/HTML/SARIF/manifest"},
                "exceptions_path": {"type": "string", "description": "Optional YAML/JSON payer-contract exception register"},
                "reference_date": {"type": "string", "description": "Optional ISO date YYYY-MM-DD"},
                "phi_safe": {"type": "boolean", "default": True},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "run_demo_rcm_audit",
        "description": "Run a full deterministic RCM audit on synthetic de-identified multi-specialty and dental claims.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "practice_name": {"type": "string", "default": "Summit Multi-Specialty & Dental Group (Demo)"},
                "out_dir": {"type": "string", "description": "Optional output directory for exported artifacts"},
                "reference_date": {"type": "string", "description": "Optional ISO date YYYY-MM-DD"},
            },
        },
    },
    {
        "name": "get_denial_recovery_summary",
        "description": "Summarize recoverable vs non-recoverable denials, appeal deadlines, and CARC breakdown from a ClaimReady assessment JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assessment_path": {"type": "string", "description": "Path to ClaimReady assessment JSON file"},
            },
            "required": ["assessment_path"],
        },
    },
    {
        "name": "get_appeal_playbook",
        "description": "Retrieve regulatory citations, required attachments, and a rendered appeal letter template for a CARC code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "carc_code": {"type": "string", "description": "CARC code such as CO-4, CO-11, CO-16, CO-50, CO-97, OA-23"},
                "claim_id": {"type": "string", "default": "CLM-SAMPLE"},
                "payer_name": {"type": "string", "default": "Commercial Payer"},
                "service_date": {"type": "string", "default": "2026-01-15"},
                "cpt_codes": {"type": "array", "items": {"type": "string"}, "default": ["99214"]},
                "icd10_codes": {"type": "array", "items": {"type": "string"}, "default": ["I10"]},
                "billed_amount": {"type": "number", "default": 500.0},
            },
            "required": ["carc_code"],
        },
    },
    {
        "name": "compare_rcm_runs",
        "description": "Compare baseline and current ClaimReady assessment JSON files to track Clean Claim Rate and recovery progress.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_path": {"type": "string"},
                "current_path": {"type": "string"},
            },
            "required": ["baseline_path", "current_path"],
        },
    },
    {
        "name": "verify_knowledge_base",
        "description": "Verify ClaimReady RCM knowledge base integrity, SHA-256 hash, CARC coverage, and NCCI/LCD rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kb_path": {"type": "string", "description": "Optional custom path to rcm_knowledge_base.json"},
            },
        },
    },
]


def call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name == "scrub_claims_batch":
        kb = RcmKnowledgeBase.load()
        claims = load_claims_file(
            input_path=Path(arguments["input_path"]),
            phi_safe=bool(arguments.get("phi_safe", True)),
            reference_date=arguments.get("reference_date"),
        )
        assessment = analyze_claims(
            claims=claims,
            kb=kb,
            practice_name=str(arguments.get("practice_name", "Independent Practice")),
            input_source=str(arguments["input_path"]),
            reference_date=arguments.get("reference_date"),
            phi_safe_mode=bool(arguments.get("phi_safe", True)),
            exceptions_path=Path(arguments["exceptions_path"]) if arguments.get("exceptions_path") else None,
        )
        result: Dict[str, Any] = {
            "assessment_id": assessment.assessment_id,
            "summary": assessment.summary.to_dict(),
            "scrub_findings_count": len(assessment.scrub_findings),
            "denial_recovery_count": len(assessment.denial_recovery_queue),
        }
        if arguments.get("out_dir"):
            result["artifacts"] = export_all_artifacts(assessment, Path(arguments["out_dir"]))
        return result

    if name == "run_demo_rcm_audit":
        assessment = run_demo_assessment(
            practice_name=str(arguments.get("practice_name", "Summit Multi-Specialty & Dental Group (Demo)")),
            reference_date=arguments.get("reference_date"),
        )
        result = {
            "assessment_id": assessment.assessment_id,
            "summary": assessment.summary.to_dict(),
            "roadmap_waves": len(assessment.roadmap),
        }
        if arguments.get("out_dir"):
            result["artifacts"] = export_all_artifacts(assessment, Path(arguments["out_dir"]))
        return result

    if name == "get_denial_recovery_summary":
        data = json.loads(Path(arguments["assessment_path"]).read_text(encoding="utf-8"))
        queue = data.get("denial_recovery_queue", [])
        recoverable = [d for d in queue if d.get("bucket") in ("RECOVERABLE", "PARTIALLY_RECOVERABLE") and d.get("urgency") != "EXPIRED"]
        non_recoverable = [d for d in queue if d.get("bucket") == "NON_RECOVERABLE" or d.get("urgency") == "EXPIRED"]
        return {
            "assessment_id": data.get("assessment_id"),
            "practice_name": data.get("practice_name"),
            "recoverable_count": len(recoverable),
            "non_recoverable_count": len(non_recoverable),
            "expected_recoverable_amount": data.get("summary", {}).get("expected_recoverable_amount", 0.0),
            "carc_breakdown": data.get("summary", {}).get("carc_breakdown", {}),
            "top_urgent_appeals": recoverable[:10],
        }

    if name == "get_appeal_playbook":
        kb = RcmKnowledgeBase.load()
        carc_code = str(arguments["carc_code"]).strip().upper()
        carc_meta = kb.get_carc(carc_code)
        if not carc_meta:
            raise ValueError(f"Unknown CARC code: {carc_code}")
        billed = float(arguments.get("billed_amount", 500.0))
        prob = float(carc_meta.get("recovery_probability", 0.0))
        rendered = kb.render_appeal_letter(
            template_id=str(carc_meta["appeal_template_id"]),
            context={
                "claim_id": arguments.get("claim_id", "CLM-SAMPLE"),
                "payer_name": arguments.get("payer_name", "Commercial Payer"),
                "service_date": arguments.get("service_date", "2026-01-15"),
                "cpt_codes": arguments.get("cpt_codes", ["99214"]),
                "icd10_codes": arguments.get("icd10_codes", ["I10"]),
                "carc_code": carc_code,
                "billed_amount": billed,
                "expected_recoverable_amount": round(billed * prob, 2),
                "recommended_action": carc_meta.get("remediation_action", ""),
            },
        )
        return {
            "carc_metadata": carc_meta,
            "appeal_packet": rendered,
        }

    if name == "compare_rcm_runs":
        return diff_assessment_files(
            Path(arguments["baseline_path"]),
            Path(arguments["current_path"]),
        )

    if name == "verify_knowledge_base":
        kb = RcmKnowledgeBase.load(Path(arguments["kb_path"])) if arguments.get("kb_path") else RcmKnowledgeBase.load()
        ok, errors = kb.verify()
        return {
            "catalog_id": kb.catalog_id,
            "sha256": kb.sha256_hex,
            "valid": ok,
            "errors": errors,
            "carc_count": len(kb.carc_codes),
            "ncci_edits_count": len(kb.ncci_ptp_edits),
            "medical_necessity_rules_count": len(kb.medical_necessity_rules),
        }

    raise ValueError(f"Unknown tool: {name}")


def handle_request(request: Dict[str, Any]) -> Dict[str, Any]:
    req_id = request.get("id")
    method = request.get("method", "")
    params = request.get("params") or {}

    try:
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                },
            }
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": TOOLS},
            }
        if method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            payload = call_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": False,
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32000, "message": str(exc)},
        }


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue

        if "id" not in req and req.get("method", "").startswith("notifications/"):
            continue

        resp = handle_request(req)
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
