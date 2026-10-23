# 0004. Run the live labs on gpt-oss-20b under a hard request budget

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23

## Context

The labs had only run against a scripted fake client. The overnight session had to run them live against Groq's free tier, unattended, within 300 HTTP requests for the whole night.

On 2026-10-23, Groq's `/models` listed: `allam-2-7b`, `canopylabs/orpheus-arabic-saudi`, `canopylabs/orpheus-v1-english`, `meta-llama/llama-prompt-guard-2-22m`, `meta-llama/llama-prompt-guard-2-86m`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `openai/gpt-oss-safeguard-20b`, `qwen/qwen3.8-27b`, `whisper-large-v3`, `whisper-large-v3-turbo`.

The OpenAI SDK retries 408, 409, 429 and 5xx on its own (`max_retries`, Retry-After honored up to 120 s). Counting `create()` calls would therefore undercount what the provider actually sees.

## Decision

- **Model:** `openai/gpt-oss-20b`, the model `.env.example` already configures as `FORGE_MODEL_FAST`. `openai/gpt-oss-120b` stays the strong model.
- **Budget:** an httpx2 request hook counts every HTTP attempt, retries included, into `runs/budget.json`. That file is shared across processes and survives restarts. Once the count reaches `FORGE_LLM_REQUEST_BUDGET`, the hook raises `BudgetExhausted`. It subclasses `OpenAIError`, which the installed SDK (openai 3.35.1) re-raises at once instead of retrying or wrapping it in `APIConnectionError`.
- **Retries:** `max_retries=3`, up from the SDK default of 2.

## Alternatives

- **`gpt-oss-120b` for everything.** A stronger model, but it costs more tokens per request against the same free-tier limits, and CLAUDE.md says to use the cheap model for dev loops.
- **`qwen/qwen3.8-27b`.** Tool calling was not verified tonight. Switching models mid-session would also have confounded the live findings.
- **`gpt-oss-safeguard-20b`.** A safety-classification model, not a general assistant.
- **Count in the agent loop.** That misses SDK retries and every caller outside the loop (`models.list`, future labs).
- **Raise a plain exception from the hook.** The SDK would treat it as a connection error, retry it, and finally raise `APIConnectionError`. Lab 0.2 maps that to `provider_unavailable`, a misleading stop reason. `tests/labs/test_llm_budget.py` pins the real behavior.

## Consequences

- The budget is a hard cap that holds across processes. Deleting `runs/budget.json` resets it.
- A run that hits the cap raises, so a batch stops loudly rather than producing partial results that look complete.
- Requests to the listing endpoint count too. That is correct: the limit is on what the provider sees.
- All live findings tonight hold for `gpt-oss-20b` only. Other models may fail differently: gpt-oss made no parallel tool calls tonight, for example.
