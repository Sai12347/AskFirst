import { FormEvent, useState } from "react";
import type { CostEstimateResponse, DataProfile, Message, ReportFeedback, ScopingReport } from "../types";

interface Props {
  sessionId: string;
  shareToken: string | null;
  report: ScopingReport;
  messages: Message[];
  dataProfile: DataProfile | null;
  costEstimate: CostEstimateResponse | null;
  feedback: ReportFeedback | null;
  uploadingData: boolean;
  estimatingCost: boolean;
  submittingFeedback: boolean;
  onUploadData: (file: File) => void;
  onEstimateCost: (payload: {
    daily_volume: number;
    avg_input_tokens: number;
    avg_output_tokens: number;
    cheap_model: string;
    strong_model: string;
  }) => void;
  onSubmitFeedback: (rating: "up" | "down", comment: string) => void;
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
    ...(report.translated_summary
      ? [``, `## Translated Summary (${report.summary_language.toUpperCase()})`, report.translated_summary]
      : []),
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
  shareToken,
  report,
  messages,
  dataProfile,
  costEstimate,
  feedback,
  uploadingData,
  estimatingCost,
  submittingFeedback,
  onUploadData,
  onEstimateCost,
  onSubmitFeedback,
  onReset,
}: Props) {
  const [activeTab, setActiveTab] = useState<"overview" | "brief" | "cost">("overview");
  const [copied, setCopied] = useState(false);
  const [linkCopied, setLinkCopied] = useState(false);
  const [showTranscript, setShowTranscript] = useState(false);
  const [selectedRating, setSelectedRating] = useState<"up" | "down" | null>(feedback?.rating ?? null);
  const [feedbackComment, setFeedbackComment] = useState(feedback?.comment ?? "");

  const [dailyVolume, setDailyVolume] = useState(costEstimate?.daily_volume ?? 1000);
  const [avgInputTokens, setAvgInputTokens] = useState(costEstimate?.avg_input_tokens ?? 1000);
  const [avgOutputTokens, setAvgOutputTokens] = useState(costEstimate?.avg_output_tokens ?? 400);
  const [cheapModel, setCheapModel] = useState("gemini-2.5-flash");
  const [strongModel, setStrongModel] = useState("claude-3-5-sonnet-latest");

  const { critic_review: critic, run_cost: run, data_readiness: readiness, client_brief: brief } = report;
  const feasTone =
    report.feasibility_score.score >= 7 ? "low" : report.feasibility_score.score >= 4 ? "medium" : "high";
  const readinessTone =
    readiness.score >= 7 ? "low" : readiness.score >= 4 ? "medium" : "high";

  async function handleCopyMd() {
    await navigator.clipboard.writeText(reportToMarkdown(report));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  async function handleCopyShareLink() {
    if (!shareToken) return;
    const shareUrl = `${window.location.origin}/share/${shareToken}`;
    await navigator.clipboard.writeText(shareUrl);
    setLinkCopied(true);
    setTimeout(() => setLinkCopied(false), 1800);
  }

  function handleEstimateSubmit(e: FormEvent) {
    e.preventDefault();
    onEstimateCost({
      daily_volume: Math.max(1, Number(dailyVolume) || 1),
      avg_input_tokens: Math.max(1, Number(avgInputTokens) || 1),
      avg_output_tokens: Math.max(1, Number(avgOutputTokens) || 1),
      cheap_model: cheapModel,
      strong_model: strongModel,
    });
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
          {shareToken && (
            <button className="btn primary" onClick={handleCopyShareLink}>
              {linkCopied ? "Link Copied!" : "Copy Link"}
            </button>
          )}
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

      <div className="report-tabs">
        <button
          type="button"
          className={`tab-btn ${activeTab === "overview" ? "active" : ""}`}
          onClick={() => setActiveTab("overview")}
        >
          Overview
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === "brief" ? "active" : ""}`}
          onClick={() => setActiveTab("brief")}
        >
          Client Brief {brief ? `(${brief.word_count}w)` : ""}
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === "cost" ? "active" : ""}`}
          onClick={() => setActiveTab("cost")}
        >
          Cost {costEstimate ? `(₹${Math.round(costEstimate.routing.monthly_cost_inr).toLocaleString("en-IN")}/mo)` : ""}
        </button>
      </div>

      {activeTab === "brief" && brief && (
        <div className="panel brief-preview">
          <div className="panel-row">
            <div>
              <span className="eyebrow">PLAIN-ENGLISH CLIENT BRIEF · UNDER 250 WORDS</span>
              <h3>{brief.headline}</h3>
            </div>
            <div className="readiness-actions">
              <span className="pill">{brief.word_count} words</span>
              {shareToken && (
                <>
                  <button className="btn primary compact-btn" onClick={handleCopyShareLink}>
                    {linkCopied ? "Link Copied!" : "Copy Link"}
                  </button>
                  <a
                    className="btn secondary compact-btn"
                    href={`/share/${shareToken}`}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Open /share ↗
                  </a>
                </>
              )}
            </div>
          </div>

          <div className="brief-section">
            <h4>What will work</h4>
            <p>{brief.what_will_work}</p>
          </div>
          <div className="brief-section">
            <h4>What won't</h4>
            <p>{brief.what_wont}</p>
          </div>
          <div className="brief-section">
            <h4>What it will cost</h4>
            <p>{brief.what_it_will_cost}</p>
          </div>
        </div>
      )}

      {activeTab === "cost" && (
        <div className="cost-tab">
          <div className="panel">
            <h3>Monthly Production Cost Estimator (INR)</h3>
            <p className="muted">
              Estimate monthly spend across models and compare a <strong>70% cheap / 30% strong</strong> routing setup.
            </p>
            <form className="estimate-form" onSubmit={handleEstimateSubmit}>
              <label>
                <span>Daily Volume (req/day)</span>
                <input
                  type="number"
                  min={1}
                  value={dailyVolume}
                  onChange={(e) => setDailyVolume(Number(e.target.value))}
                />
              </label>
              <label>
                <span>Avg Input Tokens</span>
                <input
                  type="number"
                  min={1}
                  value={avgInputTokens}
                  onChange={(e) => setAvgInputTokens(Number(e.target.value))}
                />
              </label>
              <label>
                <span>Avg Output Tokens</span>
                <input
                  type="number"
                  min={1}
                  value={avgOutputTokens}
                  onChange={(e) => setAvgOutputTokens(Number(e.target.value))}
                />
              </label>
              <label>
                <span>70% Cheap Model</span>
                <select value={cheapModel} onChange={(e) => setCheapModel(e.target.value)}>
                  <option value="gemini-2.5-flash">Gemini 2.5 Flash</option>
                  <option value="gpt-4o-mini">GPT-4o mini</option>
                  <option value="claude-3-5-haiku-latest">Claude 3.5 Haiku</option>
                </select>
              </label>
              <label>
                <span>30% Strong Model</span>
                <select value={strongModel} onChange={(e) => setStrongModel(e.target.value)}>
                  <option value="claude-3-5-sonnet-latest">Claude 3.5 Sonnet</option>
                  <option value="gpt-4o">GPT-4o</option>
                  <option value="gemini-2.5-pro">Gemini 2.5 Pro</option>
                </select>
              </label>
              <button className="btn primary" type="submit" disabled={estimatingCost}>
                {estimatingCost ? "Calculating..." : "Calculate Monthly Cost"}
              </button>
            </form>
          </div>

          {costEstimate && (
            <>
              <div className="critic-banner verdict-proceed">
                <div className="critic-top">
                  <span className="pill">70 / 30 ROUTING SETUP</span>
                  <strong>
                    ₹{costEstimate.routing.monthly_cost_inr.toLocaleString("en-IN", { maximumFractionDigits: 2 })} / month
                  </strong>
                  <span className="pill sev-low">
                    Saves {costEstimate.routing.savings_vs_strong_pct}% (₹
                    {costEstimate.routing.savings_vs_strong_inr.toLocaleString("en-IN", { maximumFractionDigits: 2 })}/mo)
                  </span>
                </div>
                <p className="critic-note">
                  70% <strong>{costEstimate.routing.cheap_model}</strong> + 30%{" "}
                  <strong>{costEstimate.routing.strong_model}</strong> across{" "}
                  {costEstimate.monthly_requests.toLocaleString()} monthly requests ({costEstimate.avg_input_tokens} in /{" "}
                  {costEstimate.avg_output_tokens} out tokens · ₹{costEstimate.usd_to_inr}/USD).
                </p>
              </div>

              <div className="panel">
                <h3>Model Cost Comparison Table</h3>
                <div className="table-wrap">
                  <table className="cost-table">
                    <thead>
                      <tr>
                        <th>Model</th>
                        <th>Provider</th>
                        <th>Tier</th>
                        <th>Input ($/1M)</th>
                        <th>Output ($/1M)</th>
                        <th>Monthly (USD)</th>
                        <th>Monthly (INR)</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr className="routing-row">
                        <td>
                          <strong>70/30 Routed ({costEstimate.routing.cheap_model} + {costEstimate.routing.strong_model})</strong>
                        </td>
                        <td>hybrid</td>
                        <td>
                          <span className="pill sev-low">ROUTED</span>
                        </td>
                        <td>—</td>
                        <td>—</td>
                        <td>${costEstimate.routing.monthly_cost_usd.toFixed(2)}</td>
                        <td>
                          <strong>₹{costEstimate.routing.monthly_cost_inr.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong>
                        </td>
                      </tr>
                      {costEstimate.models.map((m) => (
                        <tr key={m.model}>
                          <td>{m.label}</td>
                          <td>{m.provider}</td>
                          <td>
                            <span className={`pill ${m.tier === "cheap" ? "sev-low" : "sev-medium"}`}>
                              {m.tier.toUpperCase()}
                            </span>
                          </td>
                          <td>${m.input_per_million_usd.toFixed(2)}</td>
                          <td>${m.output_per_million_usd.toFixed(2)}</td>
                          <td>${m.monthly_cost_usd.toFixed(2)}</td>
                          <td>₹{m.monthly_cost_inr.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {activeTab === "overview" && (
        <>
          {report.translated_summary && (
            <div className="panel translated-box">
              <span className="eyebrow">
                TRANSLATED SUMMARY · {report.summary_language === "te" ? "తెలుగు (TELUGU)" : "हिन्दी (HINDI)"}
              </span>
              <p className="translated-text">{report.translated_summary}</p>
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
        </>
      )}

      <div className="panel feedback-bar">
        <div className="feedback-head">
          <div>
            <h3>Rate This Scoping Report</h3>
            <p className="muted">
              Thumbs-down automatically saves this session and note to <code>evals/cases.jsonl</code> as a regression case.
            </p>
          </div>
          <div className="feedback-votes">
            <button
              type="button"
              className={`btn secondary compact-btn vote-btn ${selectedRating === "up" ? "vote-up" : ""}`}
              onClick={() => setSelectedRating("up")}
              disabled={submittingFeedback}
            >
              👍 Helpful
            </button>
            <button
              type="button"
              className={`btn secondary compact-btn vote-btn ${selectedRating === "down" ? "vote-down" : ""}`}
              onClick={() => setSelectedRating("down")}
              disabled={submittingFeedback}
            >
              👎 Needs Work
            </button>
          </div>
        </div>

        <form
          className="feedback-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (!selectedRating) return;
            onSubmitFeedback(selectedRating, feedbackComment);
          }}
        >
          <input
            type="text"
            value={feedbackComment}
            onChange={(e) => setFeedbackComment(e.target.value)}
            placeholder="Optional comment (saved as note in evals/cases.jsonl on thumbs-down)..."
            disabled={submittingFeedback}
          />
          <button className="btn primary" type="submit" disabled={!selectedRating || submittingFeedback}>
            {submittingFeedback ? "Saving..." : "Save Feedback"}
          </button>
        </form>

        {feedback && (
          <p className="feedback-saved">
            Saved {feedback.rating === "up" ? "👍" : "👎"} feedback
            {feedback.saved_eval_case_id ? ` · Added eval case "${feedback.saved_eval_case_id}" to evals/cases.jsonl` : ""}
            {feedback.comment ? ` · Note: "${feedback.comment}"` : ""}
          </p>
        )}
      </div>
    </section>
  );
}
