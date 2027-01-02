"""Live evaluation for the support-message triage classifier.

This script runs every message in ``evals/cases.json`` through the existing
``LLMTriageService``. It uses the configured provider, the real prompt, the
Stage 3 validation and repair logic, and the Stage 4 timeout, retry and usage
logging. It never makes provider calls when the configuration is off.

Run it from the project root:

    python -m evals.run_eval

This is a LIVE evaluation, not a mocked test. The automated tests in
``tests/test_eval.py`` use fake clients and no API key. Never put API keys in
this file or in ``cases.json``. The script prints no keys and no raw model
output.

Exit codes:
- 0: the evaluation ran and printed a report.
- 1: the dataset or configuration is missing or invalid.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openai import OpenAIError  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.config import Settings, get_settings  # noqa: E402
from app.exceptions import TriageRepairFailedError  # noqa: E402
from app.services.llm import (  # noqa: E402
    ALLOWED_CATEGORIES,
    ALLOWED_URGENCIES,
    PROMPT_VERSION,
    LLMTriageService,
    TriageResult,
)

CASES_PATH = Path(__file__).resolve().parent / "cases.json"

REQUIRED_CASE_KEYS = frozenset(
    {
        "id",
        "message",
        "expected_category",
        "expected_urgency",
        "explanation",
    }
)


@dataclass(frozen=True)
class EvalCase:
    """One hand-labelled evaluation case."""

    id: str
    message: str
    expected_category: str
    expected_urgency: str
    explanation: str


@dataclass(frozen=True)
class CaseResult:
    """Outcome of one evaluation case."""

    case: EvalCase
    actual: TriageResult | None
    error: str | None
    correct: bool


@dataclass(frozen=True)
class EvalReport:
    """Summary of a full evaluation run."""

    results: list[CaseResult]

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def correct_count(self) -> int:
        return sum(1 for result in self.results if result.correct)

    @property
    def incorrect_count(self) -> int:
        return self.total - self.correct_count

    @property
    def accuracy(self) -> float:
        if self.total == 0:
            return 0.0
        return self.correct_count / self.total


def validate_cases(data: Any) -> list[EvalCase]:
    """Check the dataset structure and return the parsed cases."""

    if not isinstance(data, dict):
        raise ValueError("Evaluation dataset must be a JSON object.")
    if not isinstance(data.get("dataset"), str) or not data["dataset"].strip():
        raise ValueError("Evaluation dataset needs a non-empty 'dataset' name.")
    prompt_version = data.get("prompt_version")
    if not isinstance(prompt_version, str) or not prompt_version.strip():
        raise ValueError("Evaluation dataset needs a non-empty 'prompt_version'.")
    if prompt_version != PROMPT_VERSION:
        raise ValueError(
            f"Dataset prompt_version '{prompt_version}' does not match "
            f"the service prompt version '{PROMPT_VERSION}'."
        )

    raw_cases = data.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("Evaluation dataset needs a non-empty 'cases' list.")

    cases: list[EvalCase] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(raw_cases):
        label = f"cases[{index}]"
        if not isinstance(raw, dict):
            raise ValueError(f"{label} must be a JSON object.")

        keys = set(raw)
        missing = sorted(REQUIRED_CASE_KEYS - keys)
        if missing:
            raise ValueError(f"{label} is missing fields: {', '.join(missing)}.")
        extra = sorted(keys - REQUIRED_CASE_KEYS)
        if extra:
            raise ValueError(f"{label} has unexpected fields: {', '.join(extra)}.")

        for field in sorted(REQUIRED_CASE_KEYS):
            value = raw[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label}.{field} must be a non-empty string.")

        case_id = raw["id"].strip()
        if case_id in seen_ids:
            raise ValueError(f"Duplicate case id: {case_id}.")
        seen_ids.add(case_id)

        category = raw["expected_category"].strip()
        if category not in ALLOWED_CATEGORIES:
            raise ValueError(
                f"{label}.expected_category must be one of: "
                f"{', '.join(ALLOWED_CATEGORIES)}."
            )
        urgency = raw["expected_urgency"].strip()
        if urgency not in ALLOWED_URGENCIES:
            raise ValueError(
                f"{label}.expected_urgency must be one of: "
                f"{', '.join(ALLOWED_URGENCIES)}."
            )

        cases.append(
            EvalCase(
                id=case_id,
                message=raw["message"],
                expected_category=category,
                expected_urgency=urgency,
                explanation=raw["explanation"].strip(),
            )
        )
    return cases


def load_cases(path: Path | str = CASES_PATH) -> list[EvalCase]:
    """Read and validate the evaluation cases from disk."""

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_cases(data)


def _error_label(exc: Exception) -> str:
    """Turn an error into a short, safe label without provider details."""

    if isinstance(exc, TriageRepairFailedError):
        return "invalid model output after one repair attempt (HTTP 422)"
    if isinstance(exc, OpenAIError):
        return f"provider error ({type(exc).__name__})"
    return f"error ({type(exc).__name__})"


def run_evaluation(
    cases: Sequence[EvalCase],
    classify: Callable[[str], TriageResult],
) -> EvalReport:
    """Classify every case and compare the category with the expected label.

    ``classify`` is normally ``LLMTriageService.classify``. A provider or
    repair error is recorded as one incorrect case and does not stop the run.
    """

    results: list[CaseResult] = []
    for case in cases:
        try:
            actual = classify(case.message)
        except Exception as exc:  # Keep the run going for provider errors.
            results.append(
                CaseResult(
                    case=case,
                    actual=None,
                    error=_error_label(exc),
                    correct=False,
                )
            )
            continue

        actual_category = getattr(actual, "category", None)
        results.append(
            CaseResult(
                case=case,
                actual=actual,
                error=None,
                correct=actual_category == case.expected_category,
            )
        )
    return EvalReport(results=results)


def render_report(
    report: EvalReport,
    *,
    model: str,
    prompt_version: str = PROMPT_VERSION,
    evaluation_date: str | None = None,
) -> str:
    """Build the plain-text evaluation report."""

    date = evaluation_date or datetime.now(timezone.utc).date().isoformat()
    lines = [
        "Triage live evaluation (real configured provider, not mocked tests)",
        f"Date (UTC): {date}",
        f"Model: {model}",
        f"Prompt version: {prompt_version}",
        "",
    ]

    correct_results = [r for r in report.results if r.correct]
    incorrect_results = [r for r in report.results if not r.correct]

    lines.append(f"CORRECT ({len(correct_results)}/{report.total})")
    if not correct_results:
        lines.append("  (none)")
    for result in correct_results:
        case = result.case
        actual = result.actual
        lines.append(
            f"  [PASS] {case.id}: expected category={case.expected_category}, "
            f"actual category={actual.category}"
        )
        lines.append(
            f"         expected urgency={case.expected_urgency}, "
            f"actual urgency={actual.urgency}, confidence={actual.confidence:.2f}"
        )
        lines.append(f"         reason: {actual.reason}")

    lines.append("")
    lines.append(f"INCORRECT ({len(incorrect_results)}/{report.total})")
    if not incorrect_results:
        lines.append("  (none)")
    for result in incorrect_results:
        case = result.case
        actual = result.actual
        lines.append(
            f"  [FAIL] {case.id}: expected category={case.expected_category}, "
            f"actual category={actual.category if actual else 'n/a'}"
        )
        lines.append(
            f"         expected urgency={case.expected_urgency}, "
            f"actual urgency={actual.urgency if actual else 'n/a'}"
        )
        lines.append(f"         explanation: {case.explanation}")
        if result.error:
            lines.append(f"         error: {result.error}")
        if actual is not None:
            lines.append(
                f"         actual confidence={actual.confidence:.2f}, "
                f"reason: {actual.reason}"
            )

    accuracy_percent = report.accuracy * 100.0
    lines.extend(
        [
            "",
            f"Total cases: {report.total}",
            f"Correct predictions: {report.correct_count}",
            f"Incorrect predictions: {report.incorrect_count}",
            f"Category accuracy: {accuracy_percent:.2f}% "
            f"({report.correct_count}/{report.total})",
        ]
    )
    return "\n".join(lines)


def live_config_problem(settings: Settings) -> str | None:
    """Return a clear reason when live provider calls are not configured."""

    if settings.llm_stub:
        return (
            "LLM_STUB=true. Set LLM_STUB=false in .env to make real provider calls."
        )
    if not settings.llm_enabled:
        return (
            "LLM_ENABLED=false (kill switch is on). "
            "Set LLM_ENABLED=true in .env for live calls."
        )

    missing = [
        name
        for name, value in (
            ("LLM_BASE_URL", settings.llm_base_url.strip()),
            ("LLM_MODEL", settings.llm_model.strip()),
            ("LLM_API_KEY", settings.llm_api_key.get_secret_value().strip()),
        )
        if not value
    ]
    if missing:
        return "missing " + ", ".join(missing) + " in .env."
    return None


def main(argv: Sequence[str] | None = None) -> int:
    """Load cases, run the live evaluation, print the report and return a code."""

    parser = argparse.ArgumentParser(
        description=(
            "Run the live triage evaluation against the configured LLM provider. "
            "No API key is read from this script; settings come from .env."
        )
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=CASES_PATH,
        help="Path to the evaluation cases JSON file.",
    )
    args = parser.parse_args(argv)

    try:
        cases = load_cases(args.cases)
    except (OSError, ValueError) as exc:
        print(f"Cannot load evaluation cases: {exc}")
        return 1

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
        print("See .env.example for the variable names.")
        return 1

    problem = live_config_problem(settings)
    if problem is not None:
        print(f"Live evaluation cannot run: {problem}")
        print(
            "This script makes real provider calls. "
            "Configure the provider in .env and try again."
        )
        return 1

    service = LLMTriageService(settings)
    try:
        report = run_evaluation(cases, service.classify)
    except RuntimeError as exc:
        print(f"Live evaluation cannot run: {exc}")
        return 1

    print(
        render_report(
            report,
            model=settings.llm_model.strip(),
            prompt_version=PROMPT_VERSION,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
