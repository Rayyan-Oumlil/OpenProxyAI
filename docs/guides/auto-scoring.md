# Automatic scoring

Have an evaluator grade a sample of live requests. Needs the Conversation Intelligence module, an admin account, and payload capture turned on in the policy. There is an API and no console screen yet.

1. Make an evaluator (`POST /api/v1/evaluators`), of type `llm_judge` or `regex`. `exact` needs an expected answer, which live traffic does not have.
2. `POST /api/v1/scoring-policies`

```json
{"evaluator_id": "…", "sample_rate": 0.1, "model": "openai/gpt-4o-mini"}
```

`model` is optional. Only requests made after the policy is created are graded, within a few minutes. Scores appear on the request with source `judge`.

- A judge call is a normal gateway call: it counts toward the budget and shows in the logs. With the budget used up, grading waits.
- A request the judge could not grade is counted in `failed` and not retried.
- `PATCH /api/v1/scoring-policies/{id}` with `{"enabled": false}` pauses it; turning it on again grades what was captured meanwhile, if it has not expired.

## Review queue

`GET /api/v1/review-queue` lists captured conversations that a judge graded at 4 out of 5 or better, or that a person or application scored (above zero is useful, zero or below is marked down). `POST /api/v1/review-queue/decide` with `{"request_ids": ["…"], "approve": true}` decides them. `GET /api/v1/knowledge` lists what was approved and by whom, and `DELETE /api/v1/knowledge/{id}` removes one; it needs the Knowledge Foundry module.

An approved question and answer are kept after the captured request expires.
