"""Lab 0.2 checks with a scripted fake client: no network, no API key."""

import itertools
import json

import httpx2
import openai
import pytest

from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab02_structured_output.loop import (
    SYSTEM_PROMPT,
    TOOLS,
    FinalAnswer,
    Reading,
    TankTemperatureArgs,
    call_tool,
    run_agent,
)
from tests.labs.fakes import FakeClient, raw_call, reply

T_2H = tank_temperature(7200)


def answer(t_s: float, temperature_c: float) -> str:
    return json.dumps({"readings": [{"t_s": t_s, "temperature_c": temperature_c}]})


def api_error(cls: type[openai.APIStatusError], status: int) -> openai.APIStatusError:
    response = httpx2.Response(status, request=httpx2.Request("POST", "https://fake/v1"))
    return cls(f"HTTP {status}", response=response, body=None)


def test_tool_schema_is_generated_from_the_args_model() -> None:
    (tool,) = TOOLS
    params = tool["function"]["parameters"]
    assert params == TankTemperatureArgs.model_json_schema()
    assert params["additionalProperties"] is False
    assert params["required"] == ["t_s"]


def test_system_prompt_names_every_final_answer_field() -> None:
    fields = [*FinalAnswer.model_fields, *Reading.model_fields]
    assert all(f'"{name}"' in SYSTEM_PROMPT for name in fields)


def validate(raw: str, results: dict[float, float]) -> FinalAnswer:
    return FinalAnswer.model_validate_json(raw, context={"results": results})


def test_several_readings_are_each_grounded() -> None:
    results = {3600.0: tank_temperature(3600), 10800.0: tank_temperature(10800)}
    both = [{"t_s": t, "temperature_c": round(c, 2)} for t, c in results.items()]
    assert len(validate(json.dumps({"readings": both}), results).readings or []) == 2

    one_made_up = [both[0], {"t_s": 10800, "temperature_c": 65.0}]
    with pytest.raises(ValueError, match="but the tool returned"):
        validate(json.dumps({"readings": one_made_up}), results)


@pytest.mark.parametrize(
    ("raw", "error"),
    [
        ('{"cannot_answer": "the time asked about is beyond the tool range"}', None),
        ('{"cannot_answer": "it would be about 20 degC"}', "without numbers"),
        ('{"cannot_answer": "past 604800 s it is at ambient"}', "without numbers"),
        # Known gap (ADR 0005): a number spelled out in words passes the digit check.
        ('{"cannot_answer": "it would be about twenty degC"}', None),
        ("{}", "exactly one of"),
        ('{"readings": [], "cannot_answer": "no"}', "at least 1 item"),
        ('{"readings": [{"t_s": 0, "temperature_c": 85.0}], "cannot_answer": "x"}', "exactly one"),
    ],
)
def test_refusal_contract(raw: str, error: str | None) -> None:
    results = {0.0: tank_temperature(0)}
    if error is None:
        assert validate(raw, results).readings is None
    else:
        with pytest.raises(ValueError, match=error):
            validate(raw, results)


@pytest.mark.parametrize(
    "arguments",
    [
        '{"t_s": "7200"}',  # string: strict mode refuses to coerce
        '{"t_s": true}',  # bool: lax mode would read 1.0
        '{"hours": 2}',  # wrong key: rejected, not dropped
        '{"t_s": -1}',
        '{"t_s": 7200000}',  # ms sent as s
        '{"t_s": NaN}',
        '{"t_s": 7200',  # truncated JSON
    ],
)
def test_invalid_arguments_go_back_to_the_model(arguments: str) -> None:
    results: dict[float, float] = {}
    content, ok = call_tool("tank_temperature", arguments, results)

    assert not ok
    assert results == {}  # nothing ran
    body = json.loads(content)
    assert body["ok"] is False
    assert body["details"], "the model needs to know what to fix"


def test_bad_call_is_repaired_then_answered() -> None:
    client = FakeClient(
        [
            reply(None, ("call_1", "tank_temperature", {"hours": 2})),
            reply(None, ("call_2", "tank_temperature", {"t_s": 7200})),
            reply(answer(7200, round(T_2H, 1))),
        ]
    )
    result = run_agent(client, "fake", "Tank temperature after 2 hours?")

    assert result.stop_reason == "final"
    assert (result.steps, result.invalid) == (3, 1)
    assert result.answer is not None
    assert result.answer.readings == [Reading(t_s=7200, temperature_c=round(T_2H, 1))]
    first_result = json.loads(client.calls[1]["messages"][-1]["content"])
    assert [d["at"] for d in first_result["details"]] == ["hours", "t_s"]


def test_unparseable_arguments_are_repaired() -> None:
    client = FakeClient(
        [
            raw_call("call_1", "tank_temperature", "t_s=7200"),
            reply(None, ("call_2", "tank_temperature", {"t_s": 7200})),
            reply(answer(7200, T_2H)),
        ]
    )
    result = run_agent(client, "fake", "Tank temperature after 2 hours?")

    assert (result.stop_reason, result.invalid) == ("final", 1)


def test_made_up_answer_is_rejected_until_grounded() -> None:
    client = FakeClient(
        [
            reply(answer(7200, 70.0)),  # no tool call: the number is invented
            reply(None, ("call_1", "tank_temperature", {"t_s": 7200})),
            reply(answer(7200, T_2H + 1.0)),  # called the tool, then misquoted it
            reply(answer(7200, T_2H)),
        ]
    )
    result = run_agent(client, "fake", "Tank temperature after 2 hours?", repair_budget=2)

    assert (result.stop_reason, result.invalid) == ("final", 2)
    corrections = [m for m in result.messages if m["role"] == "user"][1:]
    assert "no successful tank_temperature call" in corrections[0]["content"]
    assert "but the tool returned" in corrections[1]["content"]


def test_prose_answer_is_rejected() -> None:
    client = FakeClient(
        [
            reply(None, ("call_1", "tank_temperature", {"t_s": 7200})),
            reply(f"About {T_2H:.1f} degC."),
            reply(answer(7200, T_2H)),
        ]
    )
    result = run_agent(client, "fake", "Tank temperature after 2 hours?")

    assert (result.stop_reason, result.invalid) == ("final", 1)
    correction = [m for m in result.messages if m["role"] == "user"][1]
    assert "Invalid JSON" in correction["content"]


def test_repair_budget_stops_a_model_that_never_fixes_its_call() -> None:
    forever = itertools.repeat(reply(None, ("call_n", "tank_temperature", {"t_s": "2h"})))
    client = FakeClient(forever)
    result = run_agent(client, "fake", "Tank temperature?", max_steps=10, repair_budget=2)

    assert result.stop_reason == "repair_budget"
    assert (result.steps, result.invalid) == (3, 3)
    assert result.messages[-1]["role"] == "tool"  # every call answered: safe to resend


def test_rate_limit_after_sdk_retries_stops_with_the_transcript() -> None:
    client = FakeClient(
        [
            reply(None, ("call_1", "tank_temperature", {"t_s": 7200})),
            api_error(openai.RateLimitError, 429),
        ]
    )
    result = run_agent(client, "fake", "Tank temperature after 2 hours?")

    assert result.stop_reason == "provider_unavailable"
    assert result.steps == 2
    assert "429" in result.detail
    assert [m["role"] for m in result.messages] == ["system", "user", "assistant", "tool"]


def test_bad_request_is_a_bug_not_a_stop_reason() -> None:
    client = FakeClient([api_error(openai.BadRequestError, 400)])
    with pytest.raises(openai.BadRequestError):
        run_agent(client, "fake", "Tank temperature?")
