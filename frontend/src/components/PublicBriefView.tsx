import { useEffect, useState } from "react";
import { getPublicBrief } from "../api";
import type { PublicBriefResponse } from "../types";

interface Props {
  token: string;
}

export function PublicBriefView({ token }: Props) {
  const [data, setData] = useState<PublicBriefResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getPublicBrief(token)
      .then(setData)
      .catch(() => setError("This shared brief was not found or is no longer available."));
  }, [token]);

  if (error) {
    return (
      <div className="public-shell">
        <div className="public-card">
          <span className="eyebrow">ASKFIRST · CLIENT BRIEF</span>
          <h2>Brief Not Found</h2>
          <p className="muted">{error}</p>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="public-shell">
        <div className="public-card">
          <span className="eyebrow">ASKFIRST · CLIENT BRIEF</span>
          <p className="muted">Loading summary...</p>
        </div>
      </div>
    );
  }

  const { client_brief: brief } = data;

  return (
    <div className="public-shell">
      <article className="public-card">
        <div className="public-head">
          <div>
            <span className="eyebrow">ASKFIRST · ONE-PAGE CLIENT BRIEF</span>
            <h1>{brief.headline}</h1>
          </div>
          <span className="pill">{brief.word_count} words · Read-Only</span>
        </div>

        <div className="brief-section">
          <h2>What will work</h2>
          <p>{brief.what_will_work}</p>
        </div>

        <div className="brief-section">
          <h2>What won't</h2>
          <p>{brief.what_wont}</p>
        </div>

        <div className="brief-section">
          <h2>What it will cost</h2>
          <p>{brief.what_it_will_cost}</p>
        </div>

        <footer className="public-foot">
          <span>Prepared with AskFirst · Plain-English Summary</span>
          <button className="btn secondary compact-btn" onClick={() => window.print()}>
            Print / Save PDF
          </button>
        </footer>
      </article>
    </div>
  );
}
