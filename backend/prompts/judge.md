Compare the generated report to the gold answer written by the
real client. Score 1-5 on: problem accuracy, missing risks,
realistic cost, usefulness of the first build. Return JSON with
scores and one sentence of justification per score.

Return ONLY valid JSON with this exact shape:
```json
{
  "problem_accuracy": {
    "score": 4,
    "justification": "One sentence justifying the problem accuracy score."
  },
  "missing_risks": {
    "score": 4,
    "justification": "One sentence justifying the missing risks score."
  },
  "realistic_cost": {
    "score": 4,
    "justification": "One sentence justifying the realistic cost score."
  },
  "usefulness_of_first_build": {
    "score": 5,
    "justification": "One sentence justifying the first build usefulness score."
  },
  "overall_score": 4.25
}
```
