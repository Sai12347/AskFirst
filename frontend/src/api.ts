import type { CostEstimateResponse, EvalRunRecord, LanguageCode, PublicBriefResponse, SessionState } from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export function getHealth() {
  return request<{ ok: boolean; provider: string; model: string }>("/api/health");
}

export function listSessions() {
  return request<SessionState[]>("/api/sessions");
}

export function getSession(sessionId: string) {
  return request<SessionState>(`/api/sessions/${sessionId}`);
}

export function deleteSession(sessionId: string) {
  return request<{ ok: boolean; deleted_id: string }>(`/api/sessions/${sessionId}`, {
    method: "DELETE",
  });
}

export function createSession(initialAsk: string, language: LanguageCode = "en") {
  return request<SessionState>("/api/sessions", {
    method: "POST",
    body: JSON.stringify({ initial_ask: initialAsk, language }),
  });
}

export function submitAnswer(sessionId: string, answer: string) {
  return request<SessionState>(`/api/sessions/${sessionId}/answer`, {
    method: "POST",
    body: JSON.stringify({ answer }),
  });
}

export function generateReportNow(sessionId: string) {
  return request<SessionState>(`/api/sessions/${sessionId}/generate`, {
    method: "POST",
  });
}

export async function uploadSessionData(sessionId: string, file: File): Promise<SessionState> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/sessions/${sessionId}/data`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Upload failed (${res.status})`);
  }
  return res.json() as Promise<SessionState>;
}

export function estimateSessionCost(
  sessionId: string,
  payload: {
    daily_volume: number;
    avg_input_tokens: number;
    avg_output_tokens: number;
    cheap_model?: string;
    strong_model?: string;
  }
) {
  return request<CostEstimateResponse>(`/api/sessions/${sessionId}/estimate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getPublicBrief(token: string) {
  return request<PublicBriefResponse>(`/api/share/${encodeURIComponent(token)}`);
}

export function submitFeedback(sessionId: string, rating: "up" | "down", comment: string) {
  return request<SessionState>(`/api/sessions/${sessionId}/feedback`, {
    method: "POST",
    body: JSON.stringify({ rating, comment }),
  });
}

export function listEvalRuns() {
  return request<EvalRunRecord[]>("/api/evals");
}

export function triggerEvalRun(promptVersion?: string) {
  const qs = promptVersion?.trim()
    ? `?prompt_version=${encodeURIComponent(promptVersion.trim())}&mock=true`
    : "?mock=true";
  return request<EvalRunRecord>(`/api/evals/run${qs}`, {
    method: "POST",
  });
}
