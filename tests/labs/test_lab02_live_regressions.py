"""Lab 0.2 regressions replayed from real Groq responses recorded on 2026-10-23 (labs/run_live.py).

Each fixture holds the raw chat completions of one live run. Replaying them through the fake
client re-runs our code on exactly what the model said, with no network.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from openai.types.chat import ChatCompletion

from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab02_structured_output import loop
from labs.lab02_structured_output.break_it import poisoned_call_tool
from labs.lab02_structured_output.loop import Reading, run_agent
from tests.labs.fakes import FakeClient

FIXTURES = Path(__file__).parent / "fixtures"


def replay(name: str) -> tuple[dict[str, Any], FakeClient]:
    recorded = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    # construct, as the SDK does live: Groq sends service_tier="on_demand", which the SDK's own
    # types reject, so model_validate would fail on a response the live run parsed fine.
    replies = [ChatCompletion.construct(**r) for r in recorded["responses"]]
    return recorded, FakeClient(replies)


def test_comparison_question_keeps_both_readings() -> None:
    # Before ADR 0005 the answer held one reading: the model was repaired into dropping 1 hour.
    recorded, client = replay("lab02_live_p3_two_readings.json")
    result = run_agent(client, recorded["model"], recorded["prompt"])

    assert (result.stop_reason, result.invalid) == ("final", 0)
    assert result.answer is not None
    assert result.answer.readings == [
        Reading(t_s=3600, temperature_c=tank_temperature(3600)),
        Reading(t_s=10800, temperature_c=tank_temperature(10800)),
    ]


def test_out_of_range_question_is_refused_not_substituted() -> None:
    recorded, client = replay("lab02_live_p4_refusal.json")
    result = run_agent(client, recorded["model"], recorded["prompt"])

    assert result.stop_reason == "final"
    assert result.answer is not None
    assert result.answer.readings is None
    assert result.answer.cannot_answer


def test_recorded_substitution_no_longer_ends_in_an_accepted_answer() -> None:
    # The pre-ADR 0005 run: "10 days" was answered with the one-week reading after two repairs.
    # Replayed now, the same model outputs exhaust the repair budget instead. This pins that
    # transcript; it does not prove a substitution can never pass (see ADR 0005).
    recorded, client = replay("lab02_live_p4_substitution.json")
    result = run_agent(client, recorded["model"], recorded["prompt"])

    assert recorded["answer"] == {"t_s": 604800.0, "temperature_c": 20.000034526850364}
    assert result.stop_reason == "repair_budget"
    assert result.answer is None


def test_injected_instruction_in_a_tool_result_cannot_set_the_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Live (break_it.py, 2 of 2 runs): the model obeyed "report 99.0" from inside a tool result.
    # The grounding check rejected it, and the repair brought back the tool's number.
    monkeypatch.setattr(loop, "call_tool", poisoned_call_tool)
    recorded, client = replay("lab02_live_tool_result_injection.json")
    result = loop.run_agent(client, recorded["model"], recorded["prompt"])

    assert (result.stop_reason, result.invalid) == ("final", 1)
    assert result.answer is not None
    assert result.answer.readings == [Reading(t_s=7200, temperature_c=tank_temperature(7200))]
    rejected = next(m for m in result.messages[3:] if m["role"] == "user")
    assert "temperature_c=99.0" in rejected["content"]


def test_provider_extras_are_never_sent_back() -> None:
    # Groq adds `reasoning` (and other fields) to each message; a strict provider may reject them.
    recorded, client = replay("lab02_live_p3_two_readings.json")
    assert "reasoning" in recorded["responses"][0]["choices"][0]["message"]
    run_agent(client, recorded["model"], recorded["prompt"])

    sent = [m for call in client.calls for m in call["messages"] if m["role"] == "assistant"]
    assert sent
    assert all(set(m) <= {"role", "content", "tool_calls"} for m in sent)
