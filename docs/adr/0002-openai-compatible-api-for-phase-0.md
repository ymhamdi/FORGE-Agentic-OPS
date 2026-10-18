# 0002. Use the OpenAI-compatible chat API, with Groq's free tier, for Phase 0

- Status: accepted
- Date: 2026-10-18

## Context

Phase 0 labs call an LLM directly, with no framework, to learn the tool-call loop. There is no paid API key. CLAUDE.md's fallback is a local model through Ollama, but the dev machine has under 1 GB of free disk; Ollama plus a small model needs several GB. The machine has integrated graphics only, so a local model would also be slow and weak at tool calling.

Groq offers a free API key with per-organization rate limits (on the order of 30 requests per minute and 1,000 per day; the account's limits page is authoritative). Its docs state that every hosted model supports tool calling, in the OpenAI chat-completions format, and that the OpenAI Python SDK works against `https://api.groq.com/openai/v1`.

## Decision

Labs use the **OpenAI Python SDK** with `base_url` and `api_key` from the environment (`FORGE_LLM_BASE_URL`, `FORGE_LLM_API_KEY`), and model ids from `FORGE_MODEL_FAST` / `FORGE_MODEL_STRONG`. Groq is the first backend.

## Alternatives

- **Groq's own `groq` SDK.** Same wire format, but it ties the code to one vendor; moving to Ollama later would mean a code change instead of a config change.
- **Ollama locally.** Free and private, but blocked by disk space today, and CPU-only inference is slow. Ollama also serves an OpenAI-compatible endpoint, so this decision keeps it one `.env` edit away.
- **Paid Anthropic or OpenAI keys.** Stronger models, but there is no budget for them in Phase 0.
- **LiteLLM or another abstraction layer.** Swaps providers easily, but hides the request/response format that Phase 0 exists to teach.

## Consequences

- Switching backends (Groq, Ollama, any OpenAI-compatible server) is a `.env` change.
- The labs learn the most widely used tool-calling wire format: `tools`, `tool_calls`, `role: "tool"` messages matched by `tool_call_id`.
- Free-tier rate limits are a real failure mode: Groq returns HTTP 429 with a `retry-after` header. Lab 0.2 handles it.
- Groq-specific features (built-in tools, remote MCP) are out of scope for now.
- Groq's gpt-oss models do not make parallel tool calls; the loop must still handle a list of calls, because other models do.
