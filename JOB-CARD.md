# Job Card: Support Message Triage

## Endpoint

`POST /triage`

## Input

```json
{
  "text": "string"
}
```

- `text` is a support message written by a user.
- `text` is required and must not be empty or blank.

## Output

```json
{
  "category": "billing | bug | feature | other",
  "urgency": "low | normal | high",
  "confidence": 0.0,
  "reason": "One short sentence."
}
```

- `category` is one of: `billing`, `bug`, `feature`, `other`.
- `urgency` is one of: `low`, `normal`, `high`.
- `confidence` is a number from `0` to `1`.
- `reason` is one short sentence.

## Rules

- Use only the four allowed categories. Never invent a new category.
- Use only the three allowed urgency values.
- `confidence` must stay between `0` and `1`.
- `reason` must be one short sentence.
- Keep the existing authentication, login, logout, and profile routes unchanged.
- No API keys in source code or in Git. Read keys from environment variables only.
- When the LLM is disabled or in stub mode, return the safe "unsure" result below.

## Unsure behaviour

When the classifier is not sure about the message, return:

```json
{
  "category": "other",
  "urgency": "normal",
  "confidence": 0.2,
  "reason": "The message does not clearly match a known category."
}
```

Use `other` with low confidence for unclear, mixed, greeting-only, or unrelated
messages. Do not guess a category.

## Environment variables

| Name | Purpose |
|---|---|
| `LLM_BASE_URL` | Base URL of the OpenAI-compatible LLM API |
| `LLM_API_KEY` | API key for the LLM provider (secret) |
| `LLM_MODEL` | Model name to call |
| `LLM_STUB` | `true` to use a local stub with no network calls |
| `LLM_ENABLED` | Kill switch. `false` blocks all provider calls and returns the safe unsure result |
| `LLM_TIMEOUT_SECONDS` | Provider timeout in seconds. Default `30`, must not exceed `60` |
| `LLM_MAX_RETRIES` | Transport retries for timeout, HTTP `429`, and HTTP `5xx`. Default `2`, max `5` |
| `LLM_RETRY_BASE_DELAY_SECONDS` | Base delay for exponential backoff. Default `0.5` |
| `LLM_RETRY_MAX_DELAY_SECONDS` | Max retry delay and `Retry-After` cap. Default `8` |

## Stage 4 resilience policy

- **Timeout:** explicit provider timeout, default `30` seconds, configurable with `LLM_TIMEOUT_SECONDS`, never above `60`.
- **Transport retries:** retry only request timeout, HTTP `429`, and HTTP `5xx`. Do not retry `400`, `401`, `403`, or other permanent client errors. Use exponential backoff with equal jitter. Respect `Retry-After` and cap it with `LLM_RETRY_MAX_DELAY_SECONDS`. Default max `2` retries (3 attempts). The OpenAI SDK retry layer is off (`max_retries=0`), so there is no second retry layer.
- **Repair retry:** Stage 3 still makes exactly one repair call for invalid model output. Transport retries do not repeat invalid output. If a repair call fails after its transport retries, the existing safe HTTP `422` and quarantine behaviour is preserved.
- **Usage logging:** one structured JSON `INFO` record per logical provider request (initial or repair) with `event`, `prompt_version`, `model`, `input_tokens`, `output_tokens`, `duration_ms`, `is_repair`, and `outcome`. Tokens come only from provider-reported usage; missing usage is `null`. No API keys or raw model output are logged.
- **Kill switch:** when `LLM_ENABLED=false`, no provider call is made and the endpoint returns the safe unsure result. Repair calls are blocked too. Stub mode still returns the stub result.

## Tests

Run the full suite from the project root:

```bash
pytest
```

No real API key or Supabase credentials are needed. Stage 4 tests use a fake client, recorded sleep calls, and mocked provider errors.

## Stage status

- Stage 0: job card, settings, LLM service structure, `.env.example`.
- Stage 1: `POST /triage`, input and output validation, stub mode, tests.
- Stage 2: versioned prompt `prompts/triage-v1.md` (`triage-v1`), system and user messages kept separate, low temperature `0.0`, prompt tests.
- Stage 3: JSON parsing (plain JSON, code fences, surrounding text), strict `TriageResponse` validation, exactly one repair retry, safe HTTP 422 on failure, quarantine log at `logs/quarantine.jsonl`, tests.
- Stage 4 (current): explicit 30 second provider timeout (max 60), bounded transport retries with exponential backoff and jitter plus `Retry-After`, structured usage logging, `LLM_ENABLED` kill switch, tests.
- Later stages: evaluation. Not built yet.
