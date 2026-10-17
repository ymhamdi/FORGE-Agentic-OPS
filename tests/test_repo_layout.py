"""Mechanical checks for the repo conventions in CLAUDE.md."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Exact names, so a case slip like Docs/ fails on Linux CI.
LAYOUT = [
    "labs",
    "sim",
    "pipelines",
    "twin",
    "mcp_servers",
    "agents",
    "governance",
    "evals",
    "infra",
    "docs",
    "tests",
]

# CLAUDE.md sends every session to these; they once existed only as a PDF.
DOCS_NAMED_IN_CLAUDE_MD = ["docs/PROPOSAL.md", "docs/learning-log.md", "docs/adr"]

MD_LINK = re.compile(r"\]\(([^)\s]+)\)")


def test_layout_matches_claude_md() -> None:
    present = {p.name for p in ROOT.iterdir() if p.is_dir()}
    missing = [d for d in LAYOUT if d not in present]
    assert not missing, f"missing top-level dirs: {missing}"


def test_docs_named_in_claude_md_exist() -> None:
    missing = [d for d in DOCS_NAMED_IN_CLAUDE_MD if not (ROOT / d).exists()]
    assert not missing, f"CLAUDE.md points at missing docs: {missing}"


def _markdown_files() -> list[Path]:
    """Every .md file outside hidden dirs (.venv, .git, tool caches)."""
    return [
        p
        for p in ROOT.rglob("*.md")
        if not any(part.startswith(".") for part in p.relative_to(ROOT).parts)
    ]


def test_relative_markdown_links_resolve() -> None:
    broken = []
    for md in _markdown_files():
        for target in MD_LINK.findall(md.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if not (md.parent / target.split("#", 1)[0]).exists():
                broken.append(f"{md.relative_to(ROOT)} -> {target}")
    assert not broken, f"broken relative links: {broken}"


def test_env_example_declares_model_ids() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    keys = {ln.split("=", 1)[0].strip() for ln in lines if "=" in ln and not ln.startswith("#")}
    assert {"FORGE_MODEL_FAST", "FORGE_MODEL_STRONG"} <= keys


def test_adrs_are_numbered() -> None:
    adrs = [p.name for p in (ROOT / "docs" / "adr").glob("*.md") if p.name != "TEMPLATE.md"]
    assert adrs, "expected at least ADR 0001"
    bad = [n for n in adrs if not re.fullmatch(r"\d{4}-[a-z0-9-]+\.md", n)]
    assert not bad, f"ADR names must be NNNN-title.md: {bad}"
