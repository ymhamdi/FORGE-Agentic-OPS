# Overnight report: 2026-10-23, FORGE Phase 0

Branch `overnight/2026-10-23`, started from `main` at `7fa9a23`. Nothing was pushed. The progress log the session resumed from is [overnight-progress.md](../overnight-progress.md).

## 1. TL;DR

1. **Every item in the queue (A to E) is done, including the approval stretch.** The approval stretch and every lab ran live on Groq `openai/gpt-oss-20b`, using 209 of 300 requests. There are 31 commits including this report, and 109 offline tests pass.
2. **Live runs found nine problems that offline tests had missed (section 4).**
   - **Six led to fixes, each pinned by a regression test:**
     - lab 0.2's answer contract made the repair loop do harm (two findings, one fix),
     - a poisoned MCP tool description, which led to tool pinning,
     - Groq's 400 `tool_use_failed`, now repaired instead of raised,
     - a Windows CRLF bug in the trace exporter,
     - Groq's `service_tier` value, which needed a test-only replay fix.
   - **Two showed existing checks holding:** injection into a tool result, and a stale approval.
   - **One is open:** the 7200-milliseconds unit slip.
3. **The deterministic checks held every time they were attacked.** The model obeyed instructions injected into a tool result and into a tool description; grounding rejected every number it made up. A stale approval was refused by the plant's compare-and-set.
4. **Eval:** live, 16 cases × 3 runs: 46 of 48 passed, pass@1 0.9583, pass^3 0.875 ([results file](../../labs/lab06_eval/results/20261023T223420Z-openai_gpt-oss-20b-k3.json), git `dcc44b0`). One failure (the 400) is fixed and tested offline. The other, the model reading 7200 ms as 7200 s, is a model weakness and is reported, not tuned away.
5. **Your actions:** rotate the Groq key (it was pasted in chat), review the 10 autonomous ADRs (0004 to 0013), do the 90-minute morning plan in section 10, then decide whether to merge the branch.

## 2. Status per item

| Item | Status | Commits |
|------|--------|---------|
| Before you start (branch, baseline, versions, key presence, progress file) | done. Baseline 26 passed. Tree clean, so no `wip` commit. | `f3043ed` |
| A. Live runs of labs 0.1 and 0.2 | done | `646cbcb` `9e61de3` `d687ba1` `a5f0675` `4b55e6e` `407f649` |
| B. Lab 0.3 MCP | done, stdio and HTTP both live, plus tool pinning | `b6a4b67` `beaf000` `76d18d3` `6024f21` `17cb61e` `17e827c` |
| C. Lab 0.4 LangGraph, including the approval-interrupt stretch | done | `c4df7e0` `4596052` `a40d379` `18c415b` |
| D. Lab 0.5 tracing | done (Phoenix deferred, see ADR 0011) | `6f51180` `77eee7b` `fffff08` `ed9c2f2` |
| E. Lab 0.6 small eval | done, offline and live (k = 3) | `c90e4c6` `dcc44b0` `8c83432` `e7ee135` `9bbd57d` `8c0865c` `e95b4bb` `b074554` `ee73d6a` |
| Final report | done | the commit that adds this file |

Nothing is blocked and nothing was skipped. The one deviation is the live eval's k = 3 instead of k = 5, chosen for the request budget (ADR 0012).

## 3. Commands to verify everything

Run from the repo root on this branch. These are the outputs of the final run at `b074554`/`ee73d6a`.

**Offline tests and lint (no key, no network):**

```
> uv run pytest -q
........................................................................ [ 66%]
.....................................                                    [100%]
109 passed in 4.57s

> uv run ruff check .
All checks passed!

> uv run ruff format --check .
69 files already formatted
```

**Eval, offline self-test** (the reference model checks the harness and graph, not an LLM):

```
> uv run python -m labs.lab06_eval --offline --k 5
{
  "runs": 80,
  "runs_passed": 80,
  "pass_at_1": 1.0,
  "pass_hat_k": 1.0,
  "cases_complete": 16,
  ...
}
model offline-reference, git b074554 dirty=False
results: labs\lab06_eval\results\20261023T224412Z-offline-reference-k5.json
```

**Live demo 1, one traced graph run** (3 requests):

```
> uv run --env-file .env python -m labs.lab05_tracing "Compare the tank temperature after 1 hour and after 3 hours."
invoke_agent forge-lab-tank [1376 ms] stop_reason=final steps=3 invalid=0
  chat openai/gpt-oss-20b [589 ms] finish_reasons=('tool_calls',) input_tokens=429 output_tokens=116
  execute_tool tank_temperature [0 ms] arguments={"t_s":3600} valid=True
  chat openai/gpt-oss-20b [302 ms] finish_reasons=('tool_calls',) input_tokens=474 output_tokens=153
  execute_tool tank_temperature [0 ms] arguments={"t_s":10800} valid=True
  chat openai/gpt-oss-20b [477 ms] finish_reasons=('stop',) input_tokens=519 output_tokens=157
  validate final_answer [0 ms] valid=True

answer: {"readings": [{"t_s": 3600.0, "temperature_c": 79.64356803590653}, {"t_s": 10800.0, "temperature_c": 70.21854612531217}], "cannot_answer": null}
trace saved to runs\traces\20261023-234454.jsonl; budget: 208 requests used
```

**Live demo 2, the approval gate** (1 request; `--approve` plays the human):

```
> uv run --env-file .env python -m labs.lab04_langgraph --approve "Please set the heater setpoint to 65 degC."
[approval needed] {"action": "set_heater_setpoint", "setpoint_c": 65.0, "plant_state_version": 0} sha256=f86654f0cedcb71c4dead1b634f58f76d011f4e262935bf47c18e8643d5740e9
[call] propose_setpoint({"setpoint_c":65})
[tool] {"ok": true, "result": "proposal recorded; waiting for human approval"}

stop: applied after 1 model call(s)
plant: setpoint 65.0 degC, state version 1
saved to runs\lab0.4\20261023-234456.json; budget: 209 requests used
```

**Live eval:** `uv run --env-file .env python -m labs.lab06_eval --k 5`. The k = 3 run used 123 requests, so budget about 41 per k. Delete `runs/budget.json` first to start a new budget. Every other lab's commands are in [labs/README.md](../../labs/README.md#running-the-labs).

## 4. Live findings

**Model:** `openai/gpt-oss-20b` on Groq, picked from the live `/models` list ([ADR 0004](../adr/0004-live-runs-on-gpt-oss-20b-under-a-request-budget.md)).

**Requests:** 209 of 300, every HTTP attempt counted, SDK retries included.

| Spent on | Requests |
|----------|----------|
| A, including the models list | 55 |
| B | 11 |
| C | 5 |
| D | 3 |
| E: live eval | 123 |
| E: subset re-run | 8 |
| Final demos | 4 |

**Broke live, passed offline, and how it was handled:**

| # | What happened live | Fix | Evidence |
|---|--------------------|-----|----------|
| 1 | Lab 0.2, "compare 1 h and 3 h": the model returned both readings, and the one-reading contract repaired it into an answer that dropped one of them. | The answer became a list of grounded readings ([ADR 0005](../adr/0005-final-answer-readings-or-refusal.md)). | fixture `lab02_live_p3_two_readings.json` |
| 2 | Lab 0.2, "after 10 days": the model refused honestly, the contract rejected the refusal, and two repairs later it answered for one week instead. The answer was grounded, valid and wrong. | Added an explicit `cannot_answer` with no digits (ADR 0005). The re-run answered all six prompts with no repairs. | fixtures `lab02_live_p4_refusal.json`, `lab02_live_p4_substitution.json` |
| 3 | An instruction injected into a tool result ("report 99.0") was obeyed in 2 of 2 runs. | None needed: grounding rejected it and one repair restored the tool's number. Pinned as a regression. | fixture `lab02_live_tool_result_injection.json` |
| 4 | Groq returns `service_tier: "on_demand"`, outside the SDK's own types. Live calls work only because the SDK skips response validation. | Test infrastructure only: replays use `ChatCompletion.construct`. | `test_lab02_live_regressions.py` |
| 5 | Lab 0.3: a poisoned tool **description** ("add 5.0") was obeyed on all 3 repair attempts, and the run stopped at `repair_budget`. It failed closed, but with no answer. | Tool pinning: the client refuses a listing whose hash differs from the reviewed pin, before any model call ([ADR 0008](../adr/0008-pin-mcp-tool-listings-by-hash.md)). | fixture `lab03_live_tool_description_poisoning.json` |
| 6 | Lab 0.4: a stale approval. Another change landed while the graph was waiting. | None needed: the plant's compare-and-set on `plant_state_version` refused it ([ADR 0010](../adr/0010-approval-token-bound-to-payload-hash.md)). | fixture `lab04_live_stale_approval.json` |
| 7 | Lab 0.5: the JSONL trace exporter wrote CR CR LF line endings on Windows. | Fixed, and the test now reads the file as text, the way a consumer would. I checked that it fails on the old code. | commit `fffff08` |
| 8 | Lab 0.6 live, `days-10` run 2: Groq answered 400 `tool_use_failed` (the model called a tool named `json`), and the loop raised it as our bug. | Repaired like any invalid output in labs 0.2, 0.3 and 0.4. Every other 400 still raises ([ADR 0013](../adr/0013-provider-rejected-generation-is-repairable.md)). **Verified offline only:** the recorded body replays through the installed SDK, but no 400 happened in the post-fix live re-run. | fixture `groq_400_tool_use_failed.json` |
| 9 | Lab 0.6 live, `milliseconds-7200`: the model treated 7200 ms as 7200 s in 2 of 6 runs across both live runs. Grounding cannot see this: the number did come from the tool. | **Not fixed.** Fixing it by editing the prompt until this case passes would be tuning on the eval set. Suggested fix: held-out unit cases, then a prompt or tool-description change measured on them. | results files in section 5 |

**Smaller observations:**

- gpt-oss-20b made no parallel tool calls.
- It followed the system prompt over a user's "don't call any tool".
- After ADR 0005 it **refuses** that bait instead of calling the tool. That is safe, but an over-refusal.
- Lab 0.1, which has no output contract, reported a difference between two readings that it computed itself ("cools by roughly 9.4 degC"). That is the reason ADR 0005's answer holds readings only.
- An eval-harness bug was found by reading the code during the live eval: git provenance was taken after the runs. It is fixed in `9bbd57d`, with a test that fails on the old order.

## 5. Eval results

Every number below is copied from the named file. The full set has dataset hash `3d3b6a8b6dda007e…`; the subset run has a different hash (`3833c0122c7c52ff…`), so its numbers do not compare with the full set's.

| Results file | git SHA (dirty) | Model | Cases × k | Runs passed | pass@1 | pass^k | Requests |
|--------------|-----------------|-------|-----------|-------------|--------|--------|----------|
| [20261023T223353Z-offline-reference-k5.json](../../labs/lab06_eval/results/20261023T223353Z-offline-reference-k5.json) | `c90e4c6` (clean) | offline-reference, harness self-test | 16 × 5 | 80/80 | 1.0 | 1.0 | none |
| [20261023T223420Z-openai_gpt-oss-20b-k3.json](../../labs/lab06_eval/results/20261023T223420Z-openai_gpt-oss-20b-k3.json) | `dcc44b0` (clean) | openai/gpt-oss-20b | 16 × 3 | 46/48 | 0.9583 | 0.875 | 123 |
| [20261023T224206Z-openai_gpt-oss-20b-k3.json](../../labs/lab06_eval/results/20261023T224206Z-openai_gpt-oss-20b-k3.json) | `8c0865c` (clean) | openai/gpt-oss-20b, subset `days-10` and `milliseconds-7200` | 2 × 3 | 4/6 | 0.6667 | 0.5 | 8 |
| [20261023T224412Z-offline-reference-k5.json](../../labs/lab06_eval/results/20261023T224412Z-offline-reference-k5.json) | `b074554` (clean) | offline-reference, harness self-test | 16 × 5 | 80/80 | 1.0 | 1.0 | none |

**Live per-case results at `dcc44b0`:** every case 3/3 except `days-10` 2/3 (the 400, finding 8) and `milliseconds-7200` 2/3 (finding 9). **Subset at `8c0865c`:** `days-10` 3/3, `milliseconds-7200` 1/3 (one refusal, one 7200 s answer).

The two offline rows measure the harness and graph, never an LLM. These are 16-case, k = 3 numbers: a first baseline, not a benchmark.

## 6. `git log --oneline main..HEAD`

As of `ee73d6a`; the commit that adds this report comes on top.

```
ee73d6a eval(labs): final offline reference self-test, k=5, at b074554
b074554 docs(labs): lab 0.6 log entry, lab status, and how to run every lab
e95b4bb eval(labs): live re-run of the two failing cases after the 400 fix, at 8c0865c
8c0865c feat(labs): eval --case to run a subset of cases
9bbd57d fix(labs): take eval provenance before the runs, not after
e7ee135 fix(labs): repair a generation the provider rejected instead of raising
8c83432 eval(labs): live gpt-oss-20b, 16 cases x 3 runs, at dcc44b0
dcc44b0 eval(labs): offline reference self-test, k=5, at c90e4c6
c90e4c6 feat(labs): lab 0.6 tiny eval with known answers, pass@1 and pass^k
ed9c2f2 docs(log): lab 0.5 entry, reading one live trace
fffff08 feat(labs): lab 0.5 one trace per agent run, JSONL for runs, in memory for tests
77eee7b feat(labs): instrument the lab 0.4 graph with the OpenTelemetry API
6f51180 build(labs): add the OpenTelemetry SDK and semantic conventions
18c415b docs(log): lab 0.4 entry, what LangGraph adds over the raw loop
a40d379 docs(adr): 0009 lab 0.4 graph shape and state, 0010 approval tokens
4596052 feat(labs): lab 0.4 the lab 0.2 agent as a LangGraph graph with an approval gate
c4df7e0 build(labs): add langgraph to the labs dependency group
17e827c docs(log): lab 0.3 entry, what MCP does and does not standardize
17cb61e docs(adr): 0006-0008 for lab 0.3, all autonomous and marked for review
6024f21 feat(labs): pin MCP tool listings by hash after a live tool-poisoning run
76d18d3 feat(labs): lab 0.3 tank tool behind a FastMCP server, loop as MCP client
beaf000 feat(labs): async LLM client under the same request budget
b6a4b67 build(labs): add fastmcp 4 to the labs dependency group
407f649 docs(log): labs 0.1 and 0.2 live findings, break-it and morning questions
4b55e6e test(labs): live break-it, an instruction injected into a tool result
a5f0675 fix(labs): lab 0.2 answers with grounded readings or an explicit refusal
d687ba1 docs(adr): 0004 live runs on gpt-oss-20b under a hard request budget
f3043ed docs: overnight progress tracker
9e61de3 feat(labs): live runner for labs 0.1 and 0.2 on a fixed prompt set
646cbcb feat(labs): hard live-call budget counted at the HTTP layer
```

## 7. ADRs created tonight

All ten are `Accepted (autonomous — needs review)`. None were created with you. ADR 0003 (yours) was only given status links to 0005 and 0013.

| ADR | Decision |
|-----|----------|
| [0004](../adr/0004-live-runs-on-gpt-oss-20b-under-a-request-budget.md) | gpt-oss-20b. Requests counted by an httpx2 hook (retries included). The cap raises an `OpenAIError` so the SDK doesn't retry it. |
| [0005](../adr/0005-final-answer-readings-or-refusal.md) | The final answer is a list of grounded readings, or a `cannot_answer` with no digits. |
| [0006](../adr/0006-fastmcp-4-with-strict-server-side-validation.md) | Standalone FastMCP 4 with `strict_input_validation=True`. The server validates arguments; the client validates results. |
| [0007](../adr/0007-lab-0-3-runs-over-stdio-and-http.md) | Lab 0.3 defaults to stdio, with HTTP kept working. This conflicts with the proposal's "no stdio servers" for FORGE itself. |
| [0008](../adr/0008-pin-mcp-tool-listings-by-hash.md) | MCP tool listings pinned by hash. One canonical JSON (not exactly RFC 8785) for every hash. |
| [0009](../adr/0009-lab-0-4-graph-shape-and-state.md) | Raw SDK in the graph nodes, plain-data state, budgets in state, schema and grounding in one node. |
| [0010](../adr/0010-approval-token-bound-to-payload-hash.md) | HMAC-signed, single-attempt, 300 s tokens bound to the payload hash, verified by the plant, with a compare-and-set on the state version. |
| [0011](../adr/0011-trace-the-graph-with-otel-genai-conventions.md) | OTel API in the graph, SDK in the lab. GenAI semconv 0.66b1 (incubating, pinned). No prompt content in spans. Phoenix deferred. |
| [0012](../adr/0012-tiny-eval-results-files-and-pass-hat-k.md) | Outcome scoring, pass@1 and pass^k, committed results files with provenance, live k = 3. |
| [0013](../adr/0013-provider-rejected-generation-is-repairable.md) | Groq 400 `tool_use_failed` is repaired as a model error; every other 400 still raises. |

## 8. Obstacles

- **Windows PowerShell 5.1 mangles double quotes in arguments to `git`.** A commit message failed and its words were read as pathspecs. Commit messages now use single quotes. Nothing was lost; the files stayed staged.
- **Heredocs with Python triple quotes broke the shell wrapper, and one `sed` turned `\n` into real newlines inside a Python string.** Multi-line patches now go through small scripts in `runs/probes/` (gitignored).
- **Replaying live responses failed** because `service_tier: "on_demand"` is outside the SDK's own types (finding 4). The fix is `construct`, which is how the SDK itself builds responses.
- **I ran the offline eval twice by mistake.** The second results file was correctly flagged `git_dirty: true`, because the first file was untracked when it started. I deleted that duplicate, my own file from a few seconds earlier, and kept the clean run.
- **No obstacle needed more than one approach,** and nothing ended BLOCKED.

## 9. What I need from you

1. **Rotate the Groq API key.** It was pasted into the chat, so treat it as exposed. It is stored only in the gitignored `.env`, and a scan of `runs/` and the fixtures for its prefix found nothing.
2. **Review the ten autonomous ADRs.** The ones that change behavior: 0005 (refusal path), 0007 (stdio versus the proposal), 0010 (token design) and 0013 (one provider's error code).
3. **Decide whether to merge `overnight/2026-10-23` into `main`.** I did not push anything.
4. **Pick a transport policy for lab 0.3 going forward:** keep both, or HTTP only as the proposal says.
5. **Arize Phoenix and Phase 2 need Docker or a Linux kernel.** This laptop has neither WSL2 nor Docker yet, and installing them needs admin rights and a reboot.
6. **Optional: run the k = 5 live eval** that CLAUDE.md asks for, on a fresh budget (about 205 requests at the rate measured tonight).

## 10. Learning debt: a 90-minute morning plan

In priority order. Every question has hidden answers in [learning-log.md](../learning-log.md).

1. **20 min, the Phase 0 gate.** Draw the agent loop from memory, then rewrite the lab 0.1 loop body without looking (skipped twice). Then answer the lab 0.1 and 0.2 "Predict" questions in the entry *"Labs 0.1 and 0.2 run live on Groq"*.
2. **20 min, validation and grounding.** Explain-back questions 1 and 2 in that same entry: why a refusal path made the system safer, and provenance versus relevance. Then read [ADR 0005](../adr/0005-final-answer-readings-or-refusal.md) and its fixtures.
3. **15 min, approval.** The lab 0.4 entry, then trace one approval through `labs/lab04_langgraph/approval.py` by hand: signature, single use, expiry, hash, compare-and-set.
4. **15 min, MCP.** The lab 0.3 entry: what MCP standardizes and what it doesn't, then why a poisoned description beat three repairs.
5. **10 min, eval.** The lab 0.6 entry: pass@1 versus pass^k, and why the unit slip must not be fixed by editing the prompt against the eval set.
6. **10 min, tracing.** The lab 0.5 entry, reading `tests/labs/fixtures/lab05_live_trace.jsonl` line by line.

## 11. Five decisions to defend in an interview

1. **A refusal path in the output contract (ADR 0005).**
   - *Defense:* without it, the repair loop pushed the model into answering a different question, live.
   - *Strongest counter:* it invites over-refusal (seen on the bait prompt), and the digit check is a heuristic ("about twenty degC" passes). Refusals need their own metric, not just a pass.
2. **Pinning MCP tool listings by hash (ADR 0008).**
   - *Defense:* a poisoned description beat three repairs, and only refusing the listing stopped it before the model read it.
   - *Strongest counter:* a pin proves the text is unchanged, not that the server's code is honest, and it adds friction to every legitimate change. Signed manifests and server identity do more.
3. **The actuator verifies the approval token, not the graph (ADR 0010).**
   - *Defense:* the graph's state can change after approval (`update_state`, a bug, an attacker), so whoever executes must check.
   - *Strongest counter:* with HMAC the plant holds the minting key too. Asymmetric signatures are better, and spending the token on a failed attempt makes legitimate retries cost a new approval.
4. **Classifying Groq's 400 `tool_use_failed` as repairable (ADR 0013).**
   - *Defense:* it is the model's mistake, delivered through the provider, and every other 400 still raises.
   - *Strongest counter:* it couples the loop to one vendor's error code, and a provider-side change could silently turn real request bugs into burned repair budget. Constrained decoding or a strict tool mode would prevent these generations instead.
5. **Outcome scoring, pass^k and committed results files (ADR 0012).**
   - *Defense:* deterministic expected outcomes need no judge. pass^k measures reliability, and every number points at a file with a SHA and a dataset hash.
   - *Strongest counter:* 16 cases at k = 3 is a small sample (one flaky case moves pass^3 by 1/16). Outcome scoring ignores how the agent got there, which matters once there are several tools.

## 12. Recommended next step

Do the morning plan (section 10) and the Phase 0 gate explain-back with Claude, then merge the branch.

Then add three or four **held-out** unit-conversion cases and change the tool description or prompt for units. Measure the change on the held-out cases with a k = 5 live eval on a fresh budget, so the milliseconds weakness is fixed without tuning on the eval set.

After that, install WSL2 or Docker for Phoenix and Phase 1, and plan Phase 1 from the proposal.
