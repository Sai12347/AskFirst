import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  createSession,
  deleteSession,
  estimateSessionCost,
  generateReportNow,
  getHealth,
  getSession,
  listSessions,
  submitAnswer,
  submitFeedback,
  uploadSessionData,
} from "./api";
import { EvalsPage } from "./components/EvalsPage";
import { PublicBriefView } from "./components/PublicBriefView";
import { ReportView } from "./components/ReportView";
import type { LanguageCode, SessionState } from "./types";

const LANGUAGES: Array<{ code: LanguageCode; label: string; native: string }> = [
  { code: "en", label: "English", native: "English" },
  { code: "hi", label: "Hindi", native: "हिन्दी" },
  { code: "te", label: "Telugu", native: "తెలుగు" },
];

const SAMPLE_ASKS: Record<LanguageCode, string[]> = {
  en: [
    "We want AI for customer service",
    "We need an AI chatbot for our internal IT helpdesk",
    "Can we use AI to read vendor invoices?",
    "Build us an AI sales forecasting tool",
  ],
  hi: [
    "हमें WhatsApp ग्राहक सहायता के लिए AI चाहिए",
    "हमारे कोचिंग सेंटर की फीस और टाइमटेबल के लिए AI चैटबॉट बनाना है",
  ],
  te: [
    "మా క్లినిక్ అపాయింట్‌మెంట్లు మరియు ల్యాబ్ రిపోర్టుల కోసం AI కావాలి",
    "మా హోల్‌సేల్ వ్యాపారంలో వాట్సాప్ ఆర్డర్లు చదవడానికి AI కావాలి",
  ],
};

function formatShortTime(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

export default function App() {
  const shareMatch = window.location.pathname.match(/^\/share\/([^/]+)\/?$/);
  if (shareMatch) {
    return <PublicBriefView token={decodeURIComponent(shareMatch[1])} />;
  }
  if (window.location.pathname === "/evals" || window.location.pathname === "/evals/") {
    return <EvalsPage />;
  }

  const [health, setHealth] = useState<{ provider: string; model: string } | null>(null);
  const [history, setHistory] = useState<SessionState[]>([]);
  const [historySearch, setHistorySearch] = useState("");
  const [historyFilter, setHistoryFilter] = useState<"all" | "completed" | "interviewing">("all");
  const [showHistory, setShowHistory] = useState(true);

  const [session, setSession] = useState<SessionState | null>(null);
  const [language, setLanguage] = useState<LanguageCode>("en");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploadingData, setUploadingData] = useState(false);
  const [estimatingCost, setEstimatingCost] = useState(false);
  const [submittingFeedback, setSubmittingFeedback] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refreshHistory() {
    try {
      const items = await listSessions();
      setHistory(items);
    } catch {
      // ignore if backend not ready yet
    }
  }

  useEffect(() => {
    getHealth()
      .then((h) => setHealth({ provider: h.provider, model: h.model }))
      .catch(() => setHealth(null));
    refreshHistory();
  }, []);

  const filteredHistory = useMemo(() => {
    const q = historySearch.trim().toLowerCase();
    return history.filter((item) => {
      if (historyFilter !== "all" && item.status !== historyFilter) return false;
      if (!q) return true;
      return (
        item.initial_ask.toLowerCase().includes(q) ||
        (item.report?.problem_statement || "").toLowerCase().includes(q)
      );
    });
  }, [history, historySearch, historyFilter]);

  async function handleStart(ask: string) {
    const trimmed = ask.trim();
    if (!trimmed || loading) return;
    setLoading(true);
    setError(null);
    try {
      const next = await createSession(trimmed, language);
      setSession(next);
      setInput("");
      await refreshHistory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start discovery");
    } finally {
      setLoading(false);
    }
  }

  async function handleAnswer(e: FormEvent) {
    e.preventDefault();
    if (!session || !input.trim() || loading) return;
    setLoading(true);
    setError(null);
    try {
      const updated = await submitAnswer(session.id, input.trim());
      setSession(updated);
      setInput("");
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send answer");
    } finally {
      setLoading(false);
    }
  }

  async function handleGenerateEarly() {
    if (!session || loading) return;
    setLoading(true);
    setError(null);
    try {
      const updated = await generateReportNow(session.id);
      setSession(updated);
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate report");
    } finally {
      setLoading(false);
    }
  }

  async function handleDeleteHistory(id: string) {
    try {
      await deleteSession(id);
      if (session?.id === id) setSession(null);
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete session");
    }
  }

  async function handleUploadData(file: File) {
    if (!session || uploadingData) return;
    setUploadingData(true);
    setError(null);
    try {
      const updated = await uploadSessionData(session.id, file);
      setSession(updated);
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to profile data sample");
    } finally {
      setUploadingData(false);
    }
  }

  async function handleEstimateCost(payload: {
    daily_volume: number;
    avg_input_tokens: number;
    avg_output_tokens: number;
    cheap_model: string;
    strong_model: string;
  }) {
    if (!session || estimatingCost) return;
    setEstimatingCost(true);
    setError(null);
    try {
      await estimateSessionCost(session.id, payload);
      const refreshed = await getSession(session.id);
      setSession(refreshed);
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to calculate monthly cost");
    } finally {
      setEstimatingCost(false);
    }
  }

  async function handleSubmitFeedback(rating: "up" | "down", comment: string) {
    if (!session || submittingFeedback) return;
    setSubmittingFeedback(true);
    setError(null);
    try {
      const updated = await submitFeedback(session.id, rating, comment);
      setSession(updated);
      await refreshHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save feedback");
    } finally {
      setSubmittingFeedback(false);
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="dot" />
          <div>
            <h1>AskFirst</h1>
            <p>Scope the real problem before writing code</p>
          </div>
        </div>
        <div className="status-pills">
          <button
            className="btn secondary compact-btn"
            type="button"
            onClick={() => setShowHistory((v) => !v)}
          >
            {showHistory ? "Hide History" : `History (${history.length})`}
          </button>
          <a className="btn secondary compact-btn" href="/evals">
            Evals
          </a>
          <button
            className="btn primary compact-btn"
            type="button"
            onClick={() => {
              setSession(null);
              setInput("");
              setError(null);
            }}
          >
            + New
          </button>
          {health && (
            <span className="pill">
              {health.provider.toUpperCase()} · {health.model}
            </span>
          )}
          {session && (
            <span className="pill">
              Run Cost: ${session.run_cost.total_cost_usd.toFixed(5)}
            </span>
          )}
        </div>
      </header>

      <div className={`workspace ${showHistory ? "with-sidebar" : ""}`}>
        {showHistory && (
          <aside className="history-sidebar">
            <div className="history-head">
              <h3>History ({history.length})</h3>
              <input
                type="search"
                value={historySearch}
                onChange={(e) => setHistorySearch(e.target.value)}
                placeholder="Search past scopes..."
              />
              <div className="filter-tabs">
                {(["all", "completed", "interviewing"] as const).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    className={`filter-tab ${historyFilter === tab ? "active" : ""}`}
                    onClick={() => setHistoryFilter(tab)}
                  >
                    {tab === "all" ? "All" : tab === "completed" ? "Done" : "Active"}
                  </button>
                ))}
              </div>
            </div>

            <div className="history-list">
              {filteredHistory.length === 0 && (
                <p className="muted empty-history">No saved discovery sessions yet.</p>
              )}
              {filteredHistory.map((item) => (
                <div
                  key={item.id}
                  className={`history-item ${session?.id === item.id ? "selected" : ""}`}
                  onClick={() => {
                    setSession(item);
                    setError(null);
                  }}
                >
                  <div className="history-item-top">
                    <span className={`status-badge ${item.status}`}>
                      {item.status === "completed"
                        ? `AI: ${item.report?.ai_needed.decision.toUpperCase() || "DONE"}`
                        : `Q${item.questions_asked}/${item.max_questions}`}
                    </span>
                    <button
                      type="button"
                      className="del-btn"
                      title="Delete session"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteHistory(item.id);
                      }}
                    >
                      ×
                    </button>
                  </div>
                  <p className="history-title">{item.initial_ask}</p>
                  <span className="history-time">{formatShortTime(item.updated_at)}</span>
                </div>
              ))}
            </div>
          </aside>
        )}

        <main className="main">
          {error && <div className="error-box">{error}</div>}

          {!session && (
            <section className="intake-card">
              <span className="eyebrow">STEP 01 · CLIENT INTAKE</span>
              <h2>What vague AI idea is the client asking for?</h2>
              <p className="muted">
                AskFirst interviews the client in English, Hindi, or Telugu—then produces an English scoping report
                with a translated summary.
              </p>
              <div className="lang-selector" role="group" aria-label="Interview language">
                <span className="lang-label">Interview Language:</span>
                {LANGUAGES.map((l) => (
                  <button
                    key={l.code}
                    type="button"
                    className={`lang-btn ${language === l.code ? "active" : ""}`}
                    onClick={() => setLanguage(l.code)}
                    disabled={loading}
                  >
                    {l.native} {l.code !== "en" ? `(${l.label})` : ""}
                  </button>
                ))}
              </div>
              <form
                className="intake-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  handleStart(input);
                }}
              >
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder={
                    language === "te"
                      ? 'ఉదా: "మా క్లినిక్ అపాయింట్‌మెంట్ల కోసం AI కావాలి"'
                      : language === "hi"
                        ? 'उदा: "हमें WhatsApp ग्राहक सहायता के लिए AI चाहिए"'
                        : 'e.g. "We want AI for customer service"'
                  }
                  disabled={loading}
                />
                <button className="btn primary" type="submit" disabled={loading || input.trim().length < 5}>
                  {loading ? "Starting..." : "Start Discovery"}
                </button>
              </form>
              <div className="samples">
                {SAMPLE_ASKS[language].map((ask) => (
                  <button
                    key={ask}
                    className="chip"
                    type="button"
                    onClick={() => handleStart(ask)}
                    disabled={loading}
                  >
                    {ask}
                  </button>
                ))}
              </div>
            </section>
          )}

          {session && session.status === "interviewing" && (
            <section className="chat-card">
              <div className="chat-header">
                <div>
                  <span className="eyebrow">
                    INTERVIEW IN PROGRESS · {session.language.toUpperCase()} · QUESTION {session.questions_asked} OF {session.min_questions}–{session.max_questions}
                  </span>
                  <h3>{session.initial_ask}</h3>
                </div>
                <div className="report-actions">
                  <label className="btn secondary compact-btn upload-label">
                    {uploadingData
                      ? "Profiling..."
                      : session.data_profile
                        ? `Sample: ${session.data_profile.filename} (${session.data_profile.readiness.score}/10)`
                        : "Upload Data Sample"}
                    <input
                      type="file"
                      accept=".csv,.xlsx,.pdf"
                      hidden
                      disabled={uploadingData}
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handleUploadData(f);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  {session.questions_asked >= 3 && (
                    <button className="btn secondary compact-btn" onClick={handleGenerateEarly} disabled={loading}>
                      {loading ? "Analyzing..." : "Generate Report Now"}
                    </button>
                  )}
                </div>
              </div>

              <div className="transcript">
                {session.messages.map((m, idx) => (
                  <div key={idx} className={`bubble ${m.role}`}>
                    <div className="bubble-meta">
                      <span>{m.role === "interviewer" ? "Consultant" : "Client"}</span>
                      {m.topic && <span className="topic-tag">{m.topic}</span>}
                    </div>
                    <p>{m.content}</p>
                  </div>
                ))}
              </div>

              <form className="chat-form" onSubmit={handleAnswer}>
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Type the client's answer..."
                  disabled={loading}
                  autoFocus
                />
                <button className="btn primary" type="submit" disabled={loading || !input.trim()}>
                  {loading ? "Thinking..." : "Send"}
                </button>
              </form>
            </section>
          )}

          {session && session.report && (
            <ReportView
              sessionId={session.id}
              shareToken={session.share_token}
              report={session.report}
              messages={session.messages}
              dataProfile={session.data_profile}
              costEstimate={session.cost_estimate}
              feedback={session.feedback}
              uploadingData={uploadingData}
              estimatingCost={estimatingCost}
              submittingFeedback={submittingFeedback}
              onUploadData={handleUploadData}
              onEstimateCost={handleEstimateCost}
              onSubmitFeedback={handleSubmitFeedback}
              onReset={() => {
                setSession(null);
                setInput("");
                setError(null);
              }}
            />
          )}
        </main>
      </div>
    </div>
  );
}
