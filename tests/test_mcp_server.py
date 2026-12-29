"""Tests for the ClaimReady JSON-RPC 2.0 stdio MCP server and all 6 tools."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

SERVER_PATH = Path(__file__).resolve().parent.parent / "mcp-server" / "server.py"
spec = importlib.util.spec_from_file_location("claimready_mcp_server", SERVER_PATH)
assert spec and spec.loader
mcp_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp_server)


def test_mcp_initialize_and_tools_list() -> None:
    init_resp = mcp_server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp["result"]["serverInfo"]["name"] == "claimready-mcp"

    list_resp = mcp_server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    tool_names = [t["name"] for t in list_resp["result"]["tools"]]
    assert len(tool_names) == 6
    assert set(tool_names) == {
        "scrub_claims_batch",
        "run_demo_rcm_audit",
        "get_denial_recovery_summary",
        "get_appeal_playbook",
        "compare_rcm_runs",
        "verify_knowledge_base",
    }


def test_mcp_all_six_tools(tmp_path: Path) -> None:
    # 1. verify_knowledge_base
    r1 = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "verify_knowledge_base", "arguments": {}},
        }
    )
    p1 = json.loads(r1["result"]["content"][0]["text"])
    assert p1["valid"] is True
    assert p1["carc_count"] >= 9

    # 2. run_demo_rcm_audit
    demo_dir = tmp_path / "demo"
    r2 = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "run_demo_rcm_audit",
                "arguments": {"out_dir": str(demo_dir), "reference_date": "2026-01-15"},
            },
        }
    )
    p2 = json.loads(r2["result"]["content"][0]["text"])
    assert p2["summary"]["total_claims"] == 20
    demo_json = p2["artifacts"]["json"]

    # 3. scrub_claims_batch
    csv_path = tmp_path / "claims.csv"
    csv_path.write_text(
        "claim_id,patient_id,payer_name,payer_class,provider_npi,service_date,submission_date,cpt_codes,modifiers,icd10_codes,billed_amount,claim_status\n"
        "M-1,PAT-99,Aetna Commercial,Commercial,1245319599,2026-01-10,2026-01-15,99214;20610,,M17.11,480.00,PRE_SUBMISSION\n",
        encoding="utf-8",
    )
    r3 = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "scrub_claims_batch",
                "arguments": {"input_path": str(csv_path), "out_dir": str(tmp_path / "scrub"), "reference_date": "2026-01-15"},
            },
        }
    )
    p3 = json.loads(r3["result"]["content"][0]["text"])
    assert p3["scrub_findings_count"] == 1
    scrub_json = p3["artifacts"]["json"]

    # 4. get_denial_recovery_summary
    r4 = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {"name": "get_denial_recovery_summary", "arguments": {"assessment_path": demo_json}},
        }
    )
    p4 = json.loads(r4["result"]["content"][0]["text"])
    assert p4["recoverable_count"] > 0
    assert p4["expected_recoverable_amount"] > 0

    # 5. get_appeal_playbook
    r5 = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 14,
            "method": "tools/call",
            "params": {
                "name": "get_appeal_playbook",
                "arguments": {"carc_code": "CO-97", "claim_id": "CLM-3003", "billed_amount": 1470.0},
            },
        }
    )
    p5 = json.loads(r5["result"]["content"][0]["text"])
    assert "CO-97" in p5["appeal_packet"]["letter_body"]
    assert len(p5["appeal_packet"]["regulatory_citations"]) >= 1

    # 6. compare_rcm_runs
    r6 = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 15,
            "method": "tools/call",
            "params": {"name": "compare_rcm_runs", "arguments": {"baseline_path": demo_json, "current_path": scrub_json}},
        }
    )
    p6 = json.loads(r6["result"]["content"][0]["text"])
    assert "kpi_deltas" in p6
