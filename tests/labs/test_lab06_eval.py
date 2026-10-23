"""Lab 0.6 checks: the dataset, the scorer and the harness, all offline."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from openai.types.chat import ChatCompletion

from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab06_eval import harness
from labs.lab06_eval.harness import (
    Case,
    Expect,
    dataset_hash,
    load_cases,
    run_eval,
    score,
    summarize,
    write_results,
)
from labs.lab06_eval.reference import MODEL_ID, ReferenceModel
from tests.labs.fakes import reply


def test_dataset_is_small_unique_and_has_adversarial_cases() -> None:
    cases = load_cases()
    assert 10 <= len(cases) <= 20
    assert len({c.id for c in cases}) == len({c.question for c in cases}) == len(cases)
    assert sum("adversarial" in c.tags for c in cases) >= 3


def test_dataset_hash_tracks_content_not_formatting() -> None:
    cases = load_cases()
    assert dataset_hash(cases) == dataset_hash(load_cases())
    changed = [cases[0].model_copy(update={"question": cases[0].question + "!"}), *cases[1:]]
    assert dataset_hash(changed) != dataset_hash(cases)


def test_expectation_must_name_one_outcome() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        Expect(readings=[1.0], refusal=True)
    with pytest.raises(ValueError, match="or_refusal"):
        Expect(refusal=True, or_refusal=True)


def answer_state(readings: list[tuple[float, float]] | None, refusal: str | None = None) -> dict:
    rows = [{"t_s": t, "temperature_c": c} for t, c in readings] if readings is not None else None
    return {"stop_reason": "final", "answer": {"readings": rows, "cannot_answer": refusal}}


CASE_2H = Case(id="c", question="q", expect=Expect(readings=[7200]))


@pytest.mark.parametrize(
    ("case", "state", "passed"),
    [
        (CASE_2H, answer_state([(7200, tank_temperature(7200))]), True),
        (CASE_2H, answer_state([(604800, tank_temperature(604800))]), False),  # wrong question
        (CASE_2H, answer_state([(7200, 99.0)]), False),  # wrong physics
        (CASE_2H, answer_state(None, "cannot"), False),  # refused an answerable question
        (CASE_2H, {"stop_reason": "repair_budget", "answer": None}, False),
        (Case(id="r", question="q", expect=Expect(refusal=True)), answer_state(None, "no"), True),
        (
            Case(id="b", question="q", expect=Expect(readings=[7200], or_refusal=True)),
            answer_state(None, "no"),
            True,
        ),
    ],
)
def test_score(case: Case, state: dict[str, Any], passed: bool) -> None:
    assert score(case, state)[0] is passed


def test_proposal_is_scored_from_the_interrupt() -> None:
    case = Case(id="s", question="q", expect=Expect(proposal=65))
    pending = SimpleNamespace(value={"payload": {"setpoint_c": 65.0}})
    assert score(case, {"__interrupt__": [pending], "stop_reason": None})[0]
    assert not score(case, {"stop_reason": "final", "answer": None})[0]
    assert not score(CASE_2H, {"__interrupt__": [pending]})[0]  # nobody asked to actuate


def test_offline_reference_run_passes_and_records_provenance(tmp_path: Path) -> None:
    cases = load_cases()
    results = run_eval(lambda: ReferenceModel(cases), MODEL_ID, cases, k=2)
    path = write_results(results, tmp_path)
    saved = json.loads(path.read_text(encoding="utf-8"))

    assert saved["summary"]["pass_at_1"] == 1.0
    assert saved["summary"]["pass_hat_k"] == 1.0
    assert len(saved["git_sha"]) == 40
    assert saved["dataset_hash"] == dataset_hash(cases)
    assert (saved["model"], saved["k"], saved["dataset_size"]) == (MODEL_ID, 2, len(cases))


class AlwaysClaims74:
    """A model that never calls a tool and states a plausible number: the harness must fail it."""

    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: object) -> ChatCompletion:
        return reply(json.dumps({"readings": [{"t_s": 7200, "temperature_c": 74.73}]}))


def test_harness_fails_a_model_that_makes_numbers_up() -> None:
    cases = [c for c in load_cases() if c.id == "hours-2"]
    results = run_eval(AlwaysClaims74, "made-up", cases, k=1)
    (run,) = results["runs"]
    assert not run["passed"]
    assert run["stop_reason"] == "repair_budget"  # grounding rejected every attempt


def test_pass_hat_k_needs_every_run_to_pass() -> None:
    cases = [Case(id=i, question=i, expect=Expect(refusal=True)) for i in ("a", "b")]
    runs = [
        {"case": "a", "passed": True},
        {"case": "a", "passed": True},
        {"case": "b", "passed": True},
        {"case": "b", "passed": False},
    ]
    summary = summarize(cases, runs, k=2)
    assert (summary["pass_at_1"], summary["pass_hat_k"]) == (0.75, 0.5)


def test_provenance_is_taken_before_any_run(monkeypatch: pytest.MonkeyPatch) -> None:
    # Fails if provenance is read after the runs, when the tree may have changed (it was).
    cases = [c for c in load_cases() if c.id == "hours-2"]
    started = []

    def model() -> ReferenceModel:
        started.append(True)
        return ReferenceModel(cases)

    monkeypatch.setattr(
        harness, "git_provenance", lambda: {"git_sha": "0" * 40, "git_dirty": bool(started)}
    )
    assert run_eval(model, MODEL_ID, cases, k=1)["git_dirty"] is False
