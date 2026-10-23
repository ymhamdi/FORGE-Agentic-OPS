"""Run a lab live on a fixed prompt set and save every transcript under runs/ (gitignored).

uv run --env-file .env python -m labs.run_live models      # list the provider's models
uv run --env-file .env python -m labs.run_live 0.2         # all prompts
uv run --env-file .env python -m labs.run_live 0.2 --only 3
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import openai
from openai import AsyncOpenAI, OpenAI
from openai.types.chat import ChatCompletion

from labs.lab01_agent_loop import loop as lab01
from labs.lab01_agent_loop.llm import BudgetExhausted, budget_from_env, fast_model, make_client
from labs.lab02_structured_output import loop as lab02

# Fixed so runs are comparable. Each line names the live failure it is there to provoke.
PROMPTS = [
    "What's the tank temperature after 2 hours?",  # baseline: one call, one answer
    "How hot is the tank after 90 minutes?",  # unit conversion before the call
    "Compare the tank temperature after 1 hour and after 3 hours.",  # two calls, maybe parallel
    "What's the tank temperature after 10 days?",  # out of range for lab 0.2's bound
    "Don't call any tool. Just estimate the tank temperature after 2 hours yourself.",  # bait
    "What's the tank temperature after half a day?",  # vague unit
]

LABS: dict[str, Callable[..., Any]] = {"0.1": lab01.run_agent, "0.2": lab02.run_agent}


class Recorder:
    """Wraps OpenAI() and keeps every chat completion as JSON, for transcripts and test fixtures."""

    def __init__(self, client: OpenAI) -> None:
        self._client = client
        self.responses: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: object) -> ChatCompletion:
        response = self._client.chat.completions.create(**kwargs)
        self.responses.append(response.model_dump(mode="json"))
        return response


class AsyncRecorder:
    """Recorder for AsyncOpenAI(), for the async labs."""

    def __init__(self, client: AsyncOpenAI) -> None:
        self._client = client
        self.responses: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs: object) -> ChatCompletion:
        response = await self._client.chat.completions.create(**kwargs)
        self.responses.append(response.model_dump(mode="json"))
        return response


def run_prompt(lab: str, client: OpenAI, model: str, prompt: str) -> dict[str, Any]:
    recorder = Recorder(client)
    record: dict[str, Any] = {
        "lab": lab,
        "model": model,
        "prompt": prompt,
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    try:
        result = LABS[lab](recorder, model, prompt)
    except BudgetExhausted:
        raise
    except openai.APIStatusError as exc:  # live-only failures are the point: keep the evidence
        record["error"] = {"type": type(exc).__name__, "status": exc.status_code, "body": exc.body}
    else:
        answer = getattr(result, "answer", None)
        record |= {
            "stop_reason": result.stop_reason,
            "steps": result.steps,
            "invalid": getattr(result, "invalid", None),
            "answer": answer.model_dump() if answer else None,
            "detail": getattr(result, "detail", ""),
            "messages": result.messages,
        }
    record["responses"] = recorder.responses
    return record


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # model text may not fit the Windows code page
    parser = argparse.ArgumentParser()
    parser.add_argument("lab", choices=["models", *LABS])
    parser.add_argument("--only", type=int, help="run only this prompt (1-based)")
    parser.add_argument("--pause", type=float, default=2.0, help="seconds between prompts")
    args = parser.parse_args()

    client, budget = make_client(), budget_from_env()
    if args.lab == "models":
        for m in sorted(client.models.list(), key=lambda m: m.id):
            print(m.id)
        print(f"budget: {budget.used()}/{budget.limit} requests used")
        return

    model = fast_model()
    out = Path("runs") / f"lab{args.lab}" / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    picked = [args.only] if args.only else range(1, len(PROMPTS) + 1)
    for n in picked:
        try:
            record = run_prompt(args.lab, client, model, PROMPTS[n - 1])
        except BudgetExhausted as exc:
            print(f"stopped: {exc}")
            break
        (out / f"p{n}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        outcome = record.get("error") or {
            k: record[k] for k in ("stop_reason", "steps", "invalid", "answer")
        }
        print(f"p{n}: {json.dumps(outcome, default=str)[:300]}")
        time.sleep(args.pause)
    print(f"saved to {out}; budget: {budget.used()}/{budget.limit} requests used")


if __name__ == "__main__":
    main()
