"""Manual LLM connectivity check for the triage feature.

Ask the configured LLM to reply with "ready" and print the reply.
Run from the project root:

    python -m app.services.hello
"""

import sys

from openai import (
    APIConnectionError,
    APIStatusError,
    AuthenticationError,
    OpenAI,
    OpenAIError,
    RateLimitError,
)
from pydantic import ValidationError

from app.config import get_settings

REQUEST_TIMEOUT_SECONDS = 30.0


def main() -> int:
    """Send one test message and return a process exit code."""

    try:
        settings = get_settings()
    except ValidationError as exc:
        fields = sorted(
            {
                str(error["loc"][-1])
                for error in exc.errors()
                if error.get("loc")
            }
        )
        print("Cannot load configuration. Check your .env file.")
        if fields:
            print("Missing or invalid settings: " + ", ".join(fields))
        print("See .env.example for the required variable names.")
        return 1

    base_url = settings.llm_base_url.strip()
    api_key = settings.llm_api_key.get_secret_value().strip()
    model = settings.llm_model.strip()

    missing = [
        name
        for name, value in (
            ("LLM_BASE_URL", base_url),
            ("LLM_API_KEY", api_key),
            ("LLM_MODEL", model),
        )
        if not value
    ]
    if missing:
        print("Missing LLM configuration: " + ", ".join(missing))
        print("Set these variables in your .env file. See .env.example.")
        return 1

    client = OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=min(
            float(settings.llm_timeout_seconds), REQUEST_TIMEOUT_SECONDS
        ),
        max_retries=0,
    )

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": 'Reply with the single word "ready".',
                }
            ],
        )
    except AuthenticationError:
        print("LLM authentication failed. Check LLM_API_KEY.")
        return 1
    except APIConnectionError:
        print("Cannot connect to the LLM provider. Check LLM_BASE_URL and your network.")
        return 1
    except RateLimitError:
        print("LLM provider rate limit reached. Try again later.")
        return 1
    except APIStatusError as exc:
        print(f"LLM provider returned an error (HTTP {exc.status_code}).")
        return 1
    except OpenAIError as exc:
        print(f"LLM request failed: {type(exc).__name__}")
        return 1

    content = None
    if response.choices:
        content = response.choices[0].message.content
    if not content:
        print("LLM returned an empty response.")
        return 1

    print(content.strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
