# Job Card: Support Message Triage

## Final task definition

Classify one customer support message and return one safe, schema-valid JSON
result for `POST /triage`. Use the versioned prompt `prompts/triage-v1.md`
(`triage-v1`) through an OpenAI-compatible provider. Keep the existing
authentication, login, logout, and profile routes unchanged.

## Endpoint

`POST /triage` (no token needed)

## Input

```json
{
  "text": "string"
}
```

- `text` is a support message written by a user.
- `text` is required and must be a non-empty string of at most 2000 characters.
- Invalid `text` returns HTTP `400`. Unknown fields or malformed JSON return `422`.

## Required JSON response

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

## Allowed categories

- `billing`: payments, invoices, subscriptions, refunds, charges.
- `bug`: broken behaviour, errors, crashes, failures.
- `feature`: requests for new or changed functionality.
- `other`: general enquiries, greetings, unclear, mixed, or unrelated messages.

There are no other categories.

## Allowed urgency levels

- `low`: no failure, no deadline, or minor request.
- `normal`: a problem or request with no urgent deadline.
- `high`: blocked work, a crash, a failed payment, a duplicate charge, or a near deadline.

There are no other urgency values.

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

## Must never

- Never invent a category or an urgency value. Use only the allowed values.
- Never expose raw model output to the caller.
- Never expose secrets, API keys, request headers, or settings in responses,
  logs, quarantine records, scripts, or Git.
- Never bypass schema validation. Validate the parsed JSON against
  `TriageResponse` before any result leaves the service.
- Never return a result with extra or missing JSON keys.
- Never make more than one repair retry for invalid model output.
- Never retry permanent provider errors such as HTTP `400`, `401`, or `403`.
- Never make provider calls when `LLM_STUB=true` or `LLM_ENABLED=false`.
- Never change the existing authentication, login, logout, or profile behaviour.
- Never commit `.env` or a real key. Read keys from environment variables only.

## Output checks

1. Parse JSON from the model reply (plain JSON, code fences, or harmless text).
2. Check exact keys `category`, `urgency`, `confidence`, `reason`.
3. Check the `TriageResponse` schema.
4. On invalid output, make exactly one repair request with the validation error.
5. On a failed repair, return the safe HTTP `422` error and write the failure to
   `logs/quarantine.jsonl`. Never return the raw output.

## Resilience policy

- **Timeout:** explicit provider timeout, default `30` seconds, configurable with
  `LLM_TIMEOUT_SECONDS`, never above `60`.
- **Transport retries:** retry only request timeout, HTTP `429`, and HTTP `5xx`.
  Do not retry `400`, `401`, `403`, or other permanent client errors. Use
  exponential backoff with equal jitter. Respect `Retry-After` and cap it with
  `LLM_RETRY_MAX_DELAY_SECONDS`. Default max `2` retries (3 attempts). The
  OpenAI SDK retry layer is off (`max_retries=0`), so there is no second layer.
- **Repair retry:** Stage 3 still makes exactly one repair call for invalid
  model output. Transport retries do not repeat invalid output. If a repair call
  fails after its transport retries, the safe HTTP `422` and quarantine
  behaviour is preserved.
- **Usage logging:** one structured JSON `INFO` record per logical provider
  request (initial or repair) with `event`, `prompt_version`, `model`,
  `input_tokens`, `output_tokens`, `duration_ms`, `is_repair`, and `outcome`.
  Tokens come only from provider-reported usage; missing usage is `null`. No
  API keys or raw model output are logged.
- **Kill switch:** when `LLM_ENABLED=false`, no provider call is made and the
  endpoint returns the safe unsure result. Repair calls are blocked too. Stub
  mode still returns the stub result.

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

## Evaluation (Stage 5)

- Dataset: `evals/cases.json` (dataset `triage-eval-v1`, prompt version
  `triage-v1`). 12 hand-labelled cases cover billing, bugs, feature requests,
  general enquiries, ambiguous messages, and unclear messages.
- Script: `evals/run_eval.py`. It runs every case through the existing
  `LLMTriageService` (no separate classifier and no bypassed validation or
  repair), compares actual and expected category, reports correct and incorrect
  cases with expected and actual results, and prints the total and accuracy.
  Provider and repair errors are handled per case. It prints no keys and no raw
  model output.
- Run the live evaluation from the project root with provider settings on:

```bash
.venv/bin/python -m evals.run_eval
```

The script refuses to run when `LLM_STUB=true` or `LLM_ENABLED=false`.
Automated tests in `tests/test_eval.py` use fake clients and need no API key.

## Evaluation result

- Evaluation date (UTC): `2027-01-02`
- Status: **not run** in this workspace. No `.env`, Supabase settings, or
  OpenRouter provider settings are present, so the live evaluation cannot run.
- No results or costs are fabricated. Set the real values in `.env` and run the
  command above. See README.md for the cost formula and free-router caveats.

## Tests

Run the full suite from the project root:

```bash
pytest
```

No real API key or Supabase credentials are needed. LLM and evaluation tests
use a fake client, recorded sleep calls, and mocked provider errors.

## Stage status

- Stage 0: job card, settings, LLM service structure, `.env.example`.
- Stage 1: `POST /triage`, input and output validation, stub mode, tests.
- Stage 2: versioned prompt `prompts/triage-v1.md` (`triage-v1`), system and user messages kept separate, low temperature `0.0`, prompt tests.
- Stage 3: JSON parsing (plain JSON, code fences, surrounding text), strict `TriageResponse` validation, exactly one repair retry, safe HTTP 422 on failure, quarantine log at `logs/quarantine.jsonl`, tests.
- Stage 4: explicit 30 second provider timeout (max 60), bounded transport retries with exponential backoff and jitter plus `Retry-After`, structured usage logging, `LLM_ENABLED` kill switch, tests.
- Stage 5 (current): evaluation dataset `evals/cases.json`, live evaluation script `evals/run_eval.py`, evaluation tests `tests/test_eval.py`, README evaluation, results, cost method, and project readiness notes, final job card.
