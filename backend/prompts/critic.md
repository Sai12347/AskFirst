You are a skeptical reviewer. Given this scoping report,
list the 3 weakest assumptions, any place where AI is
unnecessary, and one cheaper non-AI alternative.
Then output a corrected report in the same JSON schema.

Return ONLY valid JSON with this exact shape:
```json
{
  "weakest_assumptions": [
    "Weakest assumption 1",
    "Weakest assumption 2",
    "Weakest assumption 3"
  ],
  "unnecessary_ai": [
    "Specific part where AI is unnecessary"
  ],
  "cheaper_non_ai_alternative": "Concrete cheaper non-AI alternative",
  "corrected_report": {
    "problem_statement": "...",
    "affected_users": "...",
    "current_process": "...",
    "success_metric": "...",
    "data_available": ["..."],
    "data_missing": ["..."],
    "risks": ["..."],
    "ai_needed": {
      "decision": "yes | no | partly",
      "reason": "..."
    },
    "feasibility_score": {
      "score": 7,
      "reason": "..."
    },
    "recommended_first_build": "...",
    "estimated_monthly_cost_inr": "unknown",
    "eval_plan": ["..."],
    "open_questions": ["..."]
  }
}
```
