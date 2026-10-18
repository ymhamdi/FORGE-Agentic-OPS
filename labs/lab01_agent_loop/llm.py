"""OpenAI-compatible client and model id, both from env (ADR 0002)."""

import os

from openai import OpenAI


def _env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(
            f"{name} is not set. Copy .env.example to .env, fill it in, "
            "and run with `uv run --env-file .env ...`."
        )
    return value


def make_client() -> OpenAI:
    # Short timeout: a hung request should fail the lab run, not stall it.
    return OpenAI(
        base_url=_env("FORGE_LLM_BASE_URL"), api_key=_env("FORGE_LLM_API_KEY"), timeout=30.0
    )


def fast_model() -> str:
    return _env("FORGE_MODEL_FAST")
