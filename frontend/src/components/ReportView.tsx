import { useState } from "react";
import type { DataProfile, Message, ScopingReport } from "../types";

interface Props {
  report: ScopingReport;
  messages: Message[];
  dataProfile: DataProfile | null;
  uploadingData: boolean;
  onUploadData: (file: File) => void;
  onReset: () => void;
}

const DECISION_CLASS: Record<ScopingReport["ai_needed"]["decision"], string> = {
  yes: "verdict-proceed",
  partly: "verdict-simplify",
  no: "verdict-non_ai_first",
};

function reportToMarkdown(report: ScopingReport): string {
  const lines = [
    `# AskFirst Scoping Report`,
    ``,
    `## Problem Statement`,
    report.problem_statement,
    ``,
    `- **Affected Users:** ${report.affected_users}`,
    `- **Current Process:** ${report.current_process}`,
    `- **Success Metric:** ${report.success_metric}`,
    `- **AI Needed:** ${report.ai_needed.decision.toUpperCase()} — ${report.ai_needed.reason}`,
    `- **Feasibility:** ${report.feasibility_score.score}/10 — ${report.feasibility_score.reason}`,
    `- **Estimated Monthly Cost (INR):** ${report.estimated_monthly_cost_inr}`,
    ``,
    `## Recommended First Build`,
    report.recommended_first_build,
    ``,
    `## Critic Review`,
    `### 3 Weakest Assumptions`,
    ...report.critic_review.weakest_assumptions.map((a) => `- ${a}`),
    ``,
    `### Where AI Is Unnecessary`,
    ...report.critic_review.unnecessary_ai.map((u) => `- ${u}`),
    ``,
    `### Cheaper Non-AI Alternative`,
    report.critic_review.cheaper_non_ai_alternative,
    ``,
    `## Data Readiness (${report.data_readiness.score}/10)`,
    `### Issues`,
    ...report.data_readiness.issues.map((i) => `- ${i}`),
    `### Fixes`,
    ...report.data_readiness.fixes.map((f) => `- ${f}`),
    ``,
    `## Data Available`,
    ...report.data_available.map((d) => `- ${d}`),
    ``,
    `## Data Missing`,
    ...report.data_missing.map((d) => `- ${d}`),
    ``,
    `## Risks`,
    ...report.risks.map((r) => `- ${r}`),
    ``,
    `## Eval Plan`,
    ...report.eval_plan.map((e) => `- ${e}`),
    ``,
    `## Open Questions`,
    ...report.open_questions.map((q) => `- ${q}`),
    ``,
    `---`,
    `_Run cost: $${report.run_cost.total_cost_usd.toFixed(5)} (${report.run_cost.total_input_tokens} in / ${report.run_cost.total_output_tokens} out tokens)_`,
  ];
  return lines.join("\n");
}

function downloadFile(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function ReportView({
  report,
  messages,
  dataProfile,
  uploadingData,
  onUploadData,
  onReset,
}: Props) {
  const [copied, setCopied] = useState(false);
  const [showTranscript, setShowTranscript] = useState(false);

  const { critic_review: critic, run_cost: run, data_readiness: readiness } = report;
  const feasTone =
    report.feasibility_score.score >= 7 ? "low" : report.feasibility_score.score >= 4 ? "medium" : "high";
  const readinessTone =
    readiness.score >= 7 ? "low" : readiness.score >= 4 ? "medium" : "high";

  async function handleCopyMd() {
    await navigator.clipboard.writeText(reportToMarkdown(report));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <section className="report-shell">
      <div className="report-header">
        <div>
          <span className="eyebrow">CORRECTED ONE-PAGE SCOPING REPORT</span>
          <h2>{report.problem_statement}</h2>
          <p className="summary">
            <strong>Success Metric:</strong> {report.success_metric}
          </p>
        </div>
        <div className="report-actions">
          <button className="btn secondary" onClick={() => setShowTranscript((v) => !v)}>
            {showTranscript ? "Hide Transcript" : `Transcript (${messages.length})`}
          </button>
          <button className="btn secondary" onClick={handleCopyMd}>
            {copied ? "Copied!" : "Copy MD"}
          </button>
          <button
            className="btn secondary"
            onClick={() => downloadFile("askfirst-scope.md", reportToMarkdown(report), "text/markdown")}
          >
            Export .md
          </button>
          <button
            className="btn secondary"
            onClick={() => downloadFile("askfirst-scope.json", JSON.stringify(report, null, 2), "application/json")}
          >
            Export .json
          </button>
          <button className="btn secondary" onClick={() => window.print()}>
            Print / PDF
          </button>
          <button className="btn primary" onClick={onReset}>
            New Discovery
          </button>
        </div>
      </div>

      {showTranscript && (
        <div className="panel transcript-drawer">
          <h3>Interview Transcript</h3>
          <div className="transcript compact">
            {messages.map((m, idx) => (
              <div key={idx} className={`bubble ${m.role}`}>
                <div className="bubble-meta">
                  <span>{m.role === "interviewer" ? "Consultant" : "Client"}</span>
                  {m.topic && <span className="topic-tag">{m.topic}</span>}
                </div>
                <p>{m.content}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className={`critic-banner ${DECISION_CLASS[report.ai_needed.decision]}`}>
        <div className="critic-top">
          <span className="pill">AI NEEDED: {report.ai_needed.decision.toUpperCase()}</span>
          <strong>Skeptical Critic Pass (Applied to Report Below)</strong>
        </div>
        <p className="critic-note">{report.ai_needed.reason}</p>
        <div className="critic-grid">
          <div>
            <h4>3 Weakest Assumptions</h4>
            <ul>
              {critic.weakest_assumptions.map((c, i) => (
                <li key={i}>{c}</li>
              ))}
            </ul>
          </div>
          <div>
            <h4>Where AI Is Unnecessary</h4>
            <ul>
              {critic.unnecessary_ai.map((u, i) => (
                <li key={i}>{u}</li>
              ))}
            </ul>
            <h4>Cheaper Non-AI Alternative</h4>
            <p>{critic.cheaper_non_ai_alternative}</p>
          </div>
        </div>
      </div>

      <div className="report-grid">
        <div className="panel">
          <h3>Current Process &amp; Affected Users</h3>
          <p>
            <strong>Affected Users:</strong> {report.affected_users}
          </p>
          <p className="muted">
            <strong>Current Process:</strong> {report.current_process}
          </p>
        </div>

        <div className="panel">
          <div className="panel-row">
            <h3>Feasibility &amp; First Build</h3>
            <span className={`pill sev-${feasTone}`}>
              Feasibility: {report.feasibility_score.score}/10
            </span>
          </div>
          <p>{report.recommended_first_build}</p>
          <p className="muted">{report.feasibility_score.reason}</p>
          <p className="muted">
            <strong>Est. Monthly Cost (INR):</strong> {report.estimated_monthly_cost_inr}
          </p>
        </div>

        <div className="panel">
          <h3>Data Available</h3>
          <ul>
            {report.data_available.map((d, i) => (
              <li key={i}>{d}</li>
            ))}
          </ul>
        </div>

        <div className="panel">
          <h3>Data Missing</h3>
          <ul>
            {report.data_missing.map((d, i) => (
              <li key={i}>{d}</li>
            ))}
          </ul>
        </div>

        <div className="panel full">
          <div className="panel-row">
            <h3>Data Readiness</h3>
            <div className="readiness-actions">
              <label className="btn secondary compact-btn upload-label">
                {uploadingData ? "Profiling..." : dataProfile ? "Re-upload Sample" : "Upload CSV / XLSX / PDF"}
                <input
                  type="file"
                  accept=".csv,.xlsx,.pdf"
                  hidden
                  disabled={uploadingData}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) onUploadData(f);
                    e.target.value = "";
                  }}
                />
              </label>
              <span className={`pill sev-${readinessTone}`}>
                Readiness: {readiness.score}/10
              </span>
            </div>
          </div>

          {dataProfile && (
            <div className="profile-strip">
              <div>
                <span>Sample File</span>
                <strong>{dataProfile.filename} ({dataProfile.file_type.toUpperCase()})</strong>
              </div>
              <div>
                <span>Rows</span>
                <strong>{dataProfile.row_count.toLocaleString()}</strong>
              </div>
              <div>
                <span>Missing Rate</span>
                <strong>{(dataProfile.missing_value_rate * 100).toFixed(1)}%</strong>
              </div>
              <div>
                <span>Duplicate Rate</span>
                <strong>{(dataProfile.duplicate_rate * 100).toFixed(1)}%</strong>
              </div>
              <div>
                <span>PII Detected</span>
                <strong>
                  {dataProfile.pii_detected.emails} email · {dataProfile.pii_detected.phones} phone · {dataProfile.pii_detected.aadhaar_like} Aadhaar
                </strong>
              </div>
            </div>
          )}

          <div className="critic-grid">
            <div>
              <h4>Issues</h4>
              <ul>
                {readiness.issues.map((iss, i) => (
                  <li key={i}>{iss}</li>
                ))}
              </ul>
            </div>
            <div>
              <h4>Recommended Fixes</h4>
              <ul>
                {readiness.fixes.map((fix, i) => (
                  <li key={i}>{fix}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>

        <div className="panel full">
          <h3>Risks</h3>
          <ul>
            {report.risks.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </div>

        <div className="panel full">
          <h3>Eval Plan</h3>
          <ul>
            {report.eval_plan.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ul>
        </div>

        <div className="panel">
          <h3>Open Questions</h3>
          <ul>
            {report.open_questions.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </div>

        <div className="panel">
          <h3>Discovery Run Cost</h3>
          <div className="cost-metrics">
            <div>
              <span>Input Tokens</span>
              <strong>{run.total_input_tokens.toLocaleString()}</strong>
            </div>
            <div>
              <span>Output Tokens</span>
              <strong>{run.total_output_tokens.toLocaleString()}</strong>
            </div>
            <div>
              <span>Estimated Cost</span>
              <strong>${run.total_cost_usd.toFixed(5)}</strong>
            </div>
          </div>
          <div className="call-log">
            {run.calls.map((c, i) => (
              <div key={i} className="call-row">
                <span>{c.stage}</span>
                <span>{c.model}</span>
                <span>
                  {c.input_tokens}/{c.output_tokens} tok
                </span>
                <span>{c.latency_ms}ms</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
