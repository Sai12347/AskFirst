Write a one-page client summary strictly under 250 words in plain English.
Use zero technical jargon (avoid words like LLM, RAG, API, tokens, embeddings, vector DB, JSON, schema, or prompt).
Organize the summary into exactly three clear sections:
1. What will work
2. What won't
3. What it will cost

Be honest, direct, and easy for a non-technical business owner to read in 60 seconds.
Use only facts from the corrected scoping report; if costs are not yet known, say so plainly.

Return ONLY valid JSON with this exact shape:
```json
{
  "headline": "Short plain-English title (under 10 words)",
  "what_will_work": "2-3 plain-English sentences on what will work well first.",
  "what_wont": "2-3 plain-English sentences on what won't work yet or should wait.",
  "what_it_will_cost": "1-2 plain-English sentences on expected cost or what is needed to estimate it."
}
```
