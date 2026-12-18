import { useEffect, useState } from "react";
import { listEvalRuns, triggerEvalRun } from "../api";
import type { EvalRunRecord } from "../types";

const SERIES: Array<{
  key: keyof Pick<
    EvalRunRecord,
    | "avg_overall"
    | "avg_problem_accuracy"
    | "avg_missing_risks"
    | "avg_realistic_cost"
    | "avg_usefulness_of_first_build"
  >;
  label: string;
  color: string;
}> = [
  { key: "avg_overall", label: "Overall", color: "#f5b951" },
  { key: "avg_problem_accuracy", label: "Problem Accuracy", color: "#34d399" },
  { key: "avg_missing_risks", label: "Missing Risks", color: "#60a5fa" },
  { key: "avg_realistic_cost", label: "Realistic Cost", color: "#c084fc" },
  { key: "avg_usefulness_of_first_build", label: "First Build", color: "#f87171" },
];

function formatDelta(val: number, suffix = ""): string {
  if (Math.abs(val) < 0.0001) return `0.00${suffix}`;
  const sign = val > 0 ? "+" : "";
  return `${sign}${val.toFixed(2)}${suffix}`;
}

function deltaClass(val: number, lowerIsBetter = false): string {
  if (Math.abs(val) < 0.0001) return "delta-flat";
  const good = lowerIsBetter ? val < 0 : val > 0;
  return good ? "delta-good" : "delta-bad";
}

function ScoresLineChart({ runs }: { runs: EvalRunRecord[] }) {
  const width = 760;
  const height = 270;
  const padL = 44;
  const padR = 24;
  const padT = 20;
  const padB = 42;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const xFor = (i: number) =>
    runs.length <= 1 ? padL + plotW / 2 : padL + (i / (runs.length - 1)) * plotW;
  const yFor = (score: number) => padT + ((5 - Math.max(1, Math.min(5, score))) / 4) * plotH;

  return (
    <div className="chart-wrap">
      <svg viewBox={`0 0 ${width} ${height}`} className="eval-chart" role="img" aria-label="Eval scores per run">
        {[1, 2, 3, 4, 5].map((tick) => {
          const y = yFor(tick);
          return (
            <g key={tick}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="#252f42" strokeWidth={1} />
              <text x={padL - 10} y={y + 4} fill="#98a4b8" fontSize="11" textAnchor="end">
                {tick}.0
              </text>
            </g>
          );
        })}

        {/* Baseline threshold at 4.0 */}
        <line
          x1={padL}
          y1={yFor(4.0)}
          x2={width - padR}
          y2={yFor(4.0)}
          stroke="#f5b951"
          strokeDasharray="5 5"
          strokeOpacity={0.55}
          strokeWidth={1.5}
        />

        {SERIES.map((s) => {
          const pts = runs.map((r, i) => `${xFor(i)},${yFor(Number(r[s.key]))}`).join(" ");
          return (
            <g key={s.key}>
              {runs.length > 1 && (
                <polyline
                  fill="none"
                  stroke={s.color}
                  strokeWidth={s.key === "avg_overall" ? 3 : 1.75}
                  strokeOpacity={s.key === "avg_overall" ? 1 : 0.78}
                  points={pts}
                />
              )}
              {runs.map((r, i) => (
                <circle
                  key={`${s.key}-${r.id}`}
                  cx={xFor(i)}
                  cy={yFor(Number(r[s.key]))}
                  r={s.key === "avg_overall" ? 4.5 : 3}
                  fill={s.color}
                >
                  <title>{`${s.label} (${r.prompt_version}): ${Number(r[s.key]).toFixed(2)}/5`}</title>
                </circle>
              ))}
            </g>
          );
        })}

        {runs.map((r, i) => (
          <text
            key={`lbl-${r.id}`}
            x={xFor(i)}
            y={height - 14}
            fill="#98a4b8"
            fontSize="10.5"
            textAnchor="middle"
          >
            #{i + 1} {r.prompt_version.slice(0, 12)}
          </text>
        ))}
      </svg>

      <div className="chart-legend">
        {SERIES.map((s) => (
          <span key={s.key} className="legend-item">
            <i style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
        <span className="legend-item">
          <i className="dashed" />
          Baseline (4.0)
        </span>
      </div>
    </div>
  );
}

export function EvalsPage() {
  const [runs, setRuns] = useState<EvalRunRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [versionTag, setVersionTag] = useState("");
  const [runAId, setRunAId] = useState("");
  const [runBId, setRunBId] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      const data = await listEvalRuns();
      setRuns(data);
      if (data.length >= 2) {
        setRunAId((prev) => prev || data[data.length - 2].id);
        setRunBId((prev) => prev || data[data.length - 1].id);
      } else if (data.length === 1) {
        setRunAId(data[0].id);
        setRunBId(data[0].id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load eval runs");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handleRunNow() {
    setRunning(true);
    setError(null);
    try {
      const created = await triggerEvalRun(versionTag);
      const data = await listEvalRuns();
      setRuns(data);
      setVersionTag("");
      if (data.length >= 2) {
        setRunAId(data[data.length - 2].id);
        setRunBId(created.id);
      } else {
        setRunAId(created.id);
        setRunBId(created.id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Eval run failed");
    } finally {
      setRunning(false);
    }
  }

  const runA = runs.find((r) => r.id === runAId) ?? runs[0] ?? null;
  const runB = runs.find((r) => r.id === runBId) ?? runs[runs.length - 1] ?? null;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="dot" />
          <div>
            <h1>AskFirst · Eval Runs</h1>
            <p>Track prompt versions, judge scores per criterion, and compare runs side by side</p>
          </div>
        </div>
        <div className="status-pills">
          <a className="btn secondary compact-btn" href="/">
            ← Back to Discovery
          </a>
        </div>
      </header>

      {error && <div className="error-box">{error}</div>}

      <section className="panel eval-toolbar">
        <div>
          <span className="eyebrow">RUN EVAL HARNESS</span>
          <h3>Trigger a New Saved Eval Run (Mock Mode)</h3>
        </div>
        <div className="eval-run-controls">
          <input
            type="text"
            value={versionTag}
            onChange={(e) => setVersionTag(e.target.value)}
            placeholder="Optional prompt_version tag (e.g. v1.2)"
            disabled={running}
          />
          <button className="btn primary" onClick={handleRunNow} disabled={running}>
            {running ? "Running Evals..." : "Run Evals Now"}
          </button>
        </div>
      </section>

      {loading && <p className="muted">Loading eval history...</p>}

      {!loading && runs.length === 0 && (
        <div className="panel">
          <h3>No Eval Runs Yet</h3>
          <p className="muted">
            Click <strong>Run Evals Now</strong> above or run <code>python evals/run_evals.py --mock</code> to record your first run.
          </p>
        </div>
      )}

      {runs.length > 0 && (
        <>
          <section className="panel" style={{ marginTop: "1rem" }}>
            <span className="eyebrow">SCORE TREND</span>
            <h3>Average Scores per Eval Run (1–5)</h3>
            <ScoresLineChart runs={runs} />
          </section>

          {runA && runB && (
            <section className="panel" style={{ marginTop: "1rem" }}>
              <div className="panel-row" style={{ flexWrap: "wrap", gap: ".75rem" }}>
                <div>
                  <span className="eyebrow">SIDE-BY-SIDE COMPARISON</span>
                  <h3>Compare Two Eval Runs</h3>
                </div>
                <div className="compare-pickers">
                  <label>
                    <span>Run A (Baseline)</span>
                    <select value={runA.id} onChange={(e) => setRunAId(e.target.value)}>
                      {runs.map((r, i) => (
                        <option key={r.id} value={r.id}>
                          #{i + 1} · {r.prompt_version} · {r.model} ({r.avg_overall.toFixed(2)}/5)
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    <span>Run B (Candidate)</span>
                    <select value={runB.id} onChange={(e) => setRunBId(e.target.value)}>
                      {runs.map((r, i) => (
                        <option key={r.id} value={r.id}>
                          #{i + 1} · {r.prompt_version} · {r.model} ({r.avg_overall.toFixed(2)}/5)
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              </div>

              <div className="table-wrap">
                <table className="cost-table">
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th>Run A ({runA.prompt_version})</th>
                      <th>Run B ({runB.prompt_version})</th>
                      <th>Delta (B − A)</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Model</td>
                      <td>{runA.model}</td>
                      <td>{runB.model}</td>
                      <td className="muted">—</td>
                    </tr>
                    <tr>
                      <td>Cases Evaluated</td>
                      <td>{runA.case_count}</td>
                      <td>{runB.case_count}</td>
                      <td>{runB.case_count - runA.case_count}</td>
                    </tr>
                    <tr className="routing-row">
                      <td><strong>Overall Score</strong></td>
                      <td><strong>{runA.avg_overall.toFixed(2)} / 5</strong></td>
                      <td><strong>{runB.avg_overall.toFixed(2)} / 5</strong></td>
                      <td className={deltaClass(runB.avg_overall - runA.avg_overall)}>
                        <strong>{formatDelta(runB.avg_overall - runA.avg_overall)}</strong>
                      </td>
                    </tr>
                    <tr>
                      <td>Problem Accuracy</td>
                      <td>{runA.avg_problem_accuracy.toFixed(2)} / 5</td>
                      <td>{runB.avg_problem_accuracy.toFixed(2)} / 5</td>
                      <td className={deltaClass(runB.avg_problem_accuracy - runA.avg_problem_accuracy)}>
                        {formatDelta(runB.avg_problem_accuracy - runA.avg_problem_accuracy)}
                      </td>
                    </tr>
                    <tr>
                      <td>Missing Risks</td>
                      <td>{runA.avg_missing_risks.toFixed(2)} / 5</td>
                      <td>{runB.avg_missing_risks.toFixed(2)} / 5</td>
                      <td className={deltaClass(runB.avg_missing_risks - runA.avg_missing_risks)}>
                        {formatDelta(runB.avg_missing_risks - runA.avg_missing_risks)}
                      </td>
                    </tr>
                    <tr>
                      <td>Realistic Cost</td>
                      <td>{runA.avg_realistic_cost.toFixed(2)} / 5</td>
                      <td>{runB.avg_realistic_cost.toFixed(2)} / 5</td>
                      <td className={deltaClass(runB.avg_realistic_cost - runA.avg_realistic_cost)}>
                        {formatDelta(runB.avg_realistic_cost - runA.avg_realistic_cost)}
                      </td>
                    </tr>
                    <tr>
                      <td>Usefulness of First Build</td>
                      <td>{runA.avg_usefulness_of_first_build.toFixed(2)} / 5</td>
                      <td>{runB.avg_usefulness_of_first_build.toFixed(2)} / 5</td>
                      <td className={deltaClass(runB.avg_usefulness_of_first_build - runA.avg_usefulness_of_first_build)}>
                        {formatDelta(runB.avg_usefulness_of_first_build - runA.avg_usefulness_of_first_build)}
                      </td>
                    </tr>
                    <tr>
                      <td>Total Run Cost (USD)</td>
                      <td>${runA.total_cost_usd.toFixed(5)}</td>
                      <td>${runB.total_cost_usd.toFixed(5)}</td>
                      <td className={deltaClass(runB.total_cost_usd - runA.total_cost_usd, true)}>
                        {formatDelta(runB.total_cost_usd - runA.total_cost_usd)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
