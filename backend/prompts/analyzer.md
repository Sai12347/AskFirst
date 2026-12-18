From this interview, output JSON matching this schema:
problem_statement, affected_users, current_process,
success_metric, data_available, data_missing, risks[],
ai_needed (yes/no/partly + reason), feasibility_score (1-10 + reason),
recommended_first_build, estimated_monthly_cost_inr,
eval_plan[], open_questions[].
Use only facts from the interview. If something is unknown,
write "unknown". Do not invent numbers.

Return ONLY valid JSON with this exact shape:
```json
{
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
```
