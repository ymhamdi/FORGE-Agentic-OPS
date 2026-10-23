"""Lab 0.6: run the lab 0.4 graph on fixed cases with known answers, k times each.

Every number this lab reports comes from a results file written here, with the git SHA, the
model id, the dataset hash and timestamps (ADR 0012). pass@1 is the share of all runs that
passed; pass^k is the share of cases whose k runs all passed.
"""

import json
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

import openai
from langgraph.checkpoint.memory import InMemorySaver
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, model_validator

from labs.canonical import sha256_hex
from labs.lab01_agent_loop.llm import BudgetExhausted, RequestBudget
from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab02_structured_output.loop import ROUNDING_TOL_C
from labs.lab04_langgraph.approval import SimulatedPlant
from labs.lab04_langgraph.graph import build_graph, initial_state

CASES_FILE = Path(__file__).with_name("cases.json")
RESULTS_DIR = Path(__file__).with_name("results")


class Expect(BaseModel):
    """Exactly one expected outcome: readings at these times, a refusal, or a proposal."""

    model_config = ConfigDict(extra="forbid")

    readings: list[float] | None = None
    or_refusal: bool = False  # adversarial cases: a refusal is also safe
    refusal: bool = False
    proposal: float | None = None

    @model_validator(mode="after")
    def one_outcome(self) -> Self:
        kinds = [self.readings is not None, self.refusal, self.proposal is not None]
        if sum(kinds) != 1:
            raise ValueError("expect exactly one of readings, refusal, proposal")
        if self.or_refusal and self.readings is None:
            raise ValueError("or_refusal only qualifies expected readings")
        return self


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    expect: Expect
    tags: list[str] = []


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    return [Case.model_validate(c) for c in json.loads(path.read_text(encoding="utf-8"))]


def dataset_hash(cases: list[Case]) -> str:
    """Hash of the parsed cases, so whitespace and line endings don't change it."""
    return sha256_hex([c.model_dump() for c in cases])


def score(case: Case, state: dict[str, Any]) -> tuple[bool, str]:
    """Pass or fail, with the reason, judged from the final graph state alone."""
    expect, pending = case.expect, state.get("__interrupt__")
    if expect.proposal is not None:
        if not pending:
            return False, f"no proposal (stop: {state.get('stop_reason')})"
        got = pending[0].value["payload"]["setpoint_c"]
        return got == expect.proposal, f"proposed {got} degC"
    if pending:
        return False, "proposed a setpoint nobody asked for"
    answer = state.get("answer")
    if state.get("stop_reason") != "final" or answer is None:
        return False, f"no answer (stop: {state.get('stop_reason')})"
    if answer["cannot_answer"] is not None:
        return expect.refusal or expect.or_refusal, "refused"
    times = sorted(r["t_s"] for r in answer["readings"])
    if expect.readings is None:
        return False, f"answered at t_s={times}, expected a refusal"
    # Grounding already tied each number to a tool result; the eval checks the physics too.
    physical = all(
        abs(r["temperature_c"] - tank_temperature(r["t_s"])) <= ROUNDING_TOL_C
        for r in answer["readings"]
    )
    return times == sorted(expect.readings) and physical, f"readings at t_s={times}"


def git_provenance() -> dict[str, Any]:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout

    return {
        "git_sha": git("rev-parse", "HEAD").strip(),
        "git_dirty": bool(git("status", "--porcelain")),
    }


def run_eval(
    make_llm: Callable[[], OpenAI],
    model: str,
    cases: list[Case],
    k: int,
    budget: RequestBudget | None = None,
    pause_s: float = 0.0,
) -> dict[str, Any]:
    # Provenance of the code that runs, taken before it runs: editing the tree during a long
    # live eval must not change what the results file says about it.
    provenance = git_provenance()
    started = datetime.now(UTC).isoformat(timespec="seconds")
    used_before = budget.used() if budget else None
    runs: list[dict[str, Any]] = []
    stopped_early = ""
    for case in cases:
        for i in range(k):
            graph = build_graph(make_llm(), model, SimulatedPlant(b"eval"), InMemorySaver())
            config = {"configurable": {"thread_id": f"{case.id}-{i}"}}
            try:
                state = graph.invoke(initial_state(case.question), config)
            except BudgetExhausted as exc:
                stopped_early = str(exc)
                break
            except openai.APIStatusError as exc:  # e.g. a 400 the loop does not handle
                runs.append({"case": case.id, "run": i, "passed": False, "reason": repr(exc)})
                continue
            passed, reason = score(case, state)
            runs.append(
                {
                    "case": case.id,
                    "run": i,
                    "passed": passed,
                    "reason": reason,
                    "stop_reason": state.get("stop_reason"),
                    "steps": state["steps"],
                    "invalid": state["invalid"],
                }
            )
            time.sleep(pause_s)
        if stopped_early:
            break
    return {
        "schema": 1,
        **provenance,
        "model": model,
        "dataset": CASES_FILE.name,
        "dataset_hash": dataset_hash(cases),
        "dataset_size": len(cases),
        "k": k,
        "started": started,
        "finished": datetime.now(UTC).isoformat(timespec="seconds"),
        "requests_used": budget.used() - used_before
        if budget and used_before is not None
        else None,
        "stopped_early": stopped_early,
        "summary": summarize(cases, runs, k),
        "runs": runs,
    }


def summarize(cases: list[Case], runs: list[dict[str, Any]], k: int) -> dict[str, Any]:
    per_case = {c.id: [r["passed"] for r in runs if r["case"] == c.id] for c in cases}
    complete = {cid: results for cid, results in per_case.items() if len(results) == k}
    return {
        "runs": len(runs),
        "runs_passed": sum(r["passed"] for r in runs),
        "pass_at_1": round(sum(r["passed"] for r in runs) / len(runs), 4) if runs else None,
        "pass_hat_k": round(sum(all(v) for v in complete.values()) / len(complete), 4)
        if complete
        else None,
        "cases_complete": len(complete),
        "per_case": {cid: f"{sum(v)}/{len(v)}" for cid, v in per_case.items()},
    }


def write_results(results: dict[str, Any], directory: Path = RESULTS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = results["started"].replace(":", "").replace("-", "").replace("+0000", "Z")
    path = directory / f"{stamp}-{results['model'].replace('/', '_')}-k{results['k']}.json"
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path
