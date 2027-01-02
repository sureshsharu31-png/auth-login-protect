# Auth Login & Protect API

A FastAPI authentication service backed by **Supabase Auth**. It provides signup, login, logout, a public info route, and JWT-protected profile and dashboard routes. Access tokens are verified by Supabase, and Swagger UI has an **Authorize** button for Bearer tokens.

> **Verification note:** The default test suite uses a fake auth service and a fake Supabase SDK client. It does not call Supabase. Real Supabase behavior must be checked with the opt-in live test after you add your own project credentials.

## Stage map

This repository follows the seven stages of the FlyRank BE-03 “Auth – Login & Protect” assignment. Each stage has its own Git commit.

| Stage | Assignment stage | What was added |
|---|---|---|
| 0 | Setup server and Supabase client | FastAPI app, settings, Supabase client wrapper, health route, `.env.example`, `.gitignore` |
| 1 | Signup and login routes working | `POST /auth/signup`, `POST /auth/login`, validation, error handling, Supabase adapter |
| 2 | Public route and unverified protected route | `GET /public/info`, initial `/protected/*` routes |
| 3 | Profile route token verification | Bearer token extraction, `supabase.auth.get_user(token)` verification, verified profile route |
| 4 | Auth middleware and logout endpoint | Reusable `get_current_user` dependency, protected dashboard, `POST /auth/logout` |
| 5 | Swagger UI documentation with bearer auth | `BearerAuth` scheme, Authorize flow, documented status codes, OpenAPI tests |
| 6 | Publish to GitHub and write README | Full test suite, Docker files, README, security checks, GitHub instructions |

## Features

- `POST /auth/signup` creates a Supabase Auth user with email and password.
- `POST /auth/login` returns a Supabase access token, refresh token, expiry, and user.
- `POST /auth/logout` verifies the Bearer token and revokes the session. It returns `204 No Content`.
- `POST /triage` classifies a support message into `category`, `urgency`, `confidence`, and a short `reason`. It needs no token.
- `GET /public/info` is open to everyone.
- `GET /protected/profile` returns the verified Supabase user.
- `GET /protected/dashboard` returns a personalized dashboard message.
- JWTs are verified server-side with `supabase.auth.get_user(token)`. The API does not decode claims locally.
- Reusable FastAPI dependencies handle token extraction, verification, and the current user.
- Swagger UI at `/docs` has a **BearerAuth** Authorize button and lock icons on protected routes.
- All errors use one JSON shape: `{"error": "..."}`. Validation errors also include `details`.
- No service-role key is used. Only the Supabase anon / publishable key is required.
- `.env` is ignored by Git, Docker, and the build context.

## Tech stack

- Python 3.10+
- FastAPI
- Supabase Auth Python SDK (`supabase`)
- OpenAI-compatible Python SDK (`openai`) for the LLM integration
- JWT Bearer authentication through FastAPI `HTTPBearer`
- Swagger UI / OpenAPI
- Pytest and HTTPX
- Docker and Docker Compose (optional)
- Git and GitHub

The pinned dependencies are the newest releases that still support Python 3.10.

## Project structure

```text
auth-login-protect/
├── app/
│   ├── __init__.py
│   ├── config.py              # Environment settings
│   ├── dependencies.py        # Bearer scheme, current session, current user, auth service
│   ├── error_handlers.py      # Uniform JSON errors
│   ├── exceptions.py          # HTTP-aware application errors
│   ├── main.py                # App factory, Swagger setup, routers
│   ├── schemas.py             # Pydantic request and response models
│   ├── routers/
│   │   ├── auth.py            # signup, login, logout
│   │   ├── protected.py       # profile, dashboard
│   │   ├── public.py          # public info
│   │   └── triage.py          # POST /triage support-message classifier
│   └── services/
│       ├── hello.py           # Manual LLM check: asks the model to reply "ready"
│       ├── llm.py             # LLM triage service (prompt, parsing, repair, quarantine)
│       └── supabase_auth.py   # All Supabase SDK calls and error mapping
├── prompts/
│   └── triage-v1.md           # Versioned system prompt for triage (version triage-v1)
├── evals/
│   ├── __init__.py
│   ├── cases.json             # Hand-labelled evaluation dataset (12 cases)
│   └── run_eval.py            # Live evaluation script (uses the real triage service)
├── tests/
│   ├── conftest.py            # Fake auth service and test fixtures
│   ├── test_docs.py           # Swagger UI and OpenAPI checks
│   ├── test_eval.py           # Stage 5 dataset and evaluation script checks
│   ├── test_live_supabase.py  # Opt-in real Supabase test (skipped by default)
│   ├── test_login.py
│   ├── test_logout.py
│   ├── test_prompt.py         # Prompt version and message layout checks
│   ├── test_protected.py
│   ├── test_repair.py         # Stage 3 parsing, repair retry and quarantine checks
│   ├── test_resilience.py     # Stage 4 timeout, retries, usage logs and kill switch checks
│   ├── test_public_and_system.py
│   ├── test_signup.py
│   ├── test_supabase_service.py
│   └── test_triage.py         # POST /triage checks (validation and stub mode)
├── .dockerignore
├── .env.example
├── .gitignore
├── JOB-CARD.md
├── compose.yaml
├── Dockerfile
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

## Prerequisites

- Python 3.10 or newer
- A Supabase project (the free tier is sufficient)
- Git
- Docker Desktop or Docker Engine with Compose (only if you want to use Docker)

## 1. Supabase setup (manual)

These steps need your Supabase account. They cannot be done from this repository.

1. Sign in at [supabase.com](https://supabase.com) and create a project.
2. Open **Project Settings → API**.
3. Copy the **Project URL**.
4. Copy the **anon / publishable key**. Do not copy the `service_role` or secret key.
5. Open **Authentication → Providers → Email** and make sure Email is enabled.
6. Open **Authentication → URL Configuration** and set the Site URL to your app URL, or `http://localhost:8000` for local testing.
7. Decide how email confirmation should work:
   - **Confirmation disabled:** signup immediately returns a session with an access token. This is the easiest setup for the full curl and Swagger flow.
   - **Confirmation enabled:** signup returns `"session": null` and a message. Login returns `403` until the user confirms the email.
8. Optional: check **Authentication → Providers → Email** for password rules. Supabase may enforce its own password policy or leaked-password protection in addition to this API's validation.

No SQL tables or migrations are needed. Supabase Auth stores the users.

## 2. Local setup

Run these commands from the `auth-login-protect` folder.

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Open `.env` and fill in your real values:

```env
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_KEY=your-supabase-anon-or-publishable-key
LOGOUT_SCOPE=global
```

`requirements-dev.txt` includes the app dependencies plus pytest and HTTPX. Use `pip install -r requirements.txt` for runtime only.

## 3. Run the API

```bash
uvicorn app.main:app --reload --port 8000
```

Open these URLs:

- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>
- OpenAPI JSON: <http://127.0.0.1:8000/openapi.json>
- Health check: <http://127.0.0.1:8000/health>
- Public info: <http://127.0.0.1:8000/public/info>

The app validates its settings at startup. If `SUPABASE_URL` or `SUPABASE_KEY` is missing or invalid, startup fails instead of serving broken auth routes.

## Environment variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SUPABASE_URL` | Yes | — | Supabase project URL, for example `https://abc123.supabase.co` |
| `SUPABASE_KEY` | Yes | — | Supabase anon / publishable key. `SUPABASE_ANON_KEY` and `SUPABASE_PUBLISHABLE_KEY` are also accepted as aliases |
| `LOGOUT_SCOPE` | No | `global` | Supabase logout scope: `global`, `local`, or `others` |
| `RUN_LIVE_SUPABASE_TESTS` | No | unset | Set to `1` only when running the opt-in live test |
| `LLM_BASE_URL` | No | empty | Base URL of an OpenAI-compatible LLM API |
| `LLM_API_KEY` | No | empty | API key for the LLM provider (stored as a secret) |
| `LLM_MODEL` | No | empty | Model name to call |
| `LLM_STUB` | No | `true` | `true` uses a local stub with no network calls |
| `LLM_ENABLED` | No | `false` | Kill switch. `false` blocks all provider calls and returns the safe unsure result |
| `LLM_TIMEOUT_SECONDS` | No | `30` | Provider request timeout in seconds. Must be greater than 0 and at most `60` |
| `LLM_MAX_RETRIES` | No | `2` | Transport retries for timeout, HTTP 429, and HTTP 5xx. From `0` to `5` |
| `LLM_RETRY_BASE_DELAY_SECONDS` | No | `0.5` | Base delay for exponential backoff |
| `LLM_RETRY_MAX_DELAY_SECONDS` | No | `8` | Maximum delay between retries and cap for `Retry-After` |

`SUPABASE_KEY` is stored as a secret value and is never logged or returned. Use only an anon or publishable key. Never use a `service_role` or secret key in this project.

## Switch LLM providers

The LLM integration is OpenAI-compatible. To switch providers, change only these three variables in `.env`:

| Variable | What to set | Example |
|---|---|---|
| `LLM_BASE_URL` | The provider's OpenAI-compatible base URL | `https://api.openai.com/v1` |
| `LLM_API_KEY` | The API key from that provider | your key, never committed |
| `LLM_MODEL` | A model name that the provider offers | a model ID from the provider's docs |

No code change is needed. Any provider that speaks the OpenAI chat completions API works, for example OpenAI, Groq, OpenRouter, Together, or a local server such as Ollama or LM Studio.

Steps:

1. Copy the provider's base URL into `LLM_BASE_URL`.
2. Copy the provider's API key into `LLM_API_KEY` in `.env`. Do not put it in code or Git.
3. Set `LLM_MODEL` to a model name the provider supports.
4. Keep `LLM_STUB=true` and `LLM_ENABLED=false` until you want real LLM calls.

Check the connection with the hello script:

```bash
# macOS / Linux
.venv/bin/python -m app.services.hello
```

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m app.services.hello
```

The script asks the model to reply with `ready` and prints the reply. It fails with a clear message when configuration is missing or the provider cannot be reached. It prints no API keys.

## Prompt version

The triage system prompt is `triage-v1` and lives in `prompts/triage-v1.md`. The prompt defines the role, the allowed categories and urgency values, the confidence range, the one-sentence reason rule, the exact JSON output structure, the unsure rule (`other` with low confidence), the ban on invented categories, and the rule to treat customer text as untrusted input.

The LLM service reads this file and sends it as the **system** message. It sends the customer text as a separate **user** message. It never puts customer text into the system prompt. The request uses temperature `0.0`.

To change the prompt, create a new version file, for example `prompts/triage-v2.md`, and update `PROMPT_VERSION` in `app/services/llm.py`. Keep old prompt files so you can compare versions.

Stub mode (`LLM_STUB=true`) still returns a hard-coded result and makes no LLM call. When `LLM_STUB=false` and `LLM_ENABLED=false`, the service returns the safe unsure result and makes no network call.

## LLM parsing, validation, repair and quarantine

When a real LLM call is enabled, the service handles the model reply like this:

1. **Parse JSON.** It accepts plain JSON, JSON inside Markdown code fences (```` ```json ```` or ```` ``` ````), and JSON with harmless text before or after it.
2. **Validate the result.** The parsed data must be a JSON object with exactly four keys: `category`, `urgency`, `confidence`, and `reason`. It is checked against the `TriageResponse` schema:
   - `category` must be `billing`, `bug`, `feature`, or `other`.
   - `urgency` must be `low`, `normal`, or `high`.
   - `confidence` must be a number from `0` to `1` (not a string or boolean).
   - `reason` must be a non-blank string of 1 to 300 characters.
   - Missing fields, extra fields, and invalid types are rejected.
3. **One repair retry.** If parsing or validation fails, the service makes exactly one more LLM request. The repair request keeps the same `triage-v1` system prompt and prompt version. It sends the original customer text and a repair instruction that includes the validation error and the original invalid response, quoted as untrusted data inside `<invalid_response>` tags. The service never retries more than once.
4. **Fail safely.** If the repair attempt also fails, the endpoint returns HTTP `422` with the safe message `The LLM did not return a valid triage result after one repair attempt. Try again later.` The API never returns the raw model output to the caller.
5. **Quarantine.** The service appends one JSON object per line to `logs/quarantine.jsonl`. It creates the `logs` directory if needed. Each record has `timestamp`, `input`, `raw_output`, `validation_error`, `initial_raw_output`, `initial_validation_error`, and `prompt_version`. The record never includes API keys, secrets, or request headers. If the log write fails, the endpoint still returns the same safe `422` message.

Provider connection errors are handled as before. If the first provider call fails with a provider error, the service returns the safe unsure result. A failed repair call is quarantined and returns `422`. Timeout, retry, usage logging, and the kill switch are described in the next section.

The `logs/` folder is ignored by Git and Docker and is not included in ZIP exports.

## LLM timeout, retries, usage logging and kill switch

### Timeout

- Every provider request uses an explicit timeout. The default is `30` seconds (`LLM_TIMEOUT_SECONDS`).
- The timeout must be greater than `0` and at most `60` seconds. A value above `60` fails settings validation, and the service also caps the value at `60` before it creates the client.
- The same timeout applies to initial calls and repair calls.

### Provider retry policy

Transport retries sit below the Stage 3 repair retry. They are separate things:

- **Transport retries** repeat one provider request when the provider fails with a transient error.
- **Stage 3 repair retry** sends one more request when the provider replies with invalid JSON or an invalid schema. It does not repeat transport errors.

The transport retry policy is:

- Retry only these transient failures: request timeout, HTTP `429`, and HTTP `5xx`.
- Do not retry HTTP `400`, `401`, `403`, or other permanent client errors.
- Use exponential backoff with equal jitter. With `LLM_RETRY_BASE_DELAY_SECONDS=0.5`, the backoff for attempts 0 and 1 is `0.5` and `1.0` seconds. The delay is half of the backoff plus a random value up to the other half.
- Respect the provider `Retry-After` header when it is present. The delay is capped by `LLM_RETRY_MAX_DELAY_SECONDS`.
- The default is at most `2` transport retries, so at most `3` attempts per logical request (`LLM_MAX_RETRIES`, from `0` to `5`). Delays are capped at `8` seconds by default.
- The OpenAI SDK retry layer is turned off (`max_retries=0`). Only this bounded policy retries, so there are no duplicate retry layers.

If a first provider call still fails after its transport retries, the service keeps the existing safe unsure result. If a repair call still fails after its transport retries, the service quarantines the failure and returns the safe HTTP `422` error.

### Structured usage logging

Each logical provider request (initial or repair) writes one structured JSON log record at `INFO` level on the `app.services.llm` logger. Fields:

| Field | Meaning |
|---|---|
| `event` | Always `llm_call` |
| `prompt_version` | Prompt version, for example `triage-v1` |
| `model` | Configured model name |
| `input_tokens` | Provider-reported prompt token count, or `null` if the provider did not report it |
| `output_tokens` | Provider-reported completion token count, or `null` if the provider did not report it |
| `duration_ms` | Request duration in milliseconds |
| `is_repair` | `true` for a Stage 3 repair call, `false` for an initial call |
| `outcome` | `success` or `error` |

Token counts come only from provider-reported usage. The service never invents token counts or prices. The log records never include API keys, request headers, or raw model responses. Stage 3 quarantine behaviour is unchanged.

### Kill switch

- `LLM_ENABLED=false` is the kill switch. When it is false, the service makes no external provider call and returns the existing deterministic safe unsure result (`category: other`, low confidence).
- The kill switch also blocks repair calls. No repair request is sent when `LLM_ENABLED=false`.
- `LLM_STUB=true` still returns the hard-coded stub result with no network call.
- This project returns the safe fallback with HTTP `200`, not HTTP `503`, to stay consistent with the existing Stage 1 and Stage 2 behaviour and response schema.


## Evaluation

The evaluation checks the live classifier against hand-labelled cases. It uses the same `LLMTriageService`, `triage-v1` prompt, schema validation, repair retry, timeout, retry policy, and usage logging as `POST /triage`. There is no second classifier.

### Dataset

`evals/cases.json` holds 12 hand-labelled customer messages (dataset `triage-eval-v1`, prompt version `triage-v1`).

| Coverage | Case IDs |
|---|---|
| Billing | `billing-01`, `billing-02` |
| Technical bugs | `bug-01`, `bug-02` |
| Feature requests | `feature-01`, `feature-02` |
| General enquiries (`other`) | `other-01`, `other-02` |
| Ambiguous messages (`other`) | `ambiguous-01`, `ambiguous-02` |
| Unclear messages (`other`, low confidence) | `unclear-01`, `unclear-02` |

Each case has a unique `id`, the input `message`, `expected_category`, `expected_urgency`, and a short `explanation` for the label.

### Run the evaluation

This is a **live evaluation**. It calls the provider configured in `.env`, makes real network requests, and may add provider usage charges. It is not a mocked test. The automated tests use fake clients and no API key.

Before a live run, set these values in `.env`:

```env
LLM_STUB=false
LLM_ENABLED=true
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=your-llm-api-key
LLM_MODEL=your-model-name
```

Run from the project root:

```bash
# macOS / Linux
.venv/bin/python -m evals.run_eval
```

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m evals.run_eval
```

The script loads every case, sends it through `LLMTriageService.classify`, compares the actual category with the expected category, and prints the correct cases, the incorrect cases with expected and actual results, the total cases, and the category accuracy. A repair error or provider error is shown for that case and the run continues. The script exits with `1` when the dataset or settings are missing or invalid. It prints no API keys and no raw model output.

The script also refuses to run when `LLM_STUB=true` or `LLM_ENABLED=false`, because those settings do not make real provider calls.

### Actual evaluation results

| Item | Value |
|---|---|
| Evaluation date (UTC) | `2027-01-02` |
| Status | **Completed successfully** |
| Prompt version | `triage-v1` |
| Dataset | `triage-eval-v1`, 12 cases |
| Live model | `openrouter/free` |
| Correct predictions | 11 |
| Incorrect predictions | 1 |
| Category accuracy | **91.67% (11/12)** |

The live evaluation was run locally using the configured OpenRouter provider. Eleven cases were classified correctly and one ambiguous case (`ambiguous-01`) was classified as `billing` instead of the expected `other`. Accuracy measures category predictions only, not urgency predictions.

### Cost per call and estimate for 10,000 requests per day

Token counts come only from provider-reported usage. The Stage 4 structured log (`event: "llm_call"`) records `input_tokens` and `output_tokens` for each initial or repair call. The live evaluation completed successfully, but its console summary did not report aggregate token usage. Therefore, measured average token counts and one-call cost are not recorded here.

One call:

```text
one_call_cost_usd = (input_tokens x input_price_per_1M + output_tokens x output_price_per_1M) / 1,000,000
```

For 10,000 requests per day, with `calls_per_request` provider calls per request (`1` for a normal result, up to `2` when the repair retry is used):

```text
daily_cost_usd = 10,000 x calls_per_request x one_call_cost_usd
```

Add the provider's platform fee if it charges one. For example, the OpenRouter Standard pay-as-you-go plan lists a 5.5% platform fee. Check the current price on the provider's model page and in the provider's pricing page before you budget.

- **OpenRouter dynamic free router (`LLM_MODEL=openrouter/free`):** OpenRouter routes each request to a free model that fits it. OpenRouter says the router and requests served by free models are free. However, the selected model is dynamic and free model availability can change. Exact costs can vary by the selected model, and a fixed price cannot be guaranteed. If a request reaches a paid endpoint, that endpoint's price applies. Free-tier rate limits also apply; OpenRouter's pricing page lists 50 requests per day on the Free plan, so 10,000 requests per day needs higher limits or a paid plan. With free endpoints serving every request, the billable inference cost is `$0`, subject to those limits.
- **Priced model:** use the model's current price per million input tokens and per million output tokens from the provider. With the measured average tokens from the usage log, apply the formulas above. The result depends on the chosen model and on whether repair calls happen.

## Triage endpoint

`POST /triage` classifies a support message. It needs no token.

Request body:

```json
{
  "text": "I was charged twice for my subscription."
}
```

- `text` is required, must be a string, and must not be empty or blank spaces. Missing, non-string, empty, or blank text returns `400` and names the field `text`.
- `text` can have at most 2000 characters. Longer text returns `400` and names the field `text`.
- A missing JSON body returns `400` with a message about `text`.
- Unknown fields or malformed JSON are rejected with `422`.

Response body:

```json
{
  "category": "other",
  "urgency": "normal",
  "confidence": 0.2,
  "reason": "Stub mode is on, so the message was not sent to an LLM."
}
```

- `category` is `billing`, `bug`, `feature`, or `other`.
- `urgency` is `low`, `normal`, or `high`.
- `confidence` is a number from `0` to `1`.
- `reason` is one short sentence.
- An unclear message returns `category: other` with low confidence.
- When `LLM_STUB=true` (the default), the endpoint returns the hard-coded stub result above and makes no LLM call. When `LLM_STUB=false` and `LLM_ENABLED=true`, the endpoint sends the `triage-v1` system prompt and the customer text to the configured LLM provider.
- If the LLM reply is not valid, the service makes one repair request. If the repair also fails, the endpoint returns `422` with a safe error message and writes the failure to `logs/quarantine.jsonl`.
- When `LLM_ENABLED=false`, no provider call is made and the endpoint returns the safe unsure result. Provider calls use a 30 second timeout by default and retry only timeout, HTTP `429`, and HTTP `5xx` failures.

Valid and invalid curl examples (bash / macOS / Linux):

```bash
# Valid: classify a support message.
curl -i -X POST http://127.0.0.1:8000/triage \
  -H "Content-Type: application/json" \
  -d '{"text": "I was charged twice for my subscription."}'

# Invalid: missing text (400).
curl -i -X POST http://127.0.0.1:8000/triage \
  -H "Content-Type: application/json" \
  -d '{}'

# Invalid: empty text (400).
curl -i -X POST http://127.0.0.1:8000/triage \
  -H "Content-Type: application/json" \
  -d '{"text": ""}'

# Invalid: text is not a string (400).
curl -i -X POST http://127.0.0.1:8000/triage \
  -H "Content-Type: application/json" \
  -d '{"text": 123}'

# Invalid: text is too long (400). Build 2001 characters.
LONG_TEXT=$(python3 -c 'print("a" * 2001)')
curl -i -X POST http://127.0.0.1:8000/triage \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$LONG_TEXT\"}"
```

Windows PowerShell:

```powershell
# Valid.
curl.exe -i -X POST http://127.0.0.1:8000/triage `
  -H "Content-Type: application/json" `
  -d '{"text": "I was charged twice for my subscription."}'

# Invalid: missing text (400).
curl.exe -i -X POST http://127.0.0.1:8000/triage `
  -H "Content-Type: application/json" `
  -d '{}'

# Invalid: text is too long (400).
$long = "a" * 2001
curl.exe -i -X POST http://127.0.0.1:8000/triage `
  -H "Content-Type: application/json" `
  -d "{""text"": ""$long""}"
```

## API reference

| Method | Path | Auth | Success | Main errors |
|---|---|---|---|---|
| `GET` | `/` | None | `200` service links | — |
| `GET` | `/health` | None | `200 {"status": "ok"}` | — |
| `GET` | `/public/info` | None | `200` public message | — |
| `POST` | `/auth/signup` | None | `201` user and optional session | `400`, `409`, `422`, `429`, `503` |
| `POST` | `/auth/login` | None | `200` tokens and user | `401`, `403`, `422`, `429`, `503` |
| `POST` | `/auth/logout` | Bearer | `204` no body | `401`, `429`, `503` |
| `GET` | `/protected/profile` | Bearer | `200` user profile | `401`, `429`, `503` |
| `GET` | `/protected/dashboard` | Bearer | `200` dashboard message | `401`, `429`, `503` |
| `POST` | `/triage` | None | `200` triage result | `400`, `422` |

### Request bodies

**Signup**

```json
{
  "email": "user@example.com",
  "password": "CorrectHorse1",
  "metadata": {
    "display_name": "Ada"
  }
}
```

- `email` must be a valid email address.
- `password` must have 8 to 128 characters and must not be blank spaces.
- `metadata` is optional. It accepts up to 20 string keys. Each key is 1 to 50 characters and each value is at most 500 characters.
- Unknown fields are rejected with `422`.

**Login**

```json
{
  "email": "user@example.com",
  "password": "CorrectHorse1"
}
```

**Triage**

```json
{
  "text": "I was charged twice for my subscription."
}
```

- `text` must be a string with 1 to 2000 characters and must not be blank spaces. Invalid `text` returns `400` with a message that names `text`.

### Response examples

**Signup when Supabase returns a session**

```json
{
  "message": "Signup successful. Use the access token to call protected endpoints.",
  "user": {
    "id": "11111111-1111-1111-1111-111111111111",
    "email": "user@example.com",
    "email_confirmed_at": "2026-01-02T03:04:05Z",
    "created_at": "2026-01-02T03:04:05Z",
    "updated_at": null,
    "last_sign_in_at": null,
    "user_metadata": {"display_name": "Ada"}
  },
  "session": {
    "access_token": "eyJ...",
    "refresh_token": "v1...",
    "token_type": "bearer",
    "expires_in": 3600,
    "expires_at": 4102444800
  }
}
```

When Supabase requires email confirmation, `session` is `null` and the message tells the user to confirm the email.

**Login**

```json
{
  "access_token": "eyJ...",
  "refresh_token": "v1...",
  "token_type": "bearer",
  "expires_in": 3600,
  "expires_at": 4102444800,
  "user": {
    "id": "11111111-1111-1111-1111-111111111111",
    "email": "user@example.com",
    "email_confirmed_at": "2026-01-02T03:04:05Z",
    "created_at": "2026-01-02T03:04:05Z",
    "updated_at": null,
    "last_sign_in_at": "2026-01-03T03:04:05Z",
    "user_metadata": {"display_name": "Ada"}
  }
}
```

**Profile**

```json
{
  "id": "11111111-1111-1111-1111-111111111111",
  "email": "user@example.com",
  "email_confirmed_at": "2026-01-02T03:04:05Z",
  "created_at": "2026-01-02T03:04:05Z",
  "updated_at": null,
  "last_sign_in_at": "2026-01-03T03:04:05Z",
  "user_metadata": {"display_name": "Ada"}
}
```

**Dashboard**

```json
{
  "message": "Welcome to your personal dashboard, user@example.com!",
  "status": "authenticated"
}
```

## Swagger UI

1. Start the API and open <http://127.0.0.1:8000/docs>.
2. Call `POST /auth/signup`, then `POST /auth/login`.
3. Copy `access_token` from the login response.
4. Click **Authorize**.
5. Paste only the token into the **BearerAuth** field. Do not type `Bearer`; Swagger adds it.
6. Click **Authorize**, then **Close**.
7. Call `GET /protected/profile`, `GET /protected/dashboard`, or `POST /auth/logout`.

Swagger keeps the token while the page is open (`persistAuthorization`). Lock icons mark the routes that need a Bearer token.

## End-to-end curl walkthrough

Start the API first, then run these commands in a second terminal.

```bash
# 1. Create a user.
curl -i -X POST http://127.0.0.1:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"CorrectHorse1"}'

# 2. Log in and copy the access_token from the response.
curl -s -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"CorrectHorse1"}'

# 3. Put the token in a shell variable.
export TOKEN="paste-access-token-here"

# 4. Public route: no token.
curl -i http://127.0.0.1:8000/public/info

# 5. Protected profile.
curl -i http://127.0.0.1:8000/protected/profile \
  -H "Authorization: Bearer $TOKEN"

# 6. Protected dashboard.
curl -i http://127.0.0.1:8000/protected/dashboard \
  -H "Authorization: Bearer $TOKEN"

# 7. Missing and invalid tokens should both return 401.
curl -i http://127.0.0.1:8000/protected/profile
curl -i http://127.0.0.1:8000/protected/profile \
  -H "Authorization: Bearer not-a-real-token"

# 8. Logout. This revokes the session and returns 204.
curl -i -X POST http://127.0.0.1:8000/auth/logout \
  -H "Authorization: Bearer $TOKEN"

# 9. The old token should now return 401.
curl -i http://127.0.0.1:8000/protected/profile \
  -H "Authorization: Bearer $TOKEN"
```

On Windows PowerShell, use `$env:TOKEN = "paste-access-token-here"` and `curl.exe` with the same headers.

If signup returns `"session": null`, email confirmation is enabled. Confirm the user through the email or Supabase Dashboard before login, or disable confirmation for local testing.

## Validation and error responses

Every error uses this shape:

```json
{
  "error": "Human-readable message"
}
```

Validation errors add field details:

```json
{
  "error": "Validation failed",
  "details": [
    {
      "field": "body.email",
      "message": "value is not a valid email address",
      "type": "value_error"
    }
  ]
}
```

| Status | When it is used |
|---|---|
| `400` | Supabase rejected signup, for example signups are disabled; or triage `text` is missing, not a string, empty, blank, or too long |
| `401` | Wrong login credentials; missing, invalid, expired, or revoked access token |
| `403` | Login attempted before the email address is confirmed |
| `404` | Unknown route |
| `405` | Wrong HTTP method |
| `409` | Signup email already exists |
| `422` | Request validation failed, or Supabase rejected a weak password |
| `429` | Supabase Auth rate limit. Response includes `Retry-After: 60` |
| `500` | Unexpected server error. Details are logged server-side and not returned |
| `503` | Supabase Auth is unavailable or returned an invalid response |

Protected routes return `WWW-Authenticate: Bearer` with `401`. Provider error text, stack traces, and tokens are never returned to the client.

## Security notes

- `.env` is ignored by `.gitignore`, `.dockerignore`, and the Docker build. Only `.env.example` is committed.
- Only the Supabase anon / publishable key is used. No `service_role` key is read, stored, or required.
- Access tokens are checked by Supabase Auth with `get_user(token)`. The app does not decode and trust JWT claims locally.
- The token must have three non-empty JWT parts and be at most 8192 characters before it is sent to Supabase.
- Logout calls the Supabase Python SDK method `auth.admin.sign_out(user_jwt, scope)`. This is the same call the SDK's own `sign_out` uses: the user's JWT authorizes the revocation, so the anon key is enough.
- Error messages use a generic, safe text. Provider details stay in the service layer.
- The password is sent to Supabase Auth and is never returned or logged by this app.
- CORS is not enabled. Add FastAPI CORS middleware only if a browser app on another origin must call this API.

## Tests

Run the default suite from the project root:

```bash
pytest
```

The default suite does not need Supabase credentials, a real LLM API key, or network access. It uses fake clients and mocked provider responses. It covers:

- signup success, email-confirmation mode, duplicate email, weak password, invalid input, rate limit, and provider outage
- login success, wrong password, unknown email, unconfirmed email, invalid input, rate limit, and provider outage
- public and health routes
- missing, malformed, wrong-scheme, invalid, expired, revoked, and unavailable-token cases
- profile and dashboard access with valid tokens
- logout success, `204` body, revocation, repeat logout, and invalid token
- service adapter calls to `sign_up`, `sign_in_with_password`, `get_user`, and `admin.sign_out`
- mapping of Supabase errors to safe HTTP statuses
- Swagger UI, `BearerAuth`, security requirements, and documented responses
- uniform JSON errors for 404, 405, and malformed JSON
- Stage 3 JSON parsing, schema validation, one repair retry, safe `422`, and quarantine
- Stage 4 timeout configuration, retry on timeout/`429`/`5xx`, no retry on `400`/`401`/`403`, exponential backoff with jitter, `Retry-After`, structured usage logging, repair-call logging, and the kill switch
- Stage 5 evaluation dataset loading, structure validation, score calculation, correct and incorrect results, invalid model output, and provider error handling

LLM and evaluation checks need no real API key. Run them with:

```bash
pytest tests/test_triage.py tests/test_prompt.py tests/test_repair.py tests/test_resilience.py tests/test_eval.py
```

Run the docs checks only:

```bash
pytest tests/test_docs.py
```

### Live Supabase test (optional, skipped by default)

`tests/test_live_supabase.py` is the only test that calls real Supabase. It is skipped unless you opt in:

```bash
# macOS / Linux
RUN_LIVE_SUPABASE_TESTS=1 pytest -m live -s

# Windows PowerShell
$env:RUN_LIVE_SUPABASE_TESTS="1"; pytest -m live -s
```

It reads `SUPABASE_URL` and `SUPABASE_KEY` from the shell or from `.env`. It creates a real user with a random `@example.com` address, then tests signup, login, profile, dashboard, an invalid token, logout, and access after logout. If email confirmation is enabled, the test skips after signup. Remove test users in **Authentication → Users** in the Supabase Dashboard when you finish.

This live test is not proof for your project until you run it with your own credentials and see it pass.

## Docker

Docker is optional. The image runs as a non-root user, reads secrets from `.env` at runtime, and has a health check on `/health`.

```bash
cp .env.example .env
# Fill in .env with your Supabase URL and anon / publishable key.
docker compose up --build
```

Then open <http://127.0.0.1:8000/docs>. Check container health with:

```bash
docker compose ps
```

Stop the service with:

```bash
docker compose down
```

Build and run without Compose:

```bash
docker build -t auth-login-protect .
docker run --rm -p 8000:8000 --env-file .env auth-login-protect
```

Do not copy `.env` into the image. The `.dockerignore` file excludes it.

## Git history and GitHub publishing

This folder is its own Git repository. Check the stage commits with:

```bash
git log --oneline --decorate
```

Check that `.env` is ignored:

```bash
git check-ignore -v .env
```

No GitHub remote is configured in this project. To publish it, create an empty repository on GitHub, then run:

```bash
git remote add origin https://github.com/<your-user>/<your-repo>.git
git push -u origin main
```

Only push after you check `git status` and `git log`. Never commit `.env`.

## Manual checklist

- [ ] Create a Supabase project.
- [ ] Copy the Project URL and anon / publishable key into `.env`.
- [ ] Confirm the Email provider is enabled.
- [ ] Choose the email confirmation setting.
- [ ] Run `pytest` and confirm all default tests pass.
- [ ] Run `uvicorn app.main:app --reload --port 8000`.
- [ ] Open `/docs`, log in, click **Authorize**, and test the protected routes.
- [ ] Test signup, login, profile, dashboard, and logout with real credentials.
- [ ] Optional: run the live Supabase test.
- [ ] Optional: run `docker compose up --build`.
- [ ] Create a GitHub repository and push `main`.

## What I'd fix with another day

What I'd fix with another day: improve the prompt and evaluation examples for ambiguous messages, get a second person to review the hand-labelled dataset, and measure average token usage and cost across repeated live evaluations.

## Scope notes

This project covers the assignment's authentication flow and the LLM triage feature only. It does not add a refresh-token endpoint, password reset, email templates, roles, a database table, or CORS. Access tokens can be renewed by logging in again.
