"""The live-call budget, driven through the real SDK retry loop with a mock transport."""

from pathlib import Path

import httpx2
import openai
import pytest

from labs.lab01_agent_loop.llm import MAX_RETRIES, BudgetExhausted, RequestBudget


def client_with(budget: RequestBudget, handler: httpx2.MockTransport) -> openai.OpenAI:
    http_client = openai.DefaultHttpxClient(transport=handler, event_hooks={"request": [budget]})
    return openai.OpenAI(
        base_url="https://fake/v1", api_key="test", max_retries=MAX_RETRIES, http_client=http_client
    )


def always_429() -> httpx2.MockTransport:
    # retry-after-ms keeps the SDK's backoff sleep at 1 ms.
    return httpx2.MockTransport(lambda _: httpx2.Response(429, headers={"retry-after-ms": "1"}))


def ask(client: openai.OpenAI) -> None:
    client.chat.completions.create(model="m", messages=[{"role": "user", "content": "hi"}])


def test_every_retry_counts_against_the_budget(tmp_path: Path) -> None:
    budget = RequestBudget(tmp_path / "budget.json", limit=None)
    with pytest.raises(openai.RateLimitError):
        ask(client_with(budget, always_429()))
    assert budget.used() == 1 + MAX_RETRIES


def test_budget_stops_the_request_without_a_retry(tmp_path: Path) -> None:
    budget = RequestBudget(tmp_path / "budget.json", limit=2)
    # BudgetExhausted is an OpenAIError, so the SDK re-raises it instead of retrying it as a
    # connection error that our loop would mistake for a provider outage.
    with pytest.raises(BudgetExhausted):
        ask(client_with(budget, always_429()))
    assert budget.used() == 2


def test_budget_persists_across_clients(tmp_path: Path) -> None:
    path = tmp_path / "budget.json"
    ok = httpx2.MockTransport(lambda _: httpx2.Response(200, json={"object": "list", "data": []}))
    client_with(RequestBudget(path, limit=1), ok).models.list()
    with pytest.raises(BudgetExhausted):
        client_with(RequestBudget(path, limit=1), ok).models.list()
