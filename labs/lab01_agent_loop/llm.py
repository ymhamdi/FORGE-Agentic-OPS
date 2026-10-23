"""OpenAI-compatible client and model id, both from env (ADR 0002), with a live-call budget."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import httpx2
from openai import AsyncOpenAI, DefaultAsyncHttpxClient, DefaultHttpxClient, OpenAI, OpenAIError

BUDGET_FILE = Path("runs/budget.json")
# The SDK retries 408/409/429/5xx itself, honoring Retry-After up to 120 s (ADR 0003).
MAX_RETRIES = 3


def _env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(
            f"{name} is not set. Copy .env.example to .env, fill it in, "
            "and run with `uv run --env-file .env ...`."
        )
    return value


class BudgetExhausted(OpenAIError):
    """Raised instead of sending a request past the budget.

    An OpenAIError, so the SDK re-raises it at once instead of retrying it as a connection error.
    """


class RequestBudget:
    """Counts every HTTP request to the provider, SDK retries included, in a file shared by runs.

    Used as an httpx2 request hook: it runs before each attempt goes on the wire.
    """

    def __init__(self, path: Path, limit: int | None) -> None:
        self.path = path
        self.limit = limit  # None: count, never block

    def used(self) -> int:
        return json.loads(self.path.read_text())["used"] if self.path.exists() else 0

    def __call__(self, request: httpx2.Request) -> None:
        used = self.used()
        if self.limit is not None and used >= self.limit:
            raise BudgetExhausted(f"live-call budget used up: {used}/{self.limit} requests")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        self.path.write_text(json.dumps({"used": used + 1, "limit": self.limit, "updated": stamp}))


def budget_from_env() -> RequestBudget:
    limit = os.environ.get("FORGE_LLM_REQUEST_BUDGET", "").strip()
    return RequestBudget(BUDGET_FILE, int(limit) if limit else None)


def _client_options() -> dict[str, object]:
    # Short timeout: a hung request should fail the lab run, not stall it.
    return {
        "base_url": _env("FORGE_LLM_BASE_URL"),
        "api_key": _env("FORGE_LLM_API_KEY"),
        "timeout": 30.0,
        "max_retries": MAX_RETRIES,
    }


def make_client(budget: RequestBudget | None = None) -> OpenAI:
    budget = budget or budget_from_env()
    # DefaultHttpxClient keeps the SDK's own timeouts and limits; a plain httpx2.Client wouldn't.
    http_client = DefaultHttpxClient(event_hooks={"request": [budget]})
    return OpenAI(**_client_options(), http_client=http_client)


def make_async_client(budget: RequestBudget | None = None) -> AsyncOpenAI:
    counter = budget or budget_from_env()

    async def count(request: httpx2.Request) -> None:  # an AsyncClient awaits its hooks
        counter(request)

    http_client = DefaultAsyncHttpxClient(event_hooks={"request": [count]})
    return AsyncOpenAI(**_client_options(), http_client=http_client)


def fast_model() -> str:
    return _env("FORGE_MODEL_FAST")
