import React, { useEffect, useMemo, useState } from "react";
import {
  AuthSession,
  completeCognitoCallbackIfPresent,
  isCognitoConfigured,
  signOutCognito,
  startCognitoLogin,
} from "./auth/cognitoAuth";
import { APPEAL_PLAYBOOKS, DEMO_ASSESSMENT, RcmAssessment } from "./data/demoData";

type TabId =
  | "overview"
  | "scrubber"
  | "denials"
  | "playbooks"
  | "roadmap"
  | "trends"
  | "reports";

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "scrubber", label: "Claim Scrubber" },
  { id: "denials", label: "Denial Recovery Queue" },
  { id: "playbooks", label: "Appeal Playbooks & ROI" },
  { id: "roadmap", label: "Roadmap" },
  { id: "trends", label: "Trends & Diff" },
  { id: "reports", label: "Reports" },
];

function fmtUsd(val: number): string {
  return `$${Number(val || 0).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [assessment, setAssessment] = useState<RcmAssessment>(DEMO_ASSESSMENT);
  const [baselineAssessment, setBaselineAssessment] = useState<RcmAssessment | null>(null);
  const [session, setSession] = useState<AuthSession | null>(null);
  const [authError, setAuthError] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [severityFilter, setSeverityFilter] = useState<string>("ALL");
  const [bucketFilter, setBucketFilter] = useState<string>("ALL");

  const cognitoEnabled = isCognitoConfigured();

  useEffect(() => {
    if (!cognitoEnabled) return;
    completeCognitoCallbackIfPresent()
      .then((s) => setSession(s))
      .catch((err: unknown) => setAuthError(err instanceof Error ? err.message : String(err)));
  }, [cognitoEnabled]);

  const filteredFindings = useMemo(() => {
    return assessment.scrub_findings.filter((f) => {
      const matchesSev = severityFilter === "ALL" || f.severity.toUpperCase() === severityFilter;
      const q = searchQuery.trim().toLowerCase();
      const matchesQ =
        !q ||
        f.claim_id.toLowerCase().includes(q) ||
        f.payer_name.toLowerCase().includes(q) ||
        f.rule_id.toLowerCase().includes(q) ||
        f.title.toLowerCase().includes(q);
      return matchesSev && matchesQ;
    });
  }, [assessment.scrub_findings, severityFilter, searchQuery]);

  const filteredDenials = useMemo(() => {
    return assessment.denial_recovery_queue.filter((d) => {
      const matchesBucket = bucketFilter === "ALL" || d.bucket === bucketFilter;
      const q = searchQuery.trim().toLowerCase();
      const matchesQ =
        !q ||
        d.claim_id.toLowerCase().includes(q) ||
        d.payer_name.toLowerCase().includes(q) ||
        d.carc_code.toLowerCase().includes(q);
      return matchesBucket && matchesQ;
    });
  }, [assessment.denial_recovery_queue, bucketFilter, searchQuery]);

  const handleLoadJson = (
    event: React.ChangeEvent<HTMLInputElement>,
    target: "current" | "baseline"
  ) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result)) as RcmAssessment;
        if (!parsed.summary || !Array.isArray(parsed.scrub_findings)) {
          throw new Error("File is not a valid ClaimReady assessment JSON.");
        }
        if (target === "current") {
          setAssessment(parsed);
        } else {
          setBaselineAssessment(parsed);
        }
      } catch (err) {
        alert(err instanceof Error ? err.message : "Failed to parse JSON file.");
      }
    };
    reader.readAsText(file);
  };

  const s = assessment.summary;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="suite-bar">
            <a
              href="https://velatrix.io"
              target="_blank"
              rel="noopener noreferrer"
              className="suite-link"
            >
              velatrix.io
            </a>
            <span className="suite-sep">/</span>
            <span className="suite-host">claim.velatrix.io</span>
          </div>
          <h1>ClaimReady RCM Intelligence Portal</h1>
          <div className="subtitle">
            {assessment.practice_name} | Assessment: <code>{assessment.assessment_id}</code> | Catalog:{" "}
            <code>{assessment.catalog_id}</code>
          </div>
        </div>
        <div className="topbar-actions">
          <span className="pill pill-hipaa">
            {assessment.phi_safe_mode ? "HIPAA PHI-Safe (Zero PHI Egress)" : "Local Review Mode"}
          </span>
          <label className="btn btn-secondary">
            Load Assessment JSON
            <input
              type="file"
              accept=".json"
              style={{ display: "none" }}
              onChange={(e) => handleLoadJson(e, "current")}
            />
          </label>
          {cognitoEnabled ? (
            session ? (
              <>
                <span className="pill">
                  {session.email} ({session.isAdmin ? "RCMAdmins" : "RCMViewers"})
                </span>
                <button className="btn btn-secondary" onClick={signOutCognito}>
                  Sign Out
                </button>
              </>
            ) : (
              <button className="btn" onClick={() => void startCognitoLogin()}>
                Sign In with Cognito
              </button>
            )
          ) : (
            <span className="pill">Local Preview (Cognito PKCE Ready)</span>
          )}
        </div>
      </header>

      {authError && (
        <div className="panel" style={{ borderColor: "#ef4444" }}>
          <strong>Authentication Error:</strong> {authError}
        </div>
      )}

      <nav className="tabs" aria-label="ClaimReady Sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            className={`tab-btn ${activeTab === t.id ? "active" : ""}`}
            onClick={() => setActiveTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {activeTab === "overview" && (
        <>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="label">Clean Claim Rate</div>
              <div className="value">{s.clean_claim_rate_pct.toFixed(1)}%</div>
              <div className="hint">
                {s.clean_pre_submission_claims} clean / {s.pre_submission_claims} pre-submission
              </div>
            </div>
            <div className="kpi-card">
              <div className="label">At-Risk Pre-Sub Revenue</div>
              <div className="value">{fmtUsd(s.at_risk_pre_submission_amount)}</div>
              <div className="hint">{s.flagged_pre_submission_claims} flagged claims before transmit</div>
            </div>
            <div className="kpi-card">
              <div className="label">Recoverable Denials</div>
              <div className="value">{fmtUsd(s.expected_recoverable_amount)}</div>
              <div className="hint">{s.recoverable_denials} actionable appeals in queue</div>
            </div>
            <div className="kpi-card">
              <div className="label">Days-in-A/R Reduction</div>
              <div className="value">-{s.estimated_days_in_ar_reduction.toFixed(1)}d</div>
              <div className="hint">Estimated cash-flow acceleration</div>
            </div>
            <div className="kpi-card">
              <div className="label">Rework Cost Saved</div>
              <div className="value">{fmtUsd(s.rework_cost_saved_usd)}</div>
              <div className="hint">At $29/claim industry rework benchmark</div>
            </div>
            <div className="kpi-card">
              <div className="label">Projected Annual Benefit</div>
              <div className="value">{fmtUsd(s.projected_annual_net_benefit_usd)}</div>
              <div className="hint">Annualized prevention + denial recovery</div>
            </div>
          </div>

          <div className="panel">
            <h2>Payer Performance & Exposure Breakdown</h2>
            <table>
              <thead>
                <tr>
                  <th>Payer Name</th>
                  <th>Total Claims</th>
                  <th>Total Billed</th>
                  <th>Pre-Sub Flagged</th>
                  <th>Denied Claims</th>
                  <th>Expected Recoverable</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(s.payer_breakdown).map(([payer, stats]) => (
                  <tr key={payer}>
                    <td><strong>{payer}</strong></td>
                    <td>{stats.total_claims}</td>
                    <td>{fmtUsd(stats.billed_amount)}</td>
                    <td>{stats.pre_sub_flagged}</td>
                    <td>{stats.denied_claims}</td>
                    <td><strong>{fmtUsd(stats.expected_recoverable)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {activeTab === "scrubber" && (
        <div className="panel">
          <h2>Pre-Submission Claim Scrubber ({filteredFindings.length} Findings)</h2>
          <div className="filter-bar">
            <input
              type="text"
              placeholder="Search Claim ID, Payer, Rule..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
              <option value="ALL">All Severities</option>
              <option value="CRITICAL">CRITICAL</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
            </select>
          </div>
          <table>
            <thead>
              <tr>
                <th>Claim ID</th>
                <th>Payer</th>
                <th>Rule</th>
                <th>Severity</th>
                <th>Pred. CARC</th>
                <th>At-Risk</th>
                <th>Finding</th>
                <th>Recommended Fix</th>
              </tr>
            </thead>
            <tbody>
              {filteredFindings.map((f) => (
                <tr key={f.finding_id}>
                  <td><code>{f.claim_id}</code></td>
                  <td>{f.payer_name}</td>
                  <td><code>{f.rule_id}</code></td>
                  <td>
                    <span className={`badge sev-${f.severity.toLowerCase()}`}>{f.severity}</span>
                  </td>
                  <td><code>{f.predicted_carc}</code></td>
                  <td>{fmtUsd(f.at_risk_amount)}</td>
                  <td>{f.title}</td>
                  <td>{f.recommended_fix}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "denials" && (
        <div className="panel">
          <h2>Historical Denial Recovery Queue ({filteredDenials.length} Claims)</h2>
          <div className="filter-bar">
            <input
              type="text"
              placeholder="Search Claim ID, Payer, CARC..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select value={bucketFilter} onChange={(e) => setBucketFilter(e.target.value)}>
              <option value="ALL">All Buckets</option>
              <option value="RECOVERABLE">RECOVERABLE</option>
              <option value="PARTIALLY_RECOVERABLE">PARTIALLY_RECOVERABLE</option>
              <option value="NON_RECOVERABLE">NON_RECOVERABLE</option>
            </select>
          </div>
          <table>
            <thead>
              <tr>
                <th>Claim ID</th>
                <th>Payer</th>
                <th>CARC / RARC</th>
                <th>Bucket</th>
                <th>Urgency</th>
                <th>Appeal Deadline</th>
                <th>Denied</th>
                <th>Expected Recovery</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredDenials.map((d) => (
                <tr key={d.recovery_id}>
                  <td><code>{d.claim_id}</code></td>
                  <td>{d.payer_name}</td>
                  <td><code>{d.carc_code}{d.rarc_code ? ` / ${d.rarc_code}` : ""}</code></td>
                  <td>
                    <span className={`badge bucket-${d.bucket.toLowerCase()}`}>{d.bucket}</span>
                  </td>
                  <td>
                    <span className={`badge urg-${d.urgency.toLowerCase()}`}>{d.urgency}</span>
                  </td>
                  <td>{d.appeal_deadline} ({d.days_remaining_to_appeal}d)</td>
                  <td>{fmtUsd(d.denied_amount)}</td>
                  <td><strong>{fmtUsd(d.expected_recoverable_amount)}</strong></td>
                  <td>{d.recommended_action}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "playbooks" && (
        <div className="panel">
          <h2>CARC Appeal Playbooks & Regulatory Citations</h2>
          <div className="card-grid">
            {APPEAL_PLAYBOOKS.map((pb) => (
              <div className="subcard" key={pb.carc}>
                <h3>
                  <code>{pb.carc}</code> - {pb.title}
                </h3>
                <p>
                  <span className={`badge ${pb.recoverable ? "bucket-recoverable" : "bucket-non_recoverable"}`}>
                    {pb.recoverable ? "RECOVERABLE" : "NON-RECOVERABLE / CONDITIONAL"} ({pb.recoveryRate})
                  </span>
                </p>
                <p>{pb.guidance}</p>
                <div style={{ fontSize: "12px", color: "var(--muted)" }}>
                  <strong>Citations:</strong> {pb.citations.join("; ")}
                </div>
                <div style={{ fontSize: "12px", color: "var(--muted)", marginTop: "6px" }}>
                  <strong>Required Attachments:</strong> {pb.attachments.join(", ")}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === "roadmap" && (
        <div className="panel">
          <h2>4-Wave RCM Optimization Roadmap</h2>
          <div className="card-grid">
            {assessment.roadmap.map((w) => (
              <div className="subcard" key={w.wave}>
                <h3>{w.name}</h3>
                <p>{w.focus}</p>
                <p style={{ fontSize: "13px", color: "var(--muted)" }}>
                  Claims: <strong>{w.claim_count}</strong> | Revenue Impact:{" "}
                  <strong>{fmtUsd(w.revenue_impact_usd)}</strong> | Effort: {w.estimated_effort}
                </p>
                <ul>
                  {w.actions.map((act, i) => (
                    <li key={i}>{act}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === "trends" && (
        <div className="panel">
          <h2>Batch Trends & Baseline Comparison (Diff)</h2>
          <div className="filter-bar">
            <label className="btn btn-secondary">
              Load Baseline Assessment JSON
              <input
                type="file"
                accept=".json"
                style={{ display: "none" }}
                onChange={(e) => handleLoadJson(e, "baseline")}
              />
            </label>
          </div>
          {baselineAssessment ? (
            <div className="kpi-grid">
              <div className="kpi-card">
                <div className="label">Clean Claim Rate Delta</div>
                <div className="value">
                  {(s.clean_claim_rate_pct - baselineAssessment.summary.clean_claim_rate_pct).toFixed(2)}%
                </div>
                <div className="hint">
                  Baseline {baselineAssessment.summary.clean_claim_rate_pct.toFixed(1)}% vs Current{" "}
                  {s.clean_claim_rate_pct.toFixed(1)}%
                </div>
              </div>
              <div className="kpi-card">
                <div className="label">At-Risk Pre-Sub Delta</div>
                <div className="value">
                  {fmtUsd(
                    s.at_risk_pre_submission_amount -
                      baselineAssessment.summary.at_risk_pre_submission_amount
                  )}
                </div>
                <div className="hint">Lower is better</div>
              </div>
              <div className="kpi-card">
                <div className="label">Recoverable Queue Delta</div>
                <div className="value">
                  {fmtUsd(
                    s.expected_recoverable_amount -
                      baselineAssessment.summary.expected_recoverable_amount
                  )}
                </div>
                <div className="hint">Remaining open recoverable denials</div>
              </div>
            </div>
          ) : (
            <p style={{ color: "var(--muted)" }}>
              Load a prior ClaimReady assessment JSON above (or run{" "}
              <code>claimready diff --baseline prior.json --current latest.json</code>) to compare Clean
              Claim Rate, resolved scrub errors, and denial recovery progress across batches.
            </p>
          )}
        </div>
      )}

      {activeTab === "reports" && (
        <div className="panel">
          <h2>Tamper-Evident Audit Exports & Governance</h2>
          <p>
            All CLI scans generate timestamped, formula-safe exports inside your HIPAA boundary with zero
            external PHI egress:
          </p>
          <ul>
            <li><strong>JSON Assessment:</strong> Complete structured scrub findings, denial queue, and ROI metrics.</li>
            <li><strong>Formula-Safe CSV:</strong> Neutralizes spreadsheet injection prefixes (=, +, -, @).</li>
            <li><strong>4-Sheet Excel Workbook (.xlsx):</strong> Executive RCM Summary, Scrubbed Claims, Recoverable Denials, Appeal Queue.</li>
            <li><strong>Offline HTML Dashboard:</strong> Self-contained executive view with zero external CDN dependencies.</li>
            <li><strong>Markdown Practice Board Brief:</strong> Leadership summary ready for physician partners.</li>
            <li><strong>OASIS SARIF 2.1.0:</strong> CI/CD and compliance scanner integration.</li>
            <li><strong>SHA-256 Manifest:</strong> Tamper-evident cryptographic hash verification for every exported file.</li>
          </ul>
          <p style={{ color: "var(--muted)", fontSize: "13px" }}>
            Run <code>claimready demo --out-dir reports</code> or{" "}
            <code>claimready scan --input claims.csv --out-dir reports</code> to generate a fresh export bundle.
          </p>
        </div>
      )}

      <footer className="suite-footer">
        <span>
          ClaimReady (<code>claim.velatrix.io</code>) | Part of the{" "}
          <a href="https://velatrix.io" target="_blank" rel="noopener noreferrer">
            velatrix.io
          </a>{" "}
          suite
        </span>
      </footer>
    </div>
  );
}
