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
| `LLM_ENABLED` | `true` to enable LLM calls |

## Stage status

- Stage 0: job card, settings, LLM service structure, `.env.example`.
- Stage 1: `POST /triage`, input and output validation, stub mode, tests.
- Stage 2: versioned prompt `prompts/triage-v1.md` (`triage-v1`), system and user messages kept separate, low temperature `0.0`, prompt tests.
- Stage 3 (current): JSON parsing (plain JSON, code fences, surrounding text), strict `TriageResponse` validation, exactly one repair retry, safe HTTP 422 on failure, quarantine log at `logs/quarantine.jsonl`, tests.
- Later stages: timeout tuning, retry/backoff, cost logging, kill switch, evaluation. Not built yet.
